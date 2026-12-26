#!/usr/bin/env bash
# Contract: bin/install は自己位置から repo root を導出し、空白を含む任意配置で
# 冪等に動く。rc の managed block は BEGIN/END marker で管理し、0 個なら追加、
# 1 個なら丸ごと置換、marker 破損・重複なら rc を変えずに abort する。
# tracked file は legacy root (~/.dotfiles) を機能参照しない。
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# macOS の mktemp -d は /var/folders/... という symlink 越しの path を返す。
# install も exports.sh も自己位置を `pwd -P` で解決するため、比較する側を
# 物理 path に揃えないと、同じ場所を指しながら文字列だけが食い違う。
test_root="$(cd -- "$(mktemp -d)" && pwd -P)"
trap 'rm -rf "$test_root"' EXIT

guard="test/install-relocatable.bash"

# legacy root への機能参照が tracked file に残っていないこと。
# (.dotfiles-agent-runtime は runtime file 名であり root 参照ではない)
# 検査 pattern なので展開しない
# shellcheck disable=SC2016
legacy_re='(~|\$HOME|\$\{HOME\})/\.dotfiles'
legacy_hits="$(cd "$repo_root" && git grep -nE "$legacy_re" -- . ":(exclude)$guard" || true)"
if [[ -n "$legacy_hits" ]]; then
  echo 'tracked files must not reference the legacy ~/.dotfiles root:' >&2
  printf '%s\n' "$legacy_hits" >&2
  exit 1
fi

# 空白を含む任意配置へ working tree をコピーする (.git は不要)。
repo_copy="$test_root/re po/dotfiles"
mkdir -p "$repo_copy"
(cd "$repo_root" && tar -cf - --exclude=.git .) | (cd "$repo_copy" && tar -xf -)

fake_bin="$test_root/bin"
mkdir -p "$fake_bin"
# sheldon lock は network を触るため stub で遮る (/usr/bin の実物を shadow)。
cat >"$fake_bin/sheldon" <<'STUB'
#!/usr/bin/env bash
exit 0
STUB
chmod +x "$fake_bin/sheldon"
run_path="$fake_bin:/usr/bin:/bin"

start_mark='# DOTFILES_START'
end_mark='# DOTFILES_END'

seed_rc() {
  local home="$1"
  mkdir -p "$home"
  printf '%s\n' '# before-sentinel bash' 'export SENTINEL_BASH=1' >"$home/.bashrc"
  printf '%s\n' '# before-sentinel zsh' 'export SENTINEL_ZSH=1' >"$home/.zshrc"
}

run_install() {
  local home="$1"
  env -u XDG_CONFIG_HOME HOME="$home" PATH="$run_path" bash "$repo_copy/bin/install"
}

snapshot_home() {
  local home="$1"
  (cd "$home" && find . -mindepth 1 | LC_ALL=C sort | while IFS= read -r p; do
    if [[ -L "$p" ]]; then
      printf 'L %s -> %s\n' "$p" "$(readlink "$p")"
    elif [[ -f "$p" ]]; then
      printf 'F %s %s\n' "$p" "$(sha256sum <"$p" | awk '{ print $1 }')"
    else
      printf 'D %s\n' "$p"
    fi
  done)
}

sha256_file() {
  sha256sum <"$1" | awk '{ print $1 }'
}

home1="$test_root/home1"
seed_rc "$home1"
# Retired commands: links into this checkout go, a user's own command stays.
mkdir -p "$home1/.local/bin"
ln -s "$repo_copy/agent/common/bin/meiseki" "$home1/.local/bin/meiseki"
ln -s "$repo_copy/agent/common/bin/meiseki-lint" "$home1/.local/bin/meiseki-lint"
ln -s "$repo_copy/agent/common/bin/review" "$home1/.local/bin/review"
ln -s "$repo_copy/agent/common/bin/yomiyasu-lint" "$home1/.local/bin/yomiyasu-lint"
ln -s "$repo_copy/config/tmux/bin/tmux-session-picker" "$home1/.local/bin/tmux-session-picker"
ln -s "$repo_copy/config/tmux/bin/tmux-mux" "$home1/.local/bin/tmux-mux"
ln -s /opt/elsewhere/meiseki-rewrite "$home1/.local/bin/meiseki-rewrite"
run_install "$home1" >"$test_root/run1.out"

