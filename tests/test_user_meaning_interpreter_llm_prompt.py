from __future__ import annotations

import copy
import json
from pathlib import Path
import unittest
from unittest import mock

from jsonschema import Draft202012Validator
from agent.app.clients.ollama_client import OllamaGenerationError
from agent.app.cognitive_core.user_meaning_interpreter.engine import interpret_user_meaning
from agent.app.cognitive_core.user_meaning_interpreter.errors import InterpretationUnavailableError
from agent.app.cognitive_core.user_meaning_interpreter.engine import build_user_meaning_interpreter
from agent.app.cognitive_core.user_meaning_interpreter.model_interpreter import (
    UserMeaningInterpreter,
    _UserMeaningInterpretationSemanticStructureViolation,
    _extract_json_object,
    _payload_message_texts,
    _source_tokens,
    _without_user_meaning_interpretation_authority,
)
from agent.app.cognitive_core.user_meaning_interpreter.schema import (
    UserMeaningInterpretationRequest,
)


def _cognitive_requests(*refs: str) -> list[dict[str, object]]:
    scope = list(refs)
    return [
        {
            "authority": "goal_association",
            "responsibility_refs": scope,
        },
        {
            "authority": "planner",
            "responsibility_refs": scope,
        },
    ]


def _valid_output(
    text: str = "What's the weather in Chongqing today?",
    *,
    local_ref: str = "r1",
    unresolved: list[str] | None = None,
) -> dict[str, object]:
    tokens = _source_tokens(text)
    return {
        "confidence": 0.93,
        "responsibilities": [
            {
                "local_ref": local_ref,
                "outcome": "provide today's weather for Chongqing",


                "value_review": False,
                "confidence": 0.95,
                "source_evidence": {
                    "source_start_token_ref": tokens[0]["ref"],
                    "source_end_token_ref": tokens[-1]["ref"],
                },
            }
        ],
        "cognitive_requests": _cognitive_requests(local_ref),
        "meaning_uncertainties": [
            {
                "local_ref": f"u{index}",
                "kind": "other",
                "description": value,
                "responsibility_refs": [local_ref],
            }
            for index, value in enumerate(unresolved or [], start=1)
        ],
    }


def _compound_output() -> dict[str, object]:
    def responsibility(
        ref: str, outcome: str, source_ref: str, relation: dict[str, str]
    ) -> dict[str, object]:
        return {
            "local_ref": ref,
            "outcome": outcome,



            "value_review": False,
            "confidence": 1.0,
            "source_evidence": {
                "source_start_token_ref": source_ref,
                "source_end_token_ref": source_ref,
            },
        }

    return {
        "confidence": 1.0,
        "responsibilities": [
            responsibility("r1", "nod", "t0", {"before": "r2"}),
            responsibility("r2", "blink", "t2", {"after": "r1"}),
        ],
        "cognitive_requests": _cognitive_requests("r1", "r2"),
        "meaning_uncertainties": [],
    }


