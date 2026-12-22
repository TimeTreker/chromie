from __future__ import annotations

import asyncio
import logging
import secrets

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse, ORJSONResponse, StreamingResponse

from .settings import (
    Settings,
    agent_service_settings as settings,
    user_meaning_interpreter_settings,
)
from .capabilities.catalog import CapabilityCatalog
from .capabilities.loader import build_configured_registry, parse_manifest_paths
from .agent_skills.disclosure import without_caller_disclosure
from .agent_skills import (
    AgentSkillDisclosureService,
    AgentSkillProgressiveDisclosureCoordinator,
    AgentSkillSelectionService,
    attach_disclosure_metadata,
    attach_planner_disclosure_metadata_fail_closed,
    build_configured_agent_skill_registry,
)
from .clients.external_information_client import HttpExternalInformationClient
from .clients.model_client_factory import build_model_client
from .clients.inference_contract import InferenceError, llm_failure_metadata
from .clients.weather_client import OpenMeteoWeatherClient
from .local_tool_execution import LocalToolExecutor
from .remote_disclosure import apply_remote_inference_disclosure, disclose_request_context
from .cognitive_gateway import AttentionReviewer
from .cognitive_activation import CognitiveActivationResolver

from shared.chromie_contracts.agent_skill import AgentSkillRegistrySnapshot
from shared.chromie_contracts.core_interpretation import (
    CognitiveWorkRequest,
    CoreInterpretationResult,
    CoreInterpretationUnavailable,
)
from shared.chromie_contracts.cognitive_activation import (
    CognitiveActivationContext,
    CognitiveActivationDecision,
)
from shared.chromie_contracts.tool_result import (
    ToolExecutionRequest,
    ToolExecutionResponse,
)
from shared.chromie_contracts.user_turn import (
    AttentionReviewRequest,
    AttentionReviewResult,
    CoreTurnRequest,
)
from .goal_association import GoalAssociationResolver
from .planner import PlannerResolver
from .social_cognition import SocialCognitionResolver
from .reflection import ReflectionResolver
from .value_judgment import ValueJudgmentResolver
from shared.chromie_contracts.reflection import ReflectionRequest
from shared.chromie_contracts.value_judgment import ValueJudgmentResult
from shared.chromie_contracts.social_cognition import SocialCognitionRequest, SocialStartupGreetingRequest
from .schema import HealthResponse
from .cognitive_core.user_meaning_interpreter import (
    UserMeaningInterpretationRequest,
    initialize_user_meaning_interpreter,
    interpret_user_meaning,
)
from .cognitive_core.user_meaning_interpreter.errors import InterpretationUnavailableError
from .work_dag import (
    ExecutionTrace,
    WorkDAGCancelResponse,
    WorkDAGExecuteRequest,
    DAGEngineStatus,
    DAGEngineService,
)
from .tool_invocation import McpStreamableHttpInvoker





logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s - %(levelname)s - %(name)s - %(message)s",
)
logger = logging.getLogger("chromie.agent")


def _disclosed(request, purpose: str):
    """Project a role request's context through the remote disclosure policy."""

    if not settings.remote_inference:
        return request
    return disclose_request_context(request, policy=settings.remote_inference_disclosure, purpose=purpose)


if settings.remote_inference:
    logger.info(
        "remote_inference provider=%s disclosure=%s", settings.llm_provider, settings.remote_inference_disclosure,
    )


default_inference = build_model_client(
    model=settings.model,
    timeout_ms=settings.timeout_ms,
    purpose="agent_default",
    service_settings=settings,
)
weather_client = OpenMeteoWeatherClient(service_settings=settings) if settings.weather_enabled else None
external_information_client = (
    HttpExternalInformationClient(
        settings.external_information_url,
        timeout_s=settings.external_information_timeout_ms / 1000.0,
        bearer_token=settings.external_information_token,
    )
    if settings.external_information_enabled and settings.external_information_url
    else None
)

cognitive_gateway_attention_client = (
    build_model_client(
        model=settings.cognitive_gateway_attention_model,
        timeout_ms=settings.cognitive_gateway_attention_timeout_ms,
        purpose="cognitive_gateway_attention_review",
        service_settings=settings,
    )
    if settings.use_llm and settings.cognitive_gateway_attention_enabled
    else None
)
cognitive_gateway_attention_reviewer = AttentionReviewer(
    cognitive_gateway_attention_client,
    min_suppression_confidence=(
        settings.cognitive_gateway_attention_min_suppression_confidence
    ),
    num_ctx=settings.cognitive_gateway_attention_num_ctx,
    num_predict=settings.cognitive_gateway_attention_num_predict,
)

