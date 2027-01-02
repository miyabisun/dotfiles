#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
test_root="$(mktemp -d)"
trap 'rm -rf "$test_root"' EXIT

unset FORGE_BASE_URL FORGE_OWNER FORGE_TOKEN FORGEJO_TOKEN

fake_bin="$test_root/bin"
fake_home="$test_root/home"
log="$test_root/curl.log"
args_log="$test_root/curl-args.log"
systemctl_log="$test_root/systemctl.log"
tmp_dir="$test_root/tmp"
mkdir -p "$fake_bin" "$fake_home/.local/bin" "$tmp_dir"

cat >"$fake_bin/uname" <<'STUB'
#!/usr/bin/env bash
case "${1:-}" in
  -s) printf '%s\n' "${INSTALL_APPS_TEST_UNAME_S:-Linux}" ;;
  -m) printf '%s\n' "${INSTALL_APPS_TEST_UNAME_M:-x86_64}" ;;
  *) exit 64 ;;
esac
STUB
chmod +x "$fake_bin/uname"

cat >"$fake_bin/systemctl" <<'STUB'
#!/usr/bin/env bash
printf '%s\n' "$*" >>"$STARSTREAM_SYSTEMCTL_LOG"
if [ "${1:-}" = "--user" ] && [ "${2:-}" = "is-active" ]; then
  if [ "${STARSTREAM_TEST_SERVICE_ACTIVE:-0}" = "1" ]; then
    exit 0
  fi
  exit 3
fi
exit 0
STUB
chmod +x "$fake_bin/systemctl"

# Prepare release tarball (version 0.1.21)
printf '%s\n' '#!/bin/sh' 'echo "starstream-browser 0.1.21"' >"$test_root/starstream-browser"
chmod +x "$test_root/starstream-browser"
tar -czf "$fake_bin/starstream-browser.tar.gz" -C "$test_root" starstream-browser
sha256sum "$fake_bin/starstream-browser.tar.gz" | cut -d' ' -f1 >"$fake_bin/digest"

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

printf '%s\n' "$url" >>"$INSTALL_APPS_TEST_LOG"
case "$url" in
  https://github.com/miyabisun/starstream-browser/releases/latest)
    test "$write_out" = '%{url_effective}'
    test -n "$follow_redirects"
    echo 'https://github.com/miyabisun/starstream-browser/releases/tag/v0.1.21'
    exit 0 ;;
  https://forge.example.test/api/v1/repos/custom-owner/starstream-browser/releases/latest)
    echo '{"tag_name":"v0.1.21"}'
    exit 0 ;;
  https://github.com/miyabisun/starstream-browser/releases/download/v0.1.21/*|\
  https://forge.example.test/custom-owner/starstream-browser/releases/download/v0.1.21/*)
    case "${url##*/}" in
      starstream-browser-x86_64-unknown-linux-gnu.tar.gz)
        cp "${0%/*}/starstream-browser.tar.gz" "$output" ;;
      *.sha256)
        file="${url%.sha256}"
        printf '%s  %s\n' "$(cat "${0%/*}/digest")" "${file##*/}" >"$output" ;;
      *) exit 64 ;;
    esac
    exit 0 ;;
  *) exit 64 ;;
esac
STUB
chmod +x "$fake_bin/curl"

run_starstream() {
  PATH="$fake_bin:/usr/bin:/bin" HOME="$fake_home" TMPDIR="$tmp_dir" \
    INSTALL_APPS_TEST_LOG="$log" \
    INSTALL_APPS_TEST_ARGS_LOG="$args_log" \
    STARSTREAM_SYSTEMCTL_LOG="$systemctl_log" \
    bash "$repo_root/bin/install-apps" --run-step install_starstream_browser "$@"
}

target="$fake_home/.local/bin/starstream-browser"
unit_file="$fake_home/.config/systemd/user/starstream-browser.service"

# 0. Ambient FORGE_BASE_URL for private forge tools must not override GitHub release lookup for starstream-browser
FORGE_BASE_URL=https://private-forge.invalid FORGE_OWNER=wrong-owner run_starstream >"$test_root/install-0.out"
test -x "$target"
rm -f "$target" "$unit_file"
: >"$log"

# 1. Fresh install on Linux x86_64 with isolated HOME guard (must not call systemctl without opt-in)
run_starstream >"$test_root/install-1.out"
test -x "$target"
test "$("$target" --version)" = "starstream-browser 0.1.21"
test -f "$unit_file"
grep -Fx "ExecStart=%h/.local/bin/starstream-browser" "$unit_file" >/dev/null
grep -Fx "WantedBy=default.target" "$unit_file" >/dev/null
test ! -e "$systemctl_log"
test -z "$(find "$fake_home/.local/bin" -name '.starstream-browser.*' -print -quit)"

