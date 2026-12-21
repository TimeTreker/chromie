from __future__ import annotations

import copy
import json
import logging
import math
from itertools import permutations
from typing import Any

import httpx
from referencing.jsonschema import DRAFT202012

from shared.chromie_runtime.llm_diagnostics import ollama_prompt_preflight_diagnostics
from shared.chromie_runtime.runtime_trace import TraceModule

from ..inference_compute import CognitionComputeClass
from ..settings import AgentServiceSettings
from .ollama_client import ResponseFormat
from .openai_protocol import bearer_headers, build_openai_chat_payload
from .sglang_client import SGLangClient, SGLangGenerationError
from .sglang_protocol import expose_ga_decoder_constraints, share_planner_schema_contracts

logger = logging.getLogger("chromie.agent.openai")


class OpenAICompatibleGenerationError(SGLangGenerationError):
    """Remote OpenAI-compatible transport failure with Chromie's typed inference facts."""


def check_canonical_schema(
    text: str, schema: dict[str, Any], *, purpose: str, model: str,
) -> None:
    """Re-apply the full request schema a remote decoder may not have enforced.

    Unparseable text is left to the role's own parser, which already owns that
    failure. Any schema violation is a typed, retryable model-contract failure.
    """

    from jsonschema import Draft202012Validator

    candidate = text.strip()
    if candidate.startswith("```"):
        candidate = candidate.split("\n", 1)[-1].rsplit("```", 1)[0]
    try:
        raw = json.loads(candidate)
    except json.JSONDecodeError:
        return
    errors = sorted(
        Draft202012Validator(schema).iter_errors(raw), key=lambda error: list(error.absolute_path)
    )
    if errors:
        raise OpenAICompatibleGenerationError(
            f"Remote model output violates the request schema: {errors[0].message[:300]}",
            failure_class="structured_output_validation",
            failure_domain="model_contract",
            architecture_attribution="not_evaluated",
            retryable=True,
            details={
                "purpose": purpose, "model": model,
                "schema_errors": [
                    {"path": "/".join(str(part) for part in error.absolute_path), "message": error.message[:300]}
                    for error in errors[:8]
                ],
                "result_trusted": False,
                "new_execution_allowed": False,
            },
        )


class OpenAICompatibleClient(SGLangClient):
    """Chromie model-client contract over any remote OpenAI-compatible chat service."""

    engine = "openai"

    TRACE_MODULE = TraceModule(
        name="agent.openai",
        component_type="model_client",
        implementation="OpenAICompatibleClient",
        schema_version=1,
    )

    def __init__(
        self,
        model: str,
        *,
        timeout_ms: int,
        purpose: str | None = None,
        compute_class: CognitionComputeClass | None = None,
        service_settings: AgentServiceSettings | None = None,
    ) -> None:
        configured = service_settings or AgentServiceSettings()
        self.openai_settings = configured.openai
        resolved_model = configured.openai.model_for_role(model, purpose=purpose)
        if not resolved_model:
            # OllamaClient would otherwise fall back to the local default tag.
            raise ValueError("AGENT_OPENAI_MODEL is required when AGENT_LLM_PROVIDER=openai")
        super().__init__(
            configured.openai.base_url,
            resolved_model,
            timeout_ms=max(int(timeout_ms), configured.openai.timeout_floor_ms),
            purpose=purpose,
            compute_class=compute_class,
            service_settings=configured,
        )

    def _log_init(self) -> None:
        logger.info(
            "openai_client_init purpose=%s compute_class=%s base_url=%s model=%s structured_output=%s "
            "timeout_ms=%s credential_env=%s credential_present=%s",
            self.purpose, self.compute_class.value, self.base_url, self.model,
            self.openai_settings.structured_output, self.timeout_ms,
            self.openai_settings.api_key_env, bool(self.openai_settings.api_key()),
        )

    def _request_headers(self) -> dict[str, str]:
        return bearer_headers(self.openai_settings.api_key())

    def _payload(
        self,
        prompt: str,
        *,
        system: str | None,
        options: dict[str, Any] | None,
        response_format: ResponseFormat,
        stream: bool,
    ) -> dict[str, Any]:
        return build_openai_chat_payload(
            model=self.model,
            messages=self._chat_messages(prompt, system=system),
            compute_class=self.compute_class,
            options=options,
            response_format=response_format,
            stream=stream,
            structured_output=self.openai_settings.structured_output,
        )

    async def _preflight(
        self,
        *,
        prompt: str,
        system: str | None,
        options: dict[str, Any],
        payload: dict[str, Any],
    ) -> None:
        # The character estimate screens against a local num_ctx; a remote service
        # has no tokenizer endpoint, so the estimate is logged and the service's
        # own context-length error is the authority.
        for diagnostic in ollama_prompt_preflight_diagnostics(
            prompt_chars=len(prompt),
            system_chars=len(system or ""),
            options=options,
            chars_per_token=self.prompt_chars_per_token_estimate,
            safety_margin_tokens=self.context_safety_margin_tokens,
        ):
            self._log_budget_diagnostic(min(diagnostic.level, logging.WARNING), diagnostic.render())

    def _parse_json(self, text: str, *, schema: dict[str, Any] | None = None) -> dict[str, Any]:
        # The schema travels with the request: this client is shared by concurrent
        # calls, so instance state could validate one answer against another's schema.
        parsed = super()._parse_json(text, schema=schema)
        if isinstance(schema, dict):
            check_canonical_schema(text, schema, purpose=self.purpose, model=self.model)
        return parsed


