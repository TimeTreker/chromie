"""One request-level execution boundary for the Agent's configured model clients."""
from __future__ import annotations

import asyncio
import heapq
import json
import logging
from collections.abc import AsyncGenerator, Callable
from contextlib import aclosing
from dataclasses import asdict
from itertools import count
from typing import Any

import httpx
from jsonschema import Draft202012Validator, SchemaError

from shared.chromie_runtime.llm_diagnostics import new_llm_call_id

from ..inference_compute import compute_rank
from .inference_contract import (
    BackendSpec, InferenceBackend, InferenceError, InferenceEvent, InferenceReceipt,
    InferenceRequest, LayeredPrompt, ModelSpec, ResponseFormat, current_request_id,
    llm_failure_metadata,
)

logger = logging.getLogger("chromie.agent.inference")


def _failure(reason: str, message: str) -> InferenceError:
    return InferenceError(message, failure_class=reason, failure_domain="inference_runtime",
                          architecture_attribution="not_evaluated", retryable=False)


def _check_response_schema(schema: dict[str, Any]) -> None:
    """Validate large unions without rechecking identical Draft 2020-12 shapes."""
    if not isinstance(schema.get("oneOf"), list) or schema.get("$schema") not in (
        None, Draft202012Validator.META_SCHEMA["$id"],
    ):
        Draft202012Validator.check_schema(schema)
        return

    # The standard metaschema checks each of these child positions with the
    # same recursive #meta rule. Validate the container with valid placeholders
    # and each distinct child shape once. Literal instance data stays opaque.
    shapes: dict[str, Any] = {}
    pending: list[Any] = [schema]
    while pending:
        node = pending.pop()
        shape = node
        if isinstance(node, dict):
            shape = node.copy()
            for key in ("properties", "$defs"):
                children = node.get(key)
                if isinstance(children, dict):
                    shape[key] = dict.fromkeys(children, True)
                    pending.extend(children.values())
            for key in ("oneOf", "anyOf", "allOf", "prefixItems"):
                children = node.get(key)
                if isinstance(children, list):
                    shape[key] = [True] * len(children)
                    pending.extend(children)
            if "items" in node:
                shape["items"] = True
                pending.append(node["items"])
        shapes.setdefault(json.dumps(shape, separators=(",", ":")), shape)

    try:
        Draft202012Validator.check_schema({"$defs": {str(index): item for index, item in enumerate(shapes.values())}})
    except SchemaError:
        # Report the location in the original request.
        Draft202012Validator.check_schema(schema)


class RequestAdmission:
    """One pool per deployed endpoint. Highest waiting compute rank first, FIFO for ties."""

    def __init__(self, limit: int, max_waiting: int) -> None:
        if limit < 1 or max_waiting < 0:
            raise ValueError("invalid inference admission capacity")
        self.limit = limit
        self.max_waiting = max_waiting
        self.active = 0
        self.waiting: list[tuple[int, int, asyncio.Future[None]]] = []
        self.order = count()

    async def acquire(self, rank: int) -> None:
        if self.active < self.limit:
            self.active += 1
            return
        if len(self.waiting) >= self.max_waiting:
            raise _failure("resource_exhausted", "Inference admission queue is full")
        waiter = asyncio.get_running_loop().create_future()
        entry = (-rank, next(self.order), waiter)
        heapq.heappush(self.waiting, entry)
        try:
            await waiter
        except asyncio.CancelledError:
            if entry in self.waiting:
                self.waiting.remove(entry)
                heapq.heapify(self.waiting)
            elif not waiter.cancelled():
                self.release()
            raise

    def release(self) -> None:
        while self.waiting:
            _, _, waiter = heapq.heappop(self.waiting)
            if not waiter.done():
                waiter.set_result(None)
                return
        self.active -= 1


def _record(receipt: InferenceReceipt) -> None:
    logger.info("inference_receipt %s", json.dumps(asdict(receipt), separators=(",", ":")))


