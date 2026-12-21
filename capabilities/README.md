# External Capability Manifests

This directory contains trusted capability snapshots and owner-editable catalog
policy inputs consumed by `chromie-agent`. Docker mounts it read-only at
`/app/capabilities`.

The manifests are policy inputs, not informal tool descriptions. They define
agent identities, tool schemas, side-effect classes, confirmation requirements,
safety monitors, fallbacks, parallelism policy, and transport metadata used by
Planner-authored WorkDAG validation and deterministic DAGEngine execution.

## Live skill contracts

Soridormi owns each named action, its parameter types, preconditions,
speed adjustments and safety limits. The live catalog carries declared
constraints, completion evidence, scheduling and usage limits to the Planner.
Social Cognition receives the full descriptions and constraints only for
eligible auxiliary expressions. The Host publishes the available social
attention offer with its own duration and idle limits. Neither surface
grants permission to act or proves execution. The Runtime enforces safety.

Local weather metadata distinguishes current readings, daily fields and
day-part forecasts. A missing measurement gives no observation. The
Planner establishes the answer Need, Social Cognition authors wording
and the Host verifies playback.

## Soridormi snapshot

[`soridormi.json`](soridormi.json) is generated from Soridormi's authoritative
capability export and then materialized with Chromie's MCP Streamable HTTP
transport placeholder. The manifest owns the current Agent/tool records; the
static capability audit below derives their counts from that file. Its `metadata.upstream_commit` records generation provenance
for evidence checks; it is not a compatibility pin for normal paired Chromie/Soridormi development.

Do not hand-edit exported tools, schemas, or safety policy. Refresh the source
export and rematerialize the file instead.

Chromie adds one fail-closed visibility overlay while materializing the export:
provider compatibility tools whose input schema exposes a raw planar
`commands[]` controller vector (`vx`, `vy`, and `yaw`) are retained for trusted
runtime and acceptance use but forced to `llm_visible=false`. The static
capability audit rejects a checked-in manifest that exposes such an array to a
language model. Normal embodied planning must use named skills or structured
Soridormi task goals instead of controller recipes.

Live Soridormi named skills may also declare provider-neutral
`metadata.semantic_scope` and `metadata.resource_contract`. Chromie preserves
those declarations when importing the live catalog. A complete physical-resource
capability such as `acquire_and_deliver_resource` remains absent until Soridormi
actually advertises it; Chromie must not hand-add it to the checked-in snapshot
or infer it from walking or grasping primitives. See
[`Resource Acquisition and Delivery`](../docs/RESOURCE_ACQUISITION_AND_DELIVERY.md).