# Every managed symlink points directly into the copied checkout.
managed_links="
.editorconfig .editorconfig
.ssh/config ssh/config
.config/git config/git
.config/nvim config/nvim
.config/tmux config/tmux
.config/herdr/config.toml config/herdr/config.toml
.config/cd4a/config.json config/cd4a/config.json
.local/bin/herdr-swap config/herdr/bin/herdr-swap
.codex/ergo.config.toml agent/codex/ergo.config.toml
.codex/hooks.json agent/codex/hooks.json
.codex/hooks agent/codex/hooks
.codex/herdr-agent-state.sh agent/codex/herdr-agent-state.sh
.codex/AGENTS.md agent/common/rules/GLOBAL.md
.gemini/AGENTS.md agent/common/rules/GLOBAL.md
.agents/skills agent/common/skills
.local/bin/sec bin/sec
.local/bin/notify-turn-end.sh agent/codex/hooks/notify-turn-end.sh
.local/bin/codex-worker agent/common/bin/codex-worker
.local/bin/dev-worker agent/common/bin/dev-worker
.local/bin/knowledge-guard agent/common/bin/knowledge-guard
.local/bin/agent-test agent/common/bin/agent-test
.local/bin/bump-tag agent/common/bin/bump-tag
.local/bin/with-timeout agent/common/bin/with-timeout
.local/bin/cd4a agent/common/bin/cd4a
.local/bin/orca-agents-setup agent/orca/setup
.config/sheldon/plugins.toml config/zsh/plugins.toml
"
while read -r link_rel target_rel; do
  [[ -n "$link_rel" ]] || continue
  link_path="$home1/$link_rel"
  expected="$repo_copy/$target_rel"
  if [[ ! -L "$link_path" ]]; then
    echo "managed link missing: $link_rel" >&2
    exit 1
  fi
  actual="$(readlink "$link_path")"
  if [[ "$actual" != "$expected" ]]; then
    echo "managed link $link_rel points to $actual (want $expected)" >&2
    exit 1
  fi
  if [[ "$(realpath "$link_path")" != "$(realpath "$expected")" ]]; then
    echo "managed link $link_rel does not resolve into the repo copy" >&2
    exit 1
  fi
done <<<"$managed_links"

for retired in meiseki meiseki-lint review tmux-session-picker tmux-mux yomiyasu-lint; do
  test ! -L "$home1/.local/bin/$retired"
  test ! -e "$home1/.local/bin/$retired"
done
test "$(readlink "$home1/.local/bin/meiseki-rewrite")" = /opt/elsewhere/meiseki-rewrite

# Fresh installs do not create ~/.claude or ~/.grok.
test ! -e "$home1/.claude" && test ! -L "$home1/.claude"
test ! -e "$home1/.grok" && test ! -L "$home1/.grok"

# Machine-local configs are placed as independent copies, never symlinks.
local_copies="
.codex/config.toml agent/codex/config.toml
"
while read -r copy_rel source_rel; do
  [[ -n "$copy_rel" ]] || continue
  copy_path="$home1/$copy_rel"
  if [[ -L "$copy_path" ]]; then
    echo "$copy_rel must be an independent copy, not a symlink" >&2
    exit 1
  fi
  test -f "$copy_path"
  cmp -s "$copy_path" "$repo_copy/$source_rel" \
    || { echo "$copy_rel must start as a copy of $source_rel" >&2; exit 1; }
done <<<"$local_copies"

# live file への machine-local な書き込みは、install を再実行しても上書きされない。
printf '%s\n' '# machine-local setting' >>"$home1/.codex/config.toml"
local_codex_sha="$(sha256_file "$home1/.codex/config.toml")"
# dev-worker defaults to neon / medium / task-worker, switches cleanly, and keeps its setting across reinstalls.
test "$(env -u XDG_CONFIG_HOME HOME="$home1" PATH="$run_path" "$home1/.local/bin/dev-worker")" = $'model: neon\neffort: medium\nsession: task-worker'
test "$(env -u XDG_CONFIG_HOME HOME="$home1" PATH="$run_path" "$home1/.local/bin/dev-worker" session)" = 'task-worker'
test "$(env -u XDG_CONFIG_HOME HOME="$home1" PATH="$run_path" "$home1/.local/bin/dev-worker" astra)" = $'model: astra\neffort: medium\nsession: task-worker'
test "$(env -u XDG_CONFIG_HOME HOME="$home1" PATH="$run_path" "$home1/.local/bin/dev-worker" session custom-workers)" = $'model: astra\neffort: medium\nsession: custom-workers'
run_install "$home1" >"$test_root/run-localkeep.out"
if [[ "$(sha256_file "$home1/.codex/config.toml")" != "$local_codex_sha" ]]; then
  echo 'install must not overwrite machine-local .codex/config.toml' >&2
  exit 1
