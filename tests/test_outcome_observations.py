from __future__ import annotations

import unittest
import copy

import pytest

from scripts.outcome_observations import (
    collect_llm_integrity_violations,
    collect_observations,
    validate_expected_observations,
)
from scripts.interaction_text_mujoco_check import validate_contract
from shared.chromie_contracts.interaction import InteractionResponse


@pytest.mark.parametrize("case,expected_args", [
    ("matching", {"count": 2}),
    ("missing_contract", {}),
    ("other_request", {}),
    ("other_capability", {}),
    ("other_version", {}),
    ("missing_version", {}),
    ("required", {}),
    ("no_default", {}),
    ("explicit", {"count": 1}),
    ("explicit_null", {"count": None}),
    ("explicit_false", {"count": False}),
])
def test_precheck_and_observations_share_only_request_bound_defaults(case, expected_args):
    request = {"request_id": "blink", "capability_id": "soridormi.blink_eyes",
               "capability_version": "1", "args": {}}
    contract = {"capability_id": request["capability_id"], "capability_version": "1",
                "input_schema": {"type": "object", "properties": {
                    "count": {"type": "integer", "default": 2}}}}
    contracts = {"blink": contract}
    if case == "missing_contract":
        contracts.clear()
    elif case == "other_request":
        contracts = {"other": contract}
    elif case == "other_capability":
        contract["capability_id"] = "soridormi.nod_yes"
    elif case == "other_version":
        contract["capability_version"] = "old"
    elif case == "missing_version":
        request["capability_version"] = None
    elif case == "required":
        contract["input_schema"]["required"] = ["count"]
    elif case == "no_default":
        del contract["input_schema"]["properties"]["count"]["default"]
    elif case.startswith("explicit"):
        request["args"] = dict(expected_args)
    response = InteractionResponse(capabilities=[request])
    summary = {"interaction_response": response.model_dump(mode="json"),
               "capability_contracts": contracts}
    original = copy.deepcopy(summary)
    errors = validate_contract(
        interpretation={}, response=response, expected_capabilities=[request["capability_id"]],
        expect_no_capabilities=False, expected_args=[(0, "count", 2)], arg_tolerance=1e-6,
        capability_contracts=contracts,
    )
    assert bool(errors) == (case != "matching")
    assert collect_observations(summary)[0]["args"] == expected_args
    assert summary == original


@pytest.mark.parametrize("field", ["capability_id", "capability_version"])
def test_mismatched_receipt_cannot_qualify_an_omitted_default(field):
    request = {"request_id": "blink", "capability_id": "soridormi.blink_eyes",
               "capability_version": "1", "args": {}}
    summary = {
        "interaction_response": {"capabilities": [request]},
        "capability_contracts": {"blink": {
            "capability_id": request["capability_id"], "capability_version": "1",
            "input_schema": {"properties": {"count": {"default": 2}}},
        }},
        "execution": {"results": [{**request, field: "mismatch", "status": "completed"}]},
    }
    assert collect_observations(summary)[0]["args"] == {}