class UserMeaningInterpreterContractTests(unittest.TestCase):
    def test_source_tokens_preserve_latin_cjk_and_punctuation(self) -> None:
        self.assertEqual(
            [(item["ref"], item["surface"]) for item in _source_tokens("Walk 前!")],
            [("t0", "Walk"), ("t1", "前"), ("t2", "!")],
        )

    def test_live_primary_validation_requires_source_evidence(self) -> None:
        parsed = _valid_output()
        del parsed["responsibilities"][0]["source_evidence"]  # type: ignore[index]
        with self.assertRaisesRegex(ValueError, "lacks source_evidence"):
            UserMeaningInterpreter._validate_interpretation_content(
                UserMeaningInterpretationRequest(
                    text="What's the weather in Chongqing today?"
                ),
                json.dumps(parsed),
            )

    def test_primary_source_evidence_accepts_known_ordered_refs(self) -> None:
        decision = UserMeaningInterpreter._validate_interpretation_content(
            UserMeaningInterpretationRequest(text="What's the weather in Chongqing today?"),
            json.dumps(_valid_output()),
        )
        self.assertEqual(decision.responsibilities[0].local_ref, "r1")

    def test_primary_planner_activation_does_not_require_model_authored_sc(self) -> None:
        parsed = _valid_output()
        parsed["cognitive_requests"] = [
            {
                "authority": "planner",
                "responsibility_refs": ["r1"],
                },
        ]

        decision = UserMeaningInterpreter._validate_interpretation_content(
            UserMeaningInterpretationRequest(
                text="What's the weather in Chongqing today?"
            ),
            json.dumps(parsed),
        )

        self.assertEqual(
            [item.authority for item in decision.cognitive_requests],
            ["planner"],
        )

    def test_primary_validation_accepts_empty_non_standing_cognitive_requests(self) -> None:
        request = UserMeaningInterpretationRequest(
            text="What's the weather in Chongqing today?"
        )
        parsed = _valid_output()
        parsed["cognitive_requests"] = []

        decision = UserMeaningInterpreter._validate_interpretation_content(
            request, json.dumps(parsed),
        )

        self.assertEqual(decision.cognitive_requests, [])

    def test_primary_source_evidence_rejects_unknown_refs(self) -> None:
        parsed = _valid_output()
        parsed["responsibilities"][0]["source_evidence"][  # type: ignore[index]
            "source_end_token_ref"
        ] = "t999"
        with self.assertRaisesRegex(ValueError, "unknown authoritative"):
            UserMeaningInterpreter._validate_interpretation_content(
                UserMeaningInterpretationRequest(text="What's the weather in Chongqing today?"),
                json.dumps(parsed),
            )

    def test_mixed_greeting_and_work_requires_turn_wide_ga_and_scoped_planner(self) -> None:
        request = UserMeaningInterpretationRequest(text="Hi. Turn left.")
        parsed = _compound_output()
        parsed["responsibilities"][0].update(
            outcome="The person greets Chromie", value_review=False,
            source_evidence={"source_start_token_ref": "t0", "source_end_token_ref": "t1"},
        )
        parsed["responsibilities"][1].update(
            outcome="Turn left", value_review=False,
            source_evidence={"source_start_token_ref": "t2", "source_end_token_ref": "t4"},
        )
        parsed["cognitive_requests"][1]["responsibility_refs"] = ["r2"]
        for omitted_scope in (["r1"], ["r2"]):
            with self.subTest(ga_refs=omitted_scope):
                parsed["cognitive_requests"][0]["responsibility_refs"] = omitted_scope
                with self.assertRaisesRegex(ValueError, "turn-wide"):
                    UserMeaningInterpreter._validate_interpretation_content(
                        request, json.dumps(parsed),
                    )
        parsed["cognitive_requests"][0]["responsibility_refs"] = ["r1", "r2"]
        decision = UserMeaningInterpreter._validate_interpretation_content(
            request, json.dumps(parsed),
        )
        self.assertEqual(
            {item.authority: item.responsibility_refs for item in decision.cognitive_requests},
            {"goal_association": ["r1", "r2"], "planner": ["r2"]},
        )

    def test_primary_source_span_start_is_honoured_or_derived(self) -> None:
        """UMI names the first and last token of the words a Responsibility depends on. A
        start it leaves out is derived from the previous cited end, so end-only output
        still reads as before; an authored start is kept."""
        parsed = _compound_output()
        parsed["responsibilities"][0]["source_evidence"] = {"source_end_token_ref": "t0"}  # type: ignore[index]
        parsed["responsibilities"][1]["source_evidence"] = {"source_end_token_ref": "t2"}  # type: ignore[index]
        decision = UserMeaningInterpreter._validate_interpretation_content(
            UserMeaningInterpretationRequest(text="nod and blink"), json.dumps(parsed)
        )
        spans = [(item.source_evidence.source_start_token_ref, item.source_evidence.source_end_token_ref)
                 for item in decision.responsibilities]
        self.assertEqual(spans, [("t0", "t0"), ("t1", "t2")])
        parsed["responsibilities"][1]["source_evidence"] = {"source_start_token_ref": "t0", "source_end_token_ref": "t2"}  # type: ignore[index]
        decision = UserMeaningInterpreter._validate_interpretation_content(
            UserMeaningInterpretationRequest(text="nod and blink"), json.dumps(parsed)
        )
        self.assertEqual(decision.responsibilities[1].source_evidence.source_start_token_ref, "t0")

    def test_primary_source_evidence_allows_shared_words(self) -> None:
        """Review 2026-10-18: independent Responsibilities may depend on the same words
        (news and the feeling about it in one clause). Live 2026-10-13 a lead-in cited
        twice failed the whole turn (503); shared provenance is now accepted."""
        text = "I got promoted today, I'm so happy"
        parsed = _compound_output()
        parsed["responsibilities"][0].update({"outcome": "reply to the promotion news", "value_review": False})  # type: ignore[union-attr]
        parsed["responsibilities"][0]["source_evidence"] = {"source_start_token_ref": "t0", "source_end_token_ref": "t6"}  # type: ignore[index]
        parsed["responsibilities"][1].update({"outcome": "share the happiness", "value_review": False})  # type: ignore[union-attr]
        parsed["responsibilities"][1]["source_evidence"] = {"source_start_token_ref": "t2", "source_end_token_ref": "t6"}  # type: ignore[index]
        decision = UserMeaningInterpreter._validate_interpretation_content(
            UserMeaningInterpretationRequest(text=text), json.dumps(parsed)
        )
        spans = [(item.source_evidence.source_start_token_ref, item.source_evidence.source_end_token_ref)
                 for item in decision.responsibilities]
        self.assertEqual(spans, [("t0", "t6"), ("t2", "t6")])
        # An end already cited, with no start of its own, nests on the earlier span.
        parsed["responsibilities"][1]["source_evidence"] = {"source_end_token_ref": "t6"}  # type: ignore[index]
        decision = UserMeaningInterpreter._validate_interpretation_content(
            UserMeaningInterpretationRequest(text=text), json.dumps(parsed)
        )
        self.assertEqual(decision.responsibilities[1].source_evidence.source_start_token_ref, "t0")

    def test_primary_source_evidence_rejects_the_same_responsibility_twice(self) -> None:
        parsed = _compound_output()
        parsed["responsibilities"][1]["outcome"] = "nod"  # type: ignore[index]
        parsed["responsibilities"][1]["source_evidence"] = {"source_start_token_ref": "t0", "source_end_token_ref": "t0"}  # type: ignore[index]
        with self.assertRaisesRegex(
            _UserMeaningInterpretationSemanticStructureViolation, "repeats one Responsibility"
        ):
            UserMeaningInterpreter._validate_interpretation_content(
                UserMeaningInterpretationRequest(text="nod and blink"), json.dumps(parsed)
            )
        parsed["responsibilities"][1]["source_evidence"] = {"source_start_token_ref": "t2", "source_end_token_ref": "t0"}  # type: ignore[index]
        with self.assertRaisesRegex(ValueError, "reversed"):
            UserMeaningInterpreter._validate_interpretation_content(
                UserMeaningInterpretationRequest(text="nod and blink"), json.dumps(parsed)
            )

    def test_primary_source_evidence_allows_disjoint_atomic_siblings(self) -> None:
        decision = UserMeaningInterpreter._validate_interpretation_content(
            UserMeaningInterpretationRequest(text="nod and blink"),
            json.dumps(_compound_output()),
        )
        self.assertEqual(
            [item.local_ref for item in decision.responsibilities], ["r1", "r2"]
        )




















    def test_context_projection_removes_downstream_authority(self) -> None:
        projected = _without_user_meaning_interpretation_authority(
            {"goal_id": "goal-1", "route": "tool", "nested": {"capability_id": "weather", "outcome": "weather"}}
        )
        self.assertEqual(projected, {"goal_id": "goal-1", "nested": {"outcome": "weather"}})

    def test_extract_json_object_accepts_fenced_json(self) -> None:
        self.assertEqual(_extract_json_object("```json\n{\"confidence\":1}\n```"), {"confidence": 1})