# 2. Idempotent re-run at same version skips download
run_starstream >"$test_root/install-2.out"
grep -F "starstream-browser v0.1.21 already installed" "$test_root/install-2.out" >/dev/null
test "$(grep -Fc 'starstream-browser-x86_64-unknown-linux-gnu.tar.gz' "$log")" -eq 2

# 3. Same version with missing unit file recreates unit file
rm -f "$unit_file"
STARSTREAM_INSTALL_SYSTEMD=1 run_starstream >"$test_root/install-unit.out"
test -f "$unit_file"
grep -F "starstream-browser v0.1.21 already installed" "$test_root/install-unit.out" >/dev/null
grep -Fx -- "--user daemon-reload" "$systemctl_log" >/dev/null
grep -Fx -- "--user enable --now starstream-browser.service" "$systemctl_log" >/dev/null

# 4. --force reinstall replaces damaged binary without executing it, and invokes systemctl enable --now / restart
printf '%s\n' '#!/bin/sh' 'touch "$HOME/ran-old-starstream"' 'echo "broken"' >"$target"
chmod +x "$target"
if run_starstream >"$test_root/unrecognized.out" 2>&1; then
  echo "expected unrecognized binary to fail without --force" >&2
  exit 1
fi
grep -F -- "--force" "$test_root/unrecognized.out" >/dev/null
test -e "$fake_home/ran-old-starstream"
rm -f "$fake_home/ran-old-starstream"

: >"$systemctl_log"
STARSTREAM_INSTALL_SYSTEMD=1 STARSTREAM_TEST_SERVICE_ACTIVE=0 run_starstream --force >"$test_root/force-enable.out"
test ! -e "$fake_home/ran-old-starstream"
cmp "$test_root/starstream-browser" "$target"
grep -Fx -- "--user daemon-reload" "$systemctl_log" >/dev/null
grep -Fx -- "--user enable --now starstream-browser.service" "$systemctl_log" >/dev/null

: >"$systemctl_log"
STARSTREAM_INSTALL_SYSTEMD=1 STARSTREAM_TEST_SERVICE_ACTIVE=1 run_starstream --force >"$test_root/force-restart.out"
grep -Fx -- "--user daemon-reload" "$systemctl_log" >/dev/null
grep -Fx -- "--user is-active --quiet starstream-browser.service" "$systemctl_log" >/dev/null
grep -Fx -- "--user restart starstream-browser.service" "$systemctl_log" >/dev/null

# 5. SHA-256 mismatch rejects corrupt archive and preserves existing binary
printf 'keep-existing\n' >"$target"
chmod -x "$target"
mv "$fake_bin/starstream-browser.tar.gz" "$test_root/good.tar.gz"
printf 'corrupt\n' >"$fake_bin/starstream-browser.tar.gz"
if STARSTREAM_INSTALL_SYSTEMD=0 run_starstream --force >"$test_root/mismatch.out" 2>&1; then
  echo "expected checksum mismatch to fail" >&2
  exit 1
fi
grep -F "Checksum mismatch" "$test_root/mismatch.out" >/dev/null
test "$(cat "$target")" = "keep-existing"
mv "$test_root/good.tar.gz" "$fake_bin/starstream-browser.tar.gz"

# 6. Darwin skips cleanly with exit 0 and creates no binary or systemd unit
darwin_home="$test_root/darwin-home"
mkdir -p "$darwin_home"
PATH="$fake_bin:/usr/bin:/bin" HOME="$darwin_home" TMPDIR="$tmp_dir" \
  INSTALL_APPS_TEST_LOG="$test_root/darwin-curl.log" \
  INSTALL_APPS_TEST_ARGS_LOG="$test_root/darwin-curl-args.log" \
  INSTALL_APPS_TEST_UNAME_S=Darwin INSTALL_APPS_TEST_UNAME_M=arm64 \
  STARSTREAM_INSTALL_SYSTEMD=1 STARSTREAM_SYSTEMCTL_LOG="$test_root/darwin-systemctl.log" \
  bash "$repo_root/bin/install-apps" --run-step install_starstream_browser >"$test_root/darwin.out"
grep -F "Skipping starstream-browser CLI install on Darwin-arm64" "$test_root/darwin.out" >/dev/null
test ! -e "$darwin_home/.local/bin/starstream-browser"
test ! -e "$darwin_home/.config/systemd/user/starstream-browser.service"
test ! -e "$test_root/darwin-curl.log"
test ! -e "$test_root/darwin-systemctl.log"

echo "install-apps starstream-browser test: pass"
