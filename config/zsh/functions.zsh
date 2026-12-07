# ==================================================
# Shell functions (recognized as commands, version-controlled)
# ==================================================

# Clipboard copy: read stdin and send to the local GUI clipboard when active,
# otherwise emit an OSC 52 sequence (with tmux DCS passthrough inside tmux)
# so remote SSH sessions copy to the client terminal's clipboard.
copy() {
  if [[ "$OSTYPE" == darwin* && -z "${SSH_TTY:-}${SSH_CONNECTION:-}" ]]; then
    pbcopy
  elif [[ -n "${WAYLAND_DISPLAY:-}" ]] && command -v wl-copy > /dev/null 2>&1; then
    wl-copy
  elif [[ -n "${DISPLAY:-}" ]] && command -v xclip > /dev/null 2>&1; then
    xclip -selection clipboard
  elif [[ -n "${DISPLAY:-}" ]] && command -v xsel > /dev/null 2>&1; then
    xsel --clipboard --input
  else
    local encoded seq
    encoded="$(base64 | tr -d '\r\n')"
    if [[ -n "${TMUX:-}" ]]; then
      seq="$(printf '\033Ptmux;\033\033]52;c;%s\a\033\\' "$encoded")"
    else
      seq="$(printf '\033]52;c;%s\a' "$encoded")"
    fi
    if [[ "${COPY_OSC52_FD:-}" == "1" ]]; then
      printf '%s' "$seq"
    elif [[ -w /dev/tty ]]; then
      printf '%s' "$seq" > /dev/tty
    elif [[ -t 1 ]]; then
      printf '%s' "$seq"
    else
      echo "copy: no clipboard backend or terminal available" >&2
      return 1
    fi
  fi
}

# Codex CLI + Amazon Ergo-1.0 on Amazon Bedrock (profile: ~/.codex/ergo.config.toml).
ergo() {
  if [[ -z "${AWS_BEARER_TOKEN_BEDROCK:-}" ]]; then
    echo "ergo: AWS_BEARER_TOKEN_BEDROCK is not set (run: sec set AWS_BEARER_TOKEN_BEDROCK <key>)" >&2
    return 1
  fi
  codex -p ergo "$@"
}

# tmux attach (outside) / switch (inside): pick a session with fzf, or pass a name
a() {
  command -v tmux > /dev/null 2>&1 || { echo "tmux not found" >&2; return 1; }
  local target="${1:-}"
  if [[ -z "$target" ]]; then
    local sessions
    sessions="$(tmux list-sessions -F '#S' 2> /dev/null)" || { echo "no tmux sessions" >&2; return 1; }
    sessions="$(sed '/^_/d' <<< "$sessions")"
    [[ -n "${TMUX:-}" ]] && sessions="$(grep -vxF "$(tmux display-message -p '#S')" <<< "$sessions")"
    [[ -z "$sessions" ]] && { echo "no other sessions" >&2; return 1; }
    target="$(fzf --reverse --prompt="session> " \
      --preview 'tmux list-windows -t {} -F "#I: #W (#{pane_current_command})"; echo; tmux capture-pane -ep -t {}' \
      --preview-window=right,65% <<< "$sessions")" || return
  fi
  [[ -z "$target" ]] && return
  if [[ -n "${TMUX:-}" ]]; then
    tmux switch-client -t "=$target"
  else
    tmux attach -t "=$target"
  fi
}
