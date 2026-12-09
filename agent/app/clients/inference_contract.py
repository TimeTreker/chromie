"""Model execution contracts shared by cognitive callers and backend adapters."""
from __future__ import annotations

import json
from collections.abc import AsyncGenerator
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

import httpx

from ..inference_compute import CognitionComputeClass

current_request_id: ContextVar[str | None] = ContextVar("inference_request_id", default=None)

ResponseFormat = Literal["text", "json"] | dict[str, Any]


@dataclass(frozen=True)
class LayeredPrompt:
    """Stable prompt layers plus the volatile session/turn suffix.

    The engine owns tokenization and KV-cache lifetime.  This value only makes
    the request prefix explicit so role-local builders cannot accidentally put
    turn state ahead of otherwise reusable material.
    """

    identity_world: tuple[str, ...] = ()
    operating_contract: tuple[str, ...] = ()
    capability_contract: tuple[str, ...] = ()
    volatile_suffix: str = ""

    @classmethod
    def promote(
        cls,
        rendered_prompt: str,
        *,
        identity_world: tuple[str, ...] = (),
        operating_contract: tuple[str, ...] = (),
        capability_contract: tuple[str, ...] = (),
    ) -> "LayeredPrompt":
        """Move exact rendered fragments ahead of the volatile suffix once."""

        suffix = str(rendered_prompt)
        layers = (identity_world, operating_contract, capability_contract)
        for fragments in layers:
            for fragment in fragments:
                if not fragment:
                    continue
                if fragment not in suffix:
                    raise ValueError(
                        "stable prompt fragment is absent from rendered prompt"
                    )
                suffix = suffix.replace(fragment, "", 1)
        return cls(
            identity_world=tuple(item for item in identity_world if item),
            operating_contract=tuple(
                item for item in operating_contract if item
            ),
            capability_contract=tuple(
                item for item in capability_contract if item
            ),
            volatile_suffix=suffix,
        )

    @staticmethod
    def _join(fragments: tuple[str, ...]) -> str:
        content = "".join(fragments).rstrip()
        return f"{content}\n\n" if content else ""

    def stable_layer_items(
        self,
        *,
        system: str | None,
    ) -> tuple[tuple[str, str], ...]:
        return (
            ("layer0_constitutional_foundation", system or ""),
            ("layer1_identity_world", self._join(self.identity_world)),
            ("layer2_operating_contract", self._join(self.operating_contract)),
            ("layer3_capability_contract", self._join(self.capability_contract)),
        )

    def render(self) -> str:
        return "".join(
            (
                self._join(self.identity_world),
                self._join(self.operating_contract),
                self._join(self.capability_contract),
                self.volatile_suffix,
            )
        )

    def __str__(self) -> str:
        return self.render()

    def __contains__(self, value: object) -> bool:
        return isinstance(value, str) and value in self.render()

    def casefold(self) -> str:
        return self.render().casefold()

    def index(self, value: str, *bounds: int) -> int:
        return self.render().index(value, *bounds)