class OutcomeObservationTests(unittest.TestCase):
    def test_omitted_arguments_use_only_retained_matching_optional_defaults(self) -> None:
        for emitted, version, required, expected in (
            ({}, "1", [], {"count": 2}),
            ({"count": 1}, "1", [], {"count": 1}),
            ({}, "stale", [], {}),
            ({}, "1", ["count"], {}),
        ):
            with self.subTest(emitted=emitted, version=version, required=required):
                summary = {
                    "interaction_response": {"capabilities": [{
                        "request_id": "blink", "capability_id": "soridormi.blink_eyes",
                        "capability_version": "1", "args": dict(emitted),
                    }]},
                    "capability_contracts": {"blink": {
                        "capability_id": "soridormi.blink_eyes", "capability_version": version,
                        "input_schema": {"type": "object", "required": required,
                                         "properties": {"count": {"type": "number", "default": 2}}},
                    }},
                    "execution": {"results": [{
                        "request_id": "blink", "capability_id": "soridormi.blink_eyes",
                        "capability_version": "1", "status": "completed",
                    }]},
                }
                self.assertEqual(collect_observations(summary)[0]["args"], expected)
                self.assertEqual(summary["interaction_response"]["capabilities"][0]["args"], emitted)
        summary.pop("capability_contracts")
        self.assertEqual(collect_observations(summary)[0]["args"], {})

    def test_overlap_requires_correlated_completed_execution_intervals(self) -> None:
        for start, finish, status, version, expected in (
            ("2026-09-22T14:15:03Z", "2026-09-22T14:15:04Z", "completed", "1", True),
            ("2026-09-22T22:15:03+08:00", "2026-09-22T22:15:04+08:00", "completed", "1", True),
            ("2026-09-22T14:15:05.799822Z", "2026-09-22T14:15:06.674391Z", "completed", "1", False),
            ("2026-09-22T14:15:05.799664Z", "2026-09-22T14:15:06Z", "completed", "1", False),
            (None, None, "completed", "1", False),
            ("2026-09-22T14:15:03", "2026-09-22T14:15:04", "completed", "1", False),
            ("invalid", "invalid", "completed", "1", False),
            ("2026-09-22T14:15:04Z", "2026-09-22T14:15:03Z", "completed", "1", False),
            ("2026-09-22T14:15:03Z", "2026-09-22T14:15:04Z", "failed", "1", False),
            ("2026-09-22T14:15:03Z", "2026-09-22T14:15:04Z", "completed", "stale", False),
        ):
            with self.subTest(start=start, finish=finish, status=status, version=version):
                summary = {
                    "interaction_response": {"capabilities": [
                        {"request_id": "gaze", "capability_id": "soridormi.look_at_person", "capability_version": "1", "args": {"duration_s": 3}},
                        {"request_id": "blink", "capability_id": "soridormi.blink_eyes", "capability_version": "1", "args": {"count": 2}},
                    ]},
                    "execution": {"results": [
                        {"request_id": "gaze", "capability_id": "soridormi.look_at_person", "capability_version": "1", "status": "completed",
                         "started_at": "2026-09-22T14:15:02.537304Z", "finished_at": "2026-09-22T14:15:05.799664Z"},
                        {"request_id": "blink", "capability_id": "soridormi.blink_eyes", "capability_version": version, "status": status,
                         "started_at": start, "finished_at": finish},
                    ]},
                }
                observations = collect_observations(summary)
                errors = validate_expected_observations(observations, [{
                    "type": "social_attention.gaze", "status": "completed", "args": {"duration_s": 3},
                    "overlaps": {"type": "social_attention.blink", "status": "completed", "args": {"count": 2}},
                }])
                self.assertEqual(not errors, expected)

    def test_overlap_cannot_match_the_same_execution_twice(self) -> None:
        observation = {"type": "gesture", "status": "completed", "request_id": "one",
                       "started_at": "2026-09-22T14:15:03Z", "finished_at": "2026-09-22T14:15:04Z"}
        self.assertTrue(validate_expected_observations([observation], [{"type": "gesture", "overlaps": {"type": "gesture"}}]))

    def _summary(self) -> dict:
        return {
            "interaction_response": {
                "capabilities": [
                    {
                        "request_id": "req-blink",
                        "capability_id": "soridormi.blink_eyes",
                        "args": {"count": 2, "open_duration_s": 0.18},
                        "metadata": {
                            "source_goal_ids": ["goal-blink"],
                            "source": "goal_driven_canonical_plan",
                        },
                    },
                    {
                        "request_id": "req-attention",
                        "capability_id": "soridormi.look_at_person",
                        "args": {"target_ref": "current_speaker", "duration_s": 2.0},
                        "metadata": {
                            "auxiliary_plan_activity": True,
                            "behavior_domain": "social_attention",
                        },
                    },
                ],
                "speech": [
                    {
                        "id": "speech-1",
                        "text": "I am listening.",
                        "metadata": {"phase": "final"},
                    }
                ],
            },
            "execution": {
                "results": [
                    {"request_id": "req-blink", "status": "completed"},
                    {"request_id": "req-attention", "status": "completed"},
                    {"request_id": "speech-1", "status": "completed"},
                ]
            },
            "cognitive_runtime": {},
        }

    def test_turn_observation_retains_count_independently_of_duration(self) -> None:
        summary = {
            "interaction_response": {"capabilities": [{
                "request_id": "turn", "capability_id": "soridormi.turn_in_place",
                "args": {"count": 2, "duration_s": 1.0, "direction": "right", "turn_rate_radps": 0.12},
            }]},
            "execution": {"results": [{"request_id": "turn", "status": "completed"}]},
        }
        observations = collect_observations(summary)
        self.assertEqual(observations[0]["args"]["count"], 2)
        self.assertEqual(validate_expected_observations(observations, [
            {"type": "locomotion.turn", "args": {"count": 2, "duration_s": 1.0}},
        ]), [])
        self.assertTrue(validate_expected_observations(observations, [
            {"type": "locomotion.turn", "args": {"count": 1}},
        ]))

    def test_turn_observation_preserves_semantic_direction_and_completion(self) -> None:
        for direction in ("left", "right", None):
            for status in ("completed", "failed"):
                with self.subTest(direction=direction, status=status):
                    args = {"turn_rate_radps": 0.01}
                    if direction is not None:
                        args["direction"] = direction
                    summary = {
                        "interaction_response": {"capabilities": [{
                            "request_id": "turn", "capability_id": "soridormi.turn_in_place",
                            "args": dict(args),
                        }]},
                        "execution": {"results": [{"request_id": "turn", "status": status}]},
                    }
                    observations = collect_observations(summary)
                    self.assertEqual(observations[0]["args"], args)
                    self.assertEqual(summary["interaction_response"]["capabilities"][0]["args"], args)
                    errors = validate_expected_observations(observations, [{
                        "type": "locomotion.turn", "status": "completed",
                        "args": {"direction": "left"},
                    }])
                    self.assertEqual(not errors, direction == "left" and status == "completed")

    def test_normalizes_capabilities_into_user_observable_events(self) -> None:
        observations = collect_observations(self._summary())

        self.assertEqual(observations[0]["type"], "social_attention.blink")
        self.assertEqual(
            observations[0]["args"],
            {"count": 2, "open_duration_s": 0.18},
        )
        self.assertEqual(observations[0]["interaction_role"], "explicit_user_goal")
        self.assertEqual(observations[1]["type"], "social_attention.gaze")
        self.assertEqual(observations[1]["interaction_role"], "auxiliary_expression")
        self.assertTrue(any(item["type"] == "speech.output" for item in observations))

    def test_expected_observations_are_skill_id_independent(self) -> None:
        observations = collect_observations(self._summary())
        errors = validate_expected_observations(
            observations,
            [
                {"type": "social_attention.blink", "args": {"count": 2}},
                {"type": "speech.output"},
            ],
            sequence=["social_attention.blink", "speech.output"],
        )

        self.assertEqual(errors, [])

    def test_external_capability_completion_is_observable_evidence(self) -> None:
        summary = {
            "interaction_response": {
                "capabilities": [
                    {
                        "request_id": "req-weather",
                        "capability_id": "chromie.weather.lookup",
                        "args": {
                            "location": "重庆",
                            "date": "today",
                            "period": "morning",
                        },
                        "metadata": {"source_goal_ids": ["goal-weather"]},
                    }
                ],
                "speech": [],
            },
            "execution": {
                "results": [
                    {"request_id": "req-weather", "status": "completed"}
                ]
            },
        }

        observations = collect_observations(summary)

        self.assertEqual(len(observations), 1)
        self.assertEqual(
            observations[0]["type"],
            "capability.chromie.weather.lookup",
        )
        self.assertEqual(observations[0]["status"], "completed")
        self.assertEqual(observations[0]["args"]["period"], "morning")

    def test_argument_ranges_capture_direction_without_freezing_safe_defaults(self) -> None:
        observations = [
            {
                "type": "locomotion.turn",
                "args": {"yaw_radps": 0.15, "duration_s": 2.0},
            }
        ]

        errors = validate_expected_observations(
            observations,
            [
                {
                    "type": "locomotion.turn",
                    "arg_ranges": {"yaw_radps": {"min": 0.000001}},
                }
            ],
        )

        self.assertEqual(errors, [])
        wrong_direction = validate_expected_observations(
            [
                {
                    "type": "locomotion.turn",
                    "args": {"yaw_radps": -0.15},
                }
            ],
            [
                {
                    "type": "locomotion.turn",
                    "arg_ranges": {"yaw_radps": {"min": 0.000001}},
                }
            ],
        )
        self.assertTrue(any("locomotion.turn" in item for item in wrong_direction))

    def test_sequence_uses_execution_receipts_not_plan_order(self) -> None:
        summary = self._summary()
        summary["execution"]["results"] = [
            {"request_id": "req-attention", "status": "completed"},
            {"request_id": "req-blink", "status": "completed"},
            {"request_id": "speech-1", "status": "completed"},
        ]

        observations = collect_observations(summary)
        actual_types = [item["type"] for item in observations]

        self.assertEqual(actual_types[:2], ["social_attention.gaze", "social_attention.blink"])
        errors = validate_expected_observations(
            observations,
            [],
            sequence=["social_attention.blink", "social_attention.gaze"],
        )
        self.assertTrue(any("order mismatch" in error for error in errors))

    def test_llm_integrity_gate_detects_timeout_and_truncation(self) -> None:
        summary = self._summary()
        summary["session_state"] = {
            "workflow_events": [
                {
                    "event": "llm_output_truncated",
                    "message": "done_reason=length",
                    "stage": "planner_communicative_activity_validation",
                }
            ]
        }
        summary["cognitive_runtime"]["metadata"] = {
            "stage_diagnostics": [
                {
                    "stage": "fast_planner",
                    "failure_class": "timeout",
                    "failure_domain": "llm_transport",
                }
            ]
        }

        violations = collect_llm_integrity_violations(summary)

        events = {item["event"] for item in violations}
        self.assertIn("llm_output_truncated", events)
        self.assertIn("timeout", events)

    def test_contract_failure_without_truncation_is_diagnostic_not_integrity_failure(self) -> None:
        summary = self._summary()
        summary["cognitive_runtime"]["metadata"] = {
            "stage_diagnostics": [
                {
                    "stage": "fast_planner",
                    "failure_class": "structured_output_validation",
                    "failure_domain": "model_contract",
                }
            ]
        }

        self.assertEqual(collect_llm_integrity_violations(summary), [])

    def test_completed_detached_tts_is_observed_from_host_workflow(self) -> None:
        summary = {"interaction_response": {"capabilities": [], "speech": []}}
        summary["session_state"] = {
            "workflow_events": [
                {
                    "event": "tts_schedule",
                    "elapsed_ms": 1200.0,
                    "message": "tts_schedule: order=0 chars=16 text='I blinked twice!'",
                },
                {
                    "event": "playback_end",
                    "elapsed_ms": 2400.0,
                    "message": "playback_end: order=0 played_tts=1",
                },
            ]
        }

        self.assertEqual(
            collect_observations(summary),
            [
                {
                    "sequence": 0,
                    "type": "speech.output",
                    "domain": "speech",
                    "status": "completed",
                    "interaction_role": "task_response",
                    "text": "I blinked twice!",
                    "metadata": {
                        "source": "session_tts_playback",
                        "tts_order": 0,
                        "workflow_event_index": 0,
                        "elapsed_ms": 2400.0,
                    },
                    "planned_sequence": 0,
                }
            ],
        )

    def test_tts_chunks_count_as_one_model_authored_speech_activity(self) -> None:
        summary = self._summary()
        summary["interaction_response"]["capabilities"] = []
        summary["interaction_response"]["speech"][0]["text"] = (
            "Why don't scientists trust atoms? Because they make up everything!"
        )
        summary["execution"]["results"] = []
        summary["session_state"] = {
            "workflow_events": [
                {
                    "event": "tts_schedule",
                    "elapsed_ms": 1000.0,
                    "message": (
                        "tts_schedule: order=0 "
                        'text="Why don\'t scientists trust atoms?"'
                    ),
                },
                {
                    "event": "tts_schedule",
                    "elapsed_ms": 1001.0,
                    "message": (
                        "tts_schedule: order=1 "
                        "text='Because they make up everything!'"
                    ),
                },
                {
                    "event": "playback_end",
                    "message": "playback_end: order=0 played_tts=1",
                },
                {
                    "event": "playback_end",
                    "message": "playback_end: order=1 played_tts=2",
                },
            ]
        }

        observations = collect_observations(summary)

        self.assertEqual(len(observations), 1)
        self.assertEqual(observations[0]["type"], "speech.output")
        self.assertEqual(observations[0]["status"], "completed")
        self.assertEqual(
            observations[0]["text"],
            "Why don't scientists trust atoms? Because they make up everything!",
        )

    def test_played_speech_differing_only_by_whitespace_is_one_utterance(self) -> None:
        summary = self._summary()
        summary["interaction_response"]["capabilities"] = []
        summary["interaction_response"]["speech"][0]["text"] = "我今天过得挺开心的！你呢？"
        summary["execution"]["results"] = []
        summary["session_state"] = {
            "workflow_events": [
                {
                    "event": "tts_schedule",
                    "elapsed_ms": 1000.0,
                    "message": "tts_schedule: order=0 text='我今天过得挺开心的！ 你呢？'",
                },
                {"event": "playback_end", "message": "playback_end: order=0 played_tts=1"},
            ]
        }

        observations = collect_observations(summary)

        self.assertEqual([item["text"] for item in observations], ["我今天过得挺开心的！你呢？"])
        self.assertEqual(observations[0]["status"], "completed")

    def test_delivered_speech_before_capability_receipt_keeps_actual_chronology(self) -> None:
        summary = self._summary()
        summary["interaction_response"]["capabilities"] = [
            {
                "request_id": "req-weather",
                "capability_id": "chromie.weather.lookup",
                "args": {"location": "重庆"},
                "metadata": {"source_goal_ids": ["goal-weather"]},
            }
        ]
        summary["interaction_response"]["speech"] = []
        summary["execution"]["results"] = [
            {"request_id": "req-weather", "status": "completed"}
        ]
        summary["timings_ms"] = {"agent_ms": 74000.0}
        summary["session_state"] = {
            "workflow_events": [
                {
                    "event": "tts_schedule",
                    "elapsed_ms": 5300.0,
                    "message": "tts_schedule: order=0 text='I checked: rain is certain.'",
                },
                {
                    "event": "playback_end",
                    "elapsed_ms": 10500.0,
                    "message": "playback_end: order=0 played_tts=1",
                },
            ]
        }

        observations = collect_observations(summary)

        self.assertEqual(
            [item["type"] for item in observations],
            ["speech.output", "capability.chromie.weather.lookup"],
        )

    def test_unplayed_response_has_no_delivery_evidence(self) -> None:
        text = "Goal-driven runtime did not produce an executable interaction."
        summary = {"interaction_response": {"speech": [{"id": "notice", "text": text}]}}
        self.assertEqual(collect_observations(summary)[0]["status"], "planned")
        summary["execution"] = {"results": [{"request_id": "notice", "status": "failed"}]}
        self.assertEqual(collect_observations(summary)[0]["status"], "planned")
        summary["execution"]["results"][0]["status"] = "completed"
        self.assertEqual(collect_observations(summary)[0]["status"], "completed")
        summary["session_state"] = {"scheduled_tts": 0, "played_tts": 0, "workflow_events": []}
        self.assertEqual(collect_observations(summary)[0]["status"], "planned")

    def test_scheduled_but_unplayed_tts_is_not_observed(self) -> None:
        summary = {"interaction_response": {"capabilities": [], "speech": []}}
        summary["session_state"] = {
            "workflow_events": [
                {
                    "event": "tts_schedule",
                    "message": "tts_schedule: order=0 text='not delivered'",
                }
            ]
        }

        self.assertEqual(collect_observations(summary), [])