def _basalt_positional_choices(node: dict[str, Any]) -> None:
    """Basalt 0.7.1 applies a typed tail to every position of a mixed tuple."""
    prefix = node.get("prefixItems")
    if node.get("type") != "array" or not isinstance(prefix, list) or not prefix:
        return
    tail = node.get("items", True)
    # This lowering is for literal choices. Moving a schema that defines an
    # identifier or wraps an applicator could change another schema's references.
    if not all(isinstance(item, dict) and item.keys() <= {"type", "enum", "const"}
               and ("enum" in item or "const" in item) for item in prefix):
        return
    if isinstance(tail, dict) and not tail.keys() <= {"type", "enum", "const"}:
        return
    if all(item == tail for item in prefix):
        return  # Basalt's homogeneous item rule is already exact here.
    if node.keys() - {"type", "items", "prefixItems", "minItems", "maxItems",
                      "title", "description", "default", "examples", "$comment"}:
        return
    minimum = node.get("minItems", 0)
    maximum = node.get("maxItems")
    if tail is False:
        maximum = min(len(prefix), maximum) if maximum is not None else len(prefix)
        if minimum == maximum == len(prefix):
            return  # Already an exact closed tuple.
    # The on-wire expansion is quadratic in the number of allowed lengths.
    if maximum is None or minimum > maximum or (minimum + maximum) * (maximum - minimum + 1) // 2 > 4096:
        raise SGLangGenerationError(
            "Basalt cannot encode this positional array within its tuple expansion limit",
            failure_class="unsupported_capability", failure_domain="inference_runtime",
            architecture_attribution="basalt", retryable=False,
        )
    alternatives = []
    for length in range(minimum, maximum + 1):
        variant: dict[str, Any] = {"type": "array", "minItems": length, "maxItems": length, "items": False}
        if length:
            variant["prefixItems"] = prefix[:length] + [tail] * max(0, length - len(prefix))
        alternatives.append(variant)
    # Keep the original nodes addressable by JSON Pointer. Basalt compiles the
    # disjoint alternatives and Chromie validates the untouched role schema.
    node["anyOf"] = alternatives


def _basalt_required_array_members(node: dict[str, Any]) -> None:
    """Encode allOf/contains for finite string choices in Basalt's tuple grammar."""
    clauses = node.get("allOf")
    if node.get("type") != "array" or not clauses or not any("contains" in c for c in clauses if isinstance(c, dict)):
        return
    unsupported = SGLangGenerationError(
        "Basalt cannot encode the requested array membership constraints",
        failure_class="unsupported_capability", failure_domain="inference_runtime",
        architecture_attribution="basalt", retryable=False,
    )
    items = node.get("items")
    if (node.keys() - {"type", "items", "allOf", "minItems", "maxItems", "title", "description", "default", "examples", "$comment"}
            or not isinstance(items, dict) or items.keys() - {"enum", "type"}
            or items.get("type", "string") != "string"):
        raise unsupported
    domain = items.get("enum")
    if not isinstance(domain, list) or not all(isinstance(value, str) for value in domain):
        raise unsupported
    required: list[str] = []
    for clause in clauses:
        if not isinstance(clause, dict) or clause.keys() != {"contains"}:
            raise unsupported
        member = clause["contains"]
        if (not isinstance(member, dict) or member.keys() - {"type", "const", "enum"}
                or member.get("type", "string") != "string"):
            raise unsupported
        choices = member.get("enum", [member.get("const")])
        if len(choices) != 1 or choices[0] not in domain or member.get("const", choices[0]) != choices[0]:
            raise unsupported
        if choices[0] not in required:
            required.append(choices[0])
    minimum = max(node.get("minItems", 0), len(required))
    maximum = node.get("maxItems")
    if maximum is None or minimum > maximum or maximum > 32:
        raise unsupported
    # Bound total generated tuple positions before constructing any alternatives.
    if sum(n * math.perm(n, len(required)) for n in range(minimum, maximum + 1)) > 4096:
        raise unsupported
    alternatives = []
    for length in range(minimum, maximum + 1):
        for positions in permutations(range(length), len(required)):
            first = dict(zip(positions, required))
            prefix = []
            for index in range(length):
                if index in first:
                    prefix.append({"type": "string", "const": first[index]})
                else:
                    # Partition by the first occurrence of each required member.
                    later = {value for pos, value in first.items() if pos > index}
                    allowed = [value for value in domain if value not in later]
                    if not allowed:
                        break
                    prefix.append({"type": "string", "enum": allowed})
            if len(prefix) == length:
                alternatives.append({"type": "array", "minItems": length, "maxItems": length,
                                     "prefixItems": prefix, "items": False})
    node["anyOf"] = alternatives


