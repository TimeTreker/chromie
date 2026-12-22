import asyncio
import threading
import json
from contextlib import aclosing, asynccontextmanager
from pathlib import Path

import httpx
import pytest

from agent.app.clients.inference_contract import BackendCapabilities, BackendSpec, InferenceRequest
from agent.app.clients.inference_runtime import InferenceRuntime, RequestAdmission
from agent.app.clients.model_client_factory import build_model_client
from agent.app.inference_compute import CognitionComputeClass
from agent.app.settings import Settings


class Backend:
    model = "fixture"
    purpose = "agent_default"
    compute_class = CognitionComputeClass.INTERACTIVE
    base_url = "http://localhost"
    timeout_ms = 5000

    def __init__(self):
        self.calls = 0
        self.closed = asyncio.Event()
        self.release = asyncio.Event()

    async def generate(self, prompt, **options):
        self.calls += 1
        await self.release.wait()
        return {"word": "blue"}

    async def generate_stream(self, prompt, **options):
        self.calls += 1
        try:
            yield "one"
            await self.release.wait()
            yield "two"
        finally:
            self.closed.set()


def runtime(backend, receipts, pool=None):
    spec = BackendSpec("fixture", backend.base_url, BackendCapabilities(True, False))
    return InferenceRuntime(backend, spec, admission=pool, record=receipts.append)


@pytest.mark.asyncio
async def test_rejection_before_dispatch_and_one_receipt():
    receipts = []
    backend = Backend()
    session = runtime(backend, receipts)
    for capability in ("require_native_schema", "require_priority", "require_confirmed_cancellation"):
        events = [e async for e in session.execute(InferenceRequest("hi", **{capability: True}))]
        assert len(events) == 1 and events[0].receipt == receipts[-1]
        assert events[0].receipt.state == "unsupported_capability"
        assert events[0].receipt.backend_stop == "not_dispatched"
    assert backend.calls == 0 and len(receipts) == 3


@pytest.mark.asyncio
async def test_absolute_deadline_closes_paused_stream_and_releases_slot():
    receipts = []
    backend = Backend()
    backend.timeout_ms = 50
    pool = RequestAdmission(1, 1)
    stream = runtime(backend, receipts, pool).execute(InferenceRequest("hi", stream=True))
    async with aclosing(stream):
        assert (await anext(stream)).value == "one"
        await asyncio.wait_for(backend.closed.wait(), timeout=2)
        assert pool.active == 0
        final = await anext(stream)
    assert final.receipt == receipts[0]
    assert final.receipt.state == "timeout" and final.receipt.backend_stop == "unknown"
    assert final.receipt.output_events == 1 and len(receipts) == 1


@pytest.mark.asyncio
async def test_consumer_close_cancels_only_its_request():
    receipts = []
    backend = Backend()
    pool = RequestAdmission(1, 0)
    session = runtime(backend, receipts, pool)
    async with aclosing(session.generate_stream("first")) as stream:
        assert await anext(stream) == "one"
        rejected = [event async for event in session.execute(InferenceRequest("second"))]
        assert rejected[-1].receipt.state == "resource_exhausted"
    assert backend.closed.is_set() and backend.calls == 1
    assert receipts[-1].state == "client_cancelled" and receipts[-1].backend_stop == "unknown"
    assert pool.active == 0
    backend.release.set()
    assert await session.generate("third") == {"word": "blue"}
    assert receipts[-1].backend_stop == "terminal_observed"


@pytest.mark.asyncio
async def test_queue_orders_waiting_work_and_removes_cancelled_waiter():
    pool = RequestAdmission(1, 3)
    await pool.acquire(1)
    order = []
    async def work(rank):
        await pool.acquire(rank)
        order.append(rank)
        pool.release()
    tasks = [asyncio.create_task(work(rank)) for rank in (0, 2, 4)]
    await asyncio.sleep(0)
    tasks[1].cancel()
    with pytest.raises(asyncio.CancelledError):
        await tasks[1]
    pool.release()
    await asyncio.gather(tasks[0], tasks[2])
    assert order == [4, 0] and pool.active == 0