configured_registry = build_configured_registry(
    parse_manifest_paths(settings.capability_manifests),
    environment=settings.environment,
)
capability_registry = configured_registry.registry
configured_agent_skill_registry = build_configured_agent_skill_registry(
    settings.agent_skill_roots
)
agent_skill_registry = configured_agent_skill_registry.registry
agent_skill_selection_client = (
    build_model_client(
        model=settings.agent_skill_selection_model,
        timeout_ms=settings.agent_skill_selection_timeout_ms,
        purpose="agent_skill_selection",
        service_settings=settings,
    )
    if settings.use_llm and settings.agent_skill_selection_enabled
    else None
)
agent_skill_selection_service = (
    AgentSkillSelectionService(
        agent_skill_selection_client,
        agent_skill_registry,
        max_candidates=settings.agent_skill_selection_max_candidates,
        max_selected=settings.agent_skill_selection_max_selected,
        min_confidence=settings.agent_skill_selection_min_confidence,
        num_ctx=settings.agent_skill_selection_num_ctx,
        num_predict=settings.agent_skill_selection_num_predict,
    )
    if agent_skill_selection_client is not None
    else None
)
agent_skill_disclosure_service = AgentSkillDisclosureService(
    agent_skill_registry,
    max_projection_chars=settings.agent_skill_projection_max_chars,
    max_total_chars=settings.agent_skill_projection_total_max_chars,
    projection_count_limit=settings.agent_skill_projection_count_limit,
)
agent_skill_progressive_disclosure = AgentSkillProgressiveDisclosureCoordinator(
    agent_skill_selection_service,
    agent_skill_disclosure_service,
    enabled=settings.agent_skill_progressive_disclosure_enabled,
)
local_tool_executor = LocalToolExecutor(
    capability_registry,
    weather_client=weather_client,
    external_information_client=external_information_client,
)
try:
    capability_registry.get_tool("soridormi.skill.list")
except KeyError:
    capability_catalog_invoker = None
else:
    capability_catalog_invoker = McpStreamableHttpInvoker(capability_registry)
capability_catalog = CapabilityCatalog(
    capability_registry,
    live_invoker=capability_catalog_invoker,
    refresh_ttl_s=settings.capability_catalog_refresh_sec,
    prompt_tier_preset=CapabilityCatalog.load_prompt_tier_preset(
        settings.capability_prompt_tier_preset
    ),
    prompt_tier_overrides=CapabilityCatalog.load_prompt_tier_overrides(
        settings.capability_prompt_tier_overrides
    ),
)
read_only_invoker = (
    McpStreamableHttpInvoker(capability_registry)
    if settings.enable_read_only_dag_execution
    else None
)
planning_invoker = (
    McpStreamableHttpInvoker(capability_registry)
    if settings.enable_planning_dag_execution
    else None
)
if settings.enable_physical_dag_execution and not settings.enable_guarded_dag_execution:
    raise ValueError(
        "AGENT_ENABLE_GUARDED_DAG_EXECUTION is required when physical WorkDAG execution is enabled"
    )
if settings.enable_guarded_dag_execution and not settings.dag_engine_execution_token:
    raise ValueError(
        "AGENT_DAG_ENGINE_EXECUTION_TOKEN is required when guarded WorkDAG execution is enabled"
    )