fi
test "$(env -u XDG_CONFIG_HOME HOME="$home1" PATH="$run_path" "$home1/.local/bin/dev-worker")" = $'model: astra\neffort: medium\nsession: custom-workers'
test "$(env -u XDG_CONFIG_HOME HOME="$home1" PATH="$run_path" "$home1/.local/bin/dev-worker" neon)" = $'model: neon\neffort: medium\nsession: custom-workers'

# legacy の dotfiles symlink は内容を保ったまま独立した複製へ移行され、
# 退役した ~/.claude 向け symlink はこの checkout を指すものだけ除去される。
home_legacy="$test_root/home-legacy"
seed_rc "$home_legacy"
mkdir -p "$home_legacy/.codex" "$home_legacy/.claude/rules" "$home_legacy/.grok" "$home_legacy/.local/bin"
ln -s "$repo_copy/agent/codex/config.toml" "$home_legacy/.codex/config.toml"
ln -s /opt/elsewhere/review "$home_legacy/.local/bin/review"
ln -s /opt/elsewhere/yomiyasu-lint "$home_legacy/.local/bin/yomiyasu-lint"
ln -s "$repo_copy/agent/common/skills" "$home_legacy/.claude/skills"
ln -s "$repo_copy/agent/claude/hooks" "$home_legacy/.claude/hooks"
ln -s "$repo_copy/agent/common/rules/GLOBAL.md" "$home_legacy/.claude/rules/GLOBAL.md"
ln -s "$repo_copy/agent/claude/CLAUDE.md" "$home_legacy/.claude/CLAUDE.md"
ln -s "$repo_copy/agent/grok/hooks" "$home_legacy/.grok/hooks"
ln -s "$repo_copy/agent/common/skills" "$home_legacy/.grok/skills"
ln -s "$repo_copy/agent/common/rules/GLOBAL.md" "$home_legacy/.grok/AGENTS.md"
printf 'keep user claude config\n' >"$home_legacy/.claude/settings.json"
printf 'keep user grok config\n' >"$home_legacy/.grok/config.toml"
printf 'keep external target\n' >"$test_root/external-claude-rule"
ln -s "$test_root/external-claude-rule" "$home_legacy/.claude/GLOBAL.md"
run_install "$home_legacy" >"$test_root/run-legacy.out"
if [[ -L "$home_legacy/.codex/config.toml" ]]; then
  echo 'legacy .codex/config.toml symlink must be migrated to a copy' >&2
  exit 1
fi
cmp -s "$home_legacy/.codex/config.toml" \
  "$repo_copy/agent/codex/config.toml" \
  || { echo 'migration must preserve the live config contents' >&2; exit 1; }
for retired_claude in skills hooks rules/GLOBAL.md CLAUDE.md; do
  test ! -e "$home_legacy/.claude/$retired_claude" && test ! -L "$home_legacy/.claude/$retired_claude"
done
for retired_grok in hooks skills AGENTS.md; do
  test ! -e "$home_legacy/.grok/$retired_grok" && test ! -L "$home_legacy/.grok/$retired_grok"
done
test "$(cat "$home_legacy/.claude/settings.json")" = 'keep user claude config'
test "$(cat "$home_legacy/.grok/config.toml")" = 'keep user grok config'
test "$(readlink "$home_legacy/.claude/GLOBAL.md")" = "$test_root/external-claude-rule"
test "$(readlink "$home_legacy/.local/bin/review")" = /opt/elsewhere/review
test "$(readlink "$home_legacy/.local/bin/yomiyasu-lint")" = /opt/elsewhere/yomiyasu-lint