def test_rtx5090_shares_two_basalt_slots_across_roles(monkeypatch):
    from agent.app.cognitive_core.user_meaning_interpreter import engine
    from scripts.generate_runtime_env import parse_env_file

    root = Path(__file__).resolve().parents[1]
    for key, value in parse_env_file(root / "env/profiles/rtx5090.env").items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv("AGENT_REMOTE_INFERENCE_DISCLOSURE", raising=False)
    settings = Settings()
    monkeypatch.setattr(engine, "agent_service_settings", settings)
    role = engine.build_user_meaning_interpreter(
        ollama_url=settings.ollama_url, model=settings.model, timeout_ms=60000,
        inference_provider=settings.llm_provider, sglang_url=settings.sglang_url,
    )
    assert not settings.remote_inference
    planner = build_model_client(model=settings.model, timeout_ms=60000, purpose="fast_planner", service_settings=settings)
    assert settings.llm_provider == "basalt" and set(settings.inference.models) == {"*"}
    with pytest.raises(ValueError, match="wildcard Basalt"):
        Settings(inference={})
    assert settings.inference.backends["basalt"].max_in_flight == 2
    for client in (role.primary, role.warm, role.deeper, planner):
        assert client.admission is planner.admission
        assert client.spec.backend.name == "basalt"
        assert client.base_url == "http://chromie-llm:8080/v1"
        assert client.model == "chromie-gemma4-12b"
        assert client.spec.backend.capabilities.native_schema


@pytest.mark.parametrize("engine", ["basalt", "strata"])
@pytest.mark.asyncio
async def test_configured_local_chat_uses_requested_schema_and_receipt(engine, monkeypatch):
    monkeypatch.setenv("AGENT_INFERENCE_CONFIG", json.dumps({
        "backends": {"local": {"type": engine, "endpoint": "http://localhost:8888/v1", "max_in_flight": 1}},
        "models": {"fast_planner": {"backend": "local", "model": "exact-artifact"}},
    }))
    client = build_model_client(model="old-tag", timeout_ms=1000, purpose="fast_planner", service_settings=Settings())
    requests = []
    async def reply(self, url, *, json):
        requests.append((url, json))
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"word":"blue"}'},
                                                       "finish_reason": "stop"}]})
    monkeypatch.setattr(httpx.AsyncClient, "post", reply)
    schema = {"type": "object", "properties": {"word": {"const": "blue"}}, "required": ["word"]}
    events = [e async for e in client.execute(InferenceRequest("hi", response_format=schema))]
    assert [e.kind for e in events] == ["result", "terminal"]
    assert events[0].value == {"word": "blue"}
    assert events[-1].receipt.backend == engine and events[-1].receipt.state == "completed"
    assert events[-1].receipt.elapsed_ms >= events[-1].receipt.first_output_ms >= 0
    url, body = requests[0]
    assert url == "http://localhost:8888/v1/chat/completions" and body["model"] == "exact-artifact"
    assert body["response_format"]["json_schema"]["schema"] == schema
    assert "priority" not in body and "chat_template_kwargs" not in body
    invalid = [e async for e in client.execute(InferenceRequest("hi", response_format={"required": ["other"]}))]
    assert [e.kind for e in invalid] == ["terminal"]
    assert invalid[0].receipt.state == "structured_output_validation"