guarded_invoker = (
    McpStreamableHttpInvoker(capability_registry)
    if settings.enable_guarded_dag_execution
    else None
)
work_dag_service = DAGEngineService(
    capability_registry,
    read_only_invoker=read_only_invoker,
    planning_invoker=planning_invoker,
    guarded_invoker=guarded_invoker,
    allow_physical_motion=settings.enable_physical_dag_execution,
    enable_parallel_execution=settings.enable_parallel_dag_execution,
    max_concurrency=settings.dag_engine_max_concurrency,
    trace_max_entries=settings.dag_engine_trace_max_entries,
    trace_ttl_s=settings.dag_engine_trace_ttl_sec,
    grant_max_entries=settings.dag_engine_grant_max_entries,
)
logger.info(
    "loaded capability registry sources=%s manifests=%s tools=%d",
    ",".join(configured_registry.sources),
    ",".join(configured_registry.manifest_files) or "<none>",
    len(capability_registry.list_tools()),
)
logger.info(
    "loaded read-only Agent Skill registry roots=%s packages=%s skills=%d",
    ",".join(configured_agent_skill_registry.roots) or "<none>",
    ",".join(configured_agent_skill_registry.package_files) or "<none>",
    len(agent_skill_registry),
)
logger.info(
    "Agent Skill model selection enabled=%s model=%s max_candidates=%s "
    "max_selected=%s min_confidence=%s",
    agent_skill_selection_service is not None,
    settings.agent_skill_selection_model,
    settings.agent_skill_selection_max_candidates,
    settings.agent_skill_selection_max_selected,
    settings.agent_skill_selection_min_confidence,
)
logger.info(
    "Agent Skill progressive disclosure enabled=%s max_projection_chars=%s "
    "max_total_chars=%s projection_count_limit=%s",
    settings.agent_skill_progressive_disclosure_enabled
    and agent_skill_selection_service is not None,
    settings.agent_skill_projection_max_chars,
    settings.agent_skill_projection_total_max_chars,
    settings.agent_skill_projection_count_limit,
)
cognitive_activation_client = (
    build_model_client(
        model=settings.cognitive_activation_model,
        timeout_ms=settings.cognitive_activation_timeout_ms,
        purpose="cognitive_activation",
        service_settings=settings,
    )
    if settings.use_llm and settings.cognitive_activation_enabled
    else None
)
cognitive_activation_resolver = (
    CognitiveActivationResolver(
        cognitive_activation_client,
        num_ctx=settings.cognitive_activation_num_ctx,
        num_predict=settings.cognitive_activation_num_predict,
    )
    if cognitive_activation_client is not None
    else None
)

goal_association_client = (
    build_model_client(
        model=settings.goal_association_model,
        timeout_ms=settings.goal_association_timeout_ms,
        purpose="goal_association",
        service_settings=settings,
    )
    if settings.use_llm and settings.goal_association_enabled
    else None
)
goal_association_resolver = (
    GoalAssociationResolver(
        goal_association_client,
        min_confidence=settings.goal_association_min_confidence,
        max_active_goals=settings.goal_association_max_active_goals,
        num_ctx=settings.goal_association_num_ctx,
        num_predict=settings.goal_association_num_predict,
    )
    if goal_association_client is not None
    else None
)

planner_client = (
    build_model_client(
        model=settings.planner_model,
        timeout_ms=settings.planner_timeout_ms,
        purpose="fast_planner",
        service_settings=settings,
    )
    if settings.use_llm and settings.planner_enabled
    else None
)
planner_resolver = (
    PlannerResolver(
        planner_client,
        capability_catalog,
        num_ctx=settings.planner_num_ctx,
        num_predict=settings.planner_num_predict,
        cognitive_budget_profile=settings.cognitive_budget_profile,
        max_capabilities=settings.planner_max_capabilities,
    )
    if planner_client is not None
    else None
)
social_cognition_client = (
    build_model_client(
        model=settings.planner_model,
        timeout_ms=settings.planner_timeout_ms,
        purpose="social_cognition",
        service_settings=settings,
    )
    if settings.use_llm and settings.planner_enabled
    else None
)
social_cognition_deep_client = (
    build_model_client(
        model=settings.deliberative_model,
        timeout_ms=settings.deliberative_timeout_ms,
        purpose="social_cognition_deep",
        service_settings=settings,
    )
    if settings.use_llm and settings.deliberative_enabled
    else None
)
social_cognition_resolver = (
    SocialCognitionResolver(
        social_cognition_client, capability_catalog,
        deep_model=social_cognition_deep_client,
        disclosure=settings.remote_inference_disclosure if settings.remote_inference else "full",
        num_ctx=max(settings.planner_num_ctx, settings.deliberative_num_ctx),
        num_predict=min(settings.deliberative_num_predict, 1024),
    )
    if social_cognition_client is not None
    else None
)
# Value Judgment shares the Planner's model service and deadline: one short call that
# gates value-reviewed effects (owner amendment 2026-10-10).
value_judgment_client = (
    build_model_client(
        model=settings.planner_model,
        timeout_ms=settings.planner_timeout_ms,
        purpose="value_judgment",
        service_settings=settings,
    )
    if settings.use_llm and settings.planner_enabled
    else None
)
value_judgment_resolver = (
    ValueJudgmentResolver(value_judgment_client, num_ctx=settings.planner_num_ctx)
    if value_judgment_client is not None
    else None
)
reflection_client = (
    build_model_client(
        model=settings.deliberative_model,
        timeout_ms=settings.deliberative_timeout_ms,
        purpose="reflection",
        service_settings=settings,
    )
    if settings.use_llm and settings.deliberative_enabled
    else None
)
reflection_resolver = (
    ReflectionResolver(
        reflection_client,
        num_ctx=settings.deliberative_num_ctx,
        num_predict=settings.deliberative_num_predict,
    )
    if reflection_client is not None
    else None
)

