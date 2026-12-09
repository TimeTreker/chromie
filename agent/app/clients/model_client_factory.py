from __future__ import annotations

import asyncio
from functools import lru_cache
from typing import Any

from ..inference_compute import CognitionComputeClass
from ..settings import AgentServiceSettings
from .anthropic_client import ClaudeClient
from .ollama_client import OllamaClient
from .inference_contract import BackendCapabilities, BackendSpec, InferenceBackend, ModelSpec
from .inference_runtime import InferenceRuntime, RequestAdmission
from .openai_client import LocalChatClient, OpenAICompatibleClient
from .sglang_client import SGLangClient


def _build_backend(
    *,
    model: str,
    timeout_ms: int,
    purpose: str,
    service_settings: AgentServiceSettings,
    compute_class: CognitionComputeClass | None = None,
) -> InferenceBackend:
    """Select one operator-configured transport without changing role semantics."""

    if service_settings.llm_provider == "anthropic":
        return ClaudeClient(
            model,
            timeout_ms=timeout_ms,
            purpose=purpose,
            compute_class=compute_class,
            service_settings=service_settings,
        )
    if service_settings.llm_provider == "openai":
        return OpenAICompatibleClient(
            model,
            timeout_ms=timeout_ms,
            purpose=purpose,
            compute_class=compute_class,
            service_settings=service_settings,
        )
    if service_settings.llm_provider == "sglang":
        return SGLangClient(
            service_settings.sglang_url,
            model,
            timeout_ms=timeout_ms,
            purpose=purpose,
            compute_class=compute_class,
            service_settings=service_settings,
            priority_step=service_settings.sglang_priority_step,
        )
    if service_settings.llm_provider != "ollama":
        raise ValueError(f"Unsupported inference backend: {service_settings.llm_provider!r}")
    return OllamaClient(
        service_settings.ollama_url,
        model,
        timeout_ms=timeout_ms,
        purpose=purpose,
        compute_class=compute_class,
        service_settings=service_settings,
    )

@lru_cache(maxsize=None)
def _endpoint_admission(endpoint: str, limit: int, max_waiting: int) -> RequestAdmission:
    return RequestAdmission(limit, max_waiting)


def build_model_client(
    *, model: str, timeout_ms: int, purpose: str, service_settings: AgentServiceSettings,
    compute_class: CognitionComputeClass | None = None, keep_alive: str | None = None,
    model_role: str | None = None,
) -> InferenceRuntime:
    deployment = service_settings.inference
    selected = deployment.resolve_model(model_role or purpose)
    provider = service_settings.llm_provider
    endpoint = None
    if selected:
        endpoint = selected.backend
        provider = endpoint.name
        model = selected.model
    if endpoint and provider in {"basalt", "strata"}:
        backend = LocalChatClient(provider, endpoint.endpoint, model, timeout_ms=timeout_ms,
                                  purpose=purpose, compute_class=compute_class, service_settings=service_settings)
    else:
        if endpoint:
            service_settings = service_settings.model_copy(update={
                "llm_provider": provider, f"{provider}_url": endpoint.endpoint,
            })
        backend = _build_backend(model=model, timeout_ms=timeout_ms, purpose=purpose,
                                 service_settings=service_settings, compute_class=compute_class)
    if provider == "ollama" and isinstance(backend, OllamaClient):
        backend.keep_alive = keep_alive
    # An unbound role can select the same deployment through the original profile.
    # It shares admission with explicitly bound roles at that endpoint.
    spec = selected.backend if selected else next(
        (deployment.backend_spec(name) for name, entry in deployment.backends.items()
         if entry.endpoint.rstrip("/") == backend.base_url and entry.type == provider), None,
    )
    admission = None
    if spec and spec.deployment:
        entry = deployment.backends[spec.deployment]
        if entry.max_in_flight is not None:
            admission = _endpoint_admission(spec.endpoint, entry.max_in_flight, entry.max_waiting)
    if spec is None:
        native_schema = provider in {"ollama", "sglang"} or (
            provider == "anthropic" and service_settings.anthropic.structured_output == "native"
        )
        spec = BackendSpec(provider, backend.base_url, BackendCapabilities(
            streaming=True, native_schema=native_schema, request_priority=provider == "sglang",
        ))
    return InferenceRuntime(backend, spec, admission=admission,
                            model_spec=selected or ModelSpec(model_role or purpose, backend.model, spec))


async def warm_model_client(
    runtime: InferenceRuntime, *, num_ctx: int, timeout_s: float | None,
) -> dict[str, Any]:
    if runtime.spec.backend.name in {"anthropic", "openai"}:
        return {}
    async with asyncio.timeout(timeout_s or runtime.timeout_ms / 1000):
        if runtime.spec.backend.name == "ollama" and isinstance(runtime.backend, OllamaClient):
            return await runtime.backend.warm_model(num_ctx, timeout_s)
        evidence = await runtime.generate(
            "Reply with exactly one word: ready",
            options={"temperature": 0, "num_ctx": num_ctx, "num_predict": 8},
            prompt_family="startup_warm", completion_evidence=True,
        )
        if not isinstance(evidence, dict):
            raise ValueError("Missing model readiness evidence")
        return evidence