@pytest.mark.parametrize(("status", "error", "state"), [
    (502, {"code": "structured_output_failed", "message": "structured output was incomplete (finish_reason=length); increase the output budget"}, "output_truncated"),
    (502, {"code": "structured_output_failed", "message": "model output failed the JSON Schema at /word"}, "structured_output_validation"),
    (400, {"type": "invalid_request_error", "message": "response_format schema must accept only JSON objects at its root"}, "unsupported_capability"),
    (502, {"type": "server_error", "message": "unexpected gateway error"}, "http_error"),
])
@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.asyncio
async def test_strata_wire_errors_reach_the_terminal_receipt(monkeypatch, status, error, state, stream):
    settings = Settings(inference={"backends": {"local": {"type": "strata", "endpoint": "http://localhost/v1"}},
                                   "models": {"agent_default": {"backend": "local", "model": "fixture"}}})
    client = build_model_client(model="fixture", timeout_ms=2000, purpose="agent_default", service_settings=settings)

    async def post(*args, **kwargs):
        return httpx.Response(status, json={"error": error})

    @asynccontextmanager
    async def post_stream(*args, **kwargs):
        if error.get("code") == "structured_output_failed":
            yield httpx.Response(200, text="data: " + json.dumps({"error": error}) + "\n\ndata: [DONE]\n\n")
        else:
            yield httpx.Response(status, json={"error": error})

    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    monkeypatch.setattr(httpx.AsyncClient, "stream", post_stream)
    events = [e async for e in client.execute(InferenceRequest("write JSON", response_format={"type": "object"}, stream=stream))]
    assert len(events) == 1 and events[0].kind == "terminal"
    assert events[0].receipt.state == state
    assert events[0].receipt.output_events == 0


@pytest.mark.asyncio
async def test_invalid_schema_rejected_before_dispatch_even_without_native_requirement():
    backend = Backend()
    events = [e async for e in runtime(backend, []).execute(InferenceRequest(
        "give JSON", response_format={"type": "object", "properties": {"field": {"type": "bogus"}}},
    ))]
    assert events[-1].receipt.state == "invalid_schema"
    assert events[-1].receipt.backend_stop == "not_dispatched"
    assert backend.calls == 0


def test_cognitive_benchmark_rejects_unmatched_model_or_submitted_workload():
    import copy
    from scripts.run_workflow_replay import compare_runs

    summary = {"candidate": {"artifact_sha256": "a" * 64, "engine_version": "control", "role": "umi"},
               "source_unchanged": True, "source_files": {"agent": "same"}, "cohort_manifest_sha256": "frozen",
               "external_candidate_calls": 1, "passed": True,
               "cases": [{"case": "one", "case_sha256": "case", "passed": True,
                          "candidate_workload": [{"sha256": "actual", "elapsed_ms": 15.0}]}]}
    candidate = copy.deepcopy(summary)
    candidate["candidate"]["engine_version"] = "other"
    candidate["cases"][0]["passed"] = candidate["passed"] = False
    assert compare_runs(summary, candidate)["regressions"] == ["one"]
    candidate["cases"][0]["candidate_workload"][0]["sha256"] = "different-prompt"
    with pytest.raises(ValueError, match="workload"):
        compare_runs(summary, candidate)
    candidate["candidate"]["artifact_sha256"] = "b" * 64
    with pytest.raises(ValueError, match="identity"):
        compare_runs(summary, candidate)


@pytest.mark.asyncio
async def test_http_disconnect_cancels_a_nonstreaming_role():
    from fastapi import Depends, FastAPI
    from agent.app.main import cancel_disconnected_inference

    receipts = []
    backend = Backend()
    session = runtime(backend, receipts)
    app = FastAPI()
    entered = asyncio.Event()

    @app.post("/role", dependencies=[Depends(cancel_disconnected_inference, scope="function")])
    async def role(body: dict):
        entered.set()
        return await session.generate(body["prompt"])

    messages = asyncio.Queue()
    messages.put_nowait({"type": "http.request", "body": b'{"prompt":"hi"}', "more_body": False})
    responses = []
    async def send(message):
        responses.append(message)
    task = asyncio.create_task(app(
        {"type": "http", "method": "POST", "path": "/role", "headers": [(b"content-type", b"application/json")],
         "query_string": b"", "scheme": "http", "server": ("test", 80), "http_version": "1.1"},
        messages.get, send,
    ))
    await asyncio.wait_for(entered.wait(), 2)
    messages.put_nowait({"type": "http.disconnect"})
    await asyncio.wait_for(task, 2)
    assert len(receipts) == 1 and receipts[0].state == "client_cancelled"
    assert responses[0]["status"] == 499