if __name__ == "__main__":
    unittest.main()


@pytest.mark.parametrize('wave_start,expected', [
    (1, ['capability.soridormi.wave_hand', 'speech.output']),
    (4, ['capability.soridormi.wave_hand', 'speech.output']),
    (9, ['speech.output', 'capability.soridormi.wave_hand']),
])
def test_observation_order_uses_playback_onset_and_correlated_receipt(wave_start, expected):
    summary = {
        'interaction_response': {'capabilities': [{'request_id': 'wave', 'capability_id': 'soridormi.wave_hand',
                                                  'capability_version': '1', 'args': {}}], 'speech': []},
        'execution': {'results': [{'request_id': 'wave', 'capability_id': 'soridormi.wave_hand',
                                  'capability_version': '1', 'status': 'completed',
                                  'started_at': f'2026-11-11T00:00:0{wave_start}Z',
                                  'finished_at': f'2026-11-11T00:00:{wave_start + 1:02d}Z'}]},
        'timings_ms': {'agent_ms': 99000},
        'session_state': {'started_at_utc': '2026-11-11T00:00:00+00:00', 'workflow_events': [
            {'event': 'tts_schedule', 'elapsed_ms': 2000, 'message': "order=0 generation=0 text='A reply.'"},
            {'event': 'playback_start', 'elapsed_ms': 6000, 'message': 'order=0 generation=0'},
            {'event': 'playback_end', 'elapsed_ms': 8000, 'message': 'order=0'},
        ]},
    }
    assert [x['type'] for x in collect_observations(summary)] == expected


