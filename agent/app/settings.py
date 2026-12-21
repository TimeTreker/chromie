from __future__ import annotations

import os
from collections.abc import Mapping
from typing import Literal
from urllib.parse import urlsplit
import json

from pydantic import BaseModel, Field, model_validator

from shared.chromie_runtime.env_values import parse_bool

from .clients.inference_contract import BackendCapabilities, BackendSpec, ModelSpec

# The one code default for AGENT_USER_MEANING_INTERPRETER_MODEL. It matches
# .env.common and the default hardware profile; deployed profiles set the key.
DEFAULT_USER_MEANING_INTERPRETER_MODEL = "qwen3.5:4b"


REMOTE_LLM_PROVIDERS = frozenset({"anthropic", "openai"})


class AnthropicProviderSettings(BaseModel):
    """Claude over the Anthropic Messages API, selected by AGENT_LLM_PROVIDER=anthropic.

    Role model keys keep their local tags; a role key naming a ``claude-*``
    model is used as-is, and every other role runs on ``model``. The SDK reads
    ANTHROPIC_API_KEY itself, so no credential is stored in settings.
    """

    model: str = Field(
        default_factory=lambda: os.getenv("AGENT_ANTHROPIC_MODEL", "").strip() or "claude-opus-5-5"
    )
    base_url: str = Field(default_factory=lambda: os.getenv("AGENT_ANTHROPIC_BASE_URL", "").strip())
    effort: Literal["low", "medium", "high", "xhigh", "max"] = Field(
        default_factory=lambda: os.getenv("AGENT_ANTHROPIC_EFFORT", "medium").strip().casefold() or "medium"
    )
    structured_output: Literal["auto", "native", "prompt"] = Field(
        default_factory=lambda: os.getenv("AGENT_ANTHROPIC_STRUCTURED_OUTPUT", "auto").strip().casefold() or "auto"
    )
    # num_predict budgets visible output for a non-thinking local model; Claude's
    # max_tokens also covers adaptive thinking, so it never drops below this floor.
    max_tokens_floor: int = Field(
        default_factory=lambda: int(os.getenv("AGENT_ANTHROPIC_MAX_TOKENS_FLOOR", "16000")), ge=256, le=128000
    )
    # Role timeouts are tuned for a local GPU; a remote thinking model needs a floor.
    timeout_floor_ms: int = Field(
        default_factory=lambda: int(os.getenv("AGENT_ANTHROPIC_TIMEOUT_FLOOR_MS", "120000")), ge=1000
    )
    server_side_fallback: bool = Field(
        default_factory=lambda: parse_bool(
            os.getenv("AGENT_ANTHROPIC_SERVER_SIDE_FALLBACK"), name="AGENT_ANTHROPIC_SERVER_SIDE_FALLBACK", default=True
        )
    )

    def model_for_role(self, role_model: str | None) -> str:
        candidate = str(role_model or "").strip()
        return candidate if candidate.startswith("claude-") else self.model


_OPENAI_ROLE_MODEL_PREFIX = "AGENT_OPENAI_MODEL_"


def _openai_role_models(environ: Mapping[str, str]) -> dict[str, str]:
    """Per-purpose remote models: ``AGENT_OPENAI_MODEL_<PURPOSE>`` -> ``purpose``."""

    return {
        name[len(_OPENAI_ROLE_MODEL_PREFIX):].casefold(): value.strip()
        for name, value in environ.items()
        if name.startswith(_OPENAI_ROLE_MODEL_PREFIX) and name != _OPENAI_ROLE_MODEL_PREFIX and value.strip()
    }