@pytest.mark.asyncio
async def test_request_deadline_includes_admission_and_preserves_occupant():
    backend = Backend()
    receipts = []
    pool = RequestAdmission(1, 1)
    await pool.acquire(1)
    session = runtime(backend, receipts, pool)
    events = [event async for event in session.execute(InferenceRequest("queued", timeout_ms=20))]
    assert events[-1].receipt.state == "timeout"
    assert events[-1].receipt.backend_stop == "not_dispatched"
    assert pool.active == 1 and not pool.waiting and backend.calls == 0
    pool.release()


@pytest.mark.asyncio
async def test_native_schema_is_bound_to_deployment_and_exact_decoder_contract(monkeypatch):
    requests = []
    async def reply(self, url, *, json):
        requests.append(json)
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"word":"blue"}'},
                                                      "finish_reason": "stop"}]})
    monkeypatch.setattr(httpx.AsyncClient, "post", reply)
    request = InferenceRequest("color", response_format={"type": "object"}, require_native_schema=True)
    for provider, native, expected in (("basalt", False, "unsupported_capability"),
                                       ("basalt", True, "completed"), ("strata", False, "unsupported_capability"),
                                       ("sglang", True, "completed")):
        settings = Settings(inference={
            "backends": {"verified": {"type": provider, "endpoint": "http://localhost:8888/v1", "native_schema": native}},
            "models": {"*": {"backend": "verified", "model": "test"}},
        })
        model = build_model_client(model="unused", purpose="agent_default", timeout_ms=1000, service_settings=settings)
        events = [event async for event in model.execute(request)]
        assert events[-1].receipt.state == expected
    strict = InferenceRequest("color", response_format={"type": "object", "properties": {
        "tags": {"type": "array", "uniqueItems": True}}}, require_native_schema=True)
    events = [event async for event in model.execute(strict)]
    assert events[-1].receipt.state == "unsupported_capability"
    assert len(requests) == 2


@pytest.mark.asyncio
async def test_registry_resolves_logical_model_and_rejects_over_budget_without_dispatch():
    settings = Settings(inference={
        "backends": {"native": {"type": "basalt", "endpoint": "http://localhost:1234/v1"}},
        "models": {"*": {"backend": "native", "model": "weights", "context_window": 4096, "max_output_tokens": 128}},
    })
    model = settings.inference.resolve_model("fast_planner")
    assert model.role == "fast_planner" and model.model == "weights"
    assert model.backend == settings.inference.backend_spec("native")
    client = build_model_client(model="ignored", timeout_ms=1000, purpose="fast_planner", service_settings=settings)
    assert client.spec == model
    events = [e async for e in client.execute(InferenceRequest("hi", options={"num_predict": 129}))]
    assert len(events) == 1 and events[0].receipt.state == "model_limit_exceeded"
    assert events[0].receipt.backend_stop == "not_dispatched"


