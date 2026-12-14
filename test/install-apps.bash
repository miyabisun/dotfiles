#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
test_root="$(mktemp -d)"
trap 'rm -rf "$test_root"' EXIT

fake_bin="$test_root/bin"
fake_home="$test_root/home"
log="$test_root/curl.log"
args_log="$test_root/curl-args.log"
tmp_dir="$test_root/tmp"
mkdir -p "$fake_bin" "$fake_home/.local/bin" "$tmp_dir"

make_stub() {
  local name="$1"
  local dir="${2:-$fake_bin}"
  cat >"$dir/$name" <<'STUB'
#!/usr/bin/env bash
exit 0
STUB
  chmod +x "$dir/$name"
}

make_stub delta
make_stub obscura
make_stub chrome-devtools
# agy, age, and sops have their own contracts in install-apps-*.bash; here they are already installed.
make_stub agy
make_stub age
make_stub age-keygen
make_stub sops

cat >"$fake_bin/curl" <<'STUB'
#!/usr/bin/env bash
set -euo pipefail

{
  printf '<call>\n'
  printf '%s\n' "$@"
} >>"$INSTALL_APPS_TEST_ARGS_LOG"

url=""
output=""
while [ "$#" -gt 0 ]; do
  case "$1" in
    -o)
      output="$2"
      shift 2
      ;;
    http*)
      url="$1"
      shift
      ;;
    *) shift ;;
  esac
done

if [ "${INSTALL_APPS_TEST_FAIL_URL:-}" = "$url" ]; then
  exit 22
fi

printf '%s\n' "$url" >>"$INSTALL_APPS_TEST_LOG"
case "$url" in
  https://chatgpt.com/codex/install.sh) command_name=codex ;;
  *) exit 64 ;;
esac

if [ "${INSTALL_APPS_TEST_FAIL_RUN_URL:-}" = "$url" ]; then
  cat >"$output" <<'INSTALLER'
#!/usr/bin/env bash
exit 23
INSTALLER
  exit 0
fi

cat >"$output" <<INSTALLER
#!/usr/bin/env bash
touch "\$HOME/.local/bin/$command_name"
chmod +x "\$HOME/.local/bin/$command_name"
INSTALLER
STUB
chmod +x "$fake_bin/curl"

PATH="$fake_bin:$fake_home/.local/bin:/usr/bin:/bin" \
  HOME="$fake_home" \
  INSTALL_APPS_TEST_LOG="$log" \
  INSTALL_APPS_TEST_ARGS_LOG="$args_log" \
  TMPDIR="$tmp_dir" \
  bash "$repo_root/bin/install-apps" >"$test_root/first-run.out"

if grep -Fq "https://cursor.com/install" "$log" || grep -Fq "https://x.ai/cli/install.sh" "$log"; then
  echo "install-apps must not fetch retired Cursor or Grok installers" >&2
  exit 1
fi
grep -Fx "https://chatgpt.com/codex/install.sh" "$log" >/dev/null
grep -Fx -- "--proto" "$args_log" >/dev/null
grep -Fx -- "=https" "$args_log" >/dev/null
grep -Fx -- "--tlsv1.2" "$args_log" >/dev/null
grep -Fx -- "-fsSL" "$args_log" >/dev/null
test ! -e "$fake_home/.local/bin/cursor-agent"
test ! -e "$fake_home/.local/bin/grok"
test -x "$fake_home/.local/bin/codex"
test -z "$(find "$tmp_dir" -mindepth 1 -print -quit)"

PATH="$fake_bin:$fake_home/.local/bin:/usr/bin:/bin" \
  HOME="$fake_home" \
  INSTALL_APPS_TEST_LOG="$log" \
  INSTALL_APPS_TEST_ARGS_LOG="$args_log" \
  TMPDIR="$tmp_dir" \
  bash "$repo_root/bin/install-apps" >"$test_root/second-run.out"

test "$(grep -Fc 'https://cursor.com/install' "$log")" -eq 0
test "$(grep -Fc 'https://x.ai/cli/install.sh' "$log")" -eq 0
test "$(grep -Fc 'https://chatgpt.com/codex/install.sh' "$log")" -eq 1
grep -F "Codex CLI already installed" "$test_root/second-run.out" >/dev/null

linux_home="$test_root/linux-home"
linux_tmp="$test_root/linux-tmp"
mkdir -p "$linux_home/.local/bin" "$linux_tmp"
PATH="$fake_bin:/usr/bin:/bin" \
  HOME="$linux_home" \
  INSTALL_APPS_TEST_LOG="$test_root/linux-curl.log" \
  INSTALL_APPS_TEST_ARGS_LOG="$test_root/linux-curl-args.log" \
  TMPDIR="$linux_tmp" \
  bash "$repo_root/bin/install-apps" >"$test_root/linux.out"

if grep -Fq "https://cursor.com/install" "$test_root/linux-curl.log"; then
  echo "install-apps must not fetch the Cursor installer on Linux" >&2
  exit 1
fi
grep -Fx "https://chatgpt.com/codex/install.sh" "$test_root/linux-curl.log" >/dev/null
test ! -e "$linux_home/.local/bin/cursor-agent"
test ! -e "$linux_home/.local/bin/grok"
test -x "$linux_home/.local/bin/codex"
test -z "$(find "$linux_tmp" -mindepth 1 -print -quit)"

