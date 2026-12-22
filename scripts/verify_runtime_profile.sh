#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

if [ ! -f .env.runtime ]; then
  echo "[profile-check][error] .env.runtime is missing." >&2
  exit 1
fi
if [ ! -f .chromie/runtime_profile.json ]; then
  echo "[profile-check][error] .chromie/runtime_profile.json is missing." >&2
  exit 1
fi

set -a
# shellcheck disable=SC1091
source .env.runtime
set +a

export TZ="${CHROMIE_HOST_TIMEZONE:-UTC}"

if [ -n "${CHROMIE_SERVICE_RUNTIME_OVERRIDE_FILE:-}" ]; then
  if [ ! -f "$CHROMIE_SERVICE_RUNTIME_OVERRIDE_FILE" ]; then
    echo "[profile-check][error] Service runtime override file not found: $CHROMIE_SERVICE_RUNTIME_OVERRIDE_FILE" >&2
    exit 1
  fi
  set -a
  # shellcheck disable=SC1090
  source "$CHROMIE_SERVICE_RUNTIME_OVERRIDE_FILE"
  set +a
fi

tts_backend="${CHROMIE_TTS_BACKEND:-cosyvoice3}"
tts_service=chromie-tts
# The default service's provider identity is overridable (docker-compose.yml
# forwards TTS_PROVIDER); compare against the value the containers were given.
tts_provider="${TTS_PROVIDER:-fun-cosyvoice3-0.5b}"
compose_args=(--env-file .env.runtime -f docker-compose.yml)
case "${tts_backend,,}" in
  cosyvoice|cosyvoice3)
    tts_backend=cosyvoice3
    ;;
  oute|outetts)
    tts_backend=oute
    tts_service=chromie-tts-oute
    tts_provider=oute
    compose_args+=(--profile tts-evaluation)
    ;;
  qwen|qwen3|qwen3-tts)
    tts_backend=qwen3
    tts_service=chromie-tts-qwen3
    tts_provider=qwen3-tts-0.6b-base
    compose_args+=(--profile tts-evaluation)
    ;;
  *)
    echo "[profile-check][error] Unsupported CHROMIE_TTS_BACKEND=${CHROMIE_TTS_BACKEND:-}" >&2
    exit 2
    ;;
esac

read_manifest_field() {
  python3 - "$1" <<'PY'
import json
import sys
from pathlib import Path
payload = json.loads(Path('.chromie/runtime_profile.json').read_text())
print(payload[sys.argv[1]])
PY
}

manifest_profile="$(read_manifest_field active_profile)"
manifest_fingerprint="$(read_manifest_field fingerprint)"
if [ "$manifest_profile" != "${CHROMIE_ACTIVE_PROFILE:-}" ]; then
  echo "[profile-check][error] Manifest profile '$manifest_profile' does not match .env.runtime '${CHROMIE_ACTIVE_PROFILE:-}'" >&2
  exit 1
fi
if [ "$manifest_fingerprint" != "${CHROMIE_RUNTIME_ENV_FINGERPRINT:-}" ]; then
  echo "[profile-check][error] Manifest fingerprint does not match .env.runtime." >&2
  exit 1
fi

services=(chromie-asr chromie-llm "$tts_service" chromie-agent)
declare -A service_env
for service in "${services[@]}"; do
  container_id="$(docker compose "${compose_args[@]}" ps -q "$service")"
  if [ -z "$container_id" ]; then
    echo "[profile-check][error] $service is not running." >&2
    exit 1
  fi
  service_env["$service"]="$(docker inspect "$container_id" --format '{{range .Config.Env}}{{println .}}{{end}}')"
done

value_from_dump() {
  local dump="$1" name="$2"
  printf '%s\n' "$dump" | awk -F= -v key="$name" '$1 == key {sub(/^[^=]*=/, ""); print; exit}'
}

failures=0
check_value() {
  local service="$1" name="$2" expected actual
  expected="${!name-}"
  actual="$(value_from_dump "${service_env[$service]}" "$name")"
  if [ "$actual" != "$expected" ]; then
    echo "[profile-check][error] $service $name mismatch: runtime='$expected' container='$actual'" >&2
    failures=$((failures + 1))
  fi
}

for service in "${services[@]}"; do
  check_value "$service" CHROMIE_ACTIVE_PROFILE
  check_value "$service" CHROMIE_RUNTIME_ENV_FINGERPRINT
  check_value "$service" TZ
  container_id="$(docker compose "${compose_args[@]}" ps -q "$service")"
  localtime_mount="$(docker inspect "$container_id" --format '{{range .Mounts}}{{if eq .Destination "/etc/localtime"}}{{println .Source}}{{end}}{{end}}')"
  if [ -z "$localtime_mount" ]; then
    echo "[profile-check][error] $service does not mount host /etc/localtime." >&2
    failures=$((failures + 1))
  fi
done

for name in \
  AGENT_MODEL \
  AGENT_COGNITIVE_GATEWAY_ATTENTION_MODEL \
  AGENT_USER_MEANING_INTERPRETER_MODEL \
  AGENT_GOAL_ASSOCIATION_MODEL \
  AGENT_PLANNER_MODEL \
  AGENT_DELIBERATIVE_MODEL; do
  check_value chromie-agent "$name"
done

