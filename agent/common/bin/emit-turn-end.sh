#!/bin/bash
set -euo pipefail

SELF_PATH="${BASH_SOURCE[0]}"
[[ ! -L "$SELF_PATH" ]] || exit 126
[[ "$SELF_PATH" == */* ]] || exit 126
SELF_PARENT="${SELF_PATH%/*}"
SELF_DIR="$(cd -- "$SELF_PARENT" && pwd -P)"
RUNTIME_PATHS="$SELF_DIR/.dotfiles-agent-runtime"
AGENT="${1:-unknown}"
STATUS="${2:-success}"
[[ -f "$RUNTIME_PATHS" && ! -L "$RUNTIME_PATHS" ]] || exit 126
CURL_BIN=""
HERDR_BIN=""
JQ_BIN=""
SEEN_CURL=0
SEEN_HERDR=0
SEEN_JQ=0
while IFS= read -r RUNTIME_LINE || [[ -n "$RUNTIME_LINE" ]]; do
    case "$RUNTIME_LINE" in
        CURL_BIN=*)
            [[ "$SEEN_CURL" -eq 0 ]] || exit 126
            CURL_BIN="${RUNTIME_LINE#CURL_BIN=}"
            SEEN_CURL=1
            ;;
        HERDR_BIN=*)
            [[ "$SEEN_HERDR" -eq 0 ]] || exit 126
            HERDR_BIN="${RUNTIME_LINE#HERDR_BIN=}"
            SEEN_HERDR=1
            ;;
        JQ_BIN=*)
            [[ "$SEEN_JQ" -eq 0 ]] || exit 126
            JQ_BIN="${RUNTIME_LINE#JQ_BIN=}"
            SEEN_JQ=1
            ;;
        *) exit 126 ;;
    esac
done <"$RUNTIME_PATHS"
[[ "$SEEN_CURL" -eq 1 && "$SEEN_HERDR" -eq 1 && "$SEEN_JQ" -eq 1 ]] || exit 126
for RUNTIME_VALUE in "$CURL_BIN" "$HERDR_BIN" "$JQ_BIN"; do
    [[ "$RUNTIME_VALUE" != *[$' \t\r\n']* ]] || exit 126
done
[[ -z "$CURL_BIN" || "$CURL_BIN" == /* ]] || exit 126
[[ -z "$HERDR_BIN" || "$HERDR_BIN" == /* ]] || exit 126
[[ -z "$JQ_BIN" || "$JQ_BIN" == /* ]] || exit 126

CONTEXT="${PWD##*/}"
[[ -n "${CONTEXT}" ]] || CONTEXT="project"

# Emit completion notices only when the workspace is quiescent so multi-agent
# workflows ring once at the end. Fail open if Herdr or jq cannot be queried.
workspace_quiescent() {
    [[ -n "$HERDR_BIN" && -x "$HERDR_BIN" ]] || return 0
    [[ -n "$JQ_BIN" && -x "$JQ_BIN" ]] || return 0
    [[ -n "${HERDR_PANE_ID:-}" && -n "${HERDR_WORKSPACE_ID:-}" ]] || return 0
    local agents statuses
    agents="$("$HERDR_BIN" agent list 2>/dev/null)" || return 0
    # $ws / $self are jq variables, not shell expansions.
    # shellcheck disable=SC2016
    statuses="$(printf '%s' "$agents" | "$JQ_BIN" -r \
        --arg ws "$HERDR_WORKSPACE_ID" --arg self "$HERDR_PANE_ID" '
        .result.agents[]?
        | select(.workspace_id == $ws and .pane_id != $self)
        | .agent_status' 2>/dev/null)" || return 0
    case "$statuses" in
        *working* | *blocked* | *unknown*) return 1 ;;
    esac
    return 0
}

# Prefer the Herdr workspace label, falling back to workspace ID or cwd basename.
workspace_display_name() {
    if [[ -n "${HERDR_WORKSPACE_ID:-}" ]]; then
        if [[ -n "$HERDR_BIN" && -x "$HERDR_BIN" && -n "$JQ_BIN" && -x "$JQ_BIN" ]]; then
            local workspaces label
            if workspaces="$("$HERDR_BIN" workspace list 2>/dev/null)"; then
                # $ws is a jq variable, not a shell expansion.
                # shellcheck disable=SC2016
                label="$(printf '%s' "$workspaces" | "$JQ_BIN" -r \
                    --arg ws "$HERDR_WORKSPACE_ID" '
                    .result.workspaces[]?
                    | select(.workspace_id == $ws)
                    | .label // empty' 2>/dev/null)" || label=""
                if [[ -n "$label" ]]; then
                    printf '%s' "$label"
                    return 0
                fi
            fi
        fi
        printf '%s' "$HERDR_WORKSPACE_ID"
        return 0
    fi
    printf '%s' "$CONTEXT"
}

# Post to MOCA_URL/notify when configured. Waiting, permission, and abnormal
# exits require human attention and bypass the quiescence check.
NOTIFY=1
if [[ "$STATUS" == "success" ]] && ! workspace_quiescent; then
    NOTIFY=0
fi
if [[ -n "${MOCA_URL:-}" && -n "$CURL_BIN" && -x "$CURL_BIN" \
    && "$NOTIFY" -eq 1 ]]; then
    case "${STATUS}" in
        success) MSG="$(workspace_display_name)が完了しました" ;;
        waiting) MSG="${AGENT}が確認を求めています" ;;
        permission) MSG="${CONTEXT}でファイル操作の許可が必要です" ;;
        *)       MSG="${AGENT}が${STATUS}で終了しました" ;;
    esac
    "$CURL_BIN" -fsS -m 5 -X POST -H 'Content-Type: text/plain' \
        --data "${MSG}" "${MOCA_URL%/}/notify" >/dev/null 2>&1 || true
fi