home_grok_link="$test_root/home-grok-link"
seed_rc "$home_grok_link"
mkdir -p "$home_grok_link/.grok"
ln -s "$repo_copy/agent/grok/config.toml" "$home_grok_link/.grok/config.toml"
run_install "$home_grok_link" >/dev/null
test ! -e "$home_grok_link/.grok/config.toml" && test ! -L "$home_grok_link/.grok/config.toml"

# 移行後は source から独立している (source を触っても live は動かない)。
# copy には .git が無いので、戻すのは checkout ではなく取っておいた控えである
# (`head -n -1` は GNU 拡張で、BSD head は負の行数を受け付けない)。
codex_src="$repo_copy/agent/codex/config.toml"
cp "$codex_src" "$test_root/config.toml.orig"
printf '%s\n' '# source-moved' >>"$codex_src"
if cmp -s "$home_legacy/.codex/config.toml" "$codex_src"; then
  echo 'migrated copy must be independent of the dotfiles source' >&2
  exit 1
fi
cp "$test_root/config.toml.orig" "$codex_src"

# 実体が repo に無い .deepl.json の link 項目は撤去済みであること。
if [[ -e "$home1/.config/.deepl.json" || -L "$home1/.config/.deepl.json" ]]; then
  echo '.deepl.json must not be linked anymore' >&2
  exit 1
fi

# rc block: 各 rc に marker がちょうど 1 組、内容はコピー先 repo を指し、
# 既存行は保全される。legacy root への参照は書かれない。
for rcname in .bashrc .zshrc; do
  rcfile="$home1/$rcname"
  test "$(grep -cFx "$start_mark" "$rcfile")" -eq 1
  test "$(grep -cFx "$end_mark" "$rcfile")" -eq 1
  grep -qF "$repo_copy/config/bash/exports.sh" "$rcfile"
  grep -qF 'before-sentinel' "$rcfile"
  if grep -qE "$legacy_re" "$rcfile"; then
    echo "$rcname must not reference ~/.dotfiles" >&2
    exit 1
  fi
done
grep -qF "$repo_copy/config/zsh/init.zsh" "$home1/.zshrc"
if grep -qF "$repo_copy/config/zsh/init.zsh" "$home1/.bashrc"; then
  echo '.bashrc must not source the zsh entry point' >&2
  exit 1
fi

# exports.sh prepends ~/.local/bin (where sec and other helpers live) and
# conditionally configures Android SDK / JAVA_HOME in both bash and zsh.
count_path_entry() {
  local path_value="$1" needle="$2"
  printf '%s' "$path_value" | tr ':' '\n' | grep -cFx "$needle" || true
}

shells=(bash)
if command -v zsh >/dev/null 2>&1; then
  shells+=(zsh)
fi

home_android="$test_root/home-android"
mkdir -p \
  "$home_android/.local/bin" \
  "$home_android/.local/share/android-sdk/platform-tools" \
  "$home_android/.local/share/android-sdk/cmdline-tools/latest/bin"

home_android_partial="$test_root/home-android-partial"
mkdir -p "$home_android_partial/.local/share/android-sdk/platform-tools"

