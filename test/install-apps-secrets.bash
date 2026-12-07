#!/usr/bin/env bash
# Contract: bin/install-apps installs age (age + age-keygen) and sops into
# ~/.local/bin with SHA-256 verification and no root privileges, skips when
# already installed.
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
test_root="$(mktemp -d)"
trap 'rm -rf "$test_root"' EXIT

fake_bin="$test_root/bin"
mkdir -p "$fake_bin"

# Link only basic utilities into fake_bin so host /usr/bin/{age,sops} do not leak in.
for util in awk basename bash cat chmod cp dirname env find grep gzip head install mkdir mktemp mv python3 rm sed sh sha256sum shasum tar tr; do
  if command -v "$util" >/dev/null 2>&1; then
    ln -s "$(command -v "$util")" "$fake_bin/$util"
  fi
done
bash_bin="$(command -v bash)"

cat >"$fake_bin/uname" <<'STUB'
#!/usr/bin/env bash
case "${1:-}" in
  -s) printf '%s\n' "${SECRETS_TEST_UNAME_S:-Linux}" ;;
  -m) printf '%s\n' "${SECRETS_TEST_UNAME_M:-x86_64}" ;;
  *) exit 64 ;;
esac
STUB
chmod +x "$fake_bin/uname"

age_root="$test_root/age-pkg/age"
mkdir -p "$age_root"
cat >"$age_root/age" <<'AGE'
#!/bin/sh
[ "${1:-}" = "--version" ] && echo "v1.4.0"
exit 0
AGE
cat >"$age_root/age-keygen" <<'AGEKEYGEN'
#!/bin/sh
[ "${1:-}" = "--version" ] && echo "v1.4.0"
exit 0
AGEKEYGEN
printf 'license\n' >"$age_root/LICENSE"
chmod +x "$age_root/age" "$age_root/age-keygen"
tar -czf "$test_root/age-linux.tar.gz" -C "$test_root/age-pkg" age
cp "$test_root/age-linux.tar.gz" "$test_root/age-darwin.tar.gz"
age_sha256="$(sha256sum "$test_root/age-linux.tar.gz" | awk '{ print $1 }')"

sops_bin_src="$test_root/sops-bin"
cat >"$sops_bin_src" <<'SOPS'
#!/bin/sh
if [ "${1:-}" = "--version" ]; then
  echo "sops ${SOPS_STUB_VERSION:-3.13.3}"
  exit 0
fi
exit 0
SOPS
chmod +x "$sops_bin_src"
sops_sha256="$(sha256sum "$sops_bin_src" | awk '{ print $1 }')"

cat >"$fake_bin/curl" <<STUB
#!/usr/bin/env bash
set -euo pipefail
url="" output="" write_out=""
while [ "\$#" -gt 0 ]; do
  case "\$1" in
    -o) output="\$2"; shift 2 ;;
    -w) write_out="\$2"; shift 2 ;;
    http*) url="\$1"; shift ;;
    *) shift ;;
  esac
done
printf '%s\n' "\$url" >>"\$SECRETS_TEST_CURL_LOG"
case "\$url" in
  https://api.github.com/repos/FiloSottile/age/releases/latest)
    digest="\${SECRETS_TEST_AGE_SHA256:-$age_sha256}"
    cat >"\$output" <<JSON
{
  "tag_name": "v1.4.0",
  "assets": [
    {
      "name": "age-v1.4.0-linux-amd64.tar.gz",
      "browser_download_url": "https://github.com/FiloSottile/age/releases/download/v1.4.0/age-v1.4.0-linux-amd64.tar.gz",
      "digest": "sha256:\$digest"
    },
    {
      "name": "age-v1.4.0-darwin-arm64.tar.gz",
      "browser_download_url": "https://github.com/FiloSottile/age/releases/download/v1.4.0/age-v1.4.0-darwin-arm64.tar.gz",
      "digest": "sha256:\$digest"
    }
  ]
}
JSON
    ;;
  https://github.com/FiloSottile/age/releases/download/v1.4.0/age-v1.4.0-linux-amd64.tar.gz)
    cp '$test_root/age-linux.tar.gz' "\$output"
    ;;
  https://github.com/FiloSottile/age/releases/download/v1.4.0/age-v1.4.0-darwin-arm64.tar.gz)
    cp '$test_root/age-darwin.tar.gz' "\$output"
    ;;
  https://github.com/getsops/sops/releases/latest)
    test "\$write_out" = '%{url_effective}'
    printf 'https://github.com/getsops/sops/releases/tag/v3.13.3'
    ;;
  https://github.com/getsops/sops/releases/download/v3.13.3/sops-v3.13.3.linux.amd64|\
  https://github.com/getsops/sops/releases/download/v3.13.3/sops-v3.13.3.darwin.arm64)
    cp '$sops_bin_src' "\$output"
    ;;
  https://github.com/getsops/sops/releases/download/v3.13.3/sops-v3.13.3.checksums.txt)
    digest="\${SECRETS_TEST_SOPS_SHA256:-$sops_sha256}"
    cat >"\$output" <<SUMS