@pytest.mark.parametrize("count, served_context, expected", [
    (800, 4096, "completed"),
    (800, 830, "prompt_budget_exceeded"),
    (4080, 8192, "prompt_budget_exceeded"),
    (True, 4096, "prompt_budget_unverified"),
    (800, None, "prompt_budget_unverified"),
])
@pytest.mark.asyncio
async def test_basalt_rechecks_estimated_overflow_before_generation(monkeypatch, count, served_context, expected):
    settings = Settings(
        llm_context_safety_margin_tokens=16,
        inference={"backends": {"local": {"type": "basalt", "endpoint": "http://localhost/v1"}},
                   "models": {"*": {"backend": "local", "model": "fixture", "context_window": 4096}}},
    )
    runtime = build_model_client(model="fixture", timeout_ms=1000, purpose="agent_default", service_settings=settings)
    sent = []

    async def post(client, url, *, json):
        sent.append((url, json))
        data = ({"input_tokens": count} if url.endswith("/count_tokens") else
                {"choices": [{"message": {"content": "result"}, "finish_reason": "stop"}]})
        return httpx.Response(200, request=httpx.Request("POST", url), json=data)

    async def get(client, url):
        data = {"data": [{"id": "fixture", "meta": {"n_ctx": served_context}}]}
        return httpx.Response(200, request=httpx.Request("GET", url), json=data)

    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    monkeypatch.setattr(httpx.AsyncClient, "get", get)
    prompt = "Long conversation. " * 1100
    request = InferenceRequest(prompt, system="retain all messages", options={"num_ctx": 4096, "num_predict": 32})
    events = [event async for event in runtime.execute(request)]
    assert events[-1].receipt.state == expected
    assert sent[0][0].endswith("/v1/messages/count_tokens")
    assert sent[0][1]["messages"] == [{"role": "system", "content": request.system}, {"role": "user", "content": prompt}]
    if expected == "completed":
        assert len(sent) == 2 and sent[1][0].endswith("/v1/chat/completions")
        assert sent[1][1]["messages"] == sent[0][1]["messages"]
    else:
        assert len(sent) == 1


@pytest.mark.asyncio
async def test_health_reports_the_models_selected_by_the_registry(monkeypatch):
    from agent.app import main

    settings = Settings(inference={
        "backends": {"local": {"type": "basalt", "endpoint": "http://localhost:8080/v1"}},
        "models": {"*": {"backend": "local", "model": "actual-deployed-model"}},
    })
    for role in ("agent_skill_selection", "goal_association", "cognitive_activation", "planner"):
        client = build_model_client(model="legacy", timeout_ms=1000, purpose=role, service_settings=settings)
        monkeypatch.setattr(main, role + "_client", client)
    report = await main.health()
    assert {report.agent_skill_selection_model, report.goal_association_model,
            report.cognitive_activation_model, report.planner_model} == {"actual-deployed-model"}

def test_basalt_shares_planner_grammar_without_changing_activity_constraints():
    from copy import deepcopy

    from jsonschema import Draft202012Validator

    from agent.app.clients.openai_client import _basalt_wire_schema

    activity = {"type": "object", "required": ["refs"], "properties": {
        "refs": {"type": "array", "prefixItems": [{"const": "r1"}], "items": {"enum": ["r2"]},
                 "minItems": 1, "maxItems": 2},
    }}
    schema = {"title": "FastPlannerWorkAdvanceOutput", "type": "object", "oneOf": [
        {"type": "object", "required": ["mode", "activities"], "properties": {
            "mode": {"const": name},
            "activities": {"type": "array", "items": deepcopy(activity), "minItems": 1},
        }} for name in ("execute", "mixed")
    ]}
    original = deepcopy(schema)
    wire = _basalt_wire_schema(schema)
    first, second = [state["properties"]["activities"] for state in wire["oneOf"]]
    assert first["$ref"] == second["$ref"]
    assert schema == original
    checked = Draft202012Validator(wire)
    for mode in ("execute", "mixed", "other"):
        for refs in ([], ["r1"], ["r1", "r2"], ["r2", "r1"], ["r1", "r1"]):
            value = {"mode": mode, "activities": [{"refs": refs}]}
            assert checked.is_valid(value) == Draft202012Validator(original).is_valid(value)


