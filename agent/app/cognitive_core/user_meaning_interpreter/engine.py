from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from ...settings import (
    UserMeaningInterpreterSettings as Settings,
    AnthropicProviderSettings, OpenAICompatibleProviderSettings, agent_service_settings,
    user_meaning_interpreter_settings as settings,
)
from .errors import InterpretationUnavailableError
from ...clients.model_client_factory import build_model_client
from ...clients.inference_runtime import InferenceRuntime
from ...inference_compute import CognitionComputeClass
from .model_interpreter import UserMeaningInterpreter
from .schema import UserMeaningInterpretationDecision, UserMeaningInterpretationRequest


logger = logging.getLogger("chromie.agent.user_meaning_interpreter")


def build_user_meaning_interpreter(
    *, ollama_url: str, model: str, timeout_ms: int, deep_model: str | None = None,
    inference_provider: str = "ollama", sglang_url: str | None = None, sglang_priority_step: int = 100,
    anthropic_settings: AnthropicProviderSettings | None = None, openai_settings: OpenAICompatibleProviderSettings | None = None,
    num_ctx: int = 4096, num_predict: int = 512, keep_alive: str | None = None, prompt_path: Path | None = None,
) -> UserMeaningInterpreter:
    configured = agent_service_settings.model_copy(update={
        "llm_provider": inference_provider, "ollama_url": ollama_url,
        "sglang_url": sglang_url or agent_service_settings.sglang_url, "sglang_priority_step": sglang_priority_step,
        "anthropic": anthropic_settings or agent_service_settings.anthropic,
        "openai": openai_settings or agent_service_settings.openai,
    })

    def bind(role: str, selected: str, compute: CognitionComputeClass) -> InferenceRuntime:
        return build_model_client(
            model=selected, timeout_ms=max(timeout_ms, 100), purpose=role, compute_class=compute,
            service_settings=configured, keep_alive=keep_alive,
            model_role="user_meaning_interpreter" if role == "startup_warm" else role,
        )

    return UserMeaningInterpreter(
        primary=bind("user_meaning_interpreter", model, CognitionComputeClass.INTERPRETATION),
        deeper=bind("user_meaning_interpreter_deep", deep_model or model, CognitionComputeClass.INTERPRETATION),
        warm=bind("startup_warm", model, CognitionComputeClass.BACKGROUND),
        num_ctx=num_ctx, num_predict=num_predict, keep_alive=keep_alive, prompt_path=prompt_path,
    )


user_meaning_interpreter = build_user_meaning_interpreter(
    ollama_url=settings.ollama_url,
    model=settings.model,
    deep_model=settings.deep_model,
    inference_provider=settings.inference_provider,
    sglang_url=settings.sglang_url,
    sglang_priority_step=settings.sglang_priority_step,
    anthropic_settings=settings.anthropic,
    openai_settings=settings.openai,
    timeout_ms=settings.timeout_ms,
    num_ctx=settings.llm_num_ctx,
    num_predict=settings.llm_num_predict,
    keep_alive=settings.llm_keep_alive,
    prompt_path=Path(__file__).parent / "prompts" / "user_meaning_interpreter_system.txt",
)


async def initialize_user_meaning_interpreter() -> None:
    """Warm the meaning-and-orchestration model when configured.

    User Meaning Interpretation intentionally does not initialize or query Capability
    Catalog state. Capability availability belongs to Planner/Capability Runtime.
    """

    if not settings.warm_llm_on_startup:
        return
    try:
        await user_meaning_interpreter.warm_model(
            timeout_s=max(0.1, settings.warm_llm_timeout_ms / 1000.0)
        )
    except Exception as exc:
        logger.warning(
            "User Meaning Interpreter LLM startup warm failed: model=%s error_type=%s error=%s",
            settings.model,
            type(exc).__name__,
            exc,
        )
    else:
        logger.info(
            "User Meaning Interpreter LLM startup warm succeeded: model=%s keep_alive=%s",
            settings.model,
            settings.llm_keep_alive or "default",
        )


def interpretation_profile() -> dict[str, Any]:
    """Describe the maintained User Meaning Interpretation authority."""

    return {
        "authority": "meaning_and_cognitive_orchestration",
        "model": user_meaning_interpreter.model,
        "deep_model": user_meaning_interpreter.deep_model,
        "output": [
            "responsibilities", "confidence", "meaning_uncertainties",
            "cognitive_requests",
        ],
        "forbidden_authority": [
            "route",
            "intent",
            "activity",
            "work",
            "plan",
            "capability",
            "provider",
            "execution",
            "response_wording",
        ],
    }


async def interpret_user_meaning(
    request: UserMeaningInterpretationRequest,
) -> UserMeaningInterpretationDecision:
    """Interpret one admitted turn into WHAT plus bounded next-cognition requests."""

    request.text = " ".join(request.text.strip().split())
    if not request.text:
        raise InterpretationUnavailableError("empty admitted input cannot be interpreted")
    return await user_meaning_interpreter.interpret_user_meaning(request)