Live named-skill arguments describe targets in the agreed
[body target format](../docs/EXECUTION_LANES_AND_COORDINATION.md#body-target-descriptions):
person by referent (`"requester"` for the current speaker), object by description,
place by cited name. Soridormi resolves the physical target from its perception and
reports a typed non-completion when it cannot find it. The import hides body-frame
look offsets (`target_yaw_rad`, `target_pitch_rad`) from Chromie's catalog, and the
adapter refuses a request that carries them.

Confirmation is mode-dependent, and Chromie enforces it from Soridormi's live
per-skill and per-plan flags, not from the static `required_in_modes` and
`skippable_in_modes` lists. In `sim`, Soridormi's live catalog and freshly
created plans report `requires_confirmation=false` for supported skills; in
every other mode they report `true` (the simulation-only resource skills are not
offered outside `sim`). Chromie waives the transport-level execute-tool gate
(`trusted_preflight_authorized`) only when the live definition, the committed
request and the fresh plan all say `false`; otherwise execution needs a
confirmed `chromie.ask_confirmation`. Stop, cancel and emergency stop never need
confirmation.

The Soridormi task surface includes retry and monitoring contracts used by Chromie's
WorkDAG/DAGEngine execution boundary:

- `client_task_ref` lets Chromie retry `soridormi.task.submit` without creating
  duplicate Soridormi task records.
- `idempotent_replay` marks duplicate submits that return the original task.
- `soridormi.task.events` returns `soridormi.task_events.v1` with
  `latest_sequence`, `next_after_sequence`, `terminal`, `deadline_at`,
  `expired`, and `poll_recommendation`.

## Refresh from a Soridormi checkout

From the Chromie repository root, with Soridormi checked out at
`../soridormi`:

```bash
PYTHONPATH=../soridormi/src \
python -m soridormi_runtime.mcp.export_capabilities \
  --mode sim > /tmp/soridormi-export.json

PYTHONPATH=agent python -m app.materialize_soridormi_manifest \
  /tmp/soridormi-export.json \
  capabilities/soridormi.json \
  --upstream-commit "$(git -C ../soridormi rev-parse HEAD)"
```

Review the resulting diff, run the capability and contract tests, and record the
compatible Soridormi revision in release notes.

## Configure the Agent

```env
AGENT_CAPABILITY_MANIFESTS=/app/capabilities/soridormi.json
SORIDORMI_MCP_URL=http://host.docker.internal:8000/mcp
```

`${SORIDORMI_MCP_URL}` is resolved when the Agent loads the manifest. An unset
required variable fails startup rather than leaving a partially configured
registry.

Multiple manifest paths or directories may be separated by commas. Duplicate
agent or tool identifiers fail registry construction.

## Adding new Agent/tool capabilities

Use [`../docs/ADDING_AGENT_CAPABILITIES.md`](../docs/ADDING_AGENT_CAPABILITIES.md)
when adding a new Chromie-side Agent or read-only tool such as weather lookup.
The capability must be exposed through the Agent catalog and prompt-tier policy
before User Meaning Interpretation and downstream planning can reliably ground natural language to it.

## Selective ecosystem alignment

Chromie implements a separate owner-approved **Agent Skill** library with
read-only discovery and disclosure; see
[`docs/AGENT_SKILLS_ARCHITECTURE.md`](../docs/AGENT_SKILLS_ARCHITECTURE.md).
Agent Skills may use prose-oriented formats such as `SKILL.md`, but they are
passive LLM task methods stored outside this executable capability directory.
They cannot register a capability, provider, permission, or confirmation
exemption.

The existing typed manifest, live provider schema, `CapabilityDefinitionRegistry`, Trusted
Capability Runtime (`CapabilityRuntime`), and Soridormi validation remain the only
execution-authoritative path. Live Chromie contracts use canonical
`CapabilityRequest`, `CapabilityResult`, and `capability_id`; retired executable
`Skill*` names and `skill_id` aliases are not compatibility surfaces. Provider-local
Soridormi wire `skill_id` is translated by its adapter. Do not add a second execution
registry, script entrypoint, automatic provider-registration hook, or install mechanism. The implemented Agent Skill
registry is a read-only cognitive-content index with no execution authority.

## Prompt-tier preset

[`prompt_tiers.json`](prompt_tiers.json) is the owner-editable initial
common/rare prompt-tier preset. This is where daily/common Capabilities belong; do
not add a Python Capability list for that purpose. The Agent loads it with
`AGENT_CAPABILITY_PROMPT_TIER_PRESET`, and Docker Compose defaults that path to
`/app/capabilities/prompt_tiers.json`.

Experience-derived overlays are separate and mutable. They can be generated
under `.chromie/experience/` and loaded with
`AGENT_CAPABILITY_PROMPT_TIER_OVERRIDES`. The safety locker still wins after
both files are merged.

## Audit the capability contract

Run the static, read-only manifest audit from the repository root:

```bash
python -m tools.chromie_cli capability check
```

The command validates manifest provenance, semantic versions, transport
metadata, schema roots, side-effect declarations, safety classes, confirmation
and monitoring policy, forbidden low-level fields, and duplicate identities. It
does not register tools, import provider implementations, or execute capability
content.

When the configured MCP provider is already running, compare its advertised
`tools/list` schemas with the same checked-in manifest:

```bash
python -m tools.chromie_cli capability check --live --timeout-s 10
```

The live audit fails when a declared tool is missing or its advertised input
schema is weaker than the manifest. Provider tools absent from the manifest are
reported as drift warnings because they are not part of Chromie's registered
execution contract. Connection failures, static failures, and skipped live
checks have separate machine-readable reason codes.

The lower-level Agent-container probe remains available when debugging the exact
deployed MCP SDK environment:

```bash
./scripts/build_runtime_env.sh
docker compose --env-file .env.runtime up -d chromie-agent
docker compose --env-file .env.runtime exec -T \
  -e SORIDORMI_MCP_URL=http://host.docker.internal:8000/mcp \
  chromie-agent \
  python -m app.probe_capabilities \
  --manifest /app/capabilities/soridormi.json
```

Safe acceptance commands are documented in
[`../docs/ACCEPTANCE.md`](../docs/ACCEPTANCE.md).

## Two registries with different purposes

Chromie currently has two related but distinct capability views:

1. The Agent capability registry is a startup-loaded, static manifest view used
   to validate Planner-authored WorkDAG nodes, enforce DAGEngine execution policy, and
   invoke qualified provider operations. The registry does not plan DAG topology.
2. The Host `CapabilityDefinitionRegistry` is a runtime catalog of trusted named Capabilities
   used by `InteractionResponse` and the host Trusted Capability Runtime.

They share the principle that the model selects validated named capabilities,
not raw motor or joint commands, but they are not the same in-memory object.
The native structured Agent path now emits Trusted Capability Runtime requests
directly, while the host registry remains the final provider and execution
authority.
Future catalog-alignment work must not bypass either policy layer.
## Soridormi embodied concurrency metadata

Live `soridormi.skill.list` entries publish a canonical nested `concurrency`
object. It declares `ability_class`, `control_coupling`, exact
`write_resources`, optional locomotion envelopes, and safety-preemption policy.
Chromie preserves that object verbatim and exposes bounded flattened scheduling
fields only as a compatibility adapter. It never assigns physical semantics from
a skill name or user phrase.

Multiple exact Soridormi members selected for one parallel group are compiled
through `soridormi.activity.compile` and executed as one provider-local body
activity. The Cognitive Planner still selects every semantic capability; the
provider compiler only validates and composes physical execution. See
[Execution Lanes and Coordination](../docs/EXECUTION_LANES_AND_COORDINATION.md).