\$digest  sops-v3.13.3.linux.amd64
\$digest  sops-v3.13.3.darwin.arm64
SUMS
    ;;
  *) exit 22 ;;
esac
STUB
chmod +x "$fake_bin/curl"

run_step() {
  local step="$1" home="$2"
  shift 2
  mkdir -p "$home/.local/bin" "$home/tmp"
  env "$@" PATH="$fake_bin:$home/.local/bin" HOME="$home" TMPDIR="$home/tmp" \
    SECRETS_TEST_CURL_LOG="$home/curl.log" \
    "$bash_bin" "$repo_root/bin/install-apps" --run-step "$step" >"$home/out.log" 2>&1
}

# 1. Fresh install_age on Linux x86_64 places both age and age-keygen.
age_home="$test_root/age-home"
run_step install_age "$age_home"
test -x "$age_home/.local/bin/age"
test -x "$age_home/.local/bin/age-keygen"
test "$("$age_home/.local/bin/age" --version)" = "v1.4.0"
test -z "$(find "$age_home/tmp" -mindepth 1 -print -quit)"

# Second run of install_age skips network completely.
: >"$age_home/curl.log"
run_step install_age "$age_home"
test ! -s "$age_home/curl.log"
grep -Fq 'age already installed' "$age_home/out.log"

# Checksum mismatch on install_age fails cleanly and leaves nothing behind.
age_bad="$test_root/age-bad"
if run_step install_age "$age_bad" SECRETS_TEST_AGE_SHA256="$(printf '0%.0s' {1..64})"; then
  echo "install_age must fail on checksum mismatch" >&2
  exit 1
fi
grep -Fq 'Checksum mismatch for age' "$age_bad/out.log"
test ! -e "$age_bad/.local/bin/age"
test ! -e "$age_bad/.local/bin/age-keygen"
test -z "$(find "$age_bad/tmp" -mindepth 1 -print -quit)"

# 2. Fresh install_sops on Linux x86_64 and Darwin arm64.
sops_home="$test_root/sops-home"
run_step install_sops "$sops_home"
test -x "$sops_home/.local/bin/sops"
test "$("$sops_home/.local/bin/sops" --version)" = "sops 3.13.3"
test -z "$(find "$sops_home/tmp" -mindepth 1 -print -quit)"

# Second run of install_sops skips download when already at latest version.
: >"$sops_home/curl.log"
run_step install_sops "$sops_home"
grep -Fq 'sops v3.13.3 already installed' "$sops_home/out.log"
if grep -Fq '/releases/download/' "$sops_home/curl.log"; then
  echo "install_sops must not re-download when already at latest version" >&2
  exit 1
fi

# Older ~/.local/bin/sops upgrades to latest.
sops_old="$test_root/sops-old"
mkdir -p "$sops_old/.local/bin"
cat >"$sops_old/.local/bin/sops" <<'OLD'
#!/bin/sh
echo "sops 3.12.0"
OLD
chmod +x "$sops_old/.local/bin/sops"
run_step install_sops "$sops_old"
test "$("$sops_old/.local/bin/sops" --version)" = "sops 3.13.3"

# Darwin arm64 works for both age and sops.
darwin_home="$test_root/darwin-home"
run_step install_age "$darwin_home" SECRETS_TEST_UNAME_S=Darwin SECRETS_TEST_UNAME_M=arm64
run_step install_sops "$darwin_home" SECRETS_TEST_UNAME_S=Darwin SECRETS_TEST_UNAME_M=arm64
grep -Fq 'age-v1.4.0-darwin-arm64.tar.gz' "$darwin_home/curl.log"
grep -Fq 'sops-v3.13.3.darwin.arm64' "$darwin_home/curl.log"
test -x "$darwin_home/.local/bin/age"
test -x "$darwin_home/.local/bin/sops"

# Checksum mismatch on install_sops fails cleanly and preserves nothing.
sops_bad="$test_root/sops-bad"
if run_step install_sops "$sops_bad" SECRETS_TEST_SOPS_SHA256="$(printf '0%.0s' {1..64})"; then
  echo "install_sops must fail on checksum mismatch" >&2
  exit 1
fi
grep -Fq 'Checksum mismatch for sops' "$sops_bad/out.log"
test ! -e "$sops_bad/.local/bin/sops"
test -z "$(find "$sops_bad/tmp" -mindepth 1 -print -quit)"

# Unrecognized ~/.local/bin/sops target is refused.
sops_unknown="$test_root/sops-unknown"
mkdir -p "$sops_unknown/.local/bin"
printf '#!/bin/sh\necho custom-sops\n' >"$sops_unknown/.local/bin/sops"
chmod +x "$sops_unknown/.local/bin/sops"
if run_step install_sops "$sops_unknown"; then
  echo "install_sops must refuse unrecognized ~/.local/bin/sops" >&2
  exit 1
fi
grep -Fq 'Refusing to replace unrecognized sops target' "$sops_unknown/out.log"

echo 'install-apps secrets test: pass'