def test_reused_tts_order_does_not_deliver_a_later_unplayed_utterance():
    from scripts.outcome_observations import completed_tts_playback
    summary = {'session_state': {'workflow_events': [
        {'event': 'tts_schedule', 'elapsed_ms': 1, 'message': "order=0 generation=0 text='Acknowledged.'"},
        {'event': 'playback_start', 'elapsed_ms': 2, 'message': 'order=0 generation=0'},
        {'event': 'playback_end', 'elapsed_ms': 3, 'message': 'order=0'},
        {'event': 'tts_schedule', 'elapsed_ms': 4, 'message': "order=0 generation=0 text='Unplayed reply.'"},
    ]}}
    assert [x['text'] for x in completed_tts_playback(summary)] == ['Acknowledged.']


def test_one_played_chunk_does_not_prove_the_whole_speech_was_delivered():
    summary = {'interaction_response': {'speech': [{'id': 'reply', 'text': 'First. Second.'}]},
               'execution': {'results': [{'request_id': 'reply', 'capability_id': 'chromie.speak', 'status': 'completed'}]},
               'session_state': {'workflow_events': [
                   {'event': 'tts_schedule', 'elapsed_ms': 1, 'message': "order=0 text='First.'"},
                   {'event': 'playback_start', 'elapsed_ms': 2, 'message': 'order=0'},
                   {'event': 'playback_end', 'elapsed_ms': 3, 'message': 'order=0'},
                   {'event': 'tts_schedule', 'elapsed_ms': 4, 'message': "order=1 text='Second.'"},
               ]}}
    observations = collect_observations(summary)
    assert not any(x.get('text') == 'First. Second.' and x['status'] == 'completed' for x in observations)
    assert any(x.get('text') == 'First.' and x['status'] == 'completed' for x in observations)


