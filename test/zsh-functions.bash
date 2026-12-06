#!/usr/bin/env bash
# Contract: zsh helper functions and abbreviations work across GUI and headless
# SSH sessions without requiring sheldon or local X11/Wayland clipboard tools.
# shellcheck disable=SC2016
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
functions_zsh="$repo_root/config/zsh/functions.zsh"
abbr_zsh="$repo_root/config/zsh/abbreviations.zsh"
test_root="$(mktemp -d)"
trap 'rm -rf "$test_root"' EXIT

fake_bin="$test_root/bin"
fake_home="$test_root/home"
fzf_input="$test_root/fzf-input"
tmux_log="$test_root/tmux.log"
mkdir -p "$fake_bin" "$fake_home/.fzf/bin"

# 1. abbreviations.zsh is a safe no-op when zsh-abbr (sheldon) is not loaded,
# and functions.zsh defines only the expected helpers without shadowing CLIs.
env -i HOME="$fake_home" PATH="/usr/bin:/bin" \
  zsh -f -c 'source "$1"' zsh "$abbr_zsh"
defined_funcs="$(env -i HOME="$fake_home" PATH="/usr/bin:/bin" \
  zsh -f -c 'source "$1"; print -l ${(ko)functions}' zsh "$functions_zsh")"
test "$defined_funcs" = "$(printf 'a\ncopy\nergo\nmfa')"

# 2. copy(): uses wl-copy on Wayland, xclip on X11, and OSC 52 on headless SSH
# (wrapping in DCS passthrough when inside tmux).
clip_log="$test_root/clip.log"
cat >"$fake_bin/wl-copy" <<'STUB'
#!/usr/bin/env bash
printf 'wl-copy:%s\n' "$(cat)" >"$CLIP_LOG"
STUB
cat >"$fake_bin/xclip" <<'STUB'
#!/usr/bin/env bash
printf 'xclip(%s):%s\n' "$*" "$(cat)" >"$CLIP_LOG"
STUB
chmod +x "$fake_bin/wl-copy" "$fake_bin/xclip"

# Wayland active -> wl-copy
printf 'hello' | env -i HOME="$fake_home" PATH="$fake_bin:/usr/bin:/bin" \
  OSTYPE=linux-gnu WAYLAND_DISPLAY=wayland-0 CLIP_LOG="$clip_log" \
  zsh -f -c 'source "$1"; copy' zsh "$functions_zsh"
test "$(cat "$clip_log")" = 'wl-copy:hello'

# X11 active -> xclip
printf 'world' | env -i HOME="$fake_home" PATH="$fake_bin:/usr/bin:/bin" \
  OSTYPE=linux-gnu DISPLAY=:0 CLIP_LOG="$clip_log" \
  zsh -f -c 'source "$1"; copy' zsh "$functions_zsh"
test "$(cat "$clip_log")" = 'xclip(-selection clipboard):world'

# Headless SSH (even if xclip is on PATH, DISPLAY is unset) -> OSC 52
: >"$clip_log"
osc_plain="$(printf 'secret-totp' | env -i HOME="$fake_home" \
  PATH="$fake_bin:/usr/bin:/bin" OSTYPE=linux-gnu CLIP_LOG="$clip_log" \
  COPY_OSC52_FD=1 \
  zsh -f -c 'source "$1"; copy' zsh "$functions_zsh")"
test ! -s "$clip_log"
expected_b64="$(printf 'secret-totp' | base64 | tr -d '\r\n')"
test "$osc_plain" = "$(printf '\033]52;c;%s\a' "$expected_b64")"

# Headless SSH inside tmux -> tmux DCS passthrough OSC 52
osc_tmux="$(printf 'secret-totp' | env -i HOME="$fake_home" \
  PATH="$fake_bin:/usr/bin:/bin" OSTYPE=linux-gnu TMUX='sock,1,0' \
  COPY_OSC52_FD=1 \
  zsh -f -c 'source "$1"; copy' zsh "$functions_zsh")"
test "$osc_tmux" = "$(printf "\033Ptmux;\033\033]52;c;%s\a\033\\\\" "$expected_b64")"

# Detached non-TTY stdout without controlling terminal -> fail cleanly without leaking OSC 52 to file
no_tty_out="$test_root/no-tty.out"
if setsid bash -c 'printf secret | env -i HOME="$1" PATH="/usr/bin:/bin" OSTYPE=linux-gnu zsh -f -c "source \"\$1\"; copy" zsh "$2" >"$3" 2>/dev/null' \
  _ "$fake_home" "$functions_zsh" "$no_tty_out"; then
  echo "copy must fail when neither GUI clipboard nor TTY is available" >&2
  exit 1
fi
test ! -s "$no_tty_out"

# macOS over SSH -> OSC 52 rather than remote pbcopy
osc_darwin_ssh="$(printf 'mac-ssh' | env -i HOME="$fake_home" \
  PATH="$fake_bin:/usr/bin:/bin" OSTYPE=darwin23.0 SSH_TTY=/dev/pts/1 \
  COPY_OSC52_FD=1 \
  zsh -f -c 'source "$1"; copy' zsh "$functions_zsh")"
expected_mac_b64="$(printf 'mac-ssh' | base64 | tr -d '\r\n')"
test "$osc_darwin_ssh" = "$(printf '\033]52;c;%s\a' "$expected_mac_b64")"

# 3. a(): lists non-underscore tmux sessions via fzf or attaches directly.
cat >"$fake_bin/tmux" <<'TMUX'
#!/usr/bin/env bash
case "$1" in
  display-message) printf '%s\n' current ;;
  list-sessions) printf '%s\n' current normal-one _internal normal-two ;;
  switch-client|attach|list-windows|capture-pane)
    printf '%s\n' "$*" >>"$ZSH_FUNC_TMUX_LOG"
    ;;
  *) exit 90 ;;
esac
TMUX
cat >"$fake_home/.fzf/bin/fzf" <<'FZF'
#!/usr/bin/env bash
tee "$ZSH_FUNC_FZF_INPUT" >/dev/null
sed -n '1p' "$ZSH_FUNC_FZF_INPUT"
FZF
chmod +x "$fake_bin/tmux" "$fake_home/.fzf/bin/fzf"

env -u TMUX PATH="$fake_home/.fzf/bin:$fake_bin:/usr/bin:/bin" \
  ZSH_FUNC_FZF_INPUT="$fzf_input" ZSH_FUNC_TMUX_LOG="$tmux_log" \
  zsh -f -u -c 'source "$1"; a' zsh "$functions_zsh"

cat >"$test_root/expected-a" <<'EXPECTED'
current
normal-one
normal-two
EXPECTED
cmp "$test_root/expected-a" "$fzf_input"
grep -Fx 'attach -t =current' "$tmux_log" >/dev/null

rm -f "$fzf_input" "$tmux_log"
env -u TMUX PATH="$fake_home/.fzf/bin:$fake_bin:/usr/bin:/bin" \
  ZSH_FUNC_FZF_INPUT="$fzf_input" ZSH_FUNC_TMUX_LOG="$tmux_log" \
  zsh -f -c 'source "$1"; a _internal' zsh "$functions_zsh"

test ! -e "$fzf_input"
grep -Fx 'attach -t =_internal' "$tmux_log" >/dev/null

echo "zsh functions test: pass"
