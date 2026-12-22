from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Literal, Protocol

from pydantic import BaseModel, Field
from ..prompt_projection import bounded_json

from shared.chromie_contracts.soridormi_body_contract import (
    normalize_soridormi_body_contract,
    without_body_frame_look_target,
)
from shared.chromie_contracts.semantic_capability import normalize_semantic_capability_facade
from shared.chromie_contracts.interaction import reject_forbidden_low_level_fields
from shared.chromie_runtime.env_values import parse_bool

from .models import CapabilityRegistry, ToolCapability

logger = logging.getLogger("chromie.agent.capability_catalog")

CapabilityInvocationKind = Literal["mcp_tool", "named_skill"]
CapabilityPromptTier = Literal["common", "rare"]
def _default_capability_asset(name: str) -> Path:
    module_path = Path(__file__).resolve()
    candidates = (
        module_path.parents[2] / "capabilities" / name,
        module_path.parents[3] / "capabilities" / name,
    )
    return next(
        (candidate for candidate in candidates if candidate.is_file()),
        candidates[0],
    )


DEFAULT_PROMPT_TIER_PRESET_PATH = _default_capability_asset("prompt_tiers.json")
DEFAULT_BEHAVIOR_DOMAIN_PRESET_PATH = _default_capability_asset("behavior_domains.json")

SAFETY_LOCKED_PROMPT_TIER_SAFETY_CLASSES = {
    "guarded_operation",
    "high_risk_action",
    "restricted",
    "safety_critical",
}
SAFETY_LOCKED_PROMPT_TIER_EFFECTS = {
    "commissioning_no_motion",
    "emergency_stop",
    "safety_control",
}
SAFETY_LOCKED_PROMPT_TIER_TAGS = {
    "calibration",
    "commissioning",
    "safety-critical",
    "safety_critical",
    "safety_sensitive",
}

def json_compact(value: Any, *, max_chars: int = 420) -> str:
    return bounded_json(value or {}, max_chars)


def normalize_provider_argument_realization(
    value: Any,
    *,
    capability_id: str,
    input_schema: Mapping[str, Any],
) -> dict[str, dict[str, Any]]:
    """Validate a provider-owned human-semantic argument mapping.

    The provider owns the vocabulary mapping. Chromie only admits a declaration
    whose target arguments exist in the exact provider input schema, then exposes
    that unchanged contract to Planner.
    """

    if value is None:
        return {}
    if not isinstance(value, dict) or not value:
        raise ValueError(
            f"Capability {capability_id!r} argument_realization must be a non-empty object"
        )
    properties = input_schema.get("properties")
    declared_arguments = set(properties) if isinstance(properties, dict) else set()
    normalized: dict[str, dict[str, Any]] = {}
    for raw_name, raw_contract in value.items():
        name = str(raw_name).strip()
        if not name or not isinstance(raw_contract, dict):
            raise ValueError(
                f"Capability {capability_id!r} argument_realization entries must be named objects"
            )
        source_entity_type = raw_contract.get("source_entity_type")
        if not isinstance(source_entity_type, str) or not source_entity_type.strip():
            raise ValueError(
                f"Capability {capability_id!r} argument_realization {name!r} "
                "requires source_entity_type"
            )
        if raw_contract.get("planner_owned") is not True:
            raise ValueError(
                f"Capability {capability_id!r} argument_realization {name!r} "
                "must remain planner_owned"
            )
        raw_arguments = raw_contract.get("arguments")
        if not isinstance(raw_arguments, list) or not raw_arguments:
            raise ValueError(
                f"Capability {capability_id!r} argument_realization {name!r} "
                "requires arguments"
            )
        arguments = [str(argument).strip() for argument in raw_arguments]
        if any(not argument for argument in arguments) or len(arguments) != len(
            set(arguments)
        ):
            raise ValueError(
                f"Capability {capability_id!r} argument_realization {name!r} "
                "arguments must be unique non-empty names"
            )
        unknown_arguments = set(arguments) - declared_arguments
        if unknown_arguments:
            raise ValueError(
                f"Capability {capability_id!r} argument_realization {name!r} "
                f"names unknown arguments {sorted(unknown_arguments)}"
            )
        minimum_arguments = raw_contract.get("minimum_arguments")
        if (
            isinstance(minimum_arguments, bool)
            or not isinstance(minimum_arguments, int)
            or minimum_arguments < 1
            or minimum_arguments > len(arguments)
        ):
            raise ValueError(
                f"Capability {capability_id!r} argument_realization {name!r} "
                "has invalid minimum_arguments"
            )
        contract_text = raw_contract.get("contract")
        if not isinstance(contract_text, str) or not contract_text.strip():
            raise ValueError(
                f"Capability {capability_id!r} argument_realization {name!r} "
                "requires a contract"
            )
        normalized[name] = {
            **raw_contract,
            "source_entity_type": source_entity_type.strip(),
            "arguments": arguments,
            "contract": contract_text.strip(),
        }
    return normalized


