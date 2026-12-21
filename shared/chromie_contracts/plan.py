from __future__ import annotations

import copy
import hashlib
import json
from typing import Annotated, Any, Literal, Union, cast

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .text import normalize_unique_text_list as _normalize_ids, normalize_whitespace
from .agent_skill import PlanAgentSkillProvenance
from .interaction import CapabilityIdentityModel, reject_forbidden_low_level_fields
from .user_turn import UserTurnSourceSpan, user_turn_source_tokens
from .semantic_task import (
    InformationGap,
    InformationGapResolutionSource,
    InformationGapSourceKind,
)


def communication_need_id(plan_id: str, reference_id: str) -> str:
    """Stable bounded identity; exact source identifiers remain in the Need."""
    payload = json.dumps([plan_id, reference_id], ensure_ascii=False, separators=(",", ":"))
    return "need:" + hashlib.sha256(payload.encode("utf-8")).hexdigest()


class SocialCommunicationNeed(BaseModel):
    """An upstream-owned obligation; Social Cognition supplies its expression."""

    model_config = ConfigDict(extra="forbid")
    need_id: str = Field(min_length=1, max_length=160)
    owner: Literal["goal_association", "planner", "runtime"]
    kind: Literal["answer", "input", "confirmation", "result"]
    source_goal_ids: list[str] = Field(default_factory=list)
    source_responsibility_refs: list[str] = Field(default_factory=list)
    reference_id: str = Field(min_length=1, max_length=200)
    facts: dict[str, Any] = Field(default_factory=dict)
    delivery_phase: Literal["immediate", "pre_action", "final"] | None = None
    before_step_ids: list[str] = Field(default_factory=list, max_length=64)
    after_step_ids: list[str] = Field(default_factory=list, max_length=64)

    @model_validator(mode="after")
    def validate_facts(self) -> "SocialCommunicationNeed":
        reject_forbidden_low_level_fields(self.facts)
        if set(self.before_step_ids).intersection(self.after_step_ids):
            raise ValueError("a communication need cannot precede and follow the same step")
        return self



def validate_communicative_activity_identity(
    *,
    activity_id: str,
    text: str,
    interaction_context: dict[str, Any] | None,
    repair_of_activity_ids: list[str] | None = None,
) -> None:
    """Validate immutable identity and delivered repair refs, never meaning.

    All Planner scopes share this mechanical contract. Equal words under distinct
    identities remain valid; transport decides whether an existing act needs delivery.
    ``already_spoken`` is the delivery owner's completed-speech projection.
    Earlier turns may be referenced for repair, but cannot answer a new turn.
    """
    context = interaction_context if isinstance(interaction_context, dict) else {}

    def rows(key: str) -> list[dict[str, Any]]:
        value = context.get(key)
        return [row for row in value if isinstance(row, dict)] if isinstance(value, list) else []

    def ids(row: dict[str, Any]) -> set[str]:
        metadata = row.get("metadata")
        metadata = metadata if isinstance(metadata, dict) else {}
        values = metadata.get("communicative_activity_ids") or row.get("communicative_activity_ids") or []
        return {str(value).strip() for value in values} if isinstance(values, list) else set()

    if any(activity_id in ids(row) for row in rows("prior_delivered_speech")):
        raise ValueError("Communicative Activity from a prior turn cannot be rebound to this turn")
    for row in [
        *rows("events"),
        *rows("already_spoken"),
        *rows("pending_speech"),
        *rows("prior_delivered_speech"),
    ]:
        if activity_id in ids(row) and normalize_whitespace(row.get("text") or "") != normalize_whitespace(text):
            raise ValueError("Communicative Activity wording cannot change under one identity")
    delivered_ids = {
        value
        for row in [*rows("already_spoken"), *rows("prior_delivered_speech")]
        for value in ids(row)
    }
    if not set(repair_of_activity_ids or []).issubset(delivered_ids):
        raise ValueError("Planner repair must reference actually delivered activities")


PlanCoverage = Literal["complete", "partial", "uncertain"]
# One Planner (PLANNER-AUTHORITY-001); the tier field names it for evidence and fingerprints.
PlannerTier = Literal["fast"]
PlanDisposition = Literal[
    "respond",
    "execute",
    "mixed",
    "clarify",
    "unavailable",
    "refused",
]
GoalOutcomeDisposition = Literal[
    "respond",
    "execute",
    "clarify",
    "unavailable",
    "refused",
]
# The Planner never refuses: whether Chromie should act is Value Judgment's
# (VALUE-JUDGMENT-001). A Planner that cannot fulfil a Goal reports a limitation
# (`unavailable`) or a real input gap (`clarify`). `refused` stays in the canonical
# record types above for stored state, but every Planner-authored DTO rejects it.
# The check is a validator rather than a narrower Literal so the decoder schemas,
# which already never offer `refused`, stay byte-identical.
def reject_planner_refusal(value: Any) -> Any:
    if value == "refused":
        raise ValueError(
            "the Planner never refuses; report unavailable or clarify "
            "(refusing is Value Judgment's)"
        )
    return value


PlanTiming = Literal["sequential", "parallel"]
PlanStepPurpose = Literal["achieve_effect", "acquire_information"]
AuxiliaryActivityAnchorKind = Literal[
    "communicative_act",
    "plan_response",
    "plan_step",
]
AuxiliaryActivityExecutionRole = Literal["social_decoration"]
AuxiliarySocialFunction = Literal[
    "acknowledge",
    "listening",
    "engagement",
    "empathy",
    "turn_taking",
    "deference",
    "neutral_presence",
    "other",
]
AuxiliaryTargetSource = Literal[
    "live_perception",
    "conversation_context",
    "none",
]
ParameterResolutionStrategy = Literal[
    "user_supplied",
    "schema_default",
    "safe_default",
    "observed_context",
    "trusted_service",
    "semantic_realization",
    "ask_user",
    "unresolvable",
]
GoalSatisfactionStatus = Literal["exact", "substantial", "partial", "unsatisfied"]
FastCommunicativeActRole = Literal[
    "complete_response",
    "progress",
    "clarification",
]
FastProgressKind = Literal[
    "acknowledge_work",
    "check_information",
    "perform_action",
    "think",
]
FastProgressSpeechAct = Literal[
    "acknowledge",
    "acknowledge_and_check",
    "thinking",
]
FastCompleteResponseSpeechAct = Literal[
    "acknowledge",
    "answer",
    "apologize",
    "explain",
    "farewell",
    "greeting",
    "inform",
    "respond",
    "support",
    "thank",
]
FastClarificationSpeechAct = Literal["ask_clarification"]
PlannerInformationGapSource = InformationGapSourceKind
PlannerInformationSource = InformationGapResolutionSource
FastCommunicativeSpeechAct = Union[
    FastCompleteResponseSpeechAct,
    FastProgressSpeechAct,
    FastClarificationSpeechAct,
]
CommunicativeTruthStage = Literal[
    "context_grounded",
    "pre_evidence",
    "post_evidence",
]
CommunicativeDeliveryPhase = Literal[
    "immediate",
    "pre_action",
    "progress",
    "final",
]

_FAST_PROGRESS_SPEECH_ACT_BY_KIND: dict[FastProgressKind, FastProgressSpeechAct] = {
    "acknowledge_work": "acknowledge",
    "check_information": "acknowledge_and_check",
    "perform_action": "acknowledge",
    "think": "thinking",
}


class _FastPlannerCommunicativeActBase(BaseModel):
    """Planner-owned communicative Main Activity, including exact wording.

    Planner owns both the semantic function and the natural words. The Host may
    validate provenance, truth stage, evidence binding, safety, and delivery,
    but it does not rewrite the sentence. Vocal runtime owns acoustic delivery.
    """

    model_config = ConfigDict(extra="forbid")

    activity_id: str = Field(min_length=1, max_length=160)
    text: str = Field(min_length=1, max_length=600)
    timing: PlanTiming = "parallel"
    speech_act: str = Field(default="inform", min_length=1, max_length=120)
    source_responsibility_refs: list[str] = Field(min_length=1)
    truth_stage: CommunicativeTruthStage
    evidence_refs: list[str] = Field(default_factory=list, max_length=32)

    @field_validator("activity_id", "text", "speech_act", mode="before")
    @classmethod
    def normalize_communicative_act_text(cls, value: Any) -> Any:
        return normalize_whitespace(value)

    @field_validator("source_responsibility_refs", "evidence_refs", mode="before")
    @classmethod
    def normalize_responsibility_refs(cls, value: Any) -> list[str]:
        return _normalize_ids(value)

    @model_validator(mode="after")
    def validate_truth_provenance(self) -> "_FastPlannerCommunicativeActBase":
        if self.truth_stage == "pre_evidence" and self.evidence_refs:
            raise ValueError("pre-evidence communication must not reference Evidence")
        if self.truth_stage == "post_evidence" and not self.evidence_refs:
            raise ValueError("post-evidence communication requires Evidence refs")
        return self