app = FastAPI(
    title="Chromie Agent",
    version="0.1.0",
    default_response_class=ORJSONResponse,
)


def require_dag_engine_execution_auth(authorization: str | None) -> None:
    expected = f"Bearer {settings.dag_engine_execution_token}"
    if not authorization or not secrets.compare_digest(authorization, expected):
        raise HTTPException(status_code=401, detail="invalid WorkDAG execution authorization")


def require_dag_engine_diagnostics_auth(authorization: str | None) -> None:
    if not settings.dag_engine_diagnostics_token:
        raise HTTPException(
            status_code=503,
            detail=(
                "WorkDAG diagnostics are disabled; configure "
                "AGENT_DAG_ENGINE_DIAGNOSTICS_TOKEN"
            ),
        )
    expected = f"Bearer {settings.dag_engine_diagnostics_token}"
    if not authorization or not secrets.compare_digest(authorization, expected):
        raise HTTPException(
            status_code=401,
            detail="invalid WorkDAG diagnostics authorization",
        )


@app.on_event("startup")
async def initialize_cognitive_core() -> None:
    await initialize_user_meaning_interpreter()


@app.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    engine = work_dag_service.engine_status()
    return HealthResponse(
        ok=True,
        model=default_inference.model,
        inference_provider=default_inference.spec.backend.name,
        inference_url=default_inference.base_url,
        ollama_url=settings.ollama_url,
        use_llm=settings.use_llm,
        capability_sources=configured_registry.sources,
        capability_manifest_files=configured_registry.manifest_files,
        agent_skill_roots=list(configured_agent_skill_registry.roots),
        agent_skill_package_files=list(configured_agent_skill_registry.package_files),
        agent_skill_count=len(agent_skill_registry),
        agent_skill_model_selection_enabled=(agent_skill_selection_service is not None),
        agent_skill_selection_model=(
            agent_skill_selection_client.model
            if agent_skill_selection_client is not None
            else None
        ),
        agent_skill_selection_max_candidates=settings.agent_skill_selection_max_candidates,
        agent_skill_selection_max_selected=settings.agent_skill_selection_max_selected,
        agent_skill_progressive_disclosure_enabled=(
            settings.agent_skill_progressive_disclosure_enabled
            and agent_skill_selection_service is not None
        ),
        agent_skill_projection_max_chars=settings.agent_skill_projection_max_chars,
        agent_skill_projection_total_max_chars=(
            settings.agent_skill_projection_total_max_chars
        ),
        agent_skill_projection_count_limit=settings.agent_skill_projection_count_limit,
        read_only_work_dag_execution_enabled=read_only_invoker is not None,
        planning_work_dag_execution_enabled=planning_invoker is not None,
        parallel_work_dag_execution_enabled=(
            settings.enable_parallel_dag_execution
        ),
        dag_engine_max_concurrency=settings.dag_engine_max_concurrency,
        work_dag_active_count=engine.active_count,
        work_dag_waiting_count=engine.waiting_count,
        guarded_work_dag_execution_enabled=guarded_invoker is not None,
        physical_work_dag_execution_enabled=(
            guarded_invoker is not None and settings.enable_physical_dag_execution
        ),
        capability_catalog_enabled=True,
        capability_catalog_version=capability_catalog.version,
        goal_association_enabled=goal_association_resolver is not None,
        goal_association_model=(
            goal_association_client.model if goal_association_client is not None else None
        ),
        cognitive_activation_enabled=cognitive_activation_resolver is not None,
        cognitive_activation_model=(
            cognitive_activation_client.model if cognitive_activation_client is not None else None
        ),
        planner_enabled=planner_resolver is not None,
        planner_model=(planner_client.model if planner_client is not None else None),
    )