def test_basalt_encodes_empty_item_choices_without_changing_the_contract():
    from copy import deepcopy

    from jsonschema import Draft202012Validator

    from agent.app.clients.openai_client import _basalt_wire_schema

    literal = {"items": {"type": "string", "enum": []}}
    schema = {"type": "array", "prefixItems": [{"type": "integer"}],
              "items": deepcopy(literal["items"]), "examples": [literal]}
    original = deepcopy(schema)
    wire = _basalt_wire_schema(schema)
    assert wire["items"] is False and wire["maxItems"] == 1
    assert wire["examples"] == [literal] and schema == original
    for value in ([], [2], ["unknown"], [2, "unknown"]):
        assert Draft202012Validator(wire).is_valid(value) == Draft202012Validator(schema).is_valid(value)


def test_basalt_encodes_position_and_tail_as_disjoint_exact_lengths():
    from itertools import product

    from jsonschema import Draft202012Validator

    from agent.app.clients.openai_client import _basalt_wire_schema

    first, second, tail = {"const": "x"}, {"enum": ["y", "z"]}, {"enum": ["w"]}
    for prefix, minimum, maximum in (([first], 1, 2), ([first, second], 0, 3), ([first, second], 1, 1)):
        array = {"type": "array", "prefixItems": prefix, "items": tail, "minItems": minimum, "maxItems": maximum}
        schema = {"type": "object", "$defs": {"choices": array}, "properties": {"refs": {"$ref": "#/$defs/choices"}}}
        wire = _basalt_wire_schema(schema)
        assert "anyOf" not in array
        choices = wire["$defs"]["choices"]["anyOf"]
        assert [choice["minItems"] for choice in choices] == list(range(minimum, maximum + 1))
        for choice in choices:
            length = choice["maxItems"]
            assert choice["items"] is False and choice["minItems"] == length
            assert choice.get("prefixItems", []) == (prefix + [tail] * length)[:length]
        validator = Draft202012Validator(array)
        branch_validator = Draft202012Validator({"anyOf": choices})
        for length in range(maximum + 2):
            for values in product(("w", "x", "y", "z"), repeat=length):
                assert branch_validator.is_valid(list(values)) == validator.is_valid(list(values))


@pytest.mark.parametrize("required", [("a",), ("a", "b")])
def test_basalt_required_members_allow_every_position_and_repetition(required):
    from itertools import product
    from jsonschema import Draft202012Validator
    from agent.app.clients.openai_client import _basalt_wire_schema

    schema = {"type": "array", "minItems": 1, "maxItems": 3, "items": {"type": "string", "enum": ["a", "b", "c"]},
              "allOf": [{"contains": {"const": value}} for value in required]}
    wire = _basalt_wire_schema(schema)
    source = Draft202012Validator(schema)
    native_choices = Draft202012Validator({"oneOf": wire["anyOf"]})
    for length in range(5):
        for row in product("abc", repeat=length):
            assert native_choices.is_valid(list(row)) == source.is_valid(list(row))
    assert "anyOf" not in schema


def test_basalt_refuses_unbounded_required_members():
    from agent.app.clients.openai_client import _basalt_wire_schema
    from agent.app.clients.sglang_client import SGLangGenerationError

    with pytest.raises(SGLangGenerationError) as caught:
        _basalt_wire_schema({"type": "array", "items": {"enum": ["a", "b"]},
                             "allOf": [{"contains": {"enum": ["a"]}}]})
    assert caught.value.failure_class == "unsupported_capability"


@pytest.mark.parametrize("bounds", [{}, {"maxItems": 1000000}])
def test_basalt_rejects_unrepresentable_positional_choices(bounds):
    from agent.app.clients.openai_client import _basalt_wire_schema
    from agent.app.clients.sglang_client import SGLangGenerationError

    with pytest.raises(SGLangGenerationError) as caught:
        _basalt_wire_schema({"type": "array", "prefixItems": [{"const": "first"}], "items": {"const": "tail"}, **bounds})
    assert caught.value.failure_class == "unsupported_capability"