class CatalogCapability(BaseModel):
    capability_id: str
    agent_id: str
    description: str = ""
    input_schema: dict[str, Any] = Field(default_factory=dict)
    effects: list[str] = Field(default_factory=list)
    safety_class: str = "safe_read"
    requires_confirmation: bool = False
    available: bool = True
    source: str = "registry"
    invocation_kind: CapabilityInvocationKind = "mcp_tool"
    interaction_executable: bool = False
    prompt_tier: CapabilityPromptTier = "rare"
    prompt_tier_locked: bool = False
    prompt_tier_source: str = "preset"
    prompt_tier_reason: str | None = None
    tags: list[str] = Field(default_factory=list)
    behavior_domains: list[str] = Field(default_factory=list)
    hints: dict[str, Any] = Field(default_factory=dict)
    metadata: dict[str, Any] = Field(default_factory=dict)
    can_run_parallel: bool | None = None
    parallel_metadata_declared: bool = False
    exclusive_group: str | None = None
    resource_claims: list[str] = Field(default_factory=list)
    execution_constraints: dict[str, Any] = Field(default_factory=dict)
    # Mechanical execution facts retained from the provider/registry contract.
    # Planner-facing normalization may use these only to collapse exact duplicate
    # read Activities; they never grant execution or semantic authority.
    idempotent: bool = False
    side_effect_free: bool = False

class CapabilityMatch(CatalogCapability):
    score: float = Field(ge=0.0, le=1.0)


class CapabilitySearchResult(BaseModel):
    query: str
    matches: list[CapabilityMatch] = Field(default_factory=list)
    catalog_version: int = 0
    live_refresh_error: str | None = None


class CapabilityInvoker(Protocol):
    async def invoke(self, tool_name: str, arguments: dict[str, Any], *, context: Any = None) -> Any: ...