class FastPlannerCompleteResponseAct(_FastPlannerCommunicativeActBase):
    """An answer act that can fully complete its Responsibility once realized."""

    role: Literal["complete_response"]
    speech_act: FastCompleteResponseSpeechAct = "respond"
    truth_stage: Literal["context_grounded", "post_evidence"] = "context_grounded"


class PlannerInformationGap(InformationGap):
    """One Fast-Planner-owned input need with exact source provenance."""

    model_config = ConfigDict(extra="forbid")

    owner: Literal["fast_planner"] = "fast_planner"
    source_kind: PlannerInformationGapSource
    source_reference: str = Field(min_length=1, max_length=500)
    resolution_sources_considered: list[PlannerInformationSource] = Field(
        min_length=1,
        max_length=6,
    )

    @field_validator("source_reference", mode="before")
    @classmethod
    def normalize_source_reference(cls, value: Any) -> Any:
        return normalize_whitespace(value)

    @model_validator(mode="after")
    def validate_planner_gap(self) -> "PlannerInformationGap":
        if not self.blocking or self.resolved:
            raise ValueError("clarification InformationGap must be blocking and unresolved")
        if self.preferred_resolution != "ask_user":
            raise ValueError(
                "clarification InformationGap must select preferred_resolution=ask_user"
            )
        if not self.required_for:
            raise ValueError("Planner InformationGap must name at least one required input")
        if "authoritative_context" not in self.resolution_sources_considered:
            raise ValueError("Planner clarification must first consider authoritative context")
        if self.source_kind == "execution_input" and (
            "capability_schema" not in self.resolution_sources_considered
        ):
            raise ValueError("execution-input clarification must inspect the Capability schema")
        return self


class FastPlannerClarificationAct(_FastPlannerCommunicativeActBase):
    """A Planner-selected question carrying its owned input-need records."""

    role: Literal["clarification"]
    speech_act: FastClarificationSpeechAct = "ask_clarification"
    truth_stage: Literal["context_grounded"] = "context_grounded"
    evidence_refs: list[str] = Field(default_factory=list, max_length=0)
    information_gaps: list[PlannerInformationGap] = Field(min_length=1, max_length=8)

    @field_validator("information_gaps", mode="after")
    @classmethod
    def unique_information_gap_ids(
        cls,
        value: list[PlannerInformationGap],
    ) -> list[PlannerInformationGap]:
        ids = [item.gap_id for item in value]
        if len(ids) != len(set(ids)):
            raise ValueError("Planner InformationGap IDs must be unique")
        return value


class FastPlannerProgressAct(_FastPlannerCommunicativeActBase):
    """Planner-authored prospective communication before fresh Evidence exists."""

    role: Literal["progress"]
    truth_stage: Literal["pre_evidence"] = "pre_evidence"
    evidence_refs: list[str] = Field(default_factory=list, max_length=0)
    progress_kind: FastProgressKind
    speech_act: str = Field(
        default="acknowledge",
        json_schema_extra={"enum": ["acknowledge", "acknowledge_and_check", "thinking"]},
    )

    @model_validator(mode="before")
    @classmethod
    def bind_progress_kind_to_safe_speech_act(cls, value: Any) -> Any:
        if not isinstance(value, dict):
            return value
        normalized = dict(value)
        progress_kind = normalized.get("progress_kind")
        expected = _FAST_PROGRESS_SPEECH_ACT_BY_KIND.get(cast(FastProgressKind, progress_kind))
        if expected is None:
            return normalized
        supplied = normalized.get("speech_act")
        if supplied not in (None, "") and supplied != expected:
            raise ValueError("Planner progress speech_act must match progress_kind")
        normalized["speech_act"] = expected
        return normalized


class FastPlannerResponsibilityArgumentSource(UserTurnSourceSpan):
    """Planner-selected span in an immutable accepted Responsibility outcome.

    This cites complete WHAT, including resolved dialogue context. It grants no
    UMI parameter authority and never presents context as current-turn speech.
    """

    source_responsibility_ref: str = Field(min_length=1, max_length=80)

    @model_validator(mode="after")
    def validate_outcome_token_namespace(self) -> "FastPlannerResponsibilityArgumentSource":
        # Outcome tokens are named "<ref>.t<n>" so they can never be mistaken for the
        # user turn's "t<n>" (live 2026-10-12: user-turn t6 resolved inside r1's outcome).
        prefix = self.source_responsibility_ref + "."
        if not (self.source_start_token_ref.startswith(prefix) and self.source_end_token_ref.startswith(prefix)):
            raise ValueError("an outcome span cites its own Responsibility's outcome tokens")
        return self

    def local_span(self) -> UserTurnSourceSpan:
        """The same span over the outcome text's own token names."""
        size = len(self.source_responsibility_ref) + 1
        return UserTurnSourceSpan(source_start_token_ref=self.source_start_token_ref[size:],
                                  source_end_token_ref=self.source_end_token_ref[size:])


def responsibility_outcome_source_tokens(local_ref: str, outcome: str) -> list[dict[str, Any]]:
    """Outcome tokens in the Responsibility's own namespace ("r1.t0", ...)."""
    return [{**token, "ref": f"{local_ref}.{token['ref']}"} for token in user_turn_source_tokens(outcome)]


def argument_source_span(span: Any) -> Any:
    """The span to resolve against its own source text."""
    return span.local_span() if isinstance(span, FastPlannerResponsibilityArgumentSource) else span