@pytest.mark.asyncio
async def test_slow_schema_preflight_cannot_block_other_roles_or_dispatch_after_timeout(monkeypatch):
    from jsonschema import Draft202012Validator

    loop = asyncio.get_running_loop()
    entered = asyncio.Event()
    release = threading.Event()

    def check_schema(schema):
        loop.call_soon_threadsafe(entered.set)
        release.wait(2)

    monkeypatch.setattr(Draft202012Validator, "check_schema", check_schema)
    receipts = []
    backend = Backend()
    backend.release.set()
    session = runtime(backend, receipts, RequestAdmission(1, 0))

    async def run(request):
        return [event async for event in session.execute(request)]

    waiting = asyncio.create_task(run(InferenceRequest("planner", response_format={}, timeout_ms=150)))
    try:
        await asyncio.wait_for(entered.wait(), timeout=1)
        result = await run(InferenceRequest("speech"))
        assert result[-1].receipt.state == "completed"
        assert (await waiting)[-1].receipt.backend_stop == "not_dispatched"
        assert receipts[-1].state == "timeout" and backend.calls == 1
    finally:
        release.set()
        await waiting


@pytest.mark.parametrize("child", [
    {"type": "string", "enum": ["first", "second"]}, {"type": 7},
    {"prefixItems": []}, {"anyOf": [None]}, {"properties": ["x"]},
    {"required": ["x", "x"]}, {"const": {"properties": ["literal"]}},
    {"patternProperties": {"[": {}}}, {"not": {"items": {"type": "invalid"}}},
])
def test_union_schema_preflight_preserves_original_validity_and_error_path(child):
    from copy import deepcopy

    from jsonschema import Draft202012Validator, SchemaError

    from agent.app.clients.inference_runtime import _check_response_schema

    branch = {"properties": {"value": {"oneOf": [child]}}}
    schema = {"oneOf": [branch, {"items": deepcopy(branch)}], "$defs": {"sample": child}}
    unchanged = deepcopy(schema)
    try:
        Draft202012Validator.check_schema(schema)
    except SchemaError as expected:
        with pytest.raises(SchemaError) as result:
            _check_response_schema(schema)
        assert result.value.json_path == expected.json_path
    else:
        _check_response_schema(schema)
    assert schema == unchanged

@pytest.mark.parametrize("keyword", ["oneOf", "anyOf"])
def test_basalt_root_type_only_when_implied_by_every_alternative(keyword):
    from jsonschema import Draft202012Validator

    from agent.app.clients.openai_client import _basalt_wire_schema

    schema = {keyword: [{"type": "object", "required": ["approved"]},
                        {"type": "object", "required": ["declined"]}]}
    wire = _basalt_wire_schema(schema)
    assert wire == {"type": "object", **schema}
    for obj in (None, [], {}, {"approved": True}, {"declined": True}, {"declined": True, "approved": True}):
        assert Draft202012Validator(wire).is_valid(obj) == Draft202012Validator(schema).is_valid(obj)
    mixed = {keyword: [schema[keyword][0], {"type": "array"}]}
    assert _basalt_wire_schema(mixed) == mixed


@pytest.mark.asyncio
@pytest.mark.parametrize("message", [
    "grammar: schema: JSON schema conversion failed:",
    "response_format schema must have type object at its root",
])
async def test_basalt_grammar_rejection_records_unsupported_capability(monkeypatch, message):
    settings = Settings(inference={"backends": {"local": {"type": "basalt", "endpoint": "http://127.0.0.1:8888/v1"}},
                                   "models": {"*": {"backend": "local", "model": "fixture"}}})
    client = build_model_client(model="fixture", timeout_ms=1000, purpose="agent_default", service_settings=settings)

    async def reject(*args, **kwargs):
        return httpx.Response(400, json={"error": {"type": "invalid_request_error", "message": message}})

    monkeypatch.setattr(httpx.AsyncClient, "post", reject)
    events = [event async for event in client.execute(InferenceRequest("test", response_format={"type": "object"}))]
    assert len(events) == 1
    assert events[0].receipt.state == "unsupported_capability"
    assert events[0].receipt.output_events == 0