class InferenceError(RuntimeError):
    """Typed inference failure with immediate domain facts, not causal judgment."""

    def __init__(
        self,
        message: str,
        *,
        failure_class: str,
        failure_domain: str,
        architecture_attribution: str,
        retryable: bool,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.failure_class = failure_class
        self.failure_domain = failure_domain
        self.architecture_attribution = architecture_attribution
        self.retryable = bool(retryable)
        self.details = dict(details or {})

    def metadata(self) -> dict[str, Any]:
        public_details = {
            key: value
            for key, value in self.details.items()
            if not str(key).startswith("_")
        }
        return {
            "failure_class": self.failure_class,
            "failure_domain": self.failure_domain,
            "architecture_attribution": self.architecture_attribution,
            "retryable": self.retryable,
            **public_details,
        }

    def incident_evidence(self) -> dict[str, Any]:
        value = self.details.get("_incident_evidence")
        return dict(value) if isinstance(value, dict) else {}


def llm_failure_metadata(exc: Exception) -> dict[str, Any]:
    """Return stable failure-domain facts without assigning root cause."""

    metadata = getattr(exc, "metadata", None)
    if callable(metadata):
        return dict(metadata())
    if isinstance(exc, httpx.TimeoutException):
        return {
            "failure_class": "timeout",
            "failure_domain": "inference_transport",
            "architecture_attribution": "not_evaluated",
            "retryable": True,
        }
    if isinstance(exc, httpx.HTTPError):
        return {
            "failure_class": "http_error",
            "failure_domain": "inference_transport",
            "architecture_attribution": "not_evaluated",
            "retryable": True,
        }
    if isinstance(exc, json.JSONDecodeError):
        return {
            "failure_class": "structured_output_invalid",
            "failure_domain": "model_contract",
            "architecture_attribution": "not_evaluated",
            "retryable": True,
        }
    if type(exc).__name__ == "ValidationError":
        return {
            "failure_class": "structured_output_validation",
            "failure_domain": "model_contract",
            "architecture_attribution": "not_evaluated",
            "retryable": True,
        }
    return {
        "failure_class": "unclassified_model_failure",
        "failure_domain": "model_or_runtime",
        "architecture_attribution": "not_evaluated",
        "retryable": False,
    }


@dataclass(frozen=True)
class BackendCapabilities:
    streaming: bool
    native_schema: bool
    incremental_schema: bool = True
    request_priority: bool = False
    confirmed_cancellation: bool = False


@dataclass(frozen=True)
class BackendSpec:
    name: str
    endpoint: str
    capabilities: BackendCapabilities
    deployment: str | None = None


@dataclass(frozen=True)
class ModelSpec:
    role: str
    model: str
    backend: BackendSpec
    context_window: int | None = None
    max_output_tokens: int | None = None


@dataclass(frozen=True)
class InferenceRequest:
    prompt: str | LayeredPrompt
    system: str | None = None
    options: dict[str, Any] = field(default_factory=dict)
    response_format: ResponseFormat = "text"
    completion_evidence: bool = False
    stream: bool = False
    require_native_schema: bool = False
    require_incremental_schema: bool = False
    require_priority: bool = False
    require_confirmed_cancellation: bool = False
    prompt_family: str | None = None
    turn_id: str | None = None
    attempt: int | None = None
    timeout_ms: int | None = None


@dataclass(frozen=True)
class InferenceReceipt:
    request_id: str
    backend: str
    model: str
    role: str
    turn_id: str | None
    state: str
    elapsed_ms: float
    first_output_ms: float | None
    output_events: int
    backend_stop: Literal["unknown", "terminal_observed", "not_dispatched"]
    failure_class: str | None
    backend_id: str
    admission_ms: float | None
    backend_elapsed_ms: float | None


@dataclass(frozen=True)
class InferenceEvent:
    request_id: str
    sequence: int
    kind: Literal["delta", "result", "terminal"]
    value: str | dict[str, Any] | None = None
    receipt: InferenceReceipt | None = None
    error: Exception | None = None


class InferenceBackend(Protocol):
    model: str
    base_url: str
    purpose: str
    timeout_ms: int
    compute_class: CognitionComputeClass

    def check_native_schema(self, schema: dict[str, Any]) -> None: ...

    async def generate(
        self, prompt: str | LayeredPrompt, *, system: str | None = None,
        options: dict[str, Any] | None = None, response_format: ResponseFormat = "text",
        prompt_family: str | None = None, turn_id: str | None = None, attempt: int | None = None,
        completion_evidence: bool = False,
    ) -> str | dict[str, Any]: ...

    def generate_stream(
        self, prompt: str | LayeredPrompt, *, system: str | None = None,
        options: dict[str, Any] | None = None, response_format: ResponseFormat = "text",
        prompt_family: str | None = None, turn_id: str | None = None, attempt: int | None = None,
    ) -> AsyncGenerator[str, None]: ...
