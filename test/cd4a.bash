#!/usr/bin/env bash
# Contract: agent/common/bin/cd4a は統計・更新確認を既定で無効化し、
# システム Chrome が無い環境では ~/.cache/chrome-for-testing の最新版を自動検出して
# 未起動 daemon を start してから chrome-devtools コマンドを実行する。
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd4a="$repo_root/agent/common/bin/cd4a"
test_root="$(mktemp -d)"
trap 'rm -rf "$test_root"' EXIT

fake_bin="$test_root/bin"
mkdir -p "$fake_bin"

cat >"$fake_bin/chrome-devtools" <<'STUB'
#!/usr/bin/env bash
set -euo pipefail
{
  printf 'ENV stats=%s update=%s\n' \
    "${CHROME_DEVTOOLS_MCP_NO_USAGE_STATISTICS:-}" \
    "${CHROME_DEVTOOLS_MCP_NO_UPDATE_CHECKS:-}"
  printf 'ARGS'
  for arg in "$@"; do
    printf ' [%s]' "$arg"
  done
  printf '\n'
} >>"$CD4A_TEST_LOG"

if [ "${1:-}" = "status" ]; then
  if [ "${CD4A_TEST_RUNNING:-0}" = "1" ]; then
    echo "chrome-devtools-mcp daemon is running."
  else
    echo "chrome-devtools-mcp daemon is not running."
  fi
fi
STUB
chmod +x "$fake_bin/chrome-devtools"

make_cft_bin() {
  local home="$1" ver="$2" subdir="$3" bin="$4"
  local dir="$home/.cache/chrome-for-testing/$ver/$subdir"
  mkdir -p "$dir"
  printf '#!/bin/sh\nexit 0\n' >"$dir/$bin"
  chmod +x "$dir/$bin"
}

run_cd4a() {
  local home="$1" log="$2" running="$3" sys_paths="$4"
  shift 4
  env -i \
    HOME="$home" \
    PATH="$fake_bin:/usr/bin:/bin" \
    CD4A_TEST_LOG="$log" \
    CD4A_TEST_RUNNING="$running" \
    CD4A_SYSTEM_CHROME_PATHS="$sys_paths" \
    bash "$cd4a" "$@"
}

# Case 1: no system Chrome, daemon stopped -> pick newest version in chrome-for-testing, start, then run tool
home1="$test_root/home1"
make_cft_bin "$home1" "150.0.0.1" "chrome-headless-shell-linux64" "chrome-headless-shell"
make_cft_bin "$home1" "158.0.8127.88" "chrome-headless-shell-linux64" "chrome-headless-shell"
log1="$test_root/case1.log"
run_cd4a "$home1" "$log1" 0 "" new_page "http://127.0.0.1:5173" >/dev/null

expected_bin1="$home1/.cache/chrome-for-testing/158.0.8127.88/chrome-headless-shell-linux64/chrome-headless-shell"
grep -Fx "ENV stats=1 update=1" "$log1" >/dev/null
grep -Fx "ARGS [status]" "$log1" >/dev/null
grep -Fx "ARGS [start] [--executablePath] [$expected_bin1]" "$log1" >/dev/null
grep -Fx "ARGS [new_page] [http://127.0.0.1:5173]" "$log1" >/dev/null

# Case 2: same version has both full chrome and chrome-headless-shell -> prefer full chrome
make_cft_bin "$home1" "158.0.8127.88" "chrome-linux64" "chrome"
log2="$test_root/case2.log"
run_cd4a "$home1" "$log2" 0 "" start >/dev/null
expected_bin2="$home1/.cache/chrome-for-testing/158.0.8127.88/chrome-linux64/chrome"
grep -Fx "ARGS [start] [--executablePath] [$expected_bin2]" "$log2" >/dev/null

# Case 3: daemon already running -> skip start and invoke tool directly
log3="$test_root/case3.log"
run_cd4a "$home1" "$log3" 1 "" take_snapshot 1 >/dev/null
grep -Fx "ARGS [status]" "$log3" >/dev/null
if grep -F "ARGS [start]" "$log3" >/dev/null; then
  echo "Case 3 must not start daemon when already running" >&2
  exit 1
fi
grep -Fx "ARGS [take_snapshot] [1]" "$log3" >/dev/null

# Case 4: --sessionId is forwarded to both status and automatic start
log4="$test_root/case4.log"
run_cd4a "$home1" "$log4" 0 "" new_page "http://127.0.0.1:5173" --sessionId "00000000-0000-0000-0000-0000000000aa" >/dev/null
grep -Fx "ARGS [status] [--sessionId] [00000000-0000-0000-0000-0000000000aa]" "$log4" >/dev/null
grep -Fx "ARGS [start] [--sessionId] [00000000-0000-0000-0000-0000000000aa] [--executablePath] [$expected_bin2]" "$log4" >/dev/null
grep -Fx "ARGS [new_page] [http://127.0.0.1:5173] [--sessionId] [00000000-0000-0000-0000-0000000000aa]" "$log4" >/dev/null

# Case 5: explicit --executablePath / --browserUrl on start is never duplicated
log5="$test_root/case5.log"
run_cd4a "$home1" "$log5" 0 "" start --browserUrl "http://127.0.0.1:9222" >/dev/null
grep -Fx "ARGS [start] [--browserUrl] [http://127.0.0.1:9222]" "$log5" >/dev/null

# Case 6: --help / status / stop never auto-start daemon
log6="$test_root/case6.log"
run_cd4a "$home1" "$log6" 0 "" take_snapshot --help >/dev/null
run_cd4a "$home1" "$log6" 0 "" status >/dev/null
run_cd4a "$home1" "$log6" 0 "" stop >/dev/null
if grep -F "ARGS [start]" "$log6" >/dev/null; then
  echo "Case 6 must not auto-start daemon for --help/status/stop" >&2
  exit 1
fi

# Case 7: system Chrome exists -> pass through without probing status or adding --executablePath
sys_chrome="$test_root/sys-chrome"
printf '#!/bin/sh\nexit 0\n' >"$sys_chrome"
chmod +x "$sys_chrome"
log7="$test_root/case7.log"
run_cd4a "$home1" "$log7" 0 "$sys_chrome" new_page "http://127.0.0.1:5173" >/dev/null
if grep -F "ARGS [status]" "$log7" >/dev/null || grep -F "ARGS [start]" "$log7" >/dev/null; then
  echo "Case 7 must pass through when system Chrome exists" >&2
  exit 1
fi
grep -Fx "ARGS [new_page] [http://127.0.0.1:5173]" "$log7" >/dev/null

# Case 8: CD4A_EXECUTABLE_PATH overrides system Chrome detection
custom_chrome="$test_root/custom-chrome"
printf '#!/bin/sh\nexit 0\n' >"$custom_chrome"
chmod +x "$custom_chrome"
log8="$test_root/case8.log"
env -i \
  HOME="$home1" \
  PATH="$fake_bin:/usr/bin:/bin" \
  CD4A_TEST_LOG="$log8" \
  CD4A_TEST_RUNNING=0 \
  CD4A_SYSTEM_CHROME_PATHS="$sys_chrome" \
  CD4A_EXECUTABLE_PATH="$custom_chrome" \
  bash "$cd4a" start >/dev/null
grep -Fx "ARGS [start] [--executablePath] [$custom_chrome]" "$log8" >/dev/null

echo "cd4a wrapper test: pass"