for shell_bin in "${shells[@]}"; do
  # 1. Host without ~/.local/share/android-sdk: leave ANDROID_* unset and out of PATH.
  no_sdk_out="$(env -i HOME="$home1" PATH="$run_path" \
    EXPORTS_FILE="$repo_copy/config/bash/exports.sh" \
    "$shell_bin" -c '. "$EXPORTS_FILE"; printf "%s\n%s\n%s\n%s\n" "${ANDROID_HOME-<unset>}" "${ANDROID_SDK_ROOT-<unset>}" "${JAVA_HOME-<unset>}" "$PATH"')"
  {
    IFS= read -r actual_android_home
    IFS= read -r actual_sdk_root
    IFS= read -r actual_java_home
    IFS= read -r actual_path
  } <<<"$no_sdk_out"

  if [[ "$actual_android_home" != '<unset>' || "$actual_sdk_root" != '<unset>' ]]; then
    echo "exports.sh ($shell_bin) must leave ANDROID_HOME/ANDROID_SDK_ROOT unset when SDK is absent" >&2
    exit 1
  fi
  if [[ -d /usr/lib/jvm/java-17-openjdk ]]; then
    if [[ "$actual_java_home" != '/usr/lib/jvm/java-17-openjdk' ]]; then
      echo "exports.sh ($shell_bin) did not default JAVA_HOME to /usr/lib/jvm/java-17-openjdk" >&2
      exit 1
    fi
  elif [[ "$actual_java_home" != '<unset>' ]]; then
    echo "exports.sh ($shell_bin) must leave JAVA_HOME unset when java-17-openjdk is absent" >&2
    exit 1
  fi
  case ":$actual_path:" in
    *":$home1/.local/bin:"*) ;;
    *)
      echo "exports.sh ($shell_bin) did not add ~/.local/bin to PATH" >&2
      exit 1
      ;;
  esac
  case "$actual_path" in
    *android-sdk*)
      echo "exports.sh ($shell_bin) must not add android-sdk paths when SDK is absent" >&2
      exit 1
      ;;
  esac

  # 2. Host with ~/.local/share/android-sdk: export ANDROID_*, prepend SDK bins
  #    without duplicates on re-sourcing, and preserve pre-existing JAVA_HOME.
  sdk_root="$home_android/.local/share/android-sdk"
  sdk_out="$(env -i HOME="$home_android" PATH="$run_path" JAVA_HOME="/custom/jdk-override" \
    EXPORTS_FILE="$repo_copy/config/bash/exports.sh" \
    "$shell_bin" -c 'set -u; . "$EXPORTS_FILE"; . "$EXPORTS_FILE"; printf "%s\n%s\n%s\n%s\n" "${ANDROID_HOME-<unset>}" "${ANDROID_SDK_ROOT-<unset>}" "${JAVA_HOME-<unset>}" "$PATH"')"
  {
    IFS= read -r actual_android_home
    IFS= read -r actual_sdk_root
    IFS= read -r actual_java_home
    IFS= read -r actual_path
  } <<<"$sdk_out"

  if [[ "$actual_android_home" != "$sdk_root" ]]; then
    echo "exports.sh ($shell_bin) ANDROID_HOME=$actual_android_home (want $sdk_root)" >&2
    exit 1
  fi
  if [[ "$actual_sdk_root" != "$sdk_root" ]]; then
    echo "exports.sh ($shell_bin) ANDROID_SDK_ROOT=$actual_sdk_root (want $sdk_root)" >&2
    exit 1
  fi
  if [[ "$actual_java_home" != '/custom/jdk-override' ]]; then
    echo "exports.sh ($shell_bin) did not preserve pre-existing JAVA_HOME ($actual_java_home)" >&2
    exit 1
  fi
  case ":$actual_path:" in
    *":$sdk_root/platform-tools:$sdk_root/cmdline-tools/latest/bin:"*":$run_path:"* | \
    *":$sdk_root/platform-tools:"*":$sdk_root/cmdline-tools/latest/bin:"*":$run_path:"*) ;;
    *)
      echo "exports.sh ($shell_bin) did not prepend platform-tools before cmdline-tools/latest/bin: $actual_path" >&2
      exit 1
      ;;
  esac
  if [[ "$(count_path_entry "$actual_path" "$sdk_root/platform-tools")" -ne 1 ]]; then
    echo "exports.sh ($shell_bin) duplicated platform-tools in PATH: $actual_path" >&2
    exit 1
  fi
  if [[ "$(count_path_entry "$actual_path" "$sdk_root/cmdline-tools/latest/bin")" -ne 1 ]]; then
    echo "exports.sh ($shell_bin) duplicated cmdline-tools/latest/bin in PATH: $actual_path" >&2
    exit 1
  fi

  # 3. Partial SDK layout (only platform-tools present): do not add missing cmdline-tools.
  partial_root="$home_android_partial/.local/share/android-sdk"
  partial_path="$(env -i HOME="$home_android_partial" PATH="$run_path" \
    EXPORTS_FILE="$repo_copy/config/bash/exports.sh" \
    "$shell_bin" -c '. "$EXPORTS_FILE"; printf "%s" "$PATH"')"
  if [[ "$(count_path_entry "$partial_path" "$partial_root/platform-tools")" -ne 1 ]]; then
    echo "exports.sh ($shell_bin) did not add platform-tools for partial SDK: $partial_path" >&2
    exit 1
  fi
  if [[ "$(count_path_entry "$partial_path" "$partial_root/cmdline-tools/latest/bin")" -ne 0 ]]; then
    echo "exports.sh ($shell_bin) added missing cmdline-tools/latest/bin to PATH: $partial_path" >&2
    exit 1
  fi