def test_umi_system_prompt_preserves_information_delivery_as_terminal_what() -> None:
    prompt = (
        Path(__file__).parents[1]
        / "agent/app/cognitive_core/user_meaning_interpreter/prompts/user_meaning_interpreter_system.txt"
    ).read_text(encoding="utf-8")
    assert "every material object, person, place" in prompt
    assert "An eventual verbal delivery does not mean" in prompt
    assert "the requested result is already fulfilled" in prompt

def test_umi_system_prompt_keeps_answer_facts_and_bare_assertions_out_of_what() -> None:
    prompt = (
        Path(__file__).parents[1]
        / "agent/app/cognitive_core/user_meaning_interpreter/prompts/user_meaning_interpreter_system.txt"
    ).read_text(encoding="utf-8")
    assert "question predicate" in prompt
    assert "Do not pre-write an answer from supplied facts" in prompt
    assert "A report, feeling, correction, confirmation, question or elliptical reply" in prompt
    assert "Do not invent an external task" in prompt


def test_umi_system_prompt_carries_contextual_resource_facts_in_complete_outcome() -> None:
    prompt = (
        Path(__file__).parents[1]
        / "agent/app/cognitive_core/user_meaning_interpreter/prompts/user_meaning_interpreter_system.txt"
    ).read_text(encoding="utf-8")
    assert "include the resolved subject, need and still-applicable constraints" in prompt
    assert "every material object, person, place, quantity, unit" in prompt
    assert "in the outcome itself" in prompt
    assert "No output_mode, body_effect_family, continuity_scope, bindings" in prompt


