#!/usr/bin/env bash
# Contract: Codex's turn-end hook announces an ordinary completion, stays silent
# for subagent threads, and fails open to the normal notice on unrecognizable
# payloads.
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
test_root="$(mktemp -d)"
trap 'rm -rf "$test_root"' EXIT

fake_home="$test_root/home"
fake_bin="$test_root/bin"
event_log="$test_root/events.log"
mkdir -p "$fake_home/.codex/sessions" "$fake_home/.local/bin" "$fake_bin"
ln -s "$repo_root/agent/codex/hooks/notify-turn-end.sh" \
  "$fake_home/.local/bin/notify-turn-end.sh"

cat >"$fake_bin/emitter" <<'EMITTER'
#!/usr/bin/env bash
printf '%s\n' "$*" >>"$TURN_END_TEST_LOG"
EMITTER
chmod +x "$fake_bin/emitter"

fail() {
  printf 'turn-end notify contract broken: %s\n' "$1" >&2
  printf 'events:\n%s\n' "$(cat "$event_log")" >&2
  exit 1
}

assert_silent() {
  [[ ! -s "$event_log" ]] || fail "$1"
}

assert_event() {
  [[ "$(cat "$event_log")" == "$1" ]] || fail "expected event: $1"
}

run_codex() {
  HOME="$fake_home" CODEX_HOME="$fake_home/.codex" \
    CODEX_NOTIFY_EMITTER="$fake_bin/emitter" TURN_END_TEST_LOG="$event_log" \
    bash "$fake_home/.local/bin/notify-turn-end.sh" "$1"
}

: >"$event_log"
run_codex '{"thread-id":"parent-final","last-assistant-message":"delivery complete"}'
assert_event 'codex success'

: >"$event_log"
mkdir -p "$fake_home/.codex/sessions/2026/08/15"
printf '%s\n' \
  '{"type":"session_meta","payload":{"source":{"subagent":{"thread_spawn":{"parent_thread_id":"parent"}}}}}' \
  >"$fake_home/.codex/sessions/2026/08/15/rollout-subagent-thread.jsonl"
run_codex '{"thread-id":"subagent-thread","last-assistant-message":"child complete"}'
assert_silent 'Codex subagent announced completion'

: >"$event_log"
run_codex 'not-json'
assert_event 'codex success'

echo 'turn-end notify hooks contract: ok'