done

# 2 回目の実行は状態を 1 bit も変えない (冪等)。
snap1="$(snapshot_home "$home1")"
run_install "$home1" >"$test_root/run2.out"
snap2="$(snapshot_home "$home1")"
if [[ "$snap1" != "$snap2" ]]; then
  echo 'second install run must not change any state:' >&2
  diff <(printf '%s\n' "$snap1") <(printf '%s\n' "$snap2") >&2 || true
  exit 1
fi
test "$(grep -cFx "$start_mark" "$home1/.bashrc")" -eq 1
test "$(grep -cFx "$start_mark" "$home1/.zshrc")" -eq 1

# 既存 block (legacy 内容) は丸ごと新内容へ置換され、前後の行は保全される。
home2="$test_root/home2"
seed_rc "$home2"
for rcname in .bashrc .zshrc; do
  {
    printf '%s\n' "$start_mark"
    # rc に書く fixture 行なので展開しない
    # shellcheck disable=SC2016
    printf '%s\n' '[ -f "$HOME/LEGACY/config/bash/exports.sh" ] && . "$HOME/LEGACY/config/bash/exports.sh"'
    printf '%s\n' "$end_mark"
    printf '%s\n' '# after-sentinel'
  } >>"$home2/$rcname"
done
run_install "$home2" >"$test_root/run-replace.out"
for rcname in .bashrc .zshrc; do
  rcfile="$home2/$rcname"
  test "$(grep -cFx "$start_mark" "$rcfile")" -eq 1
  test "$(grep -cFx "$end_mark" "$rcfile")" -eq 1
  if grep -qF 'LEGACY' "$rcfile"; then
    echo "old block content must be replaced in $rcname" >&2
    exit 1
  fi
  grep -qF "$repo_copy/config/bash/exports.sh" "$rcfile"
  grep -qF 'before-sentinel' "$rcfile"
  grep -qFx '# after-sentinel' "$rcfile"
done

# 破損時は preflight で全 rc を検証してから abort し、破損した rc だけで
# なく「どの rc にも」書き込まない。before/after は全 rc の hash で比べる。
expect_abort_all_rc_unchanged() {
  local home="$1" label="$2" outfile="$3"
  local before_bash before_zsh
  before_bash="$(sha256_file "$home/.bashrc")"
  before_zsh="$(sha256_file "$home/.zshrc")"
  if run_install "$home" >"$outfile" 2>&1; then
    echo "install must abort: $label" >&2
    exit 1
  fi
  if [[ "$before_bash" != "$(sha256_file "$home/.bashrc")" ]]; then
    echo "abort must leave .bashrc untouched: $label" >&2
    exit 1
  fi
  if [[ "$before_zsh" != "$(sha256_file "$home/.zshrc")" ]]; then
    echo "abort must leave .zshrc untouched: $label" >&2
    exit 1
  fi
}

# marker 破損 (start のみ) は全 rc を変えずに abort する。
home3="$test_root/home3"
seed_rc "$home3"
printf '%s\n' "$start_mark" 'broken content without end marker' >>"$home3/.bashrc"
expect_abort_all_rc_unchanged "$home3" 'broken marker pair in .bashrc' \
  "$test_root/run-broken.out"

# 異常が後段の rc にあるケース: bash は marker 無し (正常)、zsh は 2 組。
# preflight が先に全 rc を見るので、bash にも一切書かれない。
home4="$test_root/home4"
seed_rc "$home4"
for _ in 1 2; do
  printf '%s\n' "$start_mark" 'dup' "$end_mark" >>"$home4/.zshrc"
done
expect_abort_all_rc_unchanged "$home4" 'duplicated marker blocks in .zshrc' \
  "$test_root/run-dup.out"

# marker 順序逆 (end が先) も全 rc を変えずに abort する。
home5="$test_root/home5"
seed_rc "$home5"
printf '%s\n' "$end_mark" 'reversed' "$start_mark" >>"$home5/.zshrc"
expect_abort_all_rc_unchanged "$home5" 'reversed markers in .zshrc' \
  "$test_root/run-reversed.out"

echo "install relocatable test: pass"