class UserMeaningInterpreterPromptTests(unittest.TestCase):
    def _interpreter(self) -> UserMeaningInterpreter:
        return build_user_meaning_interpreter(
            ollama_url="http://example.invalid",
            model="test-model",
            deep_model="deep-test-model",
            timeout_ms=800,
        )

    def test_current_fact_guidance_preserves_the_protected_output_stop(self):
        from shared.chromie_contracts.reflex import ReflexFilter
        from tests.cognitive_runtime_test_support import admitted_core

        text = "Turn around and then tell me the temperature."
        _, source = admitted_core(text, sid="independent", language="en-US")
        envelope = {"received_at": "2026-10-10T10:30:00Z"}
        request = UserMeaningInterpretationRequest(text=text, turn_envelope=source)
        render = self._interpreter().build_interpretation_user_prompt
        prompt = render(request)
        self.assertIn("independent current fact", prompt)
        self.assertIn("timing relation in the later outcome", prompt)
        self.assertIn(request.text, prompt)
        clock_only = UserMeaningInterpretationRequest(text=text, context={"user_turn_envelope": envelope})
        self.assertNotIn("independent current fact", render(clock_only))
        _, quiet = admitted_core("别说话，点两下头。", sid="quiet", language="zh-CN")
        quiet = type(quiet).model_validate({
            **quiet.model_dump(), "admission": "reflex_and_admit",
            "reflex": ReflexFilter().evaluate(quiet.normalized_input.text),
        })
        muted = UserMeaningInterpretationRequest(
            text=quiet.normalized_input.text, turn_envelope=quiet,
            context={"history": [{"role": "assistant", "text": "要我先介绍一下吗？"}]},
        )
        protected = render(muted)
        self.assertIn("Protective control already applied", protected)
        self.assertNotIn("independent current fact", protected)
        self.assertNotIn("本轮完整请求", protected)
        self.assertIn(quiet.received_at.isoformat(), protected)

    def test_admitted_source_and_token_spans_precede_background_as_one_block(self):
        from tests.cognitive_runtime_test_support import admitted_core

        text = "This one belongs to Kai. Mine is the smaller one. Remember that?"
        _, source = admitted_core(text, sid="ownership", language="en-US")
        request = UserMeaningInterpretationRequest(text=text, turn_envelope=source)
        prompt = self._interpreter().build_interpretation_user_prompt(request)
        self.assertEqual(prompt.count(text), 1)
        self.assertTrue(prompt.startswith("Current Turn:\n"))
        self.assertLess(prompt.index(text), prompt.index(source.received_at.isoformat()))
        self.assertLess(prompt.index(source.received_at.isoformat()), prompt.index('"ref":"t0"'))
        self.assertLess(prompt.index('"ref":"t0"'), prompt.index("Bounded Identity Context"))
        self.assertLess(prompt.index("Recent accepted dialogue JSON"), prompt.index("Construct each Responsibility"))
        active = request.model_copy(update={"context": {"session_memory": {"active_memory": {"entries": [
            {"kind": "fact", "relation": "self_fact", "text": "My cup is blue.", "cognitive_roles": ["umi"]},
        ]}}}})
        prompt = self._interpreter().build_interpretation_user_prompt(active)
        self.assertEqual(prompt.count(text), 1)
        self.assertLess(prompt.index('"ref":"t0"'), prompt.index("Bounded Identity Context"))
        self.assertLess(prompt.index("Recent accepted dialogue JSON"), prompt.index("A single change to one personal fact"))
        self.assertLess(prompt.index("A single change to one personal fact"), prompt.index("Construct each Responsibility"))

    def test_primary_decoder_and_host_agree_on_source_span_order(self) -> None:
        text = "Give the box to Dad."
        request = UserMeaningInterpretationRequest(text=text)
        validator = Draft202012Validator(self._interpreter().build_interpretation_payload(request)["format"])
        for end in range(len(_source_tokens(text)) + 1):
            parsed = _valid_output(text)
            parsed["responsibilities"][0]["source_evidence"] = {"source_end_token_ref": f"t{end}"}
            try:
                UserMeaningInterpreter._validate_interpretation_content(request, json.dumps(parsed))
                expected = True
            except ValueError:
                expected = False
            with self.subTest(end=end):
                self.assertEqual(validator.is_valid(parsed), expected)

    def test_primary_and_deep_keep_complete_long_turn_source_tokens(self) -> None:
        interpreter = self._interpreter()
        for text in (
            "The labelled box is beside " + "the marked shelf and " * 40 + "bring it to Dad, not me.",
            "沿着走廊经过" + "左侧标记的架子和" * 30 + "把盒子交给爸爸，不要交给我。",
        ):
            request = UserMeaningInterpretationRequest(text=text)
            expected = _source_tokens(request.text)
            self.assertGreater(len(json.dumps(expected, ensure_ascii=False)), 5000)
            for build in (interpreter.build_interpretation_payload, interpreter.build_deep_interpretation_payload):
                with self.subTest(language=text[:8], variant=build.__name__):
                    payload = build(request)
                    prompt = payload["messages"][1]["content"]
                    table, _ = json.JSONDecoder().raw_decode(prompt.split("token of the words it depends on):\n", 1)[1])
                    self.assertEqual(table, expected)
                    evidence_schema = payload["format"]["$defs"]["ResponsibilitySourceEvidence"]
                    validator = Draft202012Validator(evidence_schema)
                    self.assertTrue(validator.is_valid({"source_end_token_ref": table[-1]["ref"]}))

    def test_oversized_complete_source_table_fails_before_transport(self) -> None:
        import asyncio

        interpreter = self._interpreter()
        interpreter.num_ctx = 16384
        request = UserMeaningInterpretationRequest(text="word " * 2000 + "bring it to Dad, not me.")
        payload = interpreter.build_interpretation_payload(request)
        with mock.patch("httpx.AsyncClient") as transport:
            with self.assertRaises(OllamaGenerationError) as caught:
                asyncio.run(interpreter._chat(payload, stage="user_meaning_interpretation"))
        self.assertEqual(caught.exception.failure_class, "prompt_budget_exceeded")
        transport.assert_not_called()

    def test_runtime_correlation_labels_do_not_change_model_input(self) -> None:
        interpreter = self._interpreter()
        for key in ("conversation_id", "session_id", "turn_id", "sid"):
            first = UserMeaningInterpretationRequest(
                text="Blink twice.",
                context={key: "a-session-label", "discourse_focus": []},
            )
            second = first.model_copy(deep=True)
            second.context[key] = "an-unrelated-test-label"
            for build in (
                interpreter.build_interpretation_payload,
                interpreter.build_deep_interpretation_payload,
            ):
                with self.subTest(key=key, variant=build.__name__):
                    self.assertEqual(build(first), build(second))
                    self.assertEqual(first.context[key], "a-session-label")
                    self.assertEqual(second.context[key], "an-unrelated-test-label")


    def test_identity_boundary_is_lossless_in_both_interpretation_prompts(self) -> None:
        boundary = (
            "Chromie's body is robotic. Her social identity is not a claim "
            "of biological human age, birth history, or physiology."
        )
        request = UserMeaningInterpretationRequest(
            text="Blink twice.",
            context={"mind": {"identity": {
                "name": "Chromie", "model_identity_boundary": boundary,
            }}},
        )
        interpreter = self._interpreter()
        for build in (
            interpreter.build_interpretation_payload,
            interpreter.build_deep_interpretation_payload,
        ):
            with self.subTest(variant=build.__name__):
                _, user_text, _ = _payload_message_texts(build(request))
                projection = json.loads(
                    user_text.split("Bounded Identity Context:\n", 1)[1].split("\n", 1)[0]
                )
                self.assertEqual(
                    projection["self_identity"].get("model_identity_boundary"), boundary
                )

    def test_identity_projection_overflow_fails_instead_of_dropping_truth(self) -> None:
        request = UserMeaningInterpretationRequest(
            text="Blink twice.",
            context={"mind": {"identity": {
                "name": "Chromie", "model_identity_boundary": "x" * 1201,
            }}},
        )
        interpreter = self._interpreter()
        for build in (
            interpreter.build_interpretation_payload,
            interpreter.build_deep_interpretation_payload,
        ):
            with self.subTest(variant=build.__name__):
                with self.assertRaisesRegex(ValueError, "identity.*projection budget"):
                    build(request)






    def test_personal_change_guidance_requires_an_activated_fact_for_umi(self) -> None:
        interpreter = self._interpreter()
        for kind, roles, enabled in (("fact", ["umi"], True), ("fact", ["ga"], False), ("note", ["umi"], False)):
            with self.subTest(kind=kind, roles=roles):
                entry = {"kind": kind, "relation": "self_fact", "text": "A personal statement.",
                         "cognitive_roles": roles}
                request = UserMeaningInterpretationRequest(
                    text="I changed my mind. Keep that private. What time is it?",
                    context={"session_memory": {"active_memory": {"entries": [entry]}}},
                )
                prompt = interpreter.build_interpretation_user_prompt(request)
                self.assertEqual("A single change to one personal fact" in prompt, enabled)
                self.assertEqual("Keep any independent question or action" in prompt, enabled)

    def test_working_conversational_memory_resolves_followup_without_leaking_goal_identity(self) -> None:
        interpreter = self._interpreter()
        request = UserMeaningInterpretationRequest(
            text="Please add ice to it.",
            context={
                "history": [
                    {"role": "user", "text": "Bring me a cup of coffee."},
                    {"role": "assistant", "text": "Sure."},
                ],
                "user_meaning_goal_context": [{
                    "goal_id": "goal-coffee-secret",
                    "responsibility_status": "open",
                    "goal": {
                        "goal_id": "goal-coffee-secret",
                        "description": "Bring a cup of coffee to the user.",
                        "object": {"resource": "cup of coffee"},
                        "constraints": {},
                        "metadata": {"output_mode": "body_action"},
                    },
                    "source_task_id": "task-coffee-secret",
                    "last_user_update": "Bring me a cup of coffee.",
                }],
                "discourse_referents": [{
                    "referent_id": "ref-coffee-secret",
                    "entity_type": "physical_object",
                    "canonical_value": "cup of coffee",
                    "aliases": ["coffee"],
                    "scope_kind": "goal",
                    "scope_ids": ["goal-coffee-secret"],
                    "status": "foreground",
                    "confidence": 1.0,
                    "source_turn_id": "turn-coffee-secret",
                    "source_goal_ids": ["goal-coffee-secret"],
                }],
                "discourse_focus": ["ref-coffee-secret"],
                "working_goal_memory": [{"goal_id": "goal-working-secret"}],
                "long_term_goal_memory": [{"goal_id": "goal-long-term-secret"}],
            },
        )

        payload = interpreter.build_interpretation_payload(request)
        _system, user_text, _all = _payload_message_texts(payload)

        self.assertIn("Working Conversational Memory", user_text)
        self.assertIn("Bring me a cup of coffee.", user_text)
        self.assertIn("Bring a cup of coffee to the user.", user_text)
        self.assertIn('"canonical_value":"cup of coffee"', user_text)
        self.assertIn('"salience":"focus"', user_text)
        self.assertNotIn("goal-coffee-secret", user_text)
        self.assertNotIn("task-coffee-secret", user_text)
        self.assertNotIn("ref-coffee-secret", user_text)
        self.assertNotIn("goal-working-secret", user_text)
        self.assertNotIn("goal-long-term-secret", user_text)

    def test_working_conversational_memory_supports_elliptical_constraint_followup(self) -> None:
        interpreter = self._interpreter()
        request = UserMeaningInterpretationRequest(
            text="No sugar.",
            context={
                "history": [{"role": "user", "text": "Bring me a cup of coffee."}],
                "user_meaning_goal_context": [{
                    "goal": {
                        "description": "Bring a cup of coffee to the user.",
                        "object": {"resource": "cup of coffee"},
                        "constraints": {},
                        "metadata": {"output_mode": "body_action"},
                    },
                    "responsibility_status": "open",
                }],
                "discourse_referents": [{
                    "referent_id": "ref-coffee",
                    "entity_type": "physical_object",
                    "canonical_value": "cup of coffee",
                    "aliases": ["coffee"],
                    "scope_kind": "conversation",
                    "scope_ids": [],
                    "status": "foreground",
                    "confidence": 1.0,
                    "source_turn_id": "turn-coffee",
                    "source_goal_ids": [],
                }],
                "discourse_focus": ["ref-coffee"],
            },
        )
        _system, user_text, _all = _payload_message_texts(
            interpreter.build_interpretation_payload(request)
        )
        self.assertIn("No sugar.", user_text)
        self.assertIn("cup of coffee", user_text)
        self.assertIn('"canonical_value":"cup of coffee"', user_text)

    def test_current_offer_follows_retained_goal_context_without_losing_either(self) -> None:
        previous_goal = "Address an earlier request for help and clarify the need."
        current_offer = "Would you like me to bring the parcel to you?"
        request = UserMeaningInterpretationRequest(
            text="Yes, please.",
            context={
                "history": [{"role": "assistant", "text": current_offer}],
                "user_meaning_goal_context": [{
                    "goal": {"description": previous_goal,
                             "metadata": {"output_mode": "speech"}},
                    "responsibility_status": "open",
                }],
            },
        )
        payload = self._interpreter().build_interpretation_payload(request)
        _system, user_text, _all = _payload_message_texts(payload)
        self.assertLess(user_text.index(previous_goal), user_text.index(current_offer))
        self.assertIn('"output_mode":"speech"', user_text)
        self.assertIn('"original_text":"Yes, please."', user_text)
        self.assertEqual(len(payload["messages"]), 2)

    def test_new_compound_request_keeps_its_scope_after_a_narrower_offer(self) -> None:
        text = "Please play music and wave four times."
        offer = "Would you like only the wave?"
        render = self._interpreter().build_interpretation_user_prompt
        first = UserMeaningInterpretationRequest(text=text)
        self.assertNotIn("本轮完整请求", render(first))
        prompt = render(UserMeaningInterpretationRequest(
            text=text, context={"history": [{"role": "assistant", "text": offer}]},
        ))
        self.assertEqual(json.loads(prompt.splitlines()[2])["original_text"], text)
        self.assertEqual(prompt.count(text), 1)
        self.assertLess(prompt.index(offer), prompt.index("本轮完整请求"))
        self.assertIn("省略", prompt)

    def test_answered_offer_stays_in_history_without_becoming_the_current_proposal(self) -> None:
        offer = "Shall I wave instead?"
        history = [
            {"role": "assistant", "text": offer},
            {"role": "user", "text": "Yes, please."},
        ]
        render = self._interpreter().build_interpretation_user_prompt
        def with_history(turns):
            return render(UserMeaningInterpretationRequest(
                text="Please play music and wave four times.", context={"history": turns},
            ))

        answered = with_history(history)
        self.assertEqual(answered.count(offer), 1)
        self.assertLess(answered.index(offer), answered.index("Yes, please."))
        # Suppressed input was never an accepted reply.
        ignored = dict(history[-1], metadata={"cognitive_gateway_admission": "suppress"})
        self.assertEqual(with_history([history[0], ignored]), with_history(history[:1]))

    def test_primary_prompt_does_not_expose_runtime_sid(self) -> None:
        payload = self._interpreter().build_interpretation_payload(
            UserMeaningInterpretationRequest(
                sid="runtime-secret-sid",
                text="What time is it now?",
                language="en-US",
            )
        )
        _, _, all_text = _payload_message_texts(payload)
        self.assertNotIn("runtime-secret-sid", all_text)

    def test_primary_prompt_does_not_expose_planner_target_realization(self) -> None:
        payload = self._interpreter().build_interpretation_payload(
            UserMeaningInterpretationRequest(
                text="look at me",
                context={
                    "active_user_target": {
                        "target_ref": "opaque-current-speaker",
                        "relative_direction": "front",
                    },
                    "planner_target_evidence_context": {
                        "target_evidence": {
                            "available": True,
                            "target": {"target_ref": "opaque-current-speaker"},
                        }
                    },
                    "planner_auxiliary_social_context": {
                        "eligible_capabilities": [{"capability_id": "legacy-social"}],
                    },
                },
            )
        )

        _, _, all_text = _payload_message_texts(payload)

        self.assertNotIn("opaque-current-speaker", all_text)
        self.assertNotIn("active_user_target", all_text)
        self.assertNotIn("planner_auxiliary_social_context", all_text)
        self.assertNotIn("planner_target_evidence_context", all_text)

    def test_primary_prompt_exposes_semantic_identity_not_presentation_profile(self) -> None:
        payload = self._interpreter().build_interpretation_payload(
            UserMeaningInterpretationRequest(
                text="what is your name?",
                context={
                    "mind": {
                        "profile_id": "internal-profile-id",
                        "version": "internal-version",
                        "identity": {
                            "entity_id": "internal-entity-id",
                            "name": "Chromie",
                            "kind": "girl identity",
                        },
                        "personality_expression": {
                            "owner_approved": True,
                            "spoken_style": "internal-spoken-style",
                            "maturity_boundary": "internal-maturity-boundary",
                        },
                    }
                },
            )
        )

        _, user_text, _ = _payload_message_texts(payload)

        self.assertIn('"name":"Chromie"', user_text)
        self.assertNotIn("internal-profile-id", user_text)
        self.assertNotIn("internal-version", user_text)
        self.assertNotIn("internal-entity-id", user_text)
        self.assertNotIn("internal-spoken-style", user_text)
        self.assertNotIn("internal-maturity-boundary", user_text)

    def test_primary_prompt_does_not_repeat_extracted_numeric_answer_list(self) -> None:
        payload = self._interpreter().build_interpretation_payload(
            UserMeaningInterpretationRequest(text="walk forward for 15 seconds")
        )
        system_text, user_text, _ = _payload_message_texts(payload)
        self.assertNotIn("Explicit Arabic numeric values", user_text)
        self.assertNotIn("[15]", user_text)
        self.assertNotIn("Every listed explicit Arabic number", system_text)
        self.assertNotIn("speed V plus duration D", user_text)
        self.assertIn("IMMUTABLE SOURCE TURN JSON", user_text)
        self.assertIn('"original_text":"walk forward for 15 seconds"', user_text)





    def test_primary_prompt_preserves_exact_gateway_wording_once(self) -> None:
        exact = "  今晚，重庆热不热？  "
        payload = self._interpreter().build_interpretation_payload(
            UserMeaningInterpretationRequest(
                sid="turn-exact-source",
                text="今晚，重庆热不热？",
                language="zh-CN",
                context={
                    "user_turn_envelope": {
                        "turn_id": "turn-exact-source",
                        "original_input": {"text": exact},
                        "normalized_input": {
                            "text": "今晚，重庆热不热？",
                            "language": "zh-CN",
                        },
                    }
                },
            )
        )
        _, user_text, _ = _payload_message_texts(payload)

        self.assertEqual(user_text.count(exact), 1)
        self.assertIn('"authority":"read_only_source_provenance"', user_text)
        self.assertNotIn('"user_turn_envelope"', user_text)
        self.assertIn("User Meaning Interpretation owns current-turn WHAT", user_text)












    def test_an_applied_output_stop_is_a_host_fact_umi_does_not_restate(self) -> None:
        # Live 2026-10-29: the reflex silenced "嘘，安静一会儿，我在打电话。" and UMI then
        # read "keep quiet" as a body action, planned as stand_idle.
        text = "嘘，安静一会儿，我在打电话。"
        reflex = {"action": "interrupt", "trigger": "stop_command", "cancellation_scope": "output_only"}
        for admission, applied in (("reflex_and_admit", True), ("admit", False)):
            payload = self._interpreter().build_interpretation_payload(
                UserMeaningInterpretationRequest(text=text, language="zh-CN", context={"user_turn_envelope": {
                    "turn_id": "turn-hush", "original_input": {"text": text}, "admission": admission,
                    "reflex": reflex if applied else {"action": "continue"},
                }})
            )
            _, user_text, _ = _payload_message_texts(payload)
            self.assertEqual("Protective control already applied" in user_text, applied)
            if applied:
                self.assertIn('{"control":"stop_command","scope":"output_only"}', user_text)

    def test_primary_schema_closes_source_token_refs(self) -> None:
        text = "今天晚上重庆热不热"
        schema = self._interpreter().build_interpretation_payload(
            UserMeaningInterpretationRequest(text=text, language="zh-CN")
        )["format"]
        responsibility = schema["$defs"]["CognitiveResponsibilityProposal"]
        self.assertEqual(set(responsibility["required"]),
                         {"local_ref", "outcome", "value_review", "confidence", "source_evidence"})
        self.assertTrue(responsibility["additionalProperties"] is False)
        evidence = schema["$defs"]["ResponsibilitySourceEvidence"]
        refs = [item["ref"] for item in _source_tokens(text)]
        validator = Draft202012Validator(evidence)
        for ref in refs:
            # Only the end is required; Host derives an absent start from the previous cited end.
            self.assertTrue(validator.is_valid({"source_end_token_ref": ref}))
            self.assertTrue(validator.is_valid({"source_start_token_ref": ref, "source_end_token_ref": ref}))
        self.assertFalse(validator.is_valid({"source_start_token_ref": refs[0]}))
        self.assertFalse(validator.is_valid({"source_end_token_ref": "t999"}))
        Draft202012Validator.check_schema(schema)

    def test_uncertainty_is_decoded_before_meaning_and_confidence_after_it(self) -> None:
        # A leading confidence committed the model to resolving "那个" from the perceived scene.
        for payload in (
            self._interpreter().build_interpretation_payload(
                UserMeaningInterpretationRequest(text="把那个拿给我。", language="zh-CN")
            ),
            self._interpreter().build_deep_interpretation_payload(
                UserMeaningInterpretationRequest(text="把那个拿给我。", language="zh-CN")
            ),
        ):
            schema = payload["format"]
            order = ["meaning_uncertainties", "responsibilities", "confidence", "cognitive_requests"]
            self.assertEqual(list(schema["properties"]), order)
            self.assertEqual(schema["required"], order)















    def test_user_meaning_interpreter_exposes_no_same_stage_repair_payload(self) -> None:
        self.assertFalse(
            hasattr(self._interpreter(), "build_interpretation_repair_payload")
        )


    def test_output_budget_is_not_silently_capped(self) -> None:
        interpreter = build_user_meaning_interpreter(
            ollama_url="http://example.invalid", model="test-model", timeout_ms=800, num_predict=1400
        )
        payload = interpreter.build_interpretation_payload(UserMeaningInterpretationRequest(text="hello"))
        self.assertEqual(payload["options"]["num_predict"], 1400)







