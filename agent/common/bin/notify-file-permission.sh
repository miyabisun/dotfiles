#!/bin/bash
set -euo pipefail

# Refuse symlinked invocations; emit-turn-end.sh validates .dotfiles-agent-runtime.
SELF_PATH="${BASH_SOURCE[0]}"
[[ ! -L "$SELF_PATH" ]] || exit 126
[[ "$SELF_PATH" == */* ]] || exit 126
SELF_PARENT="${SELF_PATH%/*}"
SELF_DIR="$(cd -- "$SELF_PARENT" && pwd -P)"
RUNTIME_PATHS="$SELF_DIR/.dotfiles-agent-runtime"
EMITTER="$SELF_DIR/emit-turn-end.sh"
[[ -f "$RUNTIME_PATHS" && ! -L "$RUNTIME_PATHS" ]] || exit 126
[[ -f "$EMITTER" && -x "$EMITTER" && ! -L "$EMITTER" ]] || exit 126

exec "$EMITTER" "${1:-unknown}" permission
