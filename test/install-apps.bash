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
printf '%s\n' '#!/bin/sh' 'exec sha256sum "$3"' >"$fake_bin/shasum"
chmod +x "$fake_bin/shasum"

# Both download paths serve the same small release.
printf '%s\n' '#!/bin/sh' 'echo "pen 0.1.3"' >"$test_root/pen"
chmod +x "$test_root/pen"
tar -czf "$fake_bin/pen.tar.gz" -C "$test_root" pen
sha256sum "$fake_bin/pen.tar.gz" | cut -d' ' -f1 >"$fake_bin/digest"

printf '%s\n' '#!/bin/sh' 'echo "starstream-browser 0.1.21"' >"$test_root/starstream-browser"
chmod +x "$test_root/starstream-browser"
tar -czf "$fake_bin/starstream-browser.tar.gz" -C "$test_root" starstream-browser
sha256sum "$fake_bin/starstream-browser.tar.gz" | cut -d' ' -f1 >"$fake_bin/starstream-digest"

# Fail if isolated runs ever attempt to touch host systemd.
cat >"$fake_bin/systemctl" <<'STUB'
#!/usr/bin/env bash
echo "unexpected systemctl invocation in isolated test: $*" >&2
exit 99
STUB
chmod +x "$fake_bin/systemctl"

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
  https://github.com/miyabisun/pen-cli/releases/latest)
    test "$write_out" = '%{url_effective}'
    test -n "$follow_redirects"
    echo 'https://github.com/miyabisun/pen-cli-renamed/releases/tag/v0.1.3'
    exit 0 ;;
  https://forge.example.test/api/v1/repos/custom-owner/pen-cli/releases/latest)
    echo '{"tag_name":"v0.1.3"}'
    exit 0 ;;
  https://github.com/miyabisun/pen-cli-renamed/releases/download/v0.1.3/*|\
  https://forge.example.test/custom-owner/pen-cli/releases/download/v0.1.3/*)
    case "${url##*/}" in
      pen-linux-x86_64.tar.gz|pen-macos-aarch64.tar.gz) cp "${0%/*}/pen.tar.gz" "$output" ;;
      *.sha256)
        file="${url%.sha256}"
        printf '%s  %s\n' "$(cat "${0%/*}/digest")" "${file##*/}" >"$output" ;;
      *) exit 64 ;;
    esac
    exit 0 ;;
  https://github.com/miyabisun/starstream-browser/releases/latest)
    test "$write_out" = '%{url_effective}'
    test -n "$follow_redirects"
    echo 'https://github.com/miyabisun/starstream-browser/releases/tag/v0.1.21'
    exit 0 ;;
  https://github.com/miyabisun/starstream-browser/releases/download/v0.1.21/*)
    case "${url##*/}" in
      starstream-browser-x86_64-unknown-linux-gnu.tar.gz)
        cp "${0%/*}/starstream-browser.tar.gz" "$output" ;;
      *.sha256)
        file="${url%.sha256}"
        printf '%s  %s\n' "$(cat "${0%/*}/starstream-digest")" "${file##*/}" >"$output" ;;
      *) exit 64 ;;
    esac
    exit 0 ;;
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
grep -F "chrome-devtools already installed" "$test_root/failure.out" >/dev/null
test -x "$failure_home/.local/bin/pen"
if grep -Fi "yomiyasu" "$test_root/first-run.out" "$test_root/failure.out" >/dev/null; then
  echo "install-apps must not run retired yomiyasu step" >&2
  exit 1
fi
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

# Reinstall without executing the existing binary, even at the latest version.
pen="$fake_home/.local/bin/pen"
run_pen() {
  PATH="$fake_bin:/usr/bin:/bin" HOME="$fake_home" TMPDIR="$tmp_dir" \
    INSTALL_APPS_TEST_LOG="$log" INSTALL_APPS_TEST_ARGS_LOG="$args_log" \
    bash "$repo_root/bin/install-apps" --run-step install_pen "$@"
}
printf '%s\n' '#!/bin/sh' 'touch "$HOME/ran-old-pen"' 'echo "pen 0.1.3"' >"$pen"
FORGEJO_TOKEN=private-token run_pen --force
test ! -e "$fake_home/ran-old-pen"
cmp "$test_root/pen" "$pen"
if grep -Fq private-token "$args_log"; then exit 1; fi

# A failed download leaves the damaged file available for another attempt.
printf 'broken\n' >"$pen"
chmod -x "$pen"
if run_pen >"$test_root/failed-pen" 2>&1; then exit 1; fi
grep -F -- '--force' "$test_root/failed-pen" >/dev/null
mv "$fake_bin/pen.tar.gz" "$test_root/good.tar.gz"
printf 'corrupt\n' >"$fake_bin/pen.tar.gz"
if run_pen --force >"$test_root/failed-pen" 2>&1; then exit 1; fi
grep -F 'Checksum mismatch' "$test_root/failed-pen" >/dev/null
test "$(cat "$pen")" = broken
mv "$test_root/good.tar.gz" "$fake_bin/pen.tar.gz"

FORGE_BASE_URL=https://forge.example.test/ FORGE_OWNER=custom-owner FORGEJO_TOKEN=private-token \
  INSTALL_APPS_TEST_UNAME_S=Darwin INSTALL_APPS_TEST_UNAME_M=arm64 run_pen --force
grep -Fx 'Authorization: token private-token' "$args_log" >/dev/null
test "$("$pen" --version)" = 'pen 0.1.3'
test -z "$(find "$fake_home/.local/bin" -name '.pen.*' -print -quit)"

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