class CapabilityCatalog:
    """Shared, queryable catalog for Planner and trusted interaction handling.

    Static entries come from Chromie's capability registry. Soridormi named
    capabilities are refreshed from the live provider because those exact IDs are the
    IDs the host InteractionRuntime can execute.
    """

    def __init__(
        self,
        registry: CapabilityRegistry,
        *,
        live_invoker: CapabilityInvoker | None = None,
        refresh_ttl_s: float = 30.0,
        prompt_tier_preset: Mapping[str, Any] | None = None,
        prompt_tier_overrides: Mapping[str, Any] | None = None,
        behavior_domain_preset: Mapping[str, Any] | None = None,
    ) -> None:
        self.registry = registry
        self.live_invoker = live_invoker
        self.refresh_ttl_s = max(1.0, float(refresh_ttl_s))
        if prompt_tier_preset is None:
            prompt_tier_preset = self.load_prompt_tier_preset(None)
        self.prompt_tier_presets = self._normalize_prompt_tier_entries(prompt_tier_preset)
        self.prompt_tier_overrides = self._normalize_prompt_tier_overrides(prompt_tier_overrides)
        if behavior_domain_preset is None:
            behavior_domain_preset = self.load_behavior_domain_preset(None)
        self.behavior_domain_presets = self._normalize_behavior_domain_entries(
            behavior_domain_preset
        )
        self._static = self._static_entries(registry)
        self._live: dict[str, CatalogCapability] = {}
        self._refresh_lock = asyncio.Lock()
        self._last_refresh_monotonic = 0.0
        self._last_refresh_error: str | None = None
        self._version = 1

    @property
    def version(self) -> int:
        return self._version

    def entries(self) -> list[CatalogCapability]:
        merged = {item.capability_id: item for item in self._static}
        merged.update(self._live)
        return [merged[key] for key in sorted(merged)]

    async def snapshot(self, *, refresh: bool = False) -> dict[str, Any]:
        await self.refresh_live_named_capabilities(force=refresh)
        return {
            "schema_version": "0.1",
            "catalog_version": self._version,
            "capabilities": [item.model_dump(mode="json") for item in self.entries()],
            "live_refresh_error": self._last_refresh_error,
        }

    async def prompt_entries(
        self,
        *,
        scope: Literal["common", "all", "index"] = "common",
        refresh: bool = False,
    ) -> list[CatalogCapability]:
        await self.refresh_live_named_capabilities(force=refresh)
        entries = [item for item in self.entries() if scope == "index" or item.available]
        if scope == "common":
            entries = [
                item
                for item in entries
                if item.prompt_tier == "common" and not item.prompt_tier_locked
            ]
        return sorted(
            entries,
            key=lambda item: (
                item.prompt_tier != "common",
                item.prompt_tier_locked,
                not item.interaction_executable,
                item.capability_id,
            ),
        )

    async def get_capability(
        self,
        capability_id: str,
        *,
        refresh: bool = False,
    ) -> CatalogCapability | None:
        await self.refresh_live_named_capabilities(force=refresh)
        target = (capability_id or "").strip()
        if not target:
            return None
        for item in self.entries():
            if item.capability_id == target:
                return item
        return None

    async def search(
        self,
        text: str,
        *,
        language: str = "auto",
        limit: int = 8,
        refresh: bool = False,
        prefer_interaction_executable: bool = True,
    ) -> CapabilitySearchResult:
        """Return a bounded, model-neutral view of the capability catalog.

        This inspection endpoint deliberately does not infer relevance or
        semantic routing from user text. Language meaning belongs to Goal
        Interpretation and the semantic planners, which receive the declared
        capability contracts directly.
        """

        del language
        await self.refresh_live_named_capabilities(force=refresh)
        query = " ".join((text or "").strip().split())
        limit = max(1, int(limit))
        available = [item for item in self.entries() if item.available]
        available.sort(
            key=lambda item: (
                item.prompt_tier != "common",
                not item.interaction_executable if prefer_interaction_executable else False,
                item.prompt_tier_locked,
                item.capability_id,
            )
        )
        matches = [
            CapabilityMatch(**entry.model_dump(mode="python"), score=0.0)
            for entry in available[:limit]
        ]
        return CapabilitySearchResult(
            query=query,
            matches=matches,
            catalog_version=self._version,
            live_refresh_error=self._last_refresh_error,
        )

    async def llm_context(
        self,
        *,
        text: str | None = None,
        language: str = "en",
        limit: int = 12,
    ) -> str:
        del text
        entries = await self.prompt_entries(scope="all")
        zh = language.lower().startswith("zh")
        header = "Chromie 当前可用能力：" if zh else "Available Chromie capabilities:"
        lines = [header]
        for item in entries[:limit]:
            executable = "可直接执行" if zh else "interaction-executable"
            if not item.interaction_executable:
                executable = "仅供路由/规划" if zh else "routing/planning only"
            api = json_compact(item.input_schema)
            lines.append(
                f"- {item.capability_id}: {item.description} "
                f"[{executable}; effects={','.join(item.effects) or 'none'}; api={api}]"
            )
        if zh:
            lines.extend(
                [
                    "规则：只能选择目录中的能力；不得编造能力；不得生成原始关节、电机或力矩控制。",
                    "如果请求不受支持，应明确说明并给出目录中最接近的安全替代方案。",
                ]
            )
        else:
            lines.extend(
                [
                    "Rules: select only catalog capabilities; never invent capabilities; never emit raw joint, motor, or torque controls.",
                    "If the request is unsupported, say so and offer the closest safe catalog alternative.",
                ]
            )
        return "\n".join(lines)

    async def refresh_live_named_capabilities(self, *, force: bool = False) -> None:
        if self.live_invoker is None:
            return
        async with self._refresh_lock:
            now = time.monotonic()
            if not force and now - self._last_refresh_monotonic < self.refresh_ttl_s:
                return
            try:
                outcome = await self.live_invoker.invoke("soridormi.skill.list", {})
                if getattr(outcome, "status", None) != "success":
                    raise RuntimeError(getattr(outcome, "error", None) or "skill catalog lookup failed")
                output = getattr(outcome, "output", {})
                provider_skills = output.get("skills") if isinstance(output, dict) else None
                if not isinstance(provider_skills, list):
                    raise RuntimeError("skill catalog response has no skills list")
                live: dict[str, CatalogCapability] = {}
                for raw_item in provider_skills:
                    if not isinstance(raw_item, dict):
                        raise ValueError(
                            "Soridormi skill catalog entries must be objects"
                        )
                    item = dict(raw_item)
                    upstream_id = str(item.get("skill_id") or "").strip()
                    if not upstream_id:
                        raise ValueError(
                            "Soridormi skill catalog entry has no skill_id"
                        )
                    if item.get("lifecycle") == "long_running":
                        # Social Cognition starts a long-running social skill and the Host
                        # runs it; it is never a Planner step or a one-shot expression.
                        continue
                    # Soridormi wire identity stays provider-local; expose only the
                    # translated canonical capability_id above this adapter boundary.
                    capability_id = f"soridormi.{upstream_id}"
                    if capability_id in live:
                        raise ValueError(
                            "duplicate Soridormi wire skill_id in one catalog: "
                            f"{upstream_id}"
                        )

                    execution = item.get("execution")
                    execution_contract = (
                        execution if isinstance(execution, dict) else {}
                    )
                    availability = item.get("availability")
                    availability_contract = (
                        availability if isinstance(availability, dict) else {}
                    )
                    confirmation = item.get("confirmation")
                    confirmation_contract = (
                        confirmation if isinstance(confirmation, dict) else {}
                    )
                    effects_raw = item.get("effects")
                    if effects_raw is None:
                        effects = ["physical_motion"]
                    elif isinstance(effects_raw, list):
                        effects = [
                            str(value)
                            for value in effects_raw
                            if str(value).strip()
                        ]
                    else:
                        raise ValueError(
                            f"Soridormi skill {upstream_id!r} effects must be a list"
                        )
                    safety_class = str(
                        item.get("safety_class") or "physical_motion"
                    )
                    provider_requires_confirmation = bool(
                        item.get(
                            "requires_confirmation",
                            confirmation_contract.get("required", False),
                        )
                    )
                    # Confirmation is the provider's declaration, exactly as the Trusted
                    # Capability Runtime enforces it. An Agent-only "every motion confirms"
                    # rule made the canonical Planner demand a confirmation Runtime never
                    # asks for (live 2026-10-12: "nod once" failed confirmation_need_missing).
                    requires_confirmation = provider_requires_confirmation
                    upstream_metadata = item.get("metadata")
                    if not isinstance(upstream_metadata, dict):
                        upstream_metadata = {}
                    provider_input_schema = (
                        item.get("parameters_schema")
                        or item.get("input_schema")
                        or {}
                    )
                    if not isinstance(provider_input_schema, dict):
                        raise ValueError(
                            f"Soridormi skill {upstream_id!r} input schema must be an object"
                        )
                    semantic_facade = normalize_semantic_capability_facade(
                        upstream_metadata.get("semantic_facade"),
                        capability_id=capability_id,
                        provider_input_schema=provider_input_schema,
                    )
                    # Chromie describes look targets; Soridormi resolves their
                    # body-frame offsets, which the Planner never sees or authors.
                    input_schema = without_body_frame_look_target(
                        dict(semantic_facade["input_schema"])
                        if semantic_facade
                        else dict(provider_input_schema)
                    )
                    body_contract = normalize_soridormi_body_contract(item)
                    can_run_parallel = body_contract["can_run_parallel"]
                    body_lane = body_contract["body_lane"]
                    exclusive_group = body_contract["exclusive_group"]
                    resource_claims = body_contract["resource_claims"]
                    execution_constraints = dict(body_contract["execution_constraints"])
                    for field in ("semantic_speed_presets_mps", "timeout_s", "interruptible"):
                        if item.get(field) not in (None, {}):
                            execution_constraints[field] = item[field]
                    reject_forbidden_low_level_fields(execution_constraints)
                    canonical_concurrency = body_contract["canonical_concurrency"]
                    semantic_scope = upstream_metadata.get("semantic_scope")
                    if not isinstance(semantic_scope, dict):
                        semantic_scope = {}
                    resource_contract = upstream_metadata.get("resource_contract")
                    if not isinstance(resource_contract, dict):
                        resource_contract = {}
                    argument_realization = normalize_provider_argument_realization(
                        upstream_metadata.get("argument_realization"),
                        capability_id=capability_id,
                        input_schema=input_schema,
                    )

                    description = str(item.get("description") or item.get("summary") or "")
                    # The live provider may repeat its entire description as a usage hint.
                    usage = item.get("when_to_use")
                    capability = CatalogCapability(
                        capability_id=capability_id,
                        agent_id="soridormi.skill",
                        description=description,
                        input_schema=dict(input_schema),
                        effects=effects,
                        safety_class=safety_class,
                        requires_confirmation=requires_confirmation,
                        available=bool(
                            item.get(
                                "available",
                                availability_contract.get("available", True),
                            )
                        ),
                        source="soridormi.live_named_capabilities",
                        invocation_kind="named_skill",
                        interaction_executable=True,
                        prompt_tier=self._prompt_tier_for_live_skill(
                            capability_id, item
                        ),
                        prompt_tier_locked=self._prompt_tier_lock_flag(item),
                        prompt_tier_source=self._prompt_tier_source_for_live_skill(
                            capability_id, item
                        ),
                        prompt_tier_reason=self._prompt_tier_reason_from(item)
                        or self._preset_prompt_tier_reason(capability_id),
                        tags=["soridormi", "robot", "named_skill"],
                        behavior_domains=self._behavior_domains_for(
                            capability_id,
                            item.get("behavior_domains"),
                            (item.get("metadata") or {}).get("behavior_domains")
                            if isinstance(item.get("metadata"), dict)
                            else None,
                        ),
                        hints={
                            "when_to_use": "" if usage == description else usage,
                            "when_not_to_use": item.get("when_not_to_use") or "",
                            "examples": item.get("examples"),
                            "safety_sensitive": item.get("safety_sensitive"),
                            "semantic_scope": dict(semantic_scope),
                            "argument_realization": dict(argument_realization),
                            "resource_contract": dict(resource_contract),
                            "execution_lane": "activity",
                            "body_lane": body_lane,
                            "ability_class": body_contract["ability_class"],
                            "control_coupling": body_contract["control_coupling"],
                            "concurrency": dict(canonical_concurrency),
                        },
                        metadata={
                            "upstream_skill_id": upstream_id,
                            "version": item.get("version"),
                            "semantic_scope": dict(semantic_scope),
                            "argument_realization": dict(argument_realization),
                            "resource_contract": dict(resource_contract),
                            "execution_lane": "activity",
                            "body_lane": body_lane,
                            "ability_class": body_contract["ability_class"],
                            "control_coupling": body_contract["control_coupling"],
                            "concurrency": dict(canonical_concurrency),
                            "provider_local_activity_compilation": body_contract[
                                "provider_local_activity_compilation"
                            ],
                        },
                        can_run_parallel=bool(can_run_parallel),
                        parallel_metadata_declared=body_contract[
                            "parallel_metadata_declared"
                        ],
                        exclusive_group=exclusive_group,
                        resource_claims=list(resource_claims),
                        execution_constraints=dict(execution_constraints),
                    )
                    live[capability_id] = self._apply_prompt_tier_policy(
                        capability
                    )
                if live != self._live:
                    self._live = live
                    self._version += 1
                self._last_refresh_error = None
            except Exception as exc:  # keep the last known-good catalog
                self._last_refresh_error = f"{type(exc).__name__}: {exc}"
                logger.warning("live capability refresh failed: %s", self._last_refresh_error)
            # Freshness describes a published result, never an in-flight lookup.
            # Concurrent cognitive owners must join that lookup before reading;
            # cancellation leaves it stale so the next reader can retry.
            self._last_refresh_monotonic = time.monotonic()

    def _static_entries(self, registry: CapabilityRegistry) -> list[CatalogCapability]:
        entries: list[CatalogCapability] = []
        for tool in registry.tools_for_llm():
            agent = registry.get_agent(tool.agent_id)
            execution_parallel_declared = (
                "can_run_parallel" in tool.execution.model_fields_set
            )
            execution_exclusive_declared = (
                "exclusive_group" in tool.execution.model_fields_set
            )
            capability = CatalogCapability(
                capability_id=tool.name,
                agent_id=tool.agent_id,
                description=tool.description,
                input_schema=tool.input_schema,
                effects=list(tool.effects),
                safety_class=tool.safety_class,
                requires_confirmation=tool.confirmation.required,
                available=tool.availability.available and agent.status.available,
                source="registry",
                invocation_kind="mcp_tool",
                interaction_executable=self._interaction_executable_for_tool(tool),
                prompt_tier=self._prompt_tier_for_tool(tool),
                prompt_tier_locked=self._prompt_tier_lock_flag(tool.llm_hints),
                prompt_tier_source=self._prompt_tier_source_for_tool(tool),
                prompt_tier_reason=self._prompt_tier_reason_from(tool.llm_hints),
                tags=[*agent.tags],
                behavior_domains=self._behavior_domains_for(
                    tool.name,
                    tool.llm_hints.get("behavior_domains"),
                ),
                hints=dict(tool.llm_hints),
                metadata={"version": tool.version},
                can_run_parallel=(
                    tool.execution.can_run_parallel
                    if execution_parallel_declared
                    else bool(tool.llm_hints.get("can_run_parallel"))
                    if "can_run_parallel" in tool.llm_hints
                    else None
                ),
                parallel_metadata_declared=any(
                    key in tool.llm_hints
                    for key in (
                        "can_run_parallel",
                        "exclusive_group",
                        "resource_claims",
                        "execution_constraints",
                    )
                )
                or execution_parallel_declared
                or execution_exclusive_declared,
                exclusive_group=(
                    tool.execution.exclusive_group
                    if execution_exclusive_declared
                    else str(tool.llm_hints.get("exclusive_group") or "").strip()
                    or None
                ),
                resource_claims=[
                    str(value)
                    for value in (tool.llm_hints.get("resource_claims") or [])
                    if str(value).strip()
                ],
                execution_constraints=dict(
                    tool.llm_hints.get("execution_constraints") or {}
                ),
                idempotent=bool(tool.execution.idempotent),
                side_effect_free=bool(tool.execution.side_effect_free),
            )
            entries.append(self._apply_prompt_tier_policy(capability))
        return entries

    def _prompt_tier_for_live_skill(
        self,
        capability_id: str,
        item: dict[str, Any],
    ) -> CapabilityPromptTier:
        explicit = str(item.get("prompt_tier") or "").strip().lower()
        if explicit in {"common", "rare"}:
            return explicit  # type: ignore[return-value]
        preset = self.prompt_tier_presets.get(capability_id)
        if preset:
            return preset["prompt_tier"]  # type: ignore[return-value]
        return "rare"

    def _prompt_tier_source_for_live_skill(self, capability_id: str, item: dict[str, Any]) -> str:
        explicit = str(item.get("prompt_tier") or "").strip()
        if explicit:
            return "provider"
        preset = self.prompt_tier_presets.get(capability_id)
        return str(preset.get("prompt_tier_source") or "preset") if preset else "preset"

    def _prompt_tier_for_tool(self, tool: ToolCapability) -> CapabilityPromptTier:
        explicit = str(tool.llm_hints.get("prompt_tier") or "").strip().lower()
        if explicit in {"common", "rare"}:
            return explicit  # type: ignore[return-value]
        preset = self.prompt_tier_presets.get(tool.name)
        if preset:
            return preset["prompt_tier"]  # type: ignore[return-value]
        return "rare"

    def _prompt_tier_source_for_tool(self, tool: ToolCapability) -> str:
        explicit = str(tool.llm_hints.get("prompt_tier") or "").strip()
        if explicit:
            return "provider"
        preset = self.prompt_tier_presets.get(tool.name)
        return str(preset.get("prompt_tier_source") or "preset") if preset else "preset"

    @classmethod
    def load_behavior_domain_preset(cls, path: str | Path | None) -> dict[str, Any]:
        raw = str(path or "").strip()
        source = Path(raw).expanduser() if raw else DEFAULT_BEHAVIOR_DOMAIN_PRESET_PATH
        if not source.exists():
            if raw:
                raise FileNotFoundError(
                    f"behavior domain preset file does not exist: {source}"
                )
            logger.warning("default behavior domain preset not found: %s", source)
            return {}
        payload = json.loads(source.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("behavior domain preset file must contain a JSON object")
        return payload

    @staticmethod
    def _normalize_behavior_domain_entries(
        payload: Mapping[str, Any] | None,
    ) -> dict[str, list[str]]:
        if not payload:
            return {}
        raw: Any = payload.get("behavior_domains") if isinstance(
            payload.get("behavior_domains"), Mapping
        ) else payload
        if not isinstance(raw, Mapping):
            return {}
        normalized: dict[str, list[str]] = {}
        for capability_id, value in raw.items():
            if not isinstance(capability_id, str) or not capability_id.strip():
                continue
            values = value if isinstance(value, (list, tuple, set)) else [value]
            domains: list[str] = []
            seen: set[str] = set()
            for item in values:
                domain = str(item or "").strip().lower()
                if domain and domain not in seen:
                    seen.add(domain)
                    domains.append(domain)
            if domains:
                normalized[capability_id.strip()] = domains
        return normalized

    def _behavior_domains_for(self, capability_id: str, *values: Any) -> list[str]:
        domains: list[str] = []
        seen: set[str] = set()
        for value in (*values, self.behavior_domain_presets.get(capability_id, [])):
            items = value if isinstance(value, (list, tuple, set)) else [value]
            for item in items:
                domain = str(item or "").strip().lower()
                if domain and domain not in seen:
                    seen.add(domain)
                    domains.append(domain)
        return domains

    @classmethod
    def load_prompt_tier_preset(cls, path: str | Path | None) -> dict[str, Any]:
        raw = str(path or "").strip()
        source = Path(raw).expanduser() if raw else DEFAULT_PROMPT_TIER_PRESET_PATH
        if not source.exists():
            if raw:
                raise FileNotFoundError(f"prompt tier preset file does not exist: {source}")
            logger.warning("default prompt tier preset not found: %s", source)
            return {}
        payload = json.loads(source.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("prompt tier preset file must contain a JSON object")
        return payload

    @classmethod
    def load_prompt_tier_overrides(cls, path: str | Path | None) -> dict[str, dict[str, Any]]:
        if not path:
            return {}
        payload = json.loads(Path(path).expanduser().read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("prompt tier override file must contain a JSON object")
        return cls._normalize_prompt_tier_overrides(payload)

    @classmethod
    def _normalize_prompt_tier_entries(
        cls,
        payload: Mapping[str, Any] | None,
    ) -> dict[str, dict[str, Any]]:
        if not payload:
            return {}
        return cls._normalize_prompt_tier_overrides(
            {
                "prompt_tiers": payload.get("prompt_tiers")
                if isinstance(payload.get("prompt_tiers"), Mapping)
                else payload
            },
            default_source="preset",
        )

    @staticmethod
    def _normalize_prompt_tier_overrides(
        overrides: Mapping[str, Any] | None,
        *,
        default_source: str = "experience",
    ) -> dict[str, dict[str, Any]]:
        if not overrides:
            return {}
        raw: Any = overrides
        if isinstance(overrides.get("prompt_tiers"), Mapping):
            raw = overrides["prompt_tiers"]
        normalized: dict[str, dict[str, Any]] = {}
        if not isinstance(raw, Mapping):
            return normalized
        for capability_id, value in raw.items():
            if not isinstance(capability_id, str) or not capability_id.strip():
                continue
            if isinstance(value, str):
                payload: dict[str, Any] = {"prompt_tier": value}
            elif isinstance(value, Mapping):
                payload = dict(value)
            else:
                continue
            tier = str(payload.get("prompt_tier") or payload.get("tier") or "").strip().lower()
            if tier not in {"common", "rare"}:
                continue
            normalized[capability_id.strip()] = {
                "prompt_tier": tier,
                "prompt_tier_source": str(
                    payload.get("prompt_tier_source")
                    or payload.get("source")
                    or default_source
                ).strip()
                or default_source,
                "prompt_tier_reason": str(
                    payload.get("prompt_tier_reason")
                    or payload.get("reason")
                    or ""
                ).strip()
                or None,
            }
        return normalized

    def _preset_prompt_tier_reason(self, capability_id: str) -> str | None:
        preset = self.prompt_tier_presets.get(capability_id)
        if not preset:
            return None
        return str(preset.get("prompt_tier_reason") or "").strip() or None

    def _apply_prompt_tier_policy(self, capability: CatalogCapability) -> CatalogCapability:
        locked, reason = self._safety_prompt_tier_lock(capability)
        if locked:
            return capability.model_copy(
                update={
                    "prompt_tier": "rare",
                    "prompt_tier_locked": True,
                    "prompt_tier_source": "safety_lock",
                    "prompt_tier_reason": reason,
                }
            )
        override = self.prompt_tier_overrides.get(capability.capability_id)
        if not override:
            return capability
        return capability.model_copy(
            update={
                "prompt_tier": override["prompt_tier"],
                "prompt_tier_source": override.get("prompt_tier_source") or "experience",
                "prompt_tier_reason": override.get("prompt_tier_reason"),
            }
        )

    @classmethod
    def _safety_prompt_tier_lock(cls, capability: CatalogCapability) -> tuple[bool, str | None]:
        if capability.prompt_tier_locked:
            return True, capability.prompt_tier_reason or "provider marked capability prompt tier as locked"
        safety_class = str(capability.safety_class or "").strip().lower()
        if safety_class in SAFETY_LOCKED_PROMPT_TIER_SAFETY_CLASSES:
            return True, f"safety_class={safety_class} is safety-sensitive"
        effects = {str(effect).strip().lower() for effect in capability.effects}
        locked_effects = sorted(effects & SAFETY_LOCKED_PROMPT_TIER_EFFECTS)
        if locked_effects:
            return True, f"effect={locked_effects[0]} is safety-sensitive"
        tags = {str(tag).strip().lower() for tag in capability.tags}
        locked_tags = sorted(tags & SAFETY_LOCKED_PROMPT_TIER_TAGS)
        if locked_tags:
            return True, f"tag={locked_tags[0]} is safety-sensitive"
        if cls._manifest_flag(capability.hints, "safety_sensitive", capability.capability_id):
            return True, "hint safety_sensitive=true"
        if cls._manifest_flag(capability.metadata, "safety_sensitive", capability.capability_id):
            return True, "metadata safety_sensitive=true"
        return False, None

    @classmethod
    def _prompt_tier_lock_flag(cls, payload: Mapping[str, Any]) -> bool:
        return any(
            cls._manifest_flag(payload, key, "capability")
            for key in (
                "prompt_tier_locked",
                "safety_sensitive",
            )
        )

    @staticmethod
    def _prompt_tier_reason_from(payload: Mapping[str, Any]) -> str | None:
        reason = str(payload.get("prompt_tier_reason") or "").strip()
        return reason or None

    @staticmethod
    def _manifest_flag(payload: Mapping[str, Any], key: str, owner: str) -> bool:
        """Read one manifest boolean hint; an unknown value fails closed with an error."""

        return parse_bool(payload.get(key), name=f"{owner} {key}", default=False)

    @classmethod
    def _interaction_executable_for_tool(cls, tool: ToolCapability) -> bool:
        return tool.name == "chromie.speak" or cls._manifest_flag(
            tool.llm_hints, "interaction_executable", tool.name
        )
