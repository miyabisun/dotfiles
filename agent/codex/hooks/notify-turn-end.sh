#!/usr/bin/env bash
set -euo pipefail

# Codex appends one JSON notification argument to the configured command.
PAYLOAD="${1:-}"
THREAD_ID=""
if [[ "${PAYLOAD}" =~ \"thread-id\"[[:space:]]*:[[:space:]]*\"([^\"]+)\" ]]; then
    THREAD_ID="${BASH_REMATCH[1]}"
fi

# Resolve one symlink hop so invocations via ~/.local/bin reach sibling scripts.
SELF_PATH="${BASH_SOURCE[0]}"
if [[ -L "${SELF_PATH}" ]]; then
    SELF_PATH="$(readlink "${SELF_PATH}")"
fi
SELF_DIR="$(cd -- "$(dirname -- "${SELF_PATH}")" && pwd -P)"

# Suppress completion announcements from every subagent kind, including the
# automatic approval reviewer. If identification fails, preserve the parent's
# notification rather than silently dropping it.
if [[ -n "${THREAD_ID}" ]] \
    && bash "${SELF_DIR}/is-subagent.sh" "${THREAD_ID}"; then
    exit 0
fi

# Workspace quiescence gating belongs to emit-turn-end.sh.
exec bash "${CODEX_NOTIFY_EMITTER:-${HOME}/.local/bin/emit-turn-end.sh}" codex success
