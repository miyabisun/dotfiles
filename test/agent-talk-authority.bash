#!/usr/bin/env bash
# Contract: agent-talk exec-policy allows only the installed permission
# notifier at its absolute path, rejects raw broker/tmux commands or shell
# wrappers, and keeps retired agent-talk lifecycle hooks out of hooks.json.
# shellcheck disable=SC2016
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
codex_rules_template="$repo_root/agent/codex/rules/agent-talk.rules"
runtime_installer="$repo_root/agent/common/bin/install-agent-runtime"
test_root="$(mktemp -d)"
trap 'rm -rf "$test_root"' EXIT
codex_rules="$test_root/agent-talk.rules"
notifier_command="$HOME/.local/bin/notify-file-permission.sh"
sed \
  -e "s|@NOTIFY_FILE_PERMISSION@|$notifier_command|g" \
  "$codex_rules_template" >"$codex_rules"

assert_contains() {
  local file="$1"
  local text="$2"
  grep -Fq -- "$text" "$file" || {
    printf 'missing contract in %s: %s\n' "$file" "$text" >&2
    return 1
  }
}

assert_absent() {
  local file="$1"
  local text="$2"
  if grep -Fq -- "$text" "$file"; then
    printf 'retired contract still present in %s: %s\n' "$file" "$text" >&2
    return 1
  fi
}

if jq -e '.. | strings | select(test("agent-talk.*(register|unregister|busy|turn-end)|register-agent-talk|unregister-agent-talk|agent-talk-busy"))' \
  "$repo_root/agent/codex/hooks.json" >/dev/null; then
  echo "retired agent-talk lifecycle hook remains wired in hooks.json" >&2
  exit 1
fi
assert_absent "$repo_root/agent/common/bin/emit-turn-end.sh" 'turn-end'
assert_absent "$repo_root/agent/common/bin/emit-turn-end.sh" 'current/agent-talk'

test -f "$codex_rules"
assert_contains "$codex_rules_template" 'pattern = ["@NOTIFY_FILE_PERMISSION@"]'
assert_absent "$codex_rules_template" '@AGENT_TALK_PEER@'
assert_absent "$codex_rules" 'pattern = ["agent-talk"]'

result="$(codex execpolicy check --rules "$codex_rules" \
  "$notifier_command" codex 2>/dev/null)"
python3 - "$result" <<'PY'
import json
import sys

if json.loads(sys.argv[1]).get("decision") != "allow":
    raise SystemExit("permission notifier must be allowed")
PY

for unsafe_command in \
  "$HOME/.local/bin/agent-talk-peer send %24 --no-reply -- done" \
  'agent-talk-peer who' \
  'notify-file-permission.sh codex' \
  'agent-talk who' \
  'agent-talk read 619' \
  'agent-talk reply 619' \
  'agent-talk send %24 -- body' \
  'agent-talk send %24 --skill deliver -- body' \
  'agent-talk send %24 --from mobile -- body' \
  'tmux send-keys -t %24 unsafe'; do
  read -r -a command_parts <<<"$unsafe_command"
  result="$(codex execpolicy check --rules "$codex_rules" \
    "${command_parts[@]}" 2>/dev/null)"
  python3 - "$unsafe_command" "$result" <<'PY'
import json
import sys

command, raw = sys.argv[1:]
if json.loads(raw).get("decision") == "allow":
    raise SystemExit(f"unsafe command must not be allowed: {command}")
PY
done

for denied_command in register gc update run; do
  result="$(codex execpolicy check --rules "$codex_rules" \
    agent-talk "$denied_command" placeholder 2>/dev/null)"
  python3 - "$denied_command" "$result" <<'PY'
import json
import sys

command_name, raw = sys.argv[1:]
if json.loads(raw).get("decision") == "allow":
    raise SystemExit(f"agent-talk {command_name} must not be broadly allowed")
PY
done

# Shell wrappers and pipelines stay outside the narrow notification allow rules.
for wrapped_command in \
  "$notifier_command codex" \
  "$notifier_command codex | grep settings"; do
  result="$(codex execpolicy check --rules "$codex_rules" \
    bash -lc "$wrapped_command" 2>/dev/null)"
  python3 - "$result" <<'PY'
import json
import sys

if json.loads(sys.argv[1]).get("decision") == "allow":
    raise SystemExit("shell-wrapped agent-talk must stay outside the narrow allow")
PY
done

assert_contains "$runtime_installer" '@NOTIFY_FILE_PERMISSION@'
assert_contains "$runtime_installer" 'agent/common/bin/notify-file-permission.sh'
assert_contains "$runtime_installer" 'if [[ -L "$RUNTIME_TARGET" ]]'
assert_contains "$runtime_installer" 'rm -f "$RUNTIME_BIN/agent-talk-peer"'
assert_absent "$runtime_installer" 'agent/common/bin/agent-talk-peer'
assert_absent "$runtime_installer" 'link "agent/codex/rules/agent-talk.rules"'

echo 'agent-talk authority contract test: pass'