@pytest.mark.parametrize('event', ['playback_stream_incomplete', 'playback_aborted_by_interrupt', 'playback_skip_empty'])
def test_failed_playback_cannot_be_proved_by_a_later_end_event(event):
    from scripts.outcome_observations import completed_tts_playback
    summary = {'session_state': {'workflow_events': [
        {'event': 'tts_schedule', 'elapsed_ms': 1, 'message': "order=0 generation=0 text='Incomplete.'"},
        {'event': 'playback_start', 'elapsed_ms': 2, 'message': 'order=0 generation=0'},
        {'event': event, 'elapsed_ms': 3, 'message': 'order=0 generation=0'},
        {'event': 'playback_end', 'elapsed_ms': 4, 'message': 'order=0'},
    ]}}
    assert completed_tts_playback(summary) == []


def test_identical_delivered_utterances_keep_their_separate_speech_metadata():
    events = []
    for start in (0, 10):
        events += [
            {'event': 'tts_schedule', 'elapsed_ms': start, 'message': "order=0 text='Same reply.'"},
            {'event': 'playback_start', 'elapsed_ms': start + 1, 'message': 'order=0'},
            {'event': 'playback_end', 'elapsed_ms': start + 2, 'message': 'order=0'},
        ]
    summary = {'interaction_response': {'speech': [
        {'id': 'first', 'text': 'Same reply.', 'metadata': {'act': 'first'}},
        {'id': 'second', 'text': 'Same reply.', 'metadata': {'act': 'second'}},
    ]}, 'session_state': {'workflow_events': events}}
    observed = collect_observations(summary)
    assert [(x['status'], x['metadata']) for x in observed] == [
        ('completed', {'act': 'first'}), ('completed', {'act': 'second'})]