def _basalt_wire_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Express equivalent constraints required by the Basalt grammar compiler."""
    wire = copy.deepcopy(schema)
    if "type" not in wire:
        for keyword in ("oneOf", "anyOf"):
            branches = wire.get(keyword)
            if isinstance(branches, list) and branches and all(
                isinstance(branch, dict) and branch.get("type") == "object" for branch in branches
            ):
                wire["type"] = "object"
                break
    pending = [wire]
    visited: set[int] = set()
    while pending:
        node = pending.pop()
        if not isinstance(node, dict) or id(node) in visited:
            continue
        visited.add(id(node))
        # Only visit original schemas. Generated tuples are already closed.
        pending.extend(DRAFT202012.subresources_of(node))
        items = node.get("items")
        if isinstance(items, dict) and items.get("enum") == [] and items.keys() <= {"type", "enum"}:
            prefix_length = len(node.get("prefixItems", []))
            node["items"] = False
            node["maxItems"] = min(node.get("maxItems", prefix_length), prefix_length)
        _basalt_positional_choices(node)
        _basalt_required_array_members(node)
    if wire.get("title") == "FastPlannerWorkAdvanceOutput":
        # Share only after lowering positional constraints. Repeating every
        # inline contract across decision states can exhaust the Plan deadline.
        share_planner_schema_contracts(wire)
    if (wire.get("title") == "GoalAssociationModelOutput"
            and wire.get("properties", {}).get("associations", {}).get("maxItems") != 0):
        association = wire.get("$defs", {}).get("GoalAssociationModelAssociation", {})
        if association and "oneOf" not in association:
            expose_ga_decoder_constraints(wire, ordered_subsets=False)
            # A valid update may both change a requirement and resolve a gap.
            # These complete shapes implement the original inclusive anyOf.
            if "oneOf" in association:
                association["anyOf"] = association.pop("oneOf")
    return wire


class LocalChatClient(SGLangClient):
    """Basalt and Strata share the local chat wire format and own their model execution."""

    def __init__(self, engine: str, endpoint: str, model: str, **kwargs: Any) -> None:
        self.engine = engine
        self.TRACE_MODULE = TraceModule(name=f"agent.{engine}", component_type="model_client",
                                        implementation=type(self).__name__, schema_version=1)
        super().__init__(endpoint, model, **kwargs)

    def _check_wire_error(self, status: int, body: str) -> None:
        if self.engine == "strata" or status == 400:
            try:
                envelope = json.loads(body)
            except json.JSONDecodeError:
                envelope = None
            error = envelope.get("error") if isinstance(envelope, dict) else None
            if isinstance(error, dict):
                if self.engine == "strata":
                    self._check_strata_error(status, error)
                elif error.get("type") == "invalid_request_error" and str(error.get("message", "")).startswith((
                    "grammar: schema: JSON schema conversion failed:",
                    "response_format schema must have type object at its root",
                )):
                    raise SGLangGenerationError(
                        "Basalt cannot compile the requested response schema",
                        failure_class="unsupported_capability", failure_domain="inference_runtime",
                        architecture_attribution=self.engine, retryable=False,
                        details={"purpose": self.purpose, "model": self.model, "status_code": status},
                    )
        super()._check_wire_error(status, body)

    def _check_strata_error(self, status: int, error: dict[str, Any]) -> None:
        # Strata returns the same structured error inside HTTP 502 and HTTP 200 SSE.
        message = str(error.get("message", ""))
        if error.get("code") == "structured_output_failed":
            if message.startswith("structured output was incomplete (finish_reason=length)"):
                kind, domain = "output_truncated", "llm_budget"
            elif message.startswith("structured output was incomplete (finish_reason="):
                kind, domain = "stream_transport_invalid", "provider_contract"
            else:
                kind, domain = "structured_output_validation", "model_contract"
        elif status == 400 and error.get("type") == "invalid_request_error" and message.startswith((
            "response_format schema must accept only JSON objects at its root",
            "response_format supports only local schema references",
        )):
            kind, domain = "unsupported_capability", "inference_runtime"
        else:
            return
        raise SGLangGenerationError(
            f"Strata rejected structured generation ({kind})",
            failure_class=kind, failure_domain=domain, architecture_attribution=self.engine,
            retryable=False, details={"purpose": self.purpose, "model": self.model, "status_code": status},
        )

    def _payload(self, prompt: str, *, system: str | None, options: dict[str, Any] | None,
                 response_format: ResponseFormat, stream: bool) -> dict[str, Any]:
        args = dict(options or {})
        args.pop("num_ctx", None)  # Host preflight bounds the request against the role budget.
        max_tokens = args.pop("num_predict", None)
        supported = {"temperature", "top_p", "top_k", "seed", "stop", "presence_penalty", "frequency_penalty"}
        unknown = args.keys() - supported
        if unknown:
            raise SGLangGenerationError(f"Unsupported sampling options: {sorted(unknown)}",
                                        failure_class="unsupported_capability", failure_domain="inference_runtime",
                                        architecture_attribution=self.engine, retryable=False)
        payload = {"model": self.model, "messages": self._chat_messages(prompt, system=system),
                   "stream": stream, **args}
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens
        if isinstance(response_format, dict):
            if self.engine == "basalt":
                response_format = _basalt_wire_schema(response_format)
            payload["response_format"] = {"type": "json_schema", "json_schema": {
                "name": "chromie_response", "schema": response_format, "strict": True,
            }}
        elif response_format == "json":
            payload["response_format"] = {"type": "json_object"}
        elif response_format != "text":
            raise ValueError("Unsupported local chat response format")
        return payload

    async def _preflight(self, *, prompt: str, system: str | None,
                         options: dict[str, Any], payload: dict[str, Any]) -> None:
        for diagnostic in ollama_prompt_preflight_diagnostics(
            prompt_chars=len(prompt), system_chars=len(system or ""), options=options,
            chars_per_token=self.prompt_chars_per_token_estimate,
            safety_margin_tokens=self.context_safety_margin_tokens,
        ):
            if self.engine == "basalt" and diagnostic.event == "llm_prompt_budget_exceeded":
                count, limit = await self._basalt_context_capacity(payload)
                self._require_context_capacity(count, limit, options, payload, diagnostic.fields)
                continue
            self._log_budget_diagnostic(diagnostic.level, diagnostic.render())
            if diagnostic.level >= logging.ERROR:
                raise SGLangGenerationError("Inference request exceeds its declared context window",
                                            failure_class="prompt_budget_exceeded", failure_domain="llm_budget",
                                            architecture_attribution="not_evaluated", retryable=False,
                                            details=dict(diagnostic.fields))

    async def _basalt_context_capacity(self, payload: dict[str, Any]) -> tuple[int, int]:
        # LocalChat generates text-only system/user messages using the deployment's
        # default chat template. Basalt counts these without taking a generation slot.
        try:
            async with httpx.AsyncClient(timeout=self.timeout_ms / 1000.0, trust_env=False) as client:
                # In Basalt 0.7.1 adaptive leaves the template kwargs at their
                # deployment defaults, even with Anthropic thinking on_request.
                usage = await client.post(f"{self.base_url}/messages/count_tokens", json={
                    "model": self.model, "messages": payload["messages"], "thinking": {"type": "adaptive"},
                })
                usage.raise_for_status()
                count = usage.json()["input_tokens"]
                models = await client.get(f"{self.base_url}/models")
                models.raise_for_status()
                limit, = [item["meta"]["n_ctx"] for item in models.json()["data"] if item["id"] == self.model]
                if type(count) is not int or count <= 0 or type(limit) is not int or limit <= 0:
                    raise ValueError("Invalid Basalt tokenizer or model capacity")
        except (httpx.HTTPError, KeyError, ValueError, TypeError) as exc:
            raise SGLangGenerationError(
                "Basalt prompt budget could not be verified with its serving tokenizer",
                failure_class="prompt_budget_unverified", failure_domain="llm_budget",
                architecture_attribution=self.engine, retryable=False,
                details={"purpose": self.purpose, "model": self.model,
                         "result_trusted": False, "new_execution_allowed": False},
            ) from exc
        return count, limit