async def cancel_disconnected_inference(request: Request):
    """Propagate a Host HTTP disconnect to the in-flight, non-streaming role task.

    FastAPI has consumed the JSON body before resolving this dependency. The
    streaming response owns its own disconnect listener once the handler returns.
    """
    owner = asyncio.current_task()
    if owner is None:
        raise RuntimeError("Missing inference request task")
    disconnected = False

    async def watch() -> None:
        nonlocal disconnected
        while True:
            if (await request.receive())["type"] == "http.disconnect":
                disconnected = True
                owner.cancel()
                return

    watcher = asyncio.create_task(watch())
    try:
        yield
    except asyncio.CancelledError:
        if disconnected:
            raise HTTPException(status_code=499, detail="Inference client disconnected") from None
        raise
    finally:
        watcher.cancel()
        await asyncio.gather(watcher, return_exceptions=True)


_inference_dependencies = [Depends(cancel_disconnected_inference, scope="function")]


@app.post(
    "/cognitive-gateway/attention-review",
    dependencies=_inference_dependencies,
    response_model=AttentionReviewResult,
)
async def review_cognitive_gateway_attention(
    request: AttentionReviewRequest,
) -> AttentionReviewResult:
    """Review bounded addressedness before ordinary Core semantics."""
    return await cognitive_gateway_attention_reviewer.review(request)


@app.post(
    "/cognitive-core/interpret",
    dependencies=_inference_dependencies,
    response_model=CoreInterpretationResult,
    responses={503: {"model": CoreInterpretationUnavailable}},
)
async def interpret_cognitive_turn(
    request: CoreTurnRequest,
) -> CoreInterpretationResult | JSONResponse:
    """Interpret one already-admitted immutable turn inside the Core."""
    envelope = request.turn_envelope
    context = dict(request.context_snapshot.context)
    context["user_turn_envelope"] = envelope.model_dump(mode="json")
    context["gateway_context_snapshot"] = request.context_snapshot.model_dump(
        mode="json"
    )
    context["gateway_admission_complete"] = True
    if settings.remote_inference:
        context = apply_remote_inference_disclosure(
            context, policy=settings.remote_inference_disclosure, purpose="user_meaning_interpreter",
        )
    try:
        interpretation = await interpret_user_meaning(
            UserMeaningInterpretationRequest(
                sid=envelope.session_id,
                text=envelope.normalized_input.text,
                language=envelope.normalized_input.language,
                turn_envelope=envelope,
                context=context,
            )
        )
    except InterpretationUnavailableError as exc:
        unavailable = CoreInterpretationUnavailable(
            turn_id=envelope.turn_id,
            session_id=envelope.session_id,
            failure_class="user_meaning_interpreter_unavailable",
            retryable=True,
            reason=exc.reason,
        )
        return JSONResponse(
            status_code=503,
            content=unavailable.model_dump(mode="json"),
        )
    return CoreInterpretationResult(
        turn_id=envelope.turn_id,
        session_id=envelope.session_id,
        confidence=interpretation.confidence,
        language=envelope.normalized_input.language or "auto",
        responsibilities=[
            item.model_dump(mode="json", exclude_none=True)
            for item in interpretation.responsibilities
        ],
        meaning_uncertainties=list(interpretation.meaning_uncertainties),
        cognitive_requests=list(interpretation.cognitive_requests),
    )