class UserMeaningInterpreterExecutionTests(unittest.IsolatedAsyncioTestCase):

    async def test_primary_rejects_lossy_representation_repairs(self) -> None:
        cases = [
            ("missing confidence", {}, {"confidence": None}),
            ("planner-owned action", {"action": "blink as well"}, {}),
            ("raw-turn replay", {"user_input": "Nod twice."}, {}),
            ("renamed binding", [{"name": " count ", "value": 2}], {}),
            ("malformed meaning uncertainty", {}, {"meaning_uncertainties": [False]}),
            ("unknown coordination", {}, {"coordination": [{"kind": "sequence", "refs": ["r1", "r2"], "unless": "cancelled"}]}),
        ]
        for label, bindings, overrides in cases:
            with self.subTest(case=label):
                text = "Nod twice."
                raw = _valid_output(text)
                raw["responsibilities"][0].update(outcome="nod", output_mode="speech")
                if bindings:
                    raw["responsibilities"][0]["bindings"] = bindings
                raw.update(overrides)
                if label == "missing confidence":
                    del raw["confidence"]
                if label == "unknown coordination":
                    second = copy.deepcopy(raw["responsibilities"][0])
                    second.update(local_ref="r2", outcome="blink")
                    raw["responsibilities"][0]["source_evidence"] = {"source_start_token_ref": "t0", "source_end_token_ref": "t0"}
                    second["source_evidence"] = {"source_start_token_ref": "t1", "source_end_token_ref": "t1"}
                    raw["responsibilities"].append(second)
                interpreter = self._interpreter()
                interpreter._chat = mock.AsyncMock(
                    return_value={"message": {"content": json.dumps(raw, ensure_ascii=False)}}
                )
                with self.assertRaises(InterpretationUnavailableError):
                    await interpreter.interpret_user_meaning(
                        UserMeaningInterpretationRequest(text=text, language="en-US")
                    )
                self.assertEqual(interpreter._chat.await_count, 1)


    def test_parser_rejects_discarded_or_duplicate_claims(self) -> None:
        for raw in ('prefix {"confidence":1}', '{"confidence":1} suffix',
                    '{"confidence":0,"confidence":1}', '{"confidence":NaN}'):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                _extract_json_object(raw)

    def _interpreter(self) -> UserMeaningInterpreter:
        return build_user_meaning_interpreter(
            ollama_url="http://example.invalid", model="test-model", deep_model="deep-test-model", timeout_ms=800
        )


    async def test_resolved_primary_result_uses_one_model_call(self) -> None:
        interpreter = self._interpreter()
        interpreter._chat = mock.AsyncMock(  # type: ignore[method-assign]
            return_value={"message": {"content": json.dumps(_valid_output())}}
        )
        result = await interpreter.interpret_user_meaning(
            UserMeaningInterpretationRequest(text="What's the weather in Chongqing today?")
        )
        self.assertEqual(result.responsibilities[0].outcome, "provide today's weather for Chongqing")
        self.assertEqual(interpreter._chat.await_count, 1)
        self.assertEqual(interpreter._chat.await_args.kwargs["stage"], "user_meaning_interpretation")





    async def test_missing_source_evidence_fails_closed_without_second_call(self) -> None:
        interpreter = self._interpreter()
        malformed = _valid_output()
        del malformed["responsibilities"][0]["source_evidence"]  # type: ignore[index]
        interpreter._chat = mock.AsyncMock(  # type: ignore[method-assign]
            return_value={"message": {"content": json.dumps(malformed)}}
        )
        with self.assertRaisesRegex(
            InterpretationUnavailableError,
            "invalid_primary_user_meaning_interpretation_contract",
        ):
            await interpreter.interpret_user_meaning(
                UserMeaningInterpretationRequest(
                    text="What's the weather in Chongqing today?"
                )
            )
        self.assertEqual(interpreter._chat.await_count, 1)


    async def test_semantic_duplicate_responsibility_fails_closed_without_reviewer(self) -> None:
        interpreter = self._interpreter()
        invalid = _compound_output()
        invalid["responsibilities"][1]["outcome"] = "nod"  # type: ignore[index]
        invalid["responsibilities"][1]["source_evidence"]["source_start_token_ref"] = "t0"  # type: ignore[index]
        invalid["responsibilities"][1]["source_evidence"]["source_end_token_ref"] = "t0"  # type: ignore[index]
        interpreter._chat = mock.AsyncMock(  # type: ignore[method-assign]
            return_value={"message": {"content": json.dumps(invalid)}}
        )
        with self.assertRaisesRegex(InterpretationUnavailableError, "invalid_primary_user_meaning_interpretation_semantics"):
            await interpreter.interpret_user_meaning(UserMeaningInterpretationRequest(text="nod and blink"))
        self.assertEqual(interpreter._chat.await_count, 1)

    async def test_authority_violation_fails_closed_without_reviewer(self) -> None:
        interpreter = self._interpreter()
        invalid = {**_valid_output(), "route": "tool"}
        interpreter._chat = mock.AsyncMock(  # type: ignore[method-assign]
            return_value={"message": {"content": json.dumps(invalid)}}
        )
        with self.assertRaisesRegex(InterpretationUnavailableError, "invalid_primary_user_meaning_interpretation_authority"):
            await interpreter.interpret_user_meaning(
                UserMeaningInterpretationRequest(text="What's the weather in Chongqing today?")
            )
        self.assertEqual(interpreter._chat.await_count, 1)

    async def test_unresolved_meaning_delegates_once_to_deep(self) -> None:
        interpreter = self._interpreter()
        text = "turn it off"
        decision = _valid_output(text, unresolved=["which device the user means"])
        responsibility = decision["responsibilities"][0]  # type: ignore[index]
        responsibility.update(
            outcome="turn off the referenced device"
        )
        interpreter._chat = mock.AsyncMock(  # type: ignore[method-assign]
            side_effect=[
                {"message": {"content": json.dumps(decision)}},
                {"message": {"content": json.dumps(decision)}},
            ]
        )
        result = await interpreter.interpret_user_meaning(UserMeaningInterpretationRequest(text=text))
        self.assertEqual([item.description for item in result.meaning_uncertainties], ["which device the user means"])
        self.assertEqual(
            [call.kwargs["stage"] for call in interpreter._chat.await_args_list],
            ["user_meaning_interpretation", "user_meaning_interpretation_deep"],
        )

    async def test_atomic_compound_skips_deep_and_audit_calls(self) -> None:
        interpreter = self._interpreter()
        interpreter._chat = mock.AsyncMock(  # type: ignore[method-assign]
            return_value={"message": {"content": json.dumps(_compound_output())}}
        )
        result = await interpreter.interpret_user_meaning(UserMeaningInterpretationRequest(text="nod and blink"))
        self.assertEqual(len(result.responsibilities), 2)
        self.assertEqual(interpreter._chat.await_count, 1)

    async def test_llm_budget_failure_is_typed_unavailable(self) -> None:
        interpreter = self._interpreter()
        interpreter._chat = mock.AsyncMock(  # type: ignore[method-assign]
            side_effect=OllamaGenerationError(
                "structured output budget exhausted",
                failure_class="output_truncated",
                failure_domain="llm_budget",
                architecture_attribution="not_evaluated",
                retryable=False,
            )
        )
        with self.assertRaisesRegex(InterpretationUnavailableError, "structured output budget exhausted"):
            await interpreter.interpret_user_meaning(UserMeaningInterpretationRequest(text="What's the weather today?"))
        self.assertEqual(interpreter._chat.await_count, 1)

    async def test_engine_rejects_empty_admitted_input(self) -> None:
        with self.assertRaisesRegex(InterpretationUnavailableError, "empty admitted input"):
            await interpret_user_meaning(UserMeaningInterpretationRequest(text="   "))