@pytest.mark.parametrize("start,end,expected", [
    (1, 2, "after"),     # The acknowledgment alone preceded the action.
    (2, 4, "overlaps"),  # Only the setup overlaps.
    (4, 5, None),        # The action fits entirely in a pause.
    (5, 6, "overlaps"),  # The punchline is still playing.
    (6, 7, "before"),    # The entire reply finished at action start.
])
def test_action_timing_uses_the_played_chunks_of_the_requested_reply(start, end, expected):
    events = []
    for order, (text, onset, finish) in enumerate([
        ("One moment.", 0, 1), ("Setup.", 3, 4), ("Punchline!", 5, 6), ("Finished.", 7, 8),
    ]):
        events.extend([
            {"event": "tts_schedule", "message": f"order={order} text={text!r}"},
            {"event": "playback_start", "message": f"order={order}", "elapsed_ms": onset * 1000},
            {"event": "playback_end", "message": f"order={order}", "elapsed_ms": finish * 1000},
        ])
    motion = {"capability_id": "test.motion", "capability_version": "1", "request_id": "motion"}
    summary = {
        "session_state": {"started_at_utc": "2026-11-11T00:00:00Z", "workflow_events": events},
        "interaction_response": {"capabilities": [motion], "speech": [
            {"id": "ack", "text": "One moment.", "metadata": {"speech_act": "acknowledge"}},
            {"id": "reply", "text": "Setup. Punchline!",
             "metadata": {"speech_act": "respond", "addressed_need_ids": ["need:reply"]}},
        ]},
        "execution": {"results": [{**motion, "status": "completed",
                                   "started_at": f"2026-11-11T00:00:0{start}Z",
                                   "finished_at": f"2026-11-11T00:00:0{end}Z"}]},
    }
    for relation in ("before", "after", "overlaps"):
        check = [{"type": "capability.test.motion", "task_speech_timing": relation}]
        assert bool(validate_expected_observations(collect_observations(summary), check)) == (relation != expected)
    for event in ("playback_start", "playback_end"):
        summary["session_state"]["workflow_events"] = [
            item for item in events if not (item["event"] == event and item["message"] == "order=2")
        ]
        for relation in ("before", "after", "overlaps"):
            check = [{"type": "capability.test.motion", "task_speech_timing": relation}]
            assert validate_expected_observations(collect_observations(summary), check)