@app.post(
    "/cognitive-activation",
    dependencies=_inference_dependencies,
    response_model=CognitiveActivationDecision,
)
async def resolve_cognitive_activation(
    request: CognitiveActivationContext,
) -> CognitiveActivationDecision:
    if cognitive_activation_resolver is None:
        raise HTTPException(status_code=503, detail="Cognitive Activation is unavailable")
    try:
        return await cognitive_activation_resolver.resolve(_disclosed(request, "cognitive_activation"))
    except InferenceError as exc:
        raise HTTPException(status_code=503, detail=llm_failure_metadata(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/plan-advance", dependencies=_inference_dependencies)
async def resolve_plan_advance(request: CognitiveWorkRequest):
    if planner_resolver is None:
        raise HTTPException(status_code=503, detail="Planner is disabled")
    # The Planner authors the first Activity Plan over UMI Responsibility refs.
    # Agent Skill disclosure remains deferred; the endpoint may select only the
    # bounded common Capability catalog supplied by the Planner resolver.
    request = without_caller_disclosure(_disclosed(request, "fast_planner"))

    async def frames():
        async for frame in planner_resolver.stream_advance(request):
            yield frame.model_dump_json(exclude_none=True) + "\n"

    return StreamingResponse(frames(), media_type="application/x-ndjson")


@app.post("/plan", dependencies=_inference_dependencies)
async def resolve_plan(request: CognitiveWorkRequest):
    if planner_resolver is None:
        raise HTTPException(status_code=503, detail="Planner is disabled")
    prepared, disclosure = await agent_skill_progressive_disclosure.prepare_agent_request(
        _disclosed(request, "fast_planner"),
        "fast_planner",
        provider_scopes={
            item.capability_id: item.hints.get("semantic_scope")
            for item in capability_catalog.entries()
        } if request.planner_reentry_scope else None,
    )
    result = await planner_resolver.resolve(prepared)
    return attach_planner_disclosure_metadata_fail_closed(result, disclosure)


@app.post("/social-cognition", dependencies=_inference_dependencies)
async def resolve_social_cognition(request: SocialCognitionRequest):
    if social_cognition_resolver is None:
        raise HTTPException(status_code=503, detail="Social Cognition is unavailable")
    try:
        return await social_cognition_resolver.resolve(request)
    except InferenceError as exc:
        raise HTTPException(status_code=503, detail=llm_failure_metadata(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/social-cognition/startup-greeting", dependencies=_inference_dependencies)
async def resolve_social_startup_greeting(request: SocialStartupGreetingRequest):
    if social_cognition_resolver is None:
        raise HTTPException(status_code=503, detail="Social Cognition is unavailable")
    try:
        return await social_cognition_resolver.resolve_startup_greeting(_disclosed(request, "social_cognition"))
    except InferenceError as exc:
        raise HTTPException(status_code=503, detail=llm_failure_metadata(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/value-judgment", dependencies=_inference_dependencies, response_model=ValueJudgmentResult)
async def resolve_value_judgment(request: CognitiveWorkRequest):
    if value_judgment_resolver is None:
        raise HTTPException(status_code=503, detail="Value Judgment is disabled")
    return await value_judgment_resolver.resolve(_disclosed(request, "value_judgment"))


@app.post("/reflection", dependencies=_inference_dependencies)
async def resolve_reflection(request: ReflectionRequest):
    if reflection_resolver is None:
        raise HTTPException(status_code=503, detail="Reflection is disabled")
    return await reflection_resolver.resolve(_disclosed(request, "reflection"))


@app.post("/tools/execute", response_model=ToolExecutionResponse)
async def execute_local_tool(request: ToolExecutionRequest) -> ToolExecutionResponse:
    """Execute one exact planner-selected local read-only capability."""
    return await local_tool_executor.execute(request)


@app.post("/goal-association", dependencies=_inference_dependencies)
async def resolve_goal_association(request: CognitiveWorkRequest):
    if goal_association_resolver is None:
        raise HTTPException(status_code=503, detail="Goal association resolver is disabled")
    return await goal_association_resolver.resolve(_disclosed(request, "goal_association"))


@app.get("/agent-skills", response_model=AgentSkillRegistrySnapshot)
async def agent_skills() -> AgentSkillRegistrySnapshot:
    """Return bounded metadata only; no Skill body or projection is disclosed."""
    return configured_agent_skill_registry.snapshot()


@app.get("/capabilities")
async def capabilities() -> dict:
    payload = capability_registry.model_dump()
    payload["sources"] = configured_registry.sources
    payload["manifest_files"] = configured_registry.manifest_files
    return payload


@app.get("/capabilities/catalog")
async def capability_catalog_snapshot(refresh: bool = False) -> dict[str, object]:
    return await capability_catalog.snapshot(refresh=refresh)


@app.get("/capabilities/llm-context")
async def capability_llm_context(
    language: str = "en",
    text: str | None = None,
    limit: int = 20,
) -> dict[str, str]:
    return {
        "context": await capability_catalog.llm_context(
            text=text,
            language=language,
            limit=max(1, min(limit, 64)),
        )
    }


@app.post("/work-dags/execute-planning", response_model=ExecutionTrace)
async def execute_planning_work_dag(request: WorkDAGExecuteRequest) -> ExecutionTrace:
    try:
        return await work_dag_service.execute_planning(request.dag)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post(
    "/work-dags/{dag_id}/cancel",
    response_model=WorkDAGCancelResponse,
)
async def cancel_work_dag(
    dag_id: str,
    authorization: str | None = Header(default=None),
) -> WorkDAGCancelResponse:
    require_dag_engine_execution_auth(authorization)
    return work_dag_service.cancel_execution(dag_id)


@app.get("/work-dags/engine/status", response_model=DAGEngineStatus)
async def get_dag_engine_status(
    authorization: str | None = Header(default=None),
) -> DAGEngineStatus:
    require_dag_engine_diagnostics_auth(authorization)
    return work_dag_service.engine_status()




if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host=settings.host, port=settings.port, reload=False)