class FastPlannerSituationArgumentSource(BaseModel):
    """Planner-selected current Situation observation that grounds a provider source.

    Perception, not the person, says where an unstated resource is. Trusted code
    admits it only for a provider-owned resource source and only for an
    established perception interpretation of the current turn's Situation.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    situation_interpretation_ref: str = Field(min_length=1, max_length=200)

    @field_validator("situation_interpretation_ref", mode="before")
    @classmethod
    def normalize_ref(cls, value: Any) -> Any:
        return normalize_whitespace(value)


FastPlannerArgumentSource = (
    UserTurnSourceSpan | FastPlannerResponsibilityArgumentSource | FastPlannerSituationArgumentSource
)


class FastPlannerCapabilityActivity(CapabilityIdentityModel):
    """One Fast-Planner-authored executable Activity over Responsibility evidence."""

    model_config = ConfigDict(extra="forbid")

    role: Literal["capability"]
    activity_id: str = Field(min_length=1, max_length=160)
    args: dict[str, Any] = Field(default_factory=dict)
    argument_sources: dict[str, FastPlannerArgumentSource] = Field(
        default_factory=dict,
        description=(
            "For each argument actually realized from the current user turn, cite the "
            "closed UserTurnEnvelope token span that grounds it. For contextual meaning, "
            "cite an owning accepted outcome span with source_responsibility_ref. "
            "A provider-owned resource source observed rather than stated cites its "
            "current Situation interpretation as situation_interpretation_ref. "
            "Planner owns the mapping "
            "and conversion; trusted code materializes the exact source surface. Never "
            "retype or paraphrase source text. Omit provenance entries for provider "
            "defaults, Planner-owned HOW choices and trusted Runtime target references. "
            "Capability schema metadata such as type, bounds and default never belongs "
            "inside args."
        ),
    )
    depends_on: list[str] = Field(
        default_factory=list,
        max_length=8,
        description=(
            "WorkDAG dependency topology: activity_ids of earlier Capability Activities in "
            "this Work that must finish before this one starts. An Activity that depends on "
            "none of them may start together with them; Runtime overlaps independent "
            "Activities only when their declared resources allow and otherwise serializes "
            "them in list order, never adding or removing a dependency."
        ),
    )
    step_purpose: PlanStepPurpose = "achieve_effect"
    expected_outcome: str = Field(default="", max_length=500)
    deferred_requirement: str = Field(
        default="",
        max_length=240,
        description=(
            "For acquire_information only: the decision this Responsibility still owes once "
            "the trusted result re-enters, for example whether to perform a conditional "
            "action. Facts, never wording."
        ),
    )
    deferred: bool = Field(
        default=False,
        description=(
            "For an effect that waits on that decision (owner choice B, 2026-10-12): it depends "
            "on the read whose result settles it, Runtime never starts it, and the re-entry "
            "decides it from the trusted result."
        ),
    )
    source_responsibility_refs: list[str] = Field(min_length=1)
    reason_summary: str = ""

    @field_validator("activity_id", "reason_summary", "expected_outcome", "deferred_requirement", mode="before")
    @classmethod
    def normalize_text(cls, value: Any) -> Any:
        return normalize_whitespace(value)

    @field_validator("source_responsibility_refs", "depends_on", mode="before")
    @classmethod
    def normalize_responsibility_refs(cls, value: Any) -> list[str]:
        return _normalize_ids(value)

    @field_validator("args")
    @classmethod
    def reject_low_level_args(cls, value: dict[str, Any]) -> dict[str, Any]:
        return reject_forbidden_low_level_fields(value)




class AuxiliaryActivityTarget(BaseModel):
    """Bounded semantic target cited by a communication-owned auxiliary Activity.

    Live perception is authority-owned state and therefore need not be relabelled
    as retained Evidence. ``evidence_refs`` carries exact retained references when
    they exist; Runtime still checks the target against the freshest trusted state
    before dispatch.
    """

    model_config = ConfigDict(extra="forbid")

    target_ref: str = "none"
    source: AuxiliaryTargetSource = "none"
    relative_direction: str | None = None
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    evidence_refs: list[str] = Field(default_factory=list, max_length=8)

    @field_validator("target_ref", mode="before")
    @classmethod
    def normalize_target_ref(cls, value: Any) -> str:
        return normalize_whitespace(value) or "none"

    @field_validator("relative_direction", mode="before")
    @classmethod
    def normalize_relative_direction(cls, value: Any) -> str | None:
        return normalize_whitespace(value) or None

    @field_validator("evidence_refs", mode="before")
    @classmethod
    def normalize_evidence_refs(cls, value: Any) -> list[str]:
        return _normalize_ids(value)

    @model_validator(mode="after")
    def validate_target_shape(self) -> "AuxiliaryActivityTarget":
        if self.source == "none":
            if self.target_ref != "none" or self.relative_direction or self.evidence_refs:
                raise ValueError("an untargeted auxiliary Activity cannot claim target semantics")
        elif self.target_ref == "none":
            raise ValueError("a targeted auxiliary Activity requires a semantic target_ref")
        return self


class AuxiliaryPlanActivity(CapabilityIdentityModel):
    """Optional Social Cognition-authored expression around one primary Activity.

    Membership in ``auxiliary_activities`` is the non-Goal contract: there are no
    Goal IDs, outcome links, completion flags, or model-authored optionality
    booleans here. Runtime may validate, suppress, or execute this exact proposal,
    but may not select a replacement Capability, target, argument, or anchor.
    """

    model_config = ConfigDict(extra="forbid")

    auxiliary_activity_id: str = Field(min_length=1, max_length=160)
    anchor_kind: AuxiliaryActivityAnchorKind
    anchor_id: str = Field(min_length=1, max_length=160)
    args: dict[str, Any] = Field(default_factory=dict)
    execution_role: AuxiliaryActivityExecutionRole = "social_decoration"
    timing: Literal["parallel"] = "parallel"
    social_function: AuxiliarySocialFunction = "neutral_presence"
    target: AuxiliaryActivityTarget = Field(default_factory=AuxiliaryActivityTarget)
    reason_summary: str = Field(default="", max_length=320)

    @field_validator("auxiliary_activity_id", "anchor_id", "reason_summary", mode="before")
    @classmethod
    def normalize_text(cls, value: Any) -> Any:
        return normalize_whitespace(value)

    @field_validator("args")
    @classmethod
    def reject_low_level_args(cls, value: dict[str, Any]) -> dict[str, Any]:
        return reject_forbidden_low_level_fields(value)


class PlannedCommunicativeAct(BaseModel):
    """Goal-bound exact communication selected and worded by Planner."""

    model_config = ConfigDict(extra="forbid")

    activity_id: str = Field(min_length=1, max_length=160)
    text: str = Field(min_length=1, max_length=2400)
    role: FastCommunicativeActRole
    timing: PlanTiming = "parallel"
    delivery_phase: CommunicativeDeliveryPhase = "immediate"
    speech_act: FastCommunicativeSpeechAct
    source_goal_ids: list[str] = Field(min_length=1)
    source_responsibility_refs: list[str] = Field(default_factory=list)
    truth_stage: CommunicativeTruthStage = "context_grounded"
    evidence_refs: list[str] = Field(default_factory=list, max_length=32)
    information_gaps: list[PlannerInformationGap] = Field(default_factory=list, max_length=8)
    progress_kind: FastProgressKind | None = None

    @field_validator("activity_id", "text", "speech_act", mode="before")
    @classmethod
    def normalize_act_text(cls, value: Any) -> Any:
        return normalize_whitespace(value)

    @field_validator(
        "source_goal_ids",
        "source_responsibility_refs",
        "evidence_refs",
        mode="before",
    )
    @classmethod
    def normalize_act_ids(cls, value: Any) -> list[str]:
        return _normalize_ids(value)

    @model_validator(mode="after")
    def validate_role_fields(self) -> "PlannedCommunicativeAct":
        if self.truth_stage == "pre_evidence" and self.evidence_refs:
            raise ValueError("pre-evidence communication must not reference Evidence")
        if self.truth_stage == "post_evidence" and not self.evidence_refs:
            raise ValueError("post-evidence communication requires Evidence refs")
        if self.role == "progress" and self.truth_stage != "pre_evidence":
            raise ValueError("progress Communicative Acts must be pre-evidence")
        if self.role == "clarification" and self.truth_stage != "context_grounded":
            raise ValueError("clarification Communicative Acts must be context-grounded")
        if self.role == "complete_response" and self.speech_act not in {
            "acknowledge",
            "answer",
            "apologize",
            "explain",
            "farewell",
            "greeting",
            "inform",
            "respond",
            "support",
            "thank",
        }:
            raise ValueError(
                "complete-response Communicative Act requires a complete-response function"
            )
        if self.role == "clarification" and self.speech_act != "ask_clarification":
            raise ValueError("clarification Communicative Act requires ask_clarification")
        if self.role == "progress" and self.speech_act not in {
            "acknowledge",
            "acknowledge_and_check",
            "thinking",
        }:
            raise ValueError("progress Communicative Act requires a progress function")
        if self.role == "progress" and self.progress_kind is None:
            raise ValueError("progress Communicative Act requires progress_kind")
        if self.role != "progress" and self.progress_kind is not None:
            raise ValueError("only progress Communicative Acts carry progress_kind")
        if self.role == "clarification" and not self.information_gaps:
            raise ValueError("clarification Communicative Act requires Planner InformationGaps")
        if self.role != "clarification" and self.information_gaps:
            raise ValueError("only clarification Communicative Acts carry Planner InformationGaps")
        return self


FastPlannerCommunicativeAct = Annotated[
    Union[
        FastPlannerCompleteResponseAct,
        FastPlannerProgressAct,
        FastPlannerClarificationAct,
    ],
    Field(discriminator="role"),
]

FastPlannerImmediateCommunicativeAct = Annotated[
    Union[
        FastPlannerCompleteResponseAct,
        FastPlannerProgressAct,
    ],
    Field(discriminator="role"),
]






class FastPlannerResponseNeed(BaseModel):
    """Work disposition requiring an ordinary answer; SC owns the utterance.

    An information Responsibility is answered here only from the current established
    perception it cites (``situation_interpretation_refs``); Host admits no other IDs.
    """

    model_config = ConfigDict(extra="forbid")
    role: Literal["complete_response"]
    activity_id: str = Field(min_length=1, max_length=160)
    source_responsibility_refs: list[str] = Field(min_length=1)
    situation_interpretation_refs: list[str] = Field(default_factory=list, max_length=8)
    timing: PlanTiming = "parallel"
    rationale: str = Field(min_length=1, max_length=1200)


class FastPlannerInputNeed(BaseModel):
    """Work-owned missing input and provenance; SC owns the question."""

    model_config = ConfigDict(extra="forbid")
    role: Literal["clarification"]
    activity_id: str = Field(min_length=1, max_length=160)
    source_responsibility_refs: list[str] = Field(min_length=1)
    timing: PlanTiming = "parallel"
    information_gaps: list[PlannerInformationGap] = Field(min_length=1, max_length=8)


class FastPlannerUnavailableNeed(BaseModel):
    """A Responsibility Chromie cannot fulfil now; SC says so honestly.

    The Planner names what is missing (for example a Capability the loaded and library
    contracts do not provide); it never authors the words. Sibling Responsibilities in the
    same decision may still execute or be answered (one Planner, PLANNER-AUTHORITY-001).
    """

    model_config = ConfigDict(extra="forbid")
    role: Literal["unavailable"]
    activity_id: str = Field(min_length=1, max_length=160)
    source_responsibility_refs: list[str] = Field(min_length=1)
    timing: PlanTiming = "parallel"
    missing: list[str] = Field(min_length=1, max_length=4)

    @field_validator("missing", mode="before")
    @classmethod
    def normalize_missing(cls, value: Any) -> list[str]:
        items = value if isinstance(value, list) else [value]
        return [text for item in items if (text := normalize_whitespace(item))]


FastPlannerActivity = Annotated[
    Union[
        FastPlannerResponseNeed,
        FastPlannerInputNeed,
        FastPlannerCapabilityActivity,
        FastPlannerUnavailableNeed,
    ],
    Field(discriminator="role"),
]

# Fresh-evidence Responsibilities cannot be completed before new Evidence exists.
# Encode that known truth in the decoder contract itself so Goal Progress
# Communication can still choose progress/clarification without offering an
# impossible complete_response branch and discarding useful communication after
# inference.
# When WHAT is already confident, fresh Evidence forbids a complete response. The
# remaining honest branches include progress, applicable Capability work, or a
# Planner-owned clarification for a real unresolved execution input.
FastPlannerFreshEvidenceCommunicativeAct = FastPlannerProgressAct

FastPlannerFreshEvidenceClarifiableCommunicativeAct = Annotated[
    Union[
        FastPlannerProgressAct,
        FastPlannerClarificationAct,
    ],
    Field(discriminator="role"),
]


def fast_planner_activity_request_id(turn_id: str, activity_id: str) -> str:
    """Return the stable Runtime request identity for one Fast Activity."""

    digest = hashlib.sha256(f"{turn_id}|{activity_id}".encode("utf-8")).hexdigest()[:20]
    return f"fastreq_{digest}"


class FastPlannerAdvance(BaseModel):
    """The Planner's first Activity Plan over User Meaning Interpretation evidence.

    User Meaning Interpretation owns contextual WHAT. This contract is the first
    planner-owned HOW decision and may contain speaking and Capability Activities;
    Capability order and concurrency are WorkDAG dependencies. Goal Association runs independently
    from the same UMI result; it is not a Planner continuation. Runtime safety,
    confirmation, and authorization still decide whether an Activity may start.
    """

    model_config = ConfigDict(extra="forbid")

    schema_version: int = Field(default=1, ge=1)
    turn_id: str = Field(min_length=1, max_length=160)
    planner_tier: Literal["fast"] = "fast"
    plan_relation: Literal["exact", "safe_adjustment", "alternative"] = "exact"
    disposition: PlanDisposition
    coverage: PlanCoverage
    covered_responsibility_refs: list[str] = Field(default_factory=list)
    activities: list[FastPlannerActivity] = Field(default_factory=list, max_length=24)
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    unresolved: list[str] = Field(default_factory=list)
    reason_summary: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("turn_id", "reason_summary", mode="before")
    @classmethod
    def normalize_advance_text(cls, value: Any) -> Any:
        return normalize_whitespace(value)

    @field_validator("disposition")
    @classmethod
    def reject_advance_refusal(cls, value: Any) -> Any:
        return reject_planner_refusal(value)

    @field_validator("covered_responsibility_refs", "unresolved", mode="before")
    @classmethod
    def normalize_advance_lists(cls, value: Any) -> list[str]:
        return _normalize_ids(value)

    @field_validator("metadata")
    @classmethod
    def reject_advance_low_level_metadata(cls, value: dict[str, Any]) -> dict[str, Any]:
        return reject_forbidden_low_level_fields(value)

    @model_validator(mode="after")
    def validate_advance_contract(self) -> "FastPlannerAdvance":
        authored_activity_roles = {item.role for item in self.activities}
        if self.plan_relation != "exact" and (
            self.disposition not in {"execute", "mixed"} or not self.reason_summary
            or not any(item.role == "capability" and not item.deferred for item in self.activities)
        ):
            raise ValueError("a material alternative requires proposed Work and a reason for confirmation")
        if self.disposition == "execute" and "capability" not in authored_activity_roles:
            raise ValueError("executable Planner disposition requires a Capability Activity")
        if self.disposition == "mixed" and "capability" not in authored_activity_roles and len(
            authored_activity_roles.intersection({"complete_response", "clarification", "unavailable"})
        ) < 2:
            raise ValueError(
                "mixed Planner disposition requires Capability work or two independent "
                "response/clarification/unavailable outcomes"
            )
        if self.disposition == "unavailable" and authored_activity_roles - {"unavailable"}:
            raise ValueError("an unavailable Planner decision carries only unavailable Activities")
        if self.disposition == "respond" and not any(
            item.role == "complete_response" for item in self.activities
        ):
            raise ValueError("respond disposition requires a complete-response Activity")
        if self.disposition == "clarify" and not any(
            item.role == "clarification" for item in self.activities
        ):
            raise ValueError("clarify disposition requires a clarification Activity")
        if self.coverage != "complete" and self.disposition not in {
            "clarify",
            "unavailable",
        }:
            raise ValueError(
                "non-complete Planner output must clarify or report unavailable"
            )
        activity_ids = [item.activity_id for item in self.activities]
        if len(activity_ids) != len(set(activity_ids)):
            raise ValueError("Planner Activity IDs must be unique")
        for activity in self.activities:
            unknown = set(activity.source_responsibility_refs) - set(
                self.covered_responsibility_refs
            )
            if unknown:
                raise ValueError(
                    "Planner Activity references uncovered Responsibility refs: "
                    + ",".join(sorted(unknown))
                )
        activity_roles_by_ref: dict[str, set[str]] = {}
        for activity in self.activities:
            for responsibility_ref in activity.source_responsibility_refs:
                activity_roles_by_ref.setdefault(responsibility_ref, set()).add(activity.role)
        for responsibility_ref, roles in activity_roles_by_ref.items():
            terminal_roles = roles.intersection(
                {"capability", "complete_response", "clarification", "unavailable"}
            )
            if terminal_roles.intersection({"clarification", "unavailable"}) and len(terminal_roles) > 1:
                raise ValueError(
                    "one Responsibility cannot have conflicting terminal Fast "
                    f"Planner Activities: {responsibility_ref}={sorted(terminal_roles)}"
                )
        return self


AnswerSource = Literal["a current observation shows it", "a Capability or what Chromie knows answers it"]
PERCEIVED_ANSWER_SOURCE: AnswerSource = "a current observation shows it"
OTHER_ANSWER_SOURCE: AnswerSource = "a Capability or what Chromie knows answers it"


class FastPlannerResponsibilityDecision(BaseModel):
    """The Planner's decision for one Responsibility, made before its Activities.

    Every Responsibility gets one entry, so none can be forgotten. A Responsibility
    Chromie cannot fulfil now names what is missing here (facts, never wording).
    """

    model_config = ConfigDict(extra="forbid")

    # An information Responsibility that perception could answer first says where its answer
    # comes from (live 2026-10-20: "帮我拿瓶水，顺便告诉我现在几点。" listed the scene objects as
    # the time's observations), then names the observations that answer it, then decides
    # (live 2026-10-16: a bare answer let "what time is it?" cite a milk bottle).
    answer_source: AnswerSource | None = None
    observed_refs: list[str] = Field(default_factory=list, max_length=8)
    # A Responsibility that could be a limitation first states whether the abilities it needs
    # fit; only false opens unavailable (live 2026-10-22: every need fit, yet "which one is
    # 那个" was named as missing and the uncertain referent was decided unavailable).
    needed_abilities_fit: bool | None = None
    decision: Literal["work", "answer", "answer_from_perception", "clarify", "unavailable"]
    missing: list[str] = Field(default_factory=list, max_length=4)

    @field_validator("missing", mode="before")
    @classmethod
    def normalize_missing(cls, value: Any) -> list[str]:
        items = value if isinstance(value, list) else [value]
        return [text for item in items if (text := normalize_whitespace(item))]

    @model_validator(mode="after")
    def missing_names_a_limitation(self) -> "FastPlannerResponsibilityDecision":
        if (self.decision == "unavailable") != bool(self.missing):
            raise ValueError("only an unavailable decision names what is missing, and it must")
        if self.needed_abilities_fit is not None and self.needed_abilities_fit == (self.decision == "unavailable"):
            raise ValueError("unavailable is decided exactly when a needed ability does not fit")
        if (self.decision == "answer_from_perception") != bool(self.observed_refs):
            raise ValueError("only an answer_from_perception decision cites observed_refs, and it must")
        if self.answer_source is not None and (
            (self.answer_source == PERCEIVED_ANSWER_SOURCE) != (self.decision == "answer_from_perception")
        ):
            raise ValueError("only an answer a current observation shows is answered from perception")
        return self


class FastPlannerAdvanceModelOutput(BaseModel):
    """Schema-constrained model payload before host-owned turn identity is attached.

    Every decision field is required even when its value is empty or null.  The
    model must explicitly state coverage and continuation rather than relying on
    host-side defaults that can turn an omitted decision into a false terminal
    advance.
    """

    model_config = ConfigDict(extra="forbid")

    plan_relation: Literal["exact", "alternative"] = "exact"
    disposition: PlanDisposition
    coverage: PlanCoverage
    covered_responsibility_refs: list[str]
    responsibility_decisions: dict[str, FastPlannerResponsibilityDecision] = Field(default_factory=dict)
    activities: list[FastPlannerActivity]
    confidence: float = Field(ge=0.0, le=1.0)
    unresolved: list[str]
    reason_summary: str

    @field_validator("covered_responsibility_refs", "unresolved", mode="before")
    @classmethod
    def normalize_output_lists(cls, value: Any) -> list[str]:
        return _normalize_ids(value)

    @field_validator("reason_summary", mode="before")
    @classmethod
    def normalize_output_text(cls, value: Any) -> Any:
        return normalize_whitespace(value)

    @field_validator("disposition")
    @classmethod
    def reject_output_refusal(cls, value: Any) -> Any:
        return reject_planner_refusal(value)




class FastPlannerStreamTerminal(BaseModel):
    """Terminal wire frame for the same Planner semantic invocation."""

    model_config = ConfigDict(extra="forbid")

    frame_type: Literal["terminal"] = "terminal"
    schema_version: int = Field(default=1, ge=1)
    turn_id: str = Field(min_length=1, max_length=160)
    advance: FastPlannerAdvance

    @field_validator("turn_id", mode="before")
    @classmethod
    def normalize_terminal_identity(cls, value: Any) -> Any:
        return normalize_whitespace(value)


class FastPlannerStreamFailure(BaseModel):
    """Typed fail-closed terminal frame for a Planner stream."""

    model_config = ConfigDict(extra="forbid")

    frame_type: Literal["failure"] = "failure"
    schema_version: int = Field(default=1, ge=1)
    turn_id: str = Field(min_length=1, max_length=160)
    failure_stage: Literal["before_commit", "after_commit"]
    presentation_commit_id: str | None = Field(default=None, max_length=160)
    failure_class: str = Field(min_length=1, max_length=160)
    failure_domain: str = Field(min_length=1, max_length=160)
    architecture_attribution: str = Field(default="not_evaluated", max_length=160)
    retryable: bool = False
    error_type: str = Field(default="", max_length=160)
    reason: str = Field(default="", max_length=500)

    @field_validator(
        "turn_id",
        "presentation_commit_id",
        "failure_class",
        "failure_domain",
        "architecture_attribution",
        "error_type",
        "reason",
        mode="before",
    )
    @classmethod
    def normalize_failure_text(cls, value: Any) -> Any:
        if value is None:
            return None
        return normalize_whitespace(value)

    @model_validator(mode="after")
    def validate_failure_commit_reference(self) -> "FastPlannerStreamFailure":
        if self.failure_stage == "after_commit" and not self.presentation_commit_id:
            raise ValueError("post-commit failure requires presentation_commit_id")
        if self.failure_stage == "before_commit" and self.presentation_commit_id:
            raise ValueError("pre-commit failure cannot reference a commit")
        return self


FastPlannerStreamFrame = Annotated[
    Union[
        FastPlannerStreamTerminal,
        FastPlannerStreamFailure,
    ],
    Field(discriminator="frame_type"),
]


def _parameter_resolution_json_schema(schema: dict[str, Any]) -> None:
    """Render complete decoder branches for the existing resolution invariant."""
    branches = []
    for unresolved in (True, False):
        properties = copy.deepcopy(schema["properties"])
        properties["strategy"]["enum"] = (
            ["ask_user", "unresolvable"] if unresolved else [
                "user_supplied", "schema_default", "safe_default", "observed_context",
                "trusted_service", "semantic_realization",
            ]
        )
        properties["value"].pop("default", None)
        properties["value"]["type"] = (
            "null" if unresolved else ["string", "number", "boolean", "object", "array"]
        )
        if unresolved:
            properties["blocking"].pop("default", None)
            properties["blocking"]["const"] = True
        branches.append({
            "type": "object", "properties": properties,
            "required": list(dict.fromkeys([
                *schema.get("required", []), "blocking" if unresolved else "value",
            ])),
            "additionalProperties": False,
        })
    # Some constrained decoders select anyOf without intersecting outer object
    # properties. Each alternative must independently preserve the full DTO.
    schema["anyOf"] = branches


class PlanParameterResolution(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_extra=_parameter_resolution_json_schema)

    step_id: str = Field(min_length=1)
    parameter: str = Field(
        min_length=1,
        description=(
            "Exact argument key from the referenced plan step's args object. "
            "Do not prefix it with a step ID or capability ID."
        ),
    )
    strategy: ParameterResolutionStrategy
    value: Any = None
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    blocking: bool = False
    rationale: str = ""
    source_quote: str = Field(
        default="", max_length=500,
        description="Exact owning Goal requirement excerpt supporting a Planner-authored argument realization.",
    )
    source_goal_ids: list[str] = Field(default_factory=list)

    @field_validator("step_id", "parameter", "rationale", mode="before")
    @classmethod
    def normalize_text(cls, value: Any) -> Any:
        return normalize_whitespace(value)

    @field_validator("source_goal_ids", mode="before")
    @classmethod
    def normalize_source_goal_ids(cls, value: Any) -> list[str]:
        return _normalize_ids(value)

    @model_validator(mode="after")
    def validate_resolution(self) -> "PlanParameterResolution":
        if self.strategy in {"ask_user", "unresolvable"}:
            if not self.blocking:
                raise ValueError("ask_user and unresolvable parameter resolutions must be blocking")
            if self.value is not None:
                raise ValueError("blocking unresolved parameters must not carry a value")
        elif self.value is None:
            raise ValueError("resolved parameter strategies require a concrete value")
        return self


GOAL_SATISFACTION_SCORE_BANDS = {
    "exact": (0.95, 1.0),
    "substantial": (0.75, 0.949999),
    "partial": (0.01, 0.749999),
    "unsatisfied": (0.0, 0.0),
}


class GoalSatisfactionAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    score: float = Field(ge=0.0, le=1.0)
    status: GoalSatisfactionStatus
    satisfied_goal_ids: list[str] = Field(default_factory=list)
    unmet_goal_ids: list[str] = Field(default_factory=list)
    unmet_requirements: list[str] = Field(default_factory=list)
    rationale: str = ""

    @field_validator("rationale", mode="before")
    @classmethod
    def normalize_text(cls, value: Any) -> Any:
        return normalize_whitespace(value)

    @field_validator("satisfied_goal_ids", "unmet_goal_ids", mode="before")
    @classmethod
    def normalize_goal_ids(cls, value: Any) -> list[str]:
        return _normalize_ids(value)

    @model_validator(mode="after")
    def validate_status_band(self) -> "GoalSatisfactionAssessment":
        minimum, maximum = GOAL_SATISFACTION_SCORE_BANDS[self.status]
        if self.score < minimum or self.score > maximum:
            raise ValueError("goal satisfaction score is inconsistent with status")
        if self.status == "exact" and (self.unmet_goal_ids or self.unmet_requirements):
            raise ValueError("exact goal satisfaction cannot report unmet goals or requirements")
        return self


def validate_goal_satisfaction_conservation(
    outcomes: list[tuple[str, str, GoalSatisfactionAssessment | None]],
    aggregate: GoalSatisfactionAssessment | None,
) -> None:
    """Reject contradictory accounting without changing a Planner judgment."""

    unmet: set[str] = set()
    for goal_id, disposition, satisfaction in outcomes:
        if satisfaction is not None:
            unmet.update(satisfaction.unmet_goal_ids)
        if disposition not in {"clarify", "unavailable", "refused"}:
            continue
        unmet.add(goal_id)
        if satisfaction is not None and (
            satisfaction.status == "exact"
            or goal_id not in satisfaction.unmet_goal_ids
            or goal_id in satisfaction.satisfied_goal_ids
        ):
            raise ValueError("noncompletion outcome must preserve its unmet Goal satisfaction")
    if aggregate is not None and unmet and (
        aggregate.status == "exact"
        or not unmet.issubset(aggregate.unmet_goal_ids)
        or unmet.intersection(aggregate.satisfied_goal_ids)
    ):
        raise ValueError("aggregate satisfaction must preserve every unmet Goal outcome")


def validate_unmet_response_accounting(outcomes: dict[str, Any], working_goal_ids: set[str]) -> None:
    """A response that leaves its own Goal unmet works toward it or names what is missing.

    Waiting on a time condition and reporting a cancellation each name their unmet
    requirement; a response with none plans nothing toward its Goal (live 2026-10-24:
    "那上海呢？" was "respond", no step, "must first acquire", and that Plan replaced the
    first Plan's valid weather read).
    """

    for goal_id, outcome in outcomes.items():
        satisfaction = outcome.satisfaction
        if (outcome.disposition == "respond" and satisfaction is not None
                and goal_id in satisfaction.unmet_goal_ids and not satisfaction.unmet_requirements
                and not outcome.unresolved and goal_id not in working_goal_ids):
            raise ValueError("a response cannot leave its own Goal unmet without Work or a named gap: " + goal_id)


def validate_acquisition_stage_isolation(steps: list[tuple[list[str], str]]) -> None:
    """One Goal's executable steps either acquire or achieve; an effect waiting on the
    acquisition's result is a deferred step, never an executable one."""
    acquisition = {goal for goals, purpose in steps if purpose == "acquire_information" for goal in goals}
    effects = {goal for goals, purpose in steps if purpose == "achieve_effect" for goal in goals}
    if acquisition & effects:
        raise ValueError("acquisition and deferred effect for the same Goal require separate Plans")


def validate_deferred_steps(steps: list[Any], deferred_steps: list[Any]) -> None:
    """A deferred step is an effect that waits only on acquisition steps of its own Goal."""
    by_id = {step.step_id: step for step in steps}
    for step in deferred_steps:
        waits_on = [str(ref) for ref in step.metadata.get("depends_on") or []]
        if step.step_purpose != "achieve_effect" or step.step_id in by_id or not waits_on:
            raise ValueError("a deferred step is a distinct effect that waits on acquisition: " + step.step_id)
        for ref in waits_on:
            read = by_id.get(ref)
            if (read is None or read.step_purpose != "acquire_information"
                    or not set(step.source_goal_ids) <= set(read.source_goal_ids)):
                raise ValueError(
                    "a deferred step waits only on its own Goal's acquisition steps: "
                    f"{step.step_id} -> {ref}")


class PlannedGoalTimeCondition(BaseModel):
    """Planner-authored semantic wake condition before Host provenance binding.

    Planner owns *when* an existing Goal should become cognitively ready again.
    Host adds the canonical Plan ID and original Responsibility provenance only
    when persisting the condition; it never parses free-form Goal text into time
    semantics.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    condition_id: str = Field(min_length=1, max_length=200)
    goal_id: str = Field(min_length=1, max_length=160)
    due_at_ms: int = Field(ge=1)
    source_quote: str = Field(default="", max_length=500)
    reason_code: str = Field(default="planner_time_condition", min_length=1, max_length=120)

    @field_validator("condition_id", "goal_id", "reason_code", mode="before")
    @classmethod
    def normalize_text(cls, value: Any) -> Any:
        return normalize_whitespace(value)


class CanonicalPlanStep(CapabilityIdentityModel):
    """One canonical executable Capability step in a Plan."""

    step_id: str = Field(min_length=1)
    args: dict[str, Any] = Field(default_factory=dict)
    timing: PlanTiming = "sequential"
    source_goal_ids: list[str] = Field(default_factory=list)
    reuse_activity_id: str = ""
    step_purpose: PlanStepPurpose = "achieve_effect"
    expected_outcome: str = Field(default="", max_length=600)
    reason_summary: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator(
        "step_id", "reuse_activity_id", "expected_outcome", "reason_summary", mode="before"
    )
    @classmethod
    def normalize_text(cls, value: Any) -> Any:
        return normalize_whitespace(value)

    @field_validator("source_goal_ids", mode="before")
    @classmethod
    def normalize_source_goal_ids(cls, value: Any) -> list[str]:
        return _normalize_ids(value)

    @field_validator("args", "metadata")
    @classmethod
    def reject_low_level_fields(cls, value: dict[str, Any]) -> dict[str, Any]:
        return reject_forbidden_low_level_fields(value)

    @model_validator(mode="after")
    def validate_step_expectation(self) -> "CanonicalPlanStep":
        if self.step_purpose == "acquire_information" and not self.expected_outcome:
            raise ValueError(
                "information-acquisition steps require an expected_outcome describing "
                "the observation needed for progress"
            )
        return self


class _GoalPlanOutcomeBase(BaseModel):
    """Shared fields for one per-goal terminal planning outcome."""

    model_config = ConfigDict(extra="forbid")

    goal_id: str = Field(min_length=1)
    coverage: PlanCoverage
    response_text: str = ""
    unresolved: list[str] = Field(default_factory=list)
    satisfaction: GoalSatisfactionAssessment | None = None
    rationale: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("goal_id", "response_text", "rationale", mode="before")
    @classmethod
    def normalize_text(cls, value: Any) -> Any:
        return normalize_whitespace(value)

    @field_validator("unresolved", mode="before")
    @classmethod
    def normalize_text_list(cls, value: Any) -> list[str]:
        return _normalize_ids(value)

    @field_validator("metadata")
    @classmethod
    def reject_low_level_metadata(cls, value: dict[str, Any]) -> dict[str, Any]:
        return reject_forbidden_low_level_fields(value)


class ExecuteGoalPlanOutcome(_GoalPlanOutcomeBase):
    disposition: Literal["execute"]
    coverage: Literal["complete"]
    unresolved: list[str] = Field(default_factory=list, max_length=0)
    step_ids: list[str] = Field(min_length=1)

    @field_validator("step_ids", mode="before")
    @classmethod
    def normalize_step_ids(cls, value: Any) -> list[str]:
        return _normalize_ids(value)


class RespondGoalPlanOutcome(_GoalPlanOutcomeBase):
    disposition: Literal["respond"]
    coverage: Literal["complete"]
    unresolved: list[str] = Field(default_factory=list, max_length=0)
    step_ids: list[str] = Field(default_factory=list, max_length=0)
    response_text: str = ""

    @field_validator("step_ids", mode="before")
    @classmethod
    def normalize_step_ids(cls, value: Any) -> list[str]:
        return _normalize_ids(value)


class ClarifyGoalPlanOutcome(_GoalPlanOutcomeBase):
    disposition: Literal["clarify"]
    coverage: Literal["partial", "uncertain"]
    step_ids: list[str] = Field(default_factory=list, max_length=0)

    @field_validator("step_ids", mode="before")
    @classmethod
    def normalize_step_ids(cls, value: Any) -> list[str]:
        return _normalize_ids(value)

    @model_validator(mode="after")
    def validate_clarification(self) -> "ClarifyGoalPlanOutcome":
        if not self.unresolved and not self.response_text:
            raise ValueError("clarify goal outcomes require an unresolved need or response_text")
        return self


class UnavailableGoalPlanOutcome(_GoalPlanOutcomeBase):
    disposition: Literal["unavailable"]
    step_ids: list[str] = Field(default_factory=list, max_length=0)

    @field_validator("step_ids", mode="before")
    @classmethod
    def normalize_step_ids(cls, value: Any) -> list[str]:
        return _normalize_ids(value)


class RefusedGoalPlanOutcome(_GoalPlanOutcomeBase):
    disposition: Literal["refused"]
    step_ids: list[str] = Field(default_factory=list, max_length=0)

    @field_validator("step_ids", mode="before")
    @classmethod
    def normalize_step_ids(cls, value: Any) -> list[str]:
        return _normalize_ids(value)


GoalPlanOutcome = Annotated[
    Union[
        ExecuteGoalPlanOutcome,
        RespondGoalPlanOutcome,
        ClarifyGoalPlanOutcome,
        UnavailableGoalPlanOutcome,
        RefusedGoalPlanOutcome,
    ],
    Field(discriminator="disposition"),
]


class CanonicalPlan(BaseModel):
    """Planner-neutral plan consumed by one deterministic validation path."""

    model_config = ConfigDict(extra="forbid")

    schema_version: int = Field(default=1, ge=1)
    plan_id: str = Field(min_length=1)
    planner_tier: PlannerTier
    disposition: PlanDisposition
    coverage: PlanCoverage
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    goal_ids: list[str] = Field(default_factory=list)
    goal_summary: str = ""
    response_text: str = ""
    communication_needs: list[SocialCommunicationNeed] = Field(default_factory=list, max_length=32)
    communicative_acts: list[PlannedCommunicativeAct] = Field(
        default_factory=list,
        max_length=24,
    )
    steps: list[CanonicalPlanStep] = Field(default_factory=list)
    # Effects that wait on an acquisition step's result in this Plan; Runtime never
    # starts them and the evidence re-entry decides each (owner choice B, 2026-10-12).
    deferred_steps: list[CanonicalPlanStep] = Field(default_factory=list, max_length=8)
    cancel_activity_ids: list[str] = Field(default_factory=list, max_length=32)
    auxiliary_activities: list[AuxiliaryPlanActivity] = Field(
        default_factory=list,
        max_length=3,
    )
    unresolved: list[str] = Field(default_factory=list)
    parameter_resolutions: list[PlanParameterResolution] = Field(default_factory=list)
    time_conditions: list[PlannedGoalTimeCondition] = Field(default_factory=list, max_length=16)
    goal_outcomes: list[GoalPlanOutcome] = Field(default_factory=list)
    goal_satisfaction: GoalSatisfactionAssessment | None = None
    selected_agent_skills: list[PlanAgentSkillProvenance] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("plan_id", "goal_summary", "response_text", mode="before")
    @classmethod
    def normalize_text(cls, value: Any) -> Any:
        return normalize_whitespace(value)

    @field_validator("goal_ids", "unresolved", mode="before")
    @classmethod
    def normalize_text_list(cls, value: Any) -> list[str]:
        return _normalize_ids(value)

    @field_validator("metadata")
    @classmethod
    def reject_low_level_metadata(cls, value: dict[str, Any]) -> dict[str, Any]:
        return reject_forbidden_low_level_fields(value)

    def only_acquires_information(self) -> bool:
        """Every step reads information and no effect waits on it.

        Its Evidence arrives next and is said then; a Work-state line before it has
        no result to report (live 2026-10-24: a progress line said "Monday" while the
        clock read Saturday, then covered the answer).
        """

        return bool(self.steps) and not self.deferred_steps and all(
            step.step_purpose == "acquire_information" for step in self.steps
        )

    def prompt_projection(self) -> dict[str, Any]:
        """Return the closed semantic Plan projection permitted in prompts.

        Runtime and diagnostic metadata remain on the authoritative Plan object.
        Downstream model stages receive typed semantic fields plus the two
        material plan-policy values they must preserve.
        """

        payload = self.model_dump(
            mode="json",
            exclude={"metadata", "steps", "goal_outcomes"},
            exclude_none=True,
        )
        payload["steps"] = [
            item.model_dump(mode="json", exclude={"metadata"}, exclude_none=True)
            for item in self.steps
        ]
        payload["goal_outcomes"] = [
            item.model_dump(mode="json", exclude={"metadata"}, exclude_none=True)
            for item in self.goal_outcomes
        ]
        allowed_metadata: dict[str, Any] = {}
        relation = self.metadata.get("plan_relation")
        if relation in {"exact", "safe_adjustment", "alternative"}:
            allowed_metadata["plan_relation"] = relation
        confirmation = self.metadata.get("user_confirmation_required")
        if isinstance(confirmation, bool):
            allowed_metadata["user_confirmation_required"] = confirmation
        path_classification = self.metadata.get("path_classification")
        if path_classification in {
            "terminal",
            "contract_failure",
        }:
            allowed_metadata["path_classification"] = path_classification
        if allowed_metadata:
            payload["metadata"] = allowed_metadata
        serialized = json.dumps(
            payload,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
        if len(serialized) > 65_536:
            raise ValueError("Canonical Plan prompt projection exceeds 65536 UTF-8 bytes")
        return payload

    def outcome_for_goal(self, goal_id: str) -> GoalPlanOutcome | None:
        return next((item for item in self.goal_outcomes if item.goal_id == goal_id), None)

    def executable_goal_ids(self) -> list[str]:
        if self.goal_outcomes:
            return [item.goal_id for item in self.goal_outcomes if item.disposition == "execute"]
        return list(self.goal_ids) if self.disposition == "execute" else []

    def waiting_goal_ids(self) -> list[str]:
        if self.goal_outcomes:
            return [item.goal_id for item in self.goal_outcomes if item.disposition == "clarify"]
        return list(self.goal_ids) if self.disposition == "clarify" else []

    def agent_skill_provenance_for_goals(
        self,
        goal_ids: list[str] | tuple[str, ...] | set[str],
    ) -> list[PlanAgentSkillProvenance]:
        """Narrow inherited method provenance to an exact derived Goal subset."""

        allowed = {str(item).strip() for item in goal_ids if str(item).strip()}
        narrowed: list[PlanAgentSkillProvenance] = []
        for item in self.selected_agent_skills:
            relevant = tuple(goal_id for goal_id in item.relevant_goal_ids if goal_id in allowed)
            if not relevant:
                continue
            narrowed.append(item.model_copy(update={"relevant_goal_ids": relevant}))
        return narrowed

    @model_validator(mode="after")
    def validate_coverage_contract(self) -> "CanonicalPlan":
        if len(self.cancel_activity_ids) != len(set(self.cancel_activity_ids)):
            raise ValueError("cancel_activity_ids must be unique")
        if any(not item.strip() for item in self.cancel_activity_ids):
            raise ValueError("cancel_activity_ids must contain exact non-empty identities")
        if set(self.cancel_activity_ids).intersection(
            step.reuse_activity_id for step in self.steps if step.reuse_activity_id
        ):
            raise ValueError("one Activity cannot be both reused and cancelled")
        if self.coverage != "complete":
            if self.steps:
                raise ValueError("non-complete plans must not carry executable steps")
            if self.disposition not in {"clarify", "unavailable", "refused"}:
                raise ValueError(
                    "partial or uncertain plans must clarify, report unavailable, or refuse"
                )
        if self.disposition == "execute" and not self.steps:
            raise ValueError("execute disposition requires at least one step")
        if self.disposition == "mixed" and not self.steps:
            dispositions = {item.disposition for item in self.goal_outcomes}
            if not (
                "respond" in dispositions
                and dispositions.intersection({"clarify", "unavailable", "refused"})
                and dispositions <= {"respond", "clarify", "unavailable", "refused"}
            ):
                raise ValueError("mixed plan without steps requires response and limitation outcomes")
            if (
                self.metadata.get("user_confirmation_required")
                or self.metadata.get("plan_relation", "exact") != "exact"
            ):
                raise ValueError("mixed plan without steps cannot authorize or schedule Work")
        if self.disposition == "respond" and not (
            self.response_text
            or any(need.kind == "answer" for need in self.communication_needs)
            or any(item.role == "complete_response" for item in self.communicative_acts)
        ):
            raise ValueError(
                "respond disposition requires response_text or a complete-response "
                "Communicative Act"
            )
        if self.disposition not in {"execute", "mixed"} and self.steps:
            raise ValueError(f"{self.disposition} disposition must not carry executable steps")
        if self.disposition in {"execute", "respond", "mixed"} and self.coverage != "complete":
            raise ValueError(
                "respond, execute, and mixed plans require complete accounting coverage"
            )
        if self.disposition in {"execute", "respond"} and self.unresolved:
            raise ValueError(
                "complete execute or respond plans must not retain unresolved planning work"
            )
        resolution_keys = [(item.step_id, item.parameter) for item in self.parameter_resolutions]
        if len(resolution_keys) != len(set(resolution_keys)):
            raise ValueError("parameter resolution entries must be unique per step and parameter")
        blocking = [item for item in self.parameter_resolutions if item.blocking]
        if self.disposition == "execute" and blocking:
            raise ValueError("executable plans cannot retain blocking parameter resolutions")

        goal_id_set = set(self.goal_ids)
        need_ids = [need.need_id for need in self.communication_needs]
        if len(need_ids) != len(set(need_ids)):
            raise ValueError("canonical communication needs must have unique identities")
        for need in self.communication_needs:
            # Runtime-owned needs are Host facts about this Plan: a confirmation hold, a Value
            # Judgment decline result (VALUE-JUDGMENT-001), or the Value Judgment question that
            # replaces a withheld answer.
            runtime_kinds = {"confirmation", "result"} | ({"input"} if need.facts.get("value_question") else set())
            if need.owner not in {"planner", "runtime"} or (need.owner == "runtime" and need.kind not in runtime_kinds) or need.reference_id != self.plan_id:
                raise ValueError("canonical communication need must bind its exact Planner decision")
            positions = {step.step_id: index for index, step in enumerate(self.steps)}
            if set(need.before_step_ids + need.after_step_ids) - set(positions):
                raise ValueError("communication order references an unknown Work step")
            if need.before_step_ids and need.after_step_ids and max(positions[key] for key in need.after_step_ids) >= min(positions[key] for key in need.before_step_ids):
                raise ValueError("communication order contradicts Work step order")
            if not need.source_goal_ids or not set(need.source_goal_ids).issubset(goal_id_set):
                raise ValueError("canonical communication need requires exact known Goal scope")
        condition_ids = [item.condition_id for item in self.time_conditions]
        if len(condition_ids) != len(set(condition_ids)):
            raise ValueError("time condition IDs must be unique")
        unknown_time_goals = {item.goal_id for item in self.time_conditions} - goal_id_set
        if unknown_time_goals:
            raise ValueError(
                "time conditions reference unknown Goal IDs: "
                + ",".join(sorted(unknown_time_goals))
            )
        if self.time_conditions and self.disposition not in {"execute", "mixed", "respond"}:
            raise ValueError("time conditions require live Work or an unmet future Goal acknowledgement")
        timed_goals = {item.goal_id for item in self.time_conditions}
        for outcome in self.goal_outcomes:
            if outcome.goal_id in timed_goals and outcome.disposition == "respond":
                assessment = outcome.satisfaction
                if (assessment is None or assessment.score >= 0.95
                        or outcome.goal_id not in assessment.unmet_goal_ids
                        or outcome.goal_id in assessment.satisfied_goal_ids
                        or not assessment.unmet_requirements):
                    raise ValueError("a waiting response cannot fulfill its future Goal")
        if self.disposition == "respond" and timed_goals - {item.goal_id for item in self.goal_outcomes}:
            raise ValueError("waiting response requires explicit per-Goal outcomes")
        communicative_act_ids = [item.activity_id for item in self.communicative_acts]
        if len(communicative_act_ids) != len(set(communicative_act_ids)):
            raise ValueError("Canonical Plan Communicative Act IDs must be unique")
        for act in self.communicative_acts:
            unknown_act_goals = set(act.source_goal_ids) - goal_id_set
            if unknown_act_goals:
                raise ValueError(
                    "Communicative Act references unknown Goal IDs: "
                    + ",".join(sorted(unknown_act_goals))
                )
        auxiliary_ids = [item.auxiliary_activity_id for item in self.auxiliary_activities]
        if len(auxiliary_ids) != len(set(auxiliary_ids)):
            raise ValueError("Canonical Plan auxiliary Activity IDs must be unique")
        step_id_set_for_anchors = {item.step_id for item in self.steps}
        communicative_id_set = set(communicative_act_ids)
        has_plan_response = bool(
            self.response_text or any(item.response_text for item in self.goal_outcomes)
        )
        primary_capability_ids = {item.capability_id for item in self.steps}
        for auxiliary in self.auxiliary_activities:
            if auxiliary.anchor_kind == "plan_step":
                valid_anchor = auxiliary.anchor_id in step_id_set_for_anchors
            elif auxiliary.anchor_kind == "communicative_act":
                valid_anchor = auxiliary.anchor_id in communicative_id_set
            else:
                valid_anchor = auxiliary.anchor_id == "response" and has_plan_response
            if not valid_anchor:
                raise ValueError(
                    "auxiliary Activity must reference an existing primary Plan Activity"
                )
            if auxiliary.capability_id in primary_capability_ids:
                raise ValueError("an auxiliary Activity cannot duplicate a primary Plan Capability")
        provenance_keys = [
            (item.agent_skill_id, item.selected_by_agent_role)
            for item in self.selected_agent_skills
        ]
        if len(provenance_keys) != len(set(provenance_keys)):
            raise ValueError(
                "Canonical Plan Agent Skill provenance must be unique per Skill and planner role"
            )
        allowed_roles = {"fast_planner"}
        for item in self.selected_agent_skills:
            if item.selected_by_agent_role not in allowed_roles:
                raise ValueError(
                    "Canonical Plan Agent Skill provenance is inconsistent with planner_tier"
                )
            unknown_provenance_goals = set(item.relevant_goal_ids) - goal_id_set
            if unknown_provenance_goals:
                raise ValueError(
                    "Plan Agent Skill provenance references unknown goal IDs: "
                    + ",".join(sorted(unknown_provenance_goals))
                )
        if self.goal_satisfaction is not None:
            satisfaction_goal_ids = {
                *self.goal_satisfaction.satisfied_goal_ids,
                *self.goal_satisfaction.unmet_goal_ids,
            }
            unknown_satisfaction_goals = satisfaction_goal_ids - goal_id_set
            if unknown_satisfaction_goals:
                raise ValueError(
                    "goal satisfaction references unknown goal IDs: "
                    + ",".join(sorted(unknown_satisfaction_goals))
                )

        step_ids = [step.step_id for step in self.steps]
        if len(step_ids) != len(set(step_ids)):
            raise ValueError("canonical plan step_id values must be unique")
        step_id_set = set(step_ids)
        if self.steps and not goal_id_set:
            raise ValueError("executable steps require at least one canonical plan goal_id")
        for step in self.steps:
            source_goal_ids = set(step.source_goal_ids)
            if not source_goal_ids:
                raise ValueError(f"executable step {step.step_id!r} requires source_goal_ids")
            unknown = source_goal_ids - goal_id_set
            if unknown:
                raise ValueError(
                    "plan step references unknown goal IDs: " + ",".join(sorted(unknown))
                )
        for resolution in self.parameter_resolutions:
            unknown = set(resolution.source_goal_ids) - goal_id_set
            if unknown:
                raise ValueError(
                    "parameter resolution references unknown goal IDs: " + ",".join(sorted(unknown))
                )

        outcome_by_goal: dict[str, GoalPlanOutcome] = {}
        if self.goal_outcomes:
            outcome_ids = [item.goal_id for item in self.goal_outcomes]
            if len(outcome_ids) != len(set(outcome_ids)):
                raise ValueError("goal outcome IDs must be unique")
            if set(outcome_ids) != goal_id_set:
                raise ValueError("goal outcomes must cover exactly the canonical plan goal_ids")
            outcome_by_goal = {item.goal_id: item for item in self.goal_outcomes}

            for outcome in self.goal_outcomes:
                if outcome.disposition == "respond" and not (
                    outcome.response_text
                    or any(need.kind == "answer" and outcome.goal_id in need.source_goal_ids
                           for need in self.communication_needs)
                    or any(
                        act.role == "complete_response" and outcome.goal_id in act.source_goal_ids
                        for act in self.communicative_acts
                    )
                ):
                    raise ValueError(
                        "respond goal outcome requires response_text or a matching "
                        "Communicative Act"
                    )

            outcome_dispositions = {item.disposition for item in self.goal_outcomes}
            expected_disposition = (
                "mixed" if len(outcome_dispositions) > 1 else next(iter(outcome_dispositions))
            )
            if self.disposition != expected_disposition:
                raise ValueError(
                    "top-level disposition must match the per-goal outcome dispositions"
                )
            validate_acquisition_stage_isolation(
                [(step.source_goal_ids, step.step_purpose) for step in self.steps]
            )
            validate_deferred_steps(self.steps, self.deferred_steps)
            validate_goal_satisfaction_conservation(
                [(item.goal_id, item.disposition, item.satisfaction) for item in self.goal_outcomes],
                self.goal_satisfaction,
            )
            nonexecuting_time_goals = {
                item.goal_id
                for item in self.time_conditions
                if outcome_by_goal[item.goal_id].disposition not in {"execute", "respond"}
            }
            if nonexecuting_time_goals:
                raise ValueError(
                    "time conditions may only bind execute or waiting respond goal outcomes: "
                    + ",".join(sorted(nonexecuting_time_goals))
                )

            referenced_steps: set[str] = set()
            executable_owners_by_step: dict[str, set[str]] = {}
            for outcome in self.goal_outcomes:
                if outcome.satisfaction is not None:
                    outcome_satisfaction_goal_ids = {
                        *outcome.satisfaction.satisfied_goal_ids,
                        *outcome.satisfaction.unmet_goal_ids,
                    }
                    foreign_satisfaction_goals = outcome_satisfaction_goal_ids - {outcome.goal_id}
                    if foreign_satisfaction_goals:
                        raise ValueError(
                            "per-goal outcome satisfaction may reference only its "
                            f"own goal ID {outcome.goal_id!r}: "
                            + ",".join(sorted(foreign_satisfaction_goals))
                        )
                unknown_steps = set(outcome.step_ids) - step_id_set
                if unknown_steps:
                    raise ValueError(
                        "goal outcome references unknown step IDs: "
                        + ",".join(sorted(unknown_steps))
                    )
                referenced_steps.update(outcome.step_ids)
                if outcome.disposition == "execute":
                    for step_id in outcome.step_ids:
                        executable_owners_by_step.setdefault(step_id, set()).add(outcome.goal_id)
            if referenced_steps != step_id_set:
                missing = sorted(step_id_set - referenced_steps)
                raise ValueError(
                    "every executable step must belong to at least one goal outcome: "
                    + ",".join(missing)
                )
            for step in self.steps:
                expected_owners = executable_owners_by_step.get(step.step_id, set())
                if set(step.source_goal_ids) != expected_owners:
                    raise ValueError(
                        f"step {step.step_id!r} source_goal_ids must exactly match "
                        "the executable goal outcomes that reference it"
                    )
        elif self.disposition == "mixed":
            raise ValueError("mixed plans require per-goal outcomes")
        elif len(goal_id_set) > 1 and self.disposition in {"execute", "respond"}:
            raise ValueError(
                "complete multi-goal execute or respond plans require per-goal outcomes"
            )

        for resolution in blocking:
            if not resolution.source_goal_ids:
                raise ValueError("blocking parameter resolutions require source_goal_ids")
            if outcome_by_goal:
                invalid_goals = sorted(
                    goal_id
                    for goal_id in resolution.source_goal_ids
                    if outcome_by_goal[goal_id].disposition != "clarify"
                )
                if invalid_goals:
                    raise ValueError(
                        "blocking parameter resolutions may only target clarify goal outcomes: "
                        + ",".join(invalid_goals)
                    )

        if self.disposition == "mixed":
            dispositions = {item.disposition for item in self.goal_outcomes}
            if self.steps and "execute" not in dispositions:
                raise ValueError("mixed plans with steps require an executable goal outcome")
        return self


def canonical_plan_fingerprint(plan: CanonicalPlan) -> str:
    """Stable fingerprint of the immutable CanonicalPlan prompt projection."""

    payload = json.dumps(
        plan.prompt_projection(),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
