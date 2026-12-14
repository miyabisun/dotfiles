#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
test_root="$(mktemp -d)"
trap 'rm -r "$test_root"' EXIT
cmd_log="$test_root/cmd.log"

cat >"$test_root/tmux" <<'TMUX'
#!/usr/bin/env bash
set -euo pipefail
case "$1" in
  display-message) echo "$TEST_CURRENT" ;;
  list-sessions) printf '%s\n' "$TEST_SESSIONS" ;;
  switch-client) echo "tmux $*" >>"$TEST_LOG" ;;
  *) exit 90 ;;
esac
TMUX
chmod +x "$test_root/tmux"

run_cycle() {
  PATH="$test_root:$PATH" TEST_LOG="$cmd_log" \
    TEST_SESSIONS="${TEST_SESSIONS:-$'normal-two\n_internal\ncurrent\nnormal-one'}" \
    "$repo_root/config/tmux/bin/session-cycle" "$1"
}

# cycle next/previous: name order, skip _, wrap
: >"$cmd_log"
TEST_CURRENT=normal-one run_cycle next
grep -Fx 'tmux switch-client -t =normal-two' "$cmd_log" >/dev/null
: >"$cmd_log"
TEST_CURRENT=normal-two run_cycle next
grep -Fx 'tmux switch-client -t =current' "$cmd_log" >/dev/null
: >"$cmd_log"
TEST_CURRENT=current run_cycle previous
grep -Fx 'tmux switch-client -t =normal-two' "$cmd_log" >/dev/null
: >"$cmd_log"
TEST_CURRENT=only TEST_SESSIONS=$'only\n_hidden' \
  run_cycle next
test ! -s "$cmd_log"

if command -v tmux >/dev/null 2>&1; then
  sed '/^# List of plugins/,$d' "$repo_root/config/tmux/tmux.conf" >"$test_root/tmux.conf"
  socket="session-cycle-$$"
  tmux -L "$socket" -f "$test_root/tmux.conf" new-session -d -s _probe
  tmux -L "$socket" bind-key -n M-s display-message save
  tmux -L "$socket" bind-key -n M-x display-message close
  tmux -L "$socket" source-file "$test_root/tmux.conf"
  tmux -L "$socket" list-keys -T root >"$test_root/root"
  tmux -L "$socket" list-keys -T prefix >"$test_root/prefix"
  tmux -L "$socket" kill-server
  if grep -Eq '[[:space:]]M-[sx][[:space:]]' "$test_root/root"; then
    echo 'stale session bindings after reload' >&2
    exit 1
  fi
  grep -E '[[:space:]]M-h[[:space:]]+previous-window' "$test_root/root" >/dev/null
  grep -E '[[:space:]]M-l[[:space:]]+next-window' "$test_root/root" >/dev/null
  grep -E '[[:space:]]M-j[[:space:]].*session-cycle next' "$test_root/root" >/dev/null
  grep -E '[[:space:]]M-k[[:space:]].*session-cycle previous' "$test_root/root" >/dev/null
  for key in Space C-b; do
    grep -E "[[:space:]]$key[[:space:]]+choose-tree" "$test_root/prefix" >/dev/null
  done
fi

echo 'tmux session navigation: pass'