if __name__ == "__main__":
    unittest.main()


def test_user_meaning_interpreter_keeps_connected_intentions_complete() -> None:
    from pathlib import Path

    prompt = (
        (Path(__file__).resolve().parents[1] / "agent/app/cognitive_core/user_meaning_interpreter/prompts/user_meaning_interpreter_system.txt")
        .read_text(encoding="utf-8")
    )
    assert "Keep one complete Responsibility for a connected human intention" in prompt
    assert "Planner owns that decomposition" in prompt
    assert "Preserve every effect, constraint and relation explicitly" in prompt

def test_user_meaning_interpreter_retires_output_and_lifetime_classification() -> None:
    from pathlib import Path

    prompt = (
        (Path(__file__).resolve().parents[1] / "agent/app/cognitive_core/user_meaning_interpreter/prompts/user_meaning_interpreter_system.txt")
        .read_text(encoding="utf-8")
    )
    assert "No output_mode, body_effect_family, continuity_scope" in prompt
    assert "Exact requested form and desired real-world effects stay in the natural-language meaning" in prompt
    assert "UMI owns WHAT, GA identity/continuity, Planner HOW" in prompt
    assert "goal_association for canonical continuity worth checking" in prompt
    assert "including method and Skill choices" in prompt


def test_umi_preserves_explicit_social_purpose_without_inventing_emotion() -> None:
    prompt = (
        (Path(__file__).resolve().parents[1] / "agent/app/cognitive_core/user_meaning_interpreter/prompts/user_meaning_interpreter_system.txt")
        .read_text(encoding="utf-8")
    )
    assert "purpose and relation" in prompt
    assert "without requesting a new external action" in prompt
    assert "Do not add personal attributes, relationships, motives" in prompt
    assert "GA identity/continuity" in prompt


def test_umi_cannot_author_presentation_execution_or_lifetime_categories():
    from shared.chromie_contracts.core_interpretation import CognitiveResponsibilityProposal
    from pydantic import ValidationError
    text = "给我讲个故事"
    request = UserMeaningInterpretationRequest(text=text)
    schema = UserMeaningInterpreter._user_meaning_interpretation_response_schema(admitted_turn=text)
    for field, value in (("output_mode", "speech"), ("body_effect_family", "social_expression"),
                         ("continuity_scope", "turn")):
        raw = _valid_output(text)
        raw["responsibilities"][0][field] = value
        assert not Draft202012Validator(schema).is_valid(raw)
        with unittest.TestCase().assertRaises(ValueError):
            UserMeaningInterpreter._validate_interpretation_content(request, json.dumps(raw))
        with unittest.TestCase().assertRaises(ValidationError):
            CognitiveResponsibilityProposal.model_validate(raw["responsibilities"][0])