failure_home="$test_root/failure-home"
failure_tmp="$test_root/failure-tmp"
mkdir -p "$failure_home" "$failure_tmp"
if PATH="$fake_bin:/usr/bin:/bin" \
  HOME="$failure_home" \
  INSTALL_APPS_TEST_LOG="$test_root/failure-curl.log" \
  INSTALL_APPS_TEST_ARGS_LOG="$test_root/failure-curl-args.log" \
  INSTALL_APPS_TEST_FAIL_URL="https://chatgpt.com/codex/install.sh" \
  TMPDIR="$failure_tmp" \
  bash "$repo_root/bin/install-apps" >"$test_root/failure.out" 2>&1; then
  echo "install-apps should fail when an installer download fails" >&2
  exit 1
fi

grep -F "Failed to install Codex CLI" "$test_root/failure.out" >/dev/null
# A failed installer must not prevent later steps from running.
grep -F "Skipping yomiyasu" "$test_root/failure.out" >/dev/null
test -z "$(find "$failure_tmp" -mindepth 1 -print -quit)"

run_failure_home="$test_root/run-failure-home"
run_failure_tmp="$test_root/run-failure-tmp"
mkdir -p "$run_failure_home" "$run_failure_tmp"
if PATH="$fake_bin:/usr/bin:/bin" \
  HOME="$run_failure_home" \
  INSTALL_APPS_TEST_LOG="$test_root/run-failure-curl.log" \
  INSTALL_APPS_TEST_ARGS_LOG="$test_root/run-failure-curl-args.log" \
  INSTALL_APPS_TEST_FAIL_RUN_URL="https://chatgpt.com/codex/install.sh" \
  TMPDIR="$run_failure_tmp" \
  bash "$repo_root/bin/install-apps" >"$test_root/run-failure.out" 2>&1; then
  echo "install-apps should fail when an installer execution fails" >&2
  exit 1
fi

grep -F "Failed to install Codex CLI" "$test_root/run-failure.out" >/dev/null
test -z "$(find "$run_failure_tmp" -mindepth 1 -print -quit)"

# Agent tools (yomiyasu): home-server's agent-tools updater owns versions;
# install-apps runs the updater once if present and skips otherwise.
agent_tools_home="$test_root/agent-tools-home"
mkdir -p "$agent_tools_home/.local/bin"
run_agent_tools() {
  env PATH="$fake_bin:/usr/bin:/bin" HOME="$agent_tools_home" \
    bash "$repo_root/bin/install-apps" --run-step install_agent_tools
}
agent_tools_runs() {
  cat "$agent_tools_home/updater.log" 2>/dev/null | grep -Fxc run || true
}

run_agent_tools >"$test_root/agent-tools-1.out"
grep -F "Skipping yomiyasu" "$test_root/agent-tools-1.out" >/dev/null
test "$(agent_tools_runs)" -eq 0

cat >"$agent_tools_home/.local/bin/agent-tools-update" <<'STUB'
#!/usr/bin/env bash
echo run >>"$HOME/updater.log"
exit "${INSTALL_APPS_TEST_UPDATER_EXIT:-0}"
STUB
chmod +x "$agent_tools_home/.local/bin/agent-tools-update"
run_agent_tools >"$test_root/agent-tools-2.out"
test "$(agent_tools_runs)" -eq 1

# updater が上げられなかったら install-apps も失敗を返す
if INSTALL_APPS_TEST_UPDATER_EXIT=1 run_agent_tools >"$test_root/agent-tools-3.out" 2>&1; then
  echo "install-apps must fail when agent-tools-update fails" >&2
  exit 1
fi
test "$(agent_tools_runs)" -eq 2

# chrome-devtools-mcp (CLI)
cd4a_bin="$test_root/cd4a-bin"
mkdir -p "$cd4a_bin"
cat >"$cd4a_bin/npm" <<'STUB'
#!/usr/bin/env bash
printf '%s\n' "$*" >>"$CD4A_NPM_LOG"
STUB
chmod +x "$cd4a_bin/npm"

CD4A_NPM_LOG="$test_root/cd4a-npm.log" \
  env PATH="$cd4a_bin:/usr/bin:/bin" HOME="$fake_home" \
  bash "$repo_root/bin/install-apps" --run-step install_chrome_devtools >"$test_root/cd4a-1.out"
grep -Fx "install -g chrome-devtools-mcp@latest" "$test_root/cd4a-npm.log" >/dev/null

# already installed -> skip npm
make_stub chrome-devtools "$cd4a_bin"
CD4A_NPM_LOG="$test_root/cd4a-npm.log" \
  env PATH="$cd4a_bin:/usr/bin:/bin" HOME="$fake_home" \
  bash "$repo_root/bin/install-apps" --run-step install_chrome_devtools >"$test_root/cd4a-2.out"
grep -F "chrome-devtools already installed" "$test_root/cd4a-2.out" >/dev/null
test "$(wc -l <"$test_root/cd4a-npm.log")" -eq 1

# missing npm and missing chrome-devtools -> fail clearly
cd4a_empty_bin="$test_root/cd4a-empty-bin"
mkdir -p "$cd4a_empty_bin"
bash_bin="$(command -v bash)"
if env PATH="$cd4a_empty_bin" HOME="$fake_home" \
  "$bash_bin" "$repo_root/bin/install-apps" --run-step install_chrome_devtools >"$test_root/cd4a-3.out" 2>&1; then
  echo "install_chrome_devtools must fail when npm is unavailable" >&2
  exit 1
fi
grep -F "npm is required" "$test_root/cd4a-3.out" >/dev/null

echo "install-apps CLI test: pass"
