#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
test_root="$(mktemp -d)"
trap 'rm -rf "$test_root"' EXIT

# Default cases use GitHub even on hosts configured for a private forge.
unset FORGE_BASE_URL FORGE_OWNER FORGE_TOKEN FORGEJO_TOKEN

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

cat >"$fake_bin/uname" <<'STUB'
#!/usr/bin/env bash
case "${1:-}" in
  -s) printf '%s\n' "${INSTALL_APPS_TEST_UNAME_S:-Linux}" ;;
  -m) printf '%s\n' "${INSTALL_APPS_TEST_UNAME_M:-x86_64}" ;;
  *) exit 64 ;;
esac
STUB
chmod +x "$fake_bin/uname"

cat >"$fake_bin/shasum" <<'STUB'
#!/usr/bin/env bash
if [ "${1:-}" != -a ] || [ "${2:-}" != 256 ]; then
  exit 64
fi
shift 2
sha256sum "$@"
STUB
chmod +x "$fake_bin/shasum"

export LEGACY_PEN="$test_root/legacy-pen"
cat >"$LEGACY_PEN" <<'LEGACY_PEN'
#!/bin/sh
if [ "${1:-}" = --version ]; then
  echo 'unknown command: --version' >&2
  exit 1
fi
echo 'pen — suspend and restore herdr workspaces'
LEGACY_PEN
chmod +x "$LEGACY_PEN"

cat >"$fake_bin/curl" <<'STUB'
#!/usr/bin/env bash
set -euo pipefail

{
  printf '<call>\n'
  printf '%s\n' "$@"
} >>"$INSTALL_APPS_TEST_ARGS_LOG"

url=""
output=""
write_out=""
follow_redirects=""
while [ "$#" -gt 0 ]; do
  case "$1" in
    -fsSL | -L)
      follow_redirects=1
      shift
      ;;
    -o)
      output="$2"
      shift 2
      ;;
    -w)
      write_out="$2"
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
  https://github.com/miyabi-sunny-side/pen-cli/releases/latest|https://forge.example.test/custom-owner/pen-cli/releases/latest)
    test "$write_out" = '%{url_effective}'
    test -n "$follow_redirects"
    case "$url" in
      https://github.com/*) echo "https://github.com/miyabi-sunny-side/pen-cli-renamed/releases/tag/${INSTALL_APPS_TEST_PEN_LATEST_TAG:-v0.1.3}" ;;
      *) echo "https://forge.example.test/custom-owner/pen-cli/releases/tag/v0.3.0" ;;
    esac
    exit 0
    ;;
  https://github.com/miyabi-sunny-side/pen-cli-renamed/releases/download/v*/*|https://forge.example.test/custom-owner/pen-cli/releases/download/v*/*)
    case "${url##*/}" in
      pen-linux-x86_64.tar.gz|pen-macos-aarch64.tar.gz)
        archive_root="${output}.root"
        mkdir -p "$archive_root"
        if [ -n "${INSTALL_APPS_TEST_PEN_LEGACY_ARCHIVE:-}" ]; then
          cp "$LEGACY_PEN" "$archive_root/pen"
        else
          tag="${url%/*}"
          version="${tag##*/v}"
          cat >"$archive_root/pen" <<PEN
#!/bin/sh
if [ "\${1:-}" = "--version" ]; then
  echo "pen ${PEN_STUB_VERSION:-$version}"
  exit 0
fi
echo 'pen — suspend and restore herdr workspaces'
PEN
        fi
        chmod +x "$archive_root/pen"
        license="${PEN_LICENSE_NAME:-LICENSE}"
        printf '%s\n' license >"$archive_root/$license"
        tar -czf "$output" -C "$archive_root" pen "$license"
        ;;
      *.tar.gz.sha256)
        archive_path="${output%.sha256}"
        digest="$(sha256sum "$archive_path" | awk '{ print $1 }')"
        if [ -n "${INSTALL_APPS_TEST_BAD_PEN_CHECKSUM:-}" ]; then digest="$(printf '%064d' 0)"; fi
        printf '%s  %s\n' "$digest" "${archive_path##*/}" >"$output"
        ;;
      *) exit 64 ;;
    esac
    exit 0
    ;;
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
test -x "$fake_home/.local/bin/pen"
"$fake_home/.local/bin/pen" | grep -Fq 'pen — suspend and restore herdr workspaces'
test "$("$fake_home/.local/bin/pen" --version)" = "pen 0.1.3"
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
grep -F "pen v0.1.3 already installed" "$test_root/second-run.out" >/dev/null
test "$(grep -Fc 'pen-linux-x86_64.tar.gz' "$log")" -eq 2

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

# Run the real installer with a separate home for each starting state.
pen_case() {
  home="$test_root/pen-$1"
  pen="$home/.local/bin/pen"
  mkdir -p "$home/.local/bin" "$home/tmp"
}