class InferenceRuntime:
    def __init__(self, backend: InferenceBackend, spec: BackendSpec, *,
                 model_spec: ModelSpec | None = None, admission: RequestAdmission | None = None,
                 record: Callable[[InferenceReceipt], None] = _record) -> None:
        self.backend = backend
        self.spec = model_spec or ModelSpec(backend.purpose, backend.model, spec)
        self.purpose = backend.purpose
        self.model = backend.model
        self.base_url = spec.endpoint
        self.timeout_ms = backend.timeout_ms
        self.compute_class = backend.compute_class
        self.admission = admission
        self.record = record

    def _check(self, request: InferenceRequest) -> None:
        if request.timeout_ms is not None and (type(request.timeout_ms) is not int or request.timeout_ms <= 0):
            raise _failure("invalid_request", "Request timeout must be a positive integer in milliseconds")
        if not isinstance(request.response_format, dict) and request.response_format not in {"text", "json"}:
            raise _failure("unsupported_capability", "Unrecognized output format")
        caps = self.spec.backend.capabilities
        required = ((request.stream, caps.streaming, "streaming"),
                    (request.require_native_schema, caps.native_schema, "native JSON Schema"),
                    (request.require_incremental_schema, caps.incremental_schema, "incremental structured streaming"),
                    (request.require_priority, caps.request_priority, "backend request priority"),
                    (request.require_confirmed_cancellation, caps.confirmed_cancellation, "confirmed cancellation"))
        for needed, supported, name in required:
            if needed and not supported:
                raise _failure("unsupported_capability", f"{self.spec.backend.name} does not support {name}")

        if request.require_native_schema and not isinstance(request.response_format, dict):
            raise _failure("invalid_request", "Native schema enforcement requires a JSON Schema")

    async def execute(self, request: InferenceRequest) -> AsyncGenerator[InferenceEvent, None]:
        """A task owns the deadline and closes the engine even if a consumer pauses."""
        loop = asyncio.get_running_loop()
        started = loop.time()
        rid = new_llm_call_id("inference")
        # Reserve one queue cell for the terminal event when output is backpressured.
        events: asyncio.Queue[InferenceEvent] = asyncio.Queue(maxsize=2)
        output_room = asyncio.Semaphore(1)
        worker = asyncio.create_task(self._run(request, rid, started, events, output_room))
        try:
            while True:
                event = await events.get()
                if event.kind == "terminal":
                    yield event
                    return
                output_room.release()
                yield event
        finally:
            if not worker.done():
                worker.cancel()
            await asyncio.gather(worker, return_exceptions=True)
            if worker.cancelled():
                # Cancellation before the worker's first instruction cannot enter its finally block.
                self.record(InferenceReceipt(
                    rid, self.spec.backend.name, self.model, self.spec.role, request.turn_id, "client_cancelled",
                    (loop.time() - started) * 1000, None, 0, "not_dispatched", None,
                    self.spec.backend.deployment or self.spec.backend.name, None, None,
                ))

    async def _run(
        self, request: InferenceRequest, rid: str, started: float,
        events: asyncio.Queue[InferenceEvent], output_room: asyncio.Semaphore,
    ) -> None:
        loop = asyncio.get_running_loop()
        first = None
        sequence = 0
        state = "failed"
        stop = "not_dispatched"
        acquired = False
        error: Exception | None = None
        chunks: list[str] = []
        dispatched_at: float | None = None
        backend_finished_at: float | None = None
        token = current_request_id.set(rid)
        args: dict[str, Any] = dict(system=request.system, options=dict(request.options),
                                    response_format=request.response_format, prompt_family=request.prompt_family,
                                    turn_id=request.turn_id, attempt=request.attempt)
        try:
            self._check(request)
            for option, ceiling in (("num_ctx", self.spec.context_window), ("num_predict", self.spec.max_output_tokens)):
                if ceiling is None:
                    continue
                limit = args["options"].setdefault(option, ceiling)
                if type(limit) is not int or not 0 < limit <= ceiling:
                    raise _failure("model_limit_exceeded", f"{option} exceeds the configured model contract")
            budget = min(self.timeout_ms, request.timeout_ms or self.timeout_ms)
            deadline = started + budget / 1000
            async with asyncio.timeout_at(deadline):
                if loop.time() >= deadline:
                    raise TimeoutError
                if isinstance(request.response_format, dict):
                    # Large role schemas can take seconds to check. Other requests must
                    # still receive their output, cancellations and timeout receipts.
                    try:
                        await asyncio.to_thread(_check_response_schema, request.response_format)
                    except SchemaError as exc:
                        raise _failure("invalid_schema", "Invalid JSON Schema: " + exc.message) from exc
                    if request.require_native_schema:
                        await asyncio.to_thread(self.backend.check_native_schema, request.response_format)
                if self.admission:
                    await self.admission.acquire(compute_rank(self.compute_class))
                    acquired = True
                dispatched_at = loop.time()
                stop = "unknown"
                if request.stream:
                    async with aclosing(self.backend.generate_stream(request.prompt, **args)) as stream:
                        async for delta in stream:
                            if first is None:
                                first = (loop.time() - started) * 1000
                            if request.response_format != "text":
                                chunks.append(delta)
                            await output_room.acquire()
                            sequence += 1
                            events.put_nowait(InferenceEvent(rid, sequence, "delta", delta))
                    backend_finished_at = loop.time()
                    stop = "terminal_observed"
                    if request.response_format != "text":
                        self._validate(json.loads("".join(chunks), strict=False), request.response_format)
                else:
                    if request.completion_evidence:
                        args["completion_evidence"] = True
                    output = await self.backend.generate(request.prompt, **args)
                    first = (loop.time() - started) * 1000
                    backend_finished_at = loop.time()
                    stop = "terminal_observed"
                    if request.response_format != "text":
                        candidate = (json.loads(output["message"]["content"], strict=False)
                                     if request.completion_evidence and isinstance(output, dict) else output)
                        self._validate(candidate, request.response_format)
                    if loop.time() >= deadline:
                        raise TimeoutError
                    sequence = 1
                    events.put_nowait(InferenceEvent(rid, sequence, "result", output))
                if loop.time() >= deadline:
                    raise TimeoutError
                state = "completed"
        except asyncio.CancelledError:
            state = "client_cancelled"
        except (TimeoutError, httpx.TimeoutException):
            state = "timeout"
            error = _failure(state, "Inference request timed out")
        except Exception as exc:
            error = exc
            failure = llm_failure_metadata(exc)
            state = str(failure["failure_class"])
            if isinstance(exc, httpx.TransportError):
                state = "network_error"
            elif failure.get("status_code") in {429, 503, 507}:
                state = "resource_exhausted"
            if state == "unclassified_model_failure":
                state = "failed"
        finally:
            current_request_id.reset(token)
            if acquired and self.admission:
                self.admission.release()
            receipt = InferenceReceipt(
                rid, self.spec.backend.name, self.model, self.spec.role, request.turn_id, state,
                (loop.time() - started) * 1000, first, sequence, stop,
                str(llm_failure_metadata(error)["failure_class"]) if error else None,
                self.spec.backend.deployment or self.spec.backend.name,
                (dispatched_at - started) * 1000 if dispatched_at is not None else None,
                ((backend_finished_at or loop.time()) - dispatched_at) * 1000 if dispatched_at is not None else None,
            )
            events.put_nowait(InferenceEvent(rid, sequence + 1, "terminal", receipt=receipt, error=error))
            self.record(receipt)

    @staticmethod
    def _validate(candidate: Any, response_format: ResponseFormat) -> None:
        if not isinstance(candidate, dict):
            raise _failure("structured_output_invalid", "Expected one JSON object")
        if isinstance(response_format, dict):
            violation = next(Draft202012Validator(response_format).iter_errors(candidate), None)
            if violation is not None:
                raise _failure("structured_output_validation", "Output violates the requested schema at " + violation.json_path)

    async def generate(self, prompt: str | LayeredPrompt, *, system: str | None = None,
                       options: dict[str, Any] | None = None, response_format: ResponseFormat = "text",
                       prompt_family: str | None = None, turn_id: str | None = None, attempt: int | None = None,
                       completion_evidence: bool = False) -> str | dict[str, Any]:
        request = InferenceRequest(prompt, system, options or {}, response_format, prompt_family=prompt_family,
                                   turn_id=turn_id, attempt=attempt, completion_evidence=completion_evidence)
        result: str | dict[str, Any] | None = None
        async with aclosing(self.execute(request)) as events:
            async for event in events:
                if event.error:
                    raise event.error
                if event.kind == "result":
                    result = event.value
                elif event.kind == "terminal" and result is not None:
                    return result
        raise _failure("missing_result", "Inference completed without a result")

    async def generate_stream(self, prompt: str | LayeredPrompt, *, system: str | None = None,
                              options: dict[str, Any] | None = None, response_format: ResponseFormat = "text",
                              prompt_family: str | None = None, turn_id: str | None = None,
                              attempt: int | None = None) -> AsyncGenerator[str, None]:
        request = InferenceRequest(prompt, system, options or {}, response_format, stream=True,
                                   prompt_family=prompt_family, turn_id=turn_id, attempt=attempt)
        async with aclosing(self.execute(request)) as events:
            async for event in events:
                if event.error:
                    raise event.error
                if event.kind == "delta" and isinstance(event.value, str):
                    yield event.value