check_value chromie-agent AGENT_INFERENCE_CONFIG
check_value chromie-agent AGENT_LLM_PROVIDER
if [ "${AGENT_LLM_PROVIDER:-ollama}" = "sglang" ]; then
  check_value chromie-agent AGENT_SGLANG_URL
elif [ "${AGENT_LLM_PROVIDER:-ollama}" = "ollama" ]; then
  check_value chromie-llm OLLAMA_CONTEXT_LENGTH
fi

for name in \
  OLLAMA_CONTEXT_LENGTH \
  OLLAMA_NUM_CTX \
  OLLAMA_NUM_PREDICT \
  AGENT_LLM_PROMPT_CHARS_PER_TOKEN_ESTIMATE \
  AGENT_LLM_CONTEXT_SAFETY_MARGIN_TOKENS \
  AGENT_COGNITIVE_GATEWAY_ATTENTION_NUM_CTX \
  AGENT_COGNITIVE_GATEWAY_ATTENTION_NUM_PREDICT \
  AGENT_USER_MEANING_INTERPRETER_LLM_NUM_CTX \
  AGENT_USER_MEANING_INTERPRETER_LLM_NUM_PREDICT \
  AGENT_GOAL_ASSOCIATION_NUM_CTX \
  AGENT_GOAL_ASSOCIATION_NUM_PREDICT \
  AGENT_PLANNER_NUM_CTX \
  AGENT_PLANNER_NUM_PREDICT \
  AGENT_DELIBERATIVE_NUM_CTX \
  AGENT_DELIBERATIVE_NUM_PREDICT; do
  check_value chromie-agent "$name"
done
check_value "$tts_service" TTS_CUDA_ARCH
actual_tts_provider="$(value_from_dump "${service_env[$tts_service]}" TTS_PROVIDER)"
if [ "$actual_tts_provider" != "$tts_provider" ]; then
  echo "[profile-check][error] $tts_service TTS_PROVIDER mismatch: expected='$tts_provider' container='$actual_tts_provider'" >&2
  failures=$((failures + 1))
fi

tts_container_id="$(docker compose "${compose_args[@]}" ps -q "$tts_service")"
tts_image_id="$(docker inspect "$tts_container_id" --format '{{.Image}}')"
built_cuda_arch="$(docker image inspect "$tts_image_id" --format '{{index .Config.Labels "org.chromie.tts-cuda-arch"}}')"
built_profile="$(docker image inspect "$tts_image_id" --format '{{index .Config.Labels "org.chromie.hardware-profile"}}')"
if [ "$built_cuda_arch" != "${TTS_CUDA_ARCH:-}" ]; then
  echo "[profile-check][error] $tts_service image CUDA arch '$built_cuda_arch' does not match detected profile arch '${TTS_CUDA_ARCH:-}'." >&2
  echo "[profile-check][hint] Rebuild with: BUILD=1 ./scripts/start_services.sh" >&2
  failures=$((failures + 1))
fi
if [ -z "$built_profile" ] || [ "$built_profile" = "unknown" ]; then
  echo "[profile-check][error] $tts_service image lacks an automatic-profile build label." >&2
  echo "[profile-check][hint] Rebuild with: BUILD=1 ./scripts/start_services.sh" >&2
  failures=$((failures + 1))
fi

# Environment fingerprints cannot establish that the image contains the current
# Agent endpoints, stream contracts, shared DTOs, or skill definitions.
agent_container_id="$(docker compose "${compose_args[@]}" ps -q chromie-agent)"
if ! python3 scripts/capture_runtime_identity.py --verify-agent-source "$agent_container_id"; then
  echo "[profile-check][hint] Stop the Host, then run ./scripts/compose.sh build chromie-agent and ./scripts/compose.sh up -d --no-deps --force-recreate chromie-agent" >&2
  failures=$((failures + 1))
fi

if [ "$failures" -ne 0 ]; then
  echo "[profile-check][error] Runtime containers or images do not match the profile or current Agent source." >&2
  exit 1
fi

echo "[profile-check] Auto-detected profile: ${CHROMIE_ACTIVE_PROFILE}"
echo "[profile-check] Runtime timezone: ${TZ}"
echo "[profile-check] Runtime fingerprint: ${CHROMIE_RUNTIME_ENV_FINGERPRINT}"
echo "[profile-check] TTS: backend=${tts_backend} service=${tts_service} provider=${tts_provider} built_profile=${built_profile} cuda_arch=${built_cuda_arch}"
if [ "${AGENT_LLM_PROVIDER:-ollama}" = "sglang" ]; then
  echo "[profile-check] Active SGLang model: ${AGENT_MODEL}"
elif [ "${AGENT_LLM_PROVIDER:-ollama}" = "basalt" ]; then
  echo "[profile-check] Active Basalt model: ${AGENT_MODEL}"
else
  echo "[profile-check] Active Ollama models: $(./scripts/list_runtime_ollama_models.sh | paste -sd, -)"
fi
if [ -n "${AGENT_INFERENCE_CONFIG:-}" ]; then
  docker exec "$agent_container_id" python -c '
from app.cognitive_core.user_meaning_interpreter.engine import user_meaning_interpreter as role
print(f"[profile-check] Primary interpretation: {role.primary.spec.backend.name} / {role.primary.model}")
print(f"[profile-check] Deep interpretation: {role.deeper.spec.backend.name} / {role.deeper.model}")
'
fi
echo "[profile-check] All container environments match .env.runtime; Agent packaged source matches this checkout."