run_pen() {
  env PATH="$fake_bin:/usr/bin:/bin" HOME="$home" TMPDIR="$home/tmp" \
    INSTALL_APPS_TEST_LOG="$home/urls" INSTALL_APPS_TEST_ARGS_LOG="$home/args" \
    "$@" bash "$repo_root/bin/install-apps" --run-step install_pen >"$home/out" 2>&1
}

reject_pen() {
  local reason="$1"
  shift
  if [ -e "$pen" ]; then cp "$pen" "$home/before"; fi
  if run_pen "$@"; then
    echo "expected installation failure: $reason" >&2
    exit 1
  fi
  grep -F "$reason" "$home/out" >/dev/null
  if [ -e "$home/before" ]; then cmp "$home/before" "$pen"; else test ! -e "$pen"; fi
  test -z "$(find "$home/tmp" -mindepth 1 -print -quit)"
}

pen_case darwin
run_pen INSTALL_APPS_TEST_UNAME_S=Darwin INSTALL_APPS_TEST_UNAME_M=arm64
grep -F "pen-macos-aarch64.tar.gz" "$home/urls" >/dev/null
test -x "$pen"
test -z "$(find "$home/tmp" -mindepth 1 -print -quit)"

pen_case unsupported
reject_pen "pen does not support FreeBSD-x86_64" INSTALL_APPS_TEST_UNAME_S=FreeBSD
test ! -s "$home/urls"

pen_case invalid-tag
reject_pen "Cannot determine latest pen version" INSTALL_APPS_TEST_PEN_LATEST_TAG=prefix/v9.9.9
if grep -Fq '/releases/download/' "$home/urls"; then exit 1; fi

pen_case update
printf '%s\n' '#!/bin/sh' 'echo "pen 0.0.9"' >"$pen"
chmod +x "$pen"
run_pen
grep -F "pen v0.1.3 installed" "$home/out" >/dev/null
test "$("$pen" --version)" = "pen 0.1.3"
test -z "$(find "$home/tmp" -mindepth 1 -print -quit)"

# A banner-only binary can be upgraded but cannot be installed as a release.
pen_case legacy
cp "$LEGACY_PEN" "$pen"
for tag in v0.1.0 v0.1.1 v0.1.3; do
  reject_pen "pen binary version does not match $tag" \
    INSTALL_APPS_TEST_PEN_LATEST_TAG="$tag" INSTALL_APPS_TEST_PEN_LEGACY_ARCHIVE=1
done
run_pen
grep -F "Migrating legacy pen" "$home/out" >/dev/null
grep -F "pen v0.1.3 installed" "$home/out" >/dev/null
test "$("$pen" --version)" = "pen 0.1.3"
test -z "$(find "$home/tmp" -mindepth 1 -print -quit)"

pen_case invalid-artifacts
reject_pen "pen binary version does not match v0.1.3" PEN_STUB_VERSION=9.9.9
reject_pen "Checksum mismatch for pen" INSTALL_APPS_TEST_BAD_PEN_CHECKSUM=1
reject_pen "Unsafe archive member for pen" PEN_LICENSE_NAME=unexpected

pen_case unrelated
printf '%s\n' '#!/bin/sh' 'echo "another pen"' >"$pen"
chmod +x "$pen"
reject_pen "Refusing to replace unrecognized pen target"
test ! -s "$home/urls"

pen_case forge
forge_args=(FORGE_OWNER=custom-owner FORGEJO_TOKEN=test-forge-token)
run_pen FORGE_BASE_URL=https://forge.example.test/ "${forge_args[@]}"
test "$("$pen" --version)" = "pen 0.3.0"
grep -Fx 'https://forge.example.test/custom-owner/pen-cli/releases/latest' "$home/urls" >/dev/null
grep -Fx 'Authorization: token test-forge-token' "$home/args" >/dev/null
test -z "$(find "$home/tmp" -mindepth 1 -print -quit)"
: >"$home/urls"
run_pen FORGE_BASE_URL=https://forge.example.test "${forge_args[@]}"
grep -F "pen v0.3.0 already installed" "$home/out" >/dev/null
if grep -Fq '/releases/download/' "$home/urls"; then exit 1; fi

pen_case github
run_pen FORGEJO_TOKEN=secret-do-not-leak
if grep -Fq 'secret-do-not-leak' "$home/args"; then
  echo 'FORGEJO_TOKEN must never be sent to github.com' >&2
  exit 1
fi

pen_case insecure
reject_pen 'Invalid FORGE_BASE_URL' FORGE_BASE_URL=http://insecure.example.test
test ! -s "$home/urls"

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

echo "install-apps Linux/macOS agent CLI test: pass"