class OpenAICompatibleProviderSettings(BaseModel):
    """Any remote OpenAI-compatible chat service, selected by AGENT_LLM_PROVIDER=openai.

    The credential is read from the environment variable named by
    ``api_key_env`` at request time and is never stored in settings.
    """

    base_url: str = Field(
        default_factory=lambda: os.getenv("AGENT_OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    )
    model: str = Field(default_factory=lambda: os.getenv("AGENT_OPENAI_MODEL", "").strip())
    api_key_env: str = Field(
        default_factory=lambda: os.getenv("AGENT_OPENAI_API_KEY_ENV", "OPENAI_API_KEY").strip() or "OPENAI_API_KEY"
    )
    structured_output: Literal["json_schema", "prompt"] = Field(
        default_factory=lambda: os.getenv("AGENT_OPENAI_STRUCTURED_OUTPUT", "json_schema").strip().casefold()
        or "json_schema"
    )
    timeout_floor_ms: int = Field(
        default_factory=lambda: int(os.getenv("AGENT_OPENAI_TIMEOUT_FLOOR_MS", "120000")), ge=1000
    )

    role_models: dict[str, str] = Field(default_factory=lambda: _openai_role_models(os.environ))

    def model_for_role(self, role_model: str | None, *, purpose: str | None = None) -> str:
        """Resolve the remote model for one role by its explicit purpose key only.

        Role model keys (``AGENT_PLANNER_MODEL`` and friends) name local tags for
        the local providers, and an arbitrary remote name cannot be told from a
        local one (``chromie-gemma4-12b`` has no ``:tag`` either), so the local key
        is never reused here. ``AGENT_OPENAI_MODEL_<PURPOSE>`` (for example
        ``AGENT_OPENAI_MODEL_FAST_PLANNER``) overrides ``model`` for that role.
        """

        del role_model  # a local tag by contract; see the docstring
        key = str(purpose or "").strip().casefold()
        if key and key in self.role_models:
            return self.role_models[key]
        return self.model

    def api_key(self) -> str:
        return os.getenv(self.api_key_env, "").strip()


class InferenceEndpoint(BaseModel, extra="forbid"):
    type: Literal["ollama", "sglang", "basalt", "strata"]
    endpoint: str
    native_schema: bool | None = None
    max_in_flight: int | None = Field(default=None, gt=0)
    max_waiting: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def validate_endpoint(self) -> "InferenceEndpoint":
        url = urlsplit(self.endpoint)
        if (url.scheme not in {"http", "https"} or not url.hostname or url.username
                or url.password or url.fragment or url.query):
            raise ValueError("Inference endpoint must be an HTTP(S) base URL without credentials or query")
        if self.native_schema and self.type == "strata":
            raise ValueError("Strata validates structured output after decoding")
        if self.max_waiting and self.max_in_flight is None:
            raise ValueError("max_waiting requires max_in_flight")
        return self


class InferenceModelBinding(BaseModel, extra="forbid"):
    backend: str = Field(min_length=1)
    model: str = Field(min_length=1)
    context_window: int | None = Field(default=None, gt=0)
    max_output_tokens: int | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def validate_limits(self) -> "InferenceModelBinding":
        if self.context_window and self.max_output_tokens and self.max_output_tokens > self.context_window:
            raise ValueError("max_output_tokens cannot exceed context_window")
        return self


class InferenceDeployment(BaseModel, extra="forbid"):
    backends: dict[str, InferenceEndpoint] = Field(default_factory=dict)
    models: dict[str, InferenceModelBinding] = Field(default_factory=dict)

    def backend_spec(self, name: str) -> BackendSpec:
        """Look up one deployment's declared execution capabilities without dispatch."""
        entry = self.backends[name]
        native = entry.native_schema if entry.native_schema is not None else entry.type in {"ollama", "sglang"}
        return BackendSpec(entry.type, entry.endpoint.rstrip("/"), BackendCapabilities(
            streaming=True, native_schema=native, incremental_schema=entry.type != "strata",
            request_priority=entry.type == "sglang",
        ), deployment=name)

    def resolve_model(self, role: str) -> ModelSpec | None:
        binding = self.models.get(role) or self.models.get("*")
        if binding is None:
            return None
        return ModelSpec(role, binding.model, self.backend_spec(binding.backend),
                         binding.context_window, binding.max_output_tokens)

    @model_validator(mode="after")
    def validate_bindings(self) -> "InferenceDeployment":
        for role, binding in self.models.items():
            if not role.strip() or binding.backend not in self.backends:
                raise ValueError(f"Invalid inference binding for {role!r}")
        endpoints = [spec.endpoint.rstrip("/") for spec in self.backends.values()]
        if len(endpoints) != len(set(endpoints)):
            raise ValueError("Each inference endpoint must have one admission configuration")
        return self


class Settings(BaseModel):
    inference: InferenceDeployment = Field(default_factory=lambda: InferenceDeployment.model_validate(
        json.loads(os.getenv("AGENT_INFERENCE_CONFIG") or "{}")
    ))
    cognitive_budget_profile: str = Field(
        default_factory=lambda: os.getenv(
            "CHROMIE_COGNITIVE_BUDGET_PROFILE", "interactive"
        ).strip()
        or "interactive"
    )
    host: str = Field(default_factory=lambda: os.getenv("AGENT_HOST", "0.0.0.0"))
    port: int = Field(default_factory=lambda: int(os.getenv("AGENT_PORT", "8092")))
    ollama_url: str = Field(default_factory=lambda: os.getenv("AGENT_OLLAMA_URL") or os.getenv("OLLAMA_URL") or "http://chromie-llm:11434")
    model: str = Field(default_factory=lambda: os.getenv("AGENT_MODEL") or os.getenv("OLLAMA_MODEL") or "gemma4:e2b")
    timeout_ms: int = Field(default_factory=lambda: int(os.getenv("AGENT_TIMEOUT_MS") or os.getenv("OLLAMA_TIMEOUT_MS") or "30000"))
    llm_provider: Literal["ollama", "sglang", "basalt", "anthropic", "openai"] = Field(
        default_factory=lambda: os.getenv("AGENT_LLM_PROVIDER", "ollama").strip().casefold() or "ollama"
    )
    anthropic: AnthropicProviderSettings = Field(default_factory=AnthropicProviderSettings)
    openai: OpenAICompatibleProviderSettings = Field(default_factory=OpenAICompatibleProviderSettings)
    # What a remote provider may be shown. Unset keeps a remote provider from
    # starting at all; the policy is an explicit per-deployment decision.
    remote_inference_disclosure: Literal["", "full", "public_only"] = Field(
        default_factory=lambda: os.getenv("AGENT_REMOTE_INFERENCE_DISCLOSURE", "").strip().casefold()
    )
    sglang_url: str = Field(
        default_factory=lambda: os.getenv(
            "AGENT_SGLANG_URL", "http://chromie-llm:30000/v1"
        ).rstrip("/")
    )
    sglang_priority_step: int = Field(
        default_factory=lambda: int(os.getenv("AGENT_SGLANG_PRIORITY_STEP", "100")),
        ge=1,
        le=100000,
    )
    use_llm: bool = Field(
        default_factory=lambda: parse_bool(
            os.getenv("AGENT_USE_LLM"), name="AGENT_USE_LLM", default=True
        )
    )
    enable_read_only_dag_execution: bool = Field(
        default_factory=lambda: parse_bool(
            os.getenv("AGENT_ENABLE_READ_ONLY_DAG_EXECUTION"), name="AGENT_ENABLE_READ_ONLY_DAG_EXECUTION", default=False
        )
    )
    enable_planning_dag_execution: bool = Field(
        default_factory=lambda: parse_bool(
            os.getenv("AGENT_ENABLE_PLANNING_DAG_EXECUTION"), name="AGENT_ENABLE_PLANNING_DAG_EXECUTION", default=False
        )
    )
    enable_parallel_dag_execution: bool = Field(
        default_factory=lambda: parse_bool(
            os.getenv("AGENT_ENABLE_PARALLEL_DAG_EXECUTION"), name="AGENT_ENABLE_PARALLEL_DAG_EXECUTION", default=False
        )
    )
    dag_engine_max_concurrency: int = Field(
        default_factory=lambda: int(
            os.getenv("AGENT_DAG_ENGINE_MAX_CONCURRENCY", "4")
        ),
        ge=1,
        le=64,
    )
    enable_guarded_dag_execution: bool = Field(
        default_factory=lambda: parse_bool(
            os.getenv("AGENT_ENABLE_GUARDED_DAG_EXECUTION"), name="AGENT_ENABLE_GUARDED_DAG_EXECUTION", default=False
        )
    )
    enable_physical_dag_execution: bool = Field(
        default_factory=lambda: parse_bool(
            os.getenv("AGENT_ENABLE_PHYSICAL_DAG_EXECUTION"), name="AGENT_ENABLE_PHYSICAL_DAG_EXECUTION", default=False
        )
    )
    dag_engine_execution_token: str = Field(
        default_factory=lambda: os.getenv("AGENT_DAG_ENGINE_EXECUTION_TOKEN", "")
    )
    dag_engine_diagnostics_token: str = Field(
        default_factory=lambda: (
            os.getenv("AGENT_DAG_ENGINE_DIAGNOSTICS_TOKEN", "").strip()
            or os.getenv("AGENT_DAG_ENGINE_EXECUTION_TOKEN", "").strip()
        )
    )
    dag_engine_trace_max_entries: int = Field(
        default_factory=lambda: int(
            os.getenv("AGENT_DAG_ENGINE_TRACE_MAX_ENTRIES", "128")
        ),
        ge=1,
        le=10000,
    )
    dag_engine_trace_ttl_sec: float = Field(
        default_factory=lambda: float(
            os.getenv("AGENT_DAG_ENGINE_TRACE_TTL_SEC", "900")
        ),
        gt=0,
        le=86400,
    )
    dag_engine_grant_max_entries: int = Field(
        default_factory=lambda: int(
            os.getenv("AGENT_DAG_ENGINE_GRANT_MAX_ENTRIES", "128")
        ),
        ge=1,
        le=10000,
    )
    capability_manifests: str = Field(default_factory=lambda: os.getenv("AGENT_CAPABILITY_MANIFESTS", ""))
    agent_skill_roots: str = Field(
        default_factory=lambda: os.getenv("AGENT_SKILL_ROOTS", "agent-skills")
    )
    agent_skill_selection_enabled: bool = Field(
        default_factory=lambda: parse_bool(
            os.getenv("AGENT_SKILL_SELECTION_ENABLED"), name="AGENT_SKILL_SELECTION_ENABLED", default=True
        )
    )
    agent_skill_selection_model: str = Field(
        default_factory=lambda: os.getenv(
            "AGENT_SKILL_SELECTION_MODEL",
            os.getenv("AGENT_GOAL_ASSOCIATION_MODEL", "qwen3:4b"),
        )
    )
    agent_skill_selection_timeout_ms: int = Field(
        default_factory=lambda: int(
            os.getenv("AGENT_SKILL_SELECTION_TIMEOUT_MS", "10000")
        ),
        ge=100,
        le=120000,
    )
    agent_skill_selection_max_candidates: int = Field(
        default_factory=lambda: int(
            os.getenv("AGENT_SKILL_SELECTION_MAX_CANDIDATES", "12")
        ),
        ge=1,
        le=64,
    )
    agent_skill_selection_max_selected: int = Field(
        default_factory=lambda: int(
            os.getenv("AGENT_SKILL_SELECTION_MAX_SELECTED", "4")
        ),
        ge=1,
        le=8,
    )
    agent_skill_selection_min_confidence: float = Field(
        default_factory=lambda: float(
            os.getenv("AGENT_SKILL_SELECTION_MIN_CONFIDENCE", "0.55")
        ),
        ge=0.0,
        le=1.0,
    )
    agent_skill_selection_num_ctx: int = Field(
        default_factory=lambda: int(
            os.getenv("AGENT_SKILL_SELECTION_NUM_CTX", "8192")
        ),
        ge=512,
    )
    agent_skill_selection_num_predict: int = Field(
        default_factory=lambda: int(
            os.getenv("AGENT_SKILL_SELECTION_NUM_PREDICT", "512")
        ),
        ge=32,
        le=4096,
    )
    agent_skill_progressive_disclosure_enabled: bool = Field(
        default_factory=lambda: parse_bool(
            os.getenv("AGENT_SKILL_PROGRESSIVE_DISCLOSURE_ENABLED"), name="AGENT_SKILL_PROGRESSIVE_DISCLOSURE_ENABLED", default=True
        )
    )
    agent_skill_projection_max_chars: int = Field(
        default_factory=lambda: int(
            os.getenv("AGENT_SKILL_PROJECTION_MAX_CHARS", "3000")
        ),
        ge=128,
        le=50000,
    )
    agent_skill_projection_total_max_chars: int = Field(
        default_factory=lambda: int(
            os.getenv("AGENT_SKILL_PROJECTION_TOTAL_MAX_CHARS", "6000")
        ),
        ge=128,
        le=100000,
    )
    agent_skill_projection_count_limit: int = Field(
        default_factory=lambda: int(
            os.getenv("AGENT_SKILL_PROJECTION_COUNT_LIMIT", "4")
        ),
        ge=1,
        le=8,
    )
    capability_catalog_refresh_sec: float = Field(
        default_factory=lambda: float(os.getenv("AGENT_CAPABILITY_CATALOG_REFRESH_SEC", "30")),
        ge=1.0,
        le=3600.0,
    )
    capability_match_limit: int = Field(
        default_factory=lambda: int(os.getenv("AGENT_CAPABILITY_MATCH_LIMIT", "8")),
        ge=1,
        le=32,
    )
    weather_enabled: bool = Field(
        default_factory=lambda: parse_bool(
            os.getenv("AGENT_WEATHER_ENABLED"), name="AGENT_WEATHER_ENABLED", default=True
        )
    )
    external_information_enabled: bool = Field(
        default_factory=lambda: parse_bool(
            os.getenv("AGENT_EXTERNAL_INFORMATION_ENABLED"), name="AGENT_EXTERNAL_INFORMATION_ENABLED", default=False
        )
    )
    external_information_url: str = Field(
        default_factory=lambda: os.getenv("AGENT_EXTERNAL_INFORMATION_URL", "").strip()
    )
    external_information_token: str = Field(
        default_factory=lambda: os.getenv("AGENT_EXTERNAL_INFORMATION_TOKEN", "").strip()
    )
    external_information_timeout_ms: int = Field(
        default_factory=lambda: int(
            os.getenv("AGENT_EXTERNAL_INFORMATION_TIMEOUT_MS", "15000")
        ),
        ge=100,
        le=120000,
    )
    capability_prompt_tier_preset: str = Field(
        default_factory=lambda: os.getenv("AGENT_CAPABILITY_PROMPT_TIER_PRESET", "")
    )
    capability_prompt_tier_overrides: str = Field(
        default_factory=lambda: os.getenv("AGENT_CAPABILITY_PROMPT_TIER_OVERRIDES", "")
    )
    cognitive_gateway_attention_enabled: bool = Field(
        default_factory=lambda: parse_bool(
            os.getenv("AGENT_COGNITIVE_GATEWAY_ATTENTION_ENABLED"), name="AGENT_COGNITIVE_GATEWAY_ATTENTION_ENABLED", default=True
        )
    )
    cognitive_gateway_attention_model: str = Field(
        default_factory=lambda: os.getenv(
            "AGENT_COGNITIVE_GATEWAY_ATTENTION_MODEL",
            os.getenv(
                "AGENT_USER_MEANING_INTERPRETER_MODEL",
                DEFAULT_USER_MEANING_INTERPRETER_MODEL,
            ),
        )
    )
    cognitive_gateway_attention_timeout_ms: int = Field(
        default_factory=lambda: int(
            os.getenv("AGENT_COGNITIVE_GATEWAY_ATTENTION_TIMEOUT_MS", "2500")
        ),
        ge=100,
        le=120000,
    )
    cognitive_gateway_attention_min_suppression_confidence: float = Field(
        default_factory=lambda: float(
            os.getenv(
                "AGENT_COGNITIVE_GATEWAY_ATTENTION_MIN_SUPPRESSION_CONFIDENCE",
                "0.72",
            )
        ),
        ge=0.0,
        le=1.0,
    )
    cognitive_gateway_attention_num_ctx: int = Field(
        default_factory=lambda: int(
            os.getenv("AGENT_COGNITIVE_GATEWAY_ATTENTION_NUM_CTX", "2048")
        ),
        ge=512,
        le=131072,
    )
    cognitive_gateway_attention_num_predict: int = Field(
        default_factory=lambda: int(
            os.getenv("AGENT_COGNITIVE_GATEWAY_ATTENTION_NUM_PREDICT", "96")
        ),
        ge=32,
        le=1024,
    )
    cognitive_activation_enabled: bool = Field(
        default_factory=lambda: parse_bool(
            os.getenv("AGENT_COGNITIVE_ACTIVATION_ENABLED"), name="AGENT_COGNITIVE_ACTIVATION_ENABLED", default=True
        )
    )
    cognitive_activation_model: str = Field(
        default_factory=lambda: os.getenv(
            "AGENT_COGNITIVE_ACTIVATION_MODEL",
            os.getenv("AGENT_PLANNER_MODEL", "qwen3:4b"),
        )
    )
    cognitive_activation_timeout_ms: int = Field(
        default_factory=lambda: int(
            os.getenv(
                "AGENT_COGNITIVE_ACTIVATION_TIMEOUT_MS",
                os.getenv("AGENT_PLANNER_TIMEOUT_MS", "60000"),
            )
        ),
        ge=100,
        le=120000,
    )
    cognitive_activation_num_ctx: int = Field(
        default_factory=lambda: int(
            os.getenv("AGENT_COGNITIVE_ACTIVATION_NUM_CTX", "8192")
        ),
        ge=2048,
        le=131072,
    )
    cognitive_activation_num_predict: int = Field(
        default_factory=lambda: int(
            os.getenv("AGENT_COGNITIVE_ACTIVATION_NUM_PREDICT", "384")
        ),
        ge=128,
        le=4096,
    )
    goal_association_enabled: bool = Field(
        default_factory=lambda: parse_bool(
            os.getenv("AGENT_GOAL_ASSOCIATION_ENABLED"), name="AGENT_GOAL_ASSOCIATION_ENABLED", default=True
        )
    )
    goal_association_model: str = Field(
        default_factory=lambda: os.getenv("AGENT_GOAL_ASSOCIATION_MODEL", "qwen3:4b")
    )
    goal_association_timeout_ms: int = Field(
        default_factory=lambda: int(os.getenv("AGENT_GOAL_ASSOCIATION_TIMEOUT_MS", "60000")), ge=100, le=120000
    )
    goal_association_min_confidence: float = Field(
        default_factory=lambda: float(os.getenv("AGENT_GOAL_ASSOCIATION_MIN_CONFIDENCE", "0.65")), ge=0.0, le=1.0
    )
    goal_association_max_active_goals: int = Field(
        default_factory=lambda: int(os.getenv("AGENT_GOAL_ASSOCIATION_MAX_ACTIVE_GOALS", "8")), ge=1, le=32
    )
    goal_association_num_ctx: int = Field(
        default_factory=lambda: int(os.getenv("AGENT_GOAL_ASSOCIATION_NUM_CTX", "4096")), ge=2048, le=131072
    )
    goal_association_num_predict: int = Field(
        default_factory=lambda: int(os.getenv("AGENT_GOAL_ASSOCIATION_NUM_PREDICT", "512")), ge=128, le=4096
    )
    planner_enabled: bool = Field(
        default_factory=lambda: parse_bool(
            os.getenv("AGENT_PLANNER_ENABLED"), name="AGENT_PLANNER_ENABLED", default=True
        )
    )
    planner_model: str = Field(default_factory=lambda: os.getenv("AGENT_PLANNER_MODEL", "qwen3:4b"))
    planner_timeout_ms: int = Field(
        default_factory=lambda: int(os.getenv("AGENT_PLANNER_TIMEOUT_MS", "60000")), ge=100, le=120000
    )
    planner_num_ctx: int = Field(
        default_factory=lambda: int(os.getenv("AGENT_PLANNER_NUM_CTX", "8192")), ge=2048, le=131072
    )
    planner_num_predict: int = Field(
        default_factory=lambda: int(os.getenv("AGENT_PLANNER_NUM_PREDICT", "2048")), ge=128, le=4096
    )
    planner_max_capabilities: int = Field(
        default_factory=lambda: int(os.getenv("AGENT_PLANNER_MAX_CAPABILITIES", "24")), ge=1, le=64
    )
    # The deliberative model service shared by Social Cognition's deep path and Reflection.
    deliberative_enabled: bool = Field(
        default_factory=lambda: parse_bool(
            os.getenv("AGENT_DELIBERATIVE_ENABLED"), name="AGENT_DELIBERATIVE_ENABLED", default=True
        )
    )
    deliberative_model: str = Field(default_factory=lambda: os.getenv("AGENT_DELIBERATIVE_MODEL", "gemma4:e2b"))
    deliberative_timeout_ms: int = Field(
        default_factory=lambda: int(os.getenv("AGENT_DELIBERATIVE_TIMEOUT_MS", "120000")), ge=100, le=120000
    )
    deliberative_num_ctx: int = Field(
        default_factory=lambda: int(os.getenv("AGENT_DELIBERATIVE_NUM_CTX", "8192")), ge=4096, le=131072
    )
    deliberative_num_predict: int = Field(
        default_factory=lambda: int(os.getenv("AGENT_DELIBERATIVE_NUM_PREDICT", "1024")), ge=256, le=8192
    )
    log_level: str = Field(default_factory=lambda: os.getenv("AGENT_LOG_LEVEL", os.getenv("LOG_LEVEL", "INFO")))
    ollama_fallback_url: str = Field(default_factory=lambda: os.getenv("OLLAMA_URL", "http://chromie-llm:11434"))
    ollama_fallback_model: str = Field(default_factory=lambda: os.getenv("OLLAMA_MODEL", "qwen3:4b"))
    ollama_fallback_timeout_ms: int = Field(default_factory=lambda: int(os.getenv("OLLAMA_TIMEOUT_MS", "3000")))
    ollama_num_ctx: int = Field(default_factory=lambda: int(float(os.getenv("OLLAMA_NUM_CTX", os.getenv("OLLAMA_CONTEXT_LENGTH", "0")) or "0")), ge=0)
    ollama_num_predict: int = Field(default_factory=lambda: int(float(os.getenv("OLLAMA_NUM_PREDICT", "0") or "0")), ge=0)
    llm_prompt_chars_per_token_estimate: float = Field(default_factory=lambda: float(os.getenv("AGENT_LLM_PROMPT_CHARS_PER_TOKEN_ESTIMATE", "2.0")), gt=0.0)
    llm_context_safety_margin_tokens: int = Field(default_factory=lambda: int(os.getenv("AGENT_LLM_CONTEXT_SAFETY_MARGIN_TOKENS", "0")), ge=0)
    user_meaning_interpreter_debug_raw: bool = Field(
        default_factory=lambda: parse_bool(
            os.getenv(
                "CHROMIE_AGENT_USER_MEANING_INTERPRETER_DEBUG_RAW",
                os.getenv("AGENT_USER_MEANING_INTERPRETER_DEBUG_RAW"),
            ),
            name="CHROMIE_AGENT_USER_MEANING_INTERPRETER_DEBUG_RAW",
            default=False,
        )
    )
    user_meaning_interpreter_debug_prompt: bool = Field(
        default_factory=lambda: parse_bool(
            os.getenv(
                "CHROMIE_AGENT_USER_MEANING_INTERPRETER_DEBUG_PROMPT",
                os.getenv("AGENT_USER_MEANING_INTERPRETER_DEBUG_PROMPT"),
            ),
            name="CHROMIE_AGENT_USER_MEANING_INTERPRETER_DEBUG_PROMPT",
            default=False,
        )
    )
    weather_geocoding_url: str = Field(default_factory=lambda: os.getenv("AGENT_WEATHER_GEOCODING_URL", "https://geocoding-api.open-meteo.com/v1/search"))
    weather_forecast_url: str = Field(default_factory=lambda: os.getenv("AGENT_WEATHER_FORECAST_URL", "https://api.open-meteo.com/v1/forecast"))
    weather_timeout_s: float = Field(default_factory=lambda: float(os.getenv("AGENT_WEATHER_TIMEOUT_S", "7")), gt=0.0)
    environment: dict[str, str] = Field(default_factory=lambda: dict(os.environ), exclude=True, repr=False)
    mode: Literal["runtime"] = "runtime"

    @model_validator(mode="after")
    def require_basalt_binding(self) -> "Settings":
        if self.llm_provider == "basalt":
            default = self.inference.resolve_model("*")
            if default is None or default.backend.name != "basalt":
                raise ValueError("Basalt startup requires a wildcard Basalt model in AGENT_INFERENCE_CONFIG")
        return self

    @property
    def remote_inference(self) -> bool:
        local_hosts = {"localhost", "127.0.0.1", "::1", "chromie-llm", "chromie-basalt", "host.docker.internal"}
        return self.llm_provider in REMOTE_LLM_PROVIDERS or any(
            urlsplit(self.inference.backends[binding.backend].endpoint).hostname not in local_hosts
            for binding in self.inference.models.values()
        )

    @model_validator(mode="after")
    def require_remote_disclosure_policy(self) -> "Settings":
        if self.remote_inference and not self.remote_inference_disclosure:
            raise ValueError(
                f"AGENT_LLM_PROVIDER={self.llm_provider} sends cognitive context off the device; set "
                "AGENT_REMOTE_INFERENCE_DISCLOSURE=full or public_only to state what it may be shown"
            )
        return self


class UserMeaningInterpreterSettings(BaseModel):
    ollama_url: str = Field(default_factory=lambda: os.getenv("AGENT_USER_MEANING_INTERPRETER_OLLAMA_URL", "http://chromie-llm:11434"))
    inference_provider: Literal["ollama", "sglang", "basalt", "anthropic", "openai"] = Field(
        default_factory=lambda: os.getenv("AGENT_LLM_PROVIDER", "ollama").strip().casefold() or "ollama"
    )
    anthropic: AnthropicProviderSettings = Field(default_factory=AnthropicProviderSettings)
    openai: OpenAICompatibleProviderSettings = Field(default_factory=OpenAICompatibleProviderSettings)
    sglang_url: str = Field(
        default_factory=lambda: os.getenv(
            "AGENT_SGLANG_URL", "http://chromie-llm:30000/v1"
        ).rstrip("/")
    )
    sglang_priority_step: int = Field(
        default_factory=lambda: int(os.getenv("AGENT_SGLANG_PRIORITY_STEP", "100")),
        ge=1,
        le=100000,
    )
    model: str = Field(default_factory=lambda: os.getenv("AGENT_USER_MEANING_INTERPRETER_MODEL", DEFAULT_USER_MEANING_INTERPRETER_MODEL))
    deep_model: str = Field(
        # Deep User Meaning Interpretation retains the same WHAT-only model authority.
        # Reusing the deliberative model here couples semantic interpretation to
        # a separately tuned HOW owner and has produced responsibility collapse.
        default_factory=lambda: os.getenv("AGENT_USER_MEANING_INTERPRETER_MODEL", DEFAULT_USER_MEANING_INTERPRETER_MODEL)
    )
    timeout_ms: int = Field(default_factory=lambda: int(os.getenv("AGENT_USER_MEANING_INTERPRETER_TIMEOUT_MS", "5400")))
    llm_num_ctx: int = Field(
        default_factory=lambda: int(os.getenv("AGENT_USER_MEANING_INTERPRETER_LLM_NUM_CTX", "4096")),
        ge=2048,
        le=131072,
    )
    llm_num_predict: int = Field(default_factory=lambda: int(os.getenv("AGENT_USER_MEANING_INTERPRETER_LLM_NUM_PREDICT", "512")))
    llm_keep_alive: str = Field(
        default_factory=lambda: os.getenv(
            "AGENT_USER_MEANING_INTERPRETER_LLM_KEEP_ALIVE",
            os.getenv("OLLAMA_KEEP_ALIVE", "24h"),
        )
    )
    warm_llm_on_startup: bool = Field(
        default_factory=lambda: parse_bool(
            os.getenv("AGENT_USER_MEANING_INTERPRETER_WARM_LLM_ON_STARTUP"), name="AGENT_USER_MEANING_INTERPRETER_WARM_LLM_ON_STARTUP", default=True
        )
    )
    warm_llm_timeout_ms: int = Field(
        default_factory=lambda: int(os.getenv("AGENT_USER_MEANING_INTERPRETER_WARM_LLM_TIMEOUT_MS", "60000"))
    )
    log_level: str = Field(default_factory=lambda: os.getenv("AGENT_USER_MEANING_INTERPRETER_LOG_LEVEL", os.getenv("LOG_LEVEL", "INFO")))

AgentServiceSettings = Settings
agent_service_settings = Settings()
user_meaning_interpreter_settings = UserMeaningInterpreterSettings()
