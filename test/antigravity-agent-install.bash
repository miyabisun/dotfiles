#!/usr/bin/env bash
# Contract: bin/install wires Antigravity CLI (agy): the shared rules
# and a machine-local MCP config seed.
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
install_script="$repo_root/bin/install"
mcp_template="$repo_root/agent/antigravity/mcp_config.json"
test_root="$(mktemp -d)"
trap 'rm -rf "$test_root"' EXIT

tool_bin="$test_root/tools"
mkdir -p "$tool_bin"
for tool_name in tmux curl sheldon; do
  printf '#!/bin/bash\nexit 0\n' >"$tool_bin/$tool_name"
  chmod 0755 "$tool_bin/$tool_name"
done
# agy is not on this PATH: bin/install must not need it.
test_path="$tool_bin:/usr/bin:/bin"
if PATH="$test_path" command -v agy >/dev/null 2>&1; then
  echo 'test setup: agy must not be on the test PATH' >&2
  exit 1
fi

run_install() {
  HOME="$1" PATH="$test_path" /bin/bash "$install_script" >/dev/null
}

assert_link() {
  local path="$1" expected="$repo_root/$2"
  if [ ! -L "$path" ] || [ "$(readlink "$path")" != "$expected" ]; then
    echo "expected $path -> $expected, got: $(readlink "$path" || echo none)" >&2
    exit 1
  fi
}

assert_seeded() {
  local live="$1/.gemini/config/mcp_config.json"
  if [ -L "$live" ] || ! cmp -s "$live" "$mcp_template"; then
    echo "expected $live to be a copy of the template" >&2
    exit 1
  fi
}

snapshot() {
  (cd "$1" && find . -printf '%p %y %l\n' | sort \
    && find . -type f -exec sha256sum {} + | sort)
}

# 1. Fresh home without ~/.gemini.
fresh="$test_root/fresh"
mkdir -p "$fresh"
run_install "$fresh"
assert_link "$fresh/.gemini/AGENTS.md" "agent/common/rules/GLOBAL.md"
for retired_dir in rules agents; do
  if [ -e "$fresh/.gemini/config/$retired_dir" ] || [ -L "$fresh/.gemini/config/$retired_dir" ]; then
    echo "unexpected $fresh/.gemini/config/$retired_dir" >&2
    exit 1
  fi
done
assert_seeded "$fresh"

# 4. A second run changes nothing and succeeds.
before="$(snapshot "$fresh")"
run_install "$fresh"
if [ "$before" != "$(snapshot "$fresh")" ]; then
  echo 'second bin/install changed the home' >&2
  exit 1
fi

# 2. agy's first run leaves an empty or whitespace-only mcp_config.json: treat it as unseeded.
empty="$test_root/empty"
mkdir -p "$empty/.gemini/config"
printf '  \n\t\n' >"$empty/.gemini/config/mcp_config.json"
run_install "$empty"
assert_seeded "$empty"

# 3. A registered config without retired servers is kept byte for byte.
kept="$test_root/kept"
mkdir -p "$kept/.gemini/config"
printf '{"mcpServers":{"local":{"serverUrl":"http://example.invalid/mcp"}}}' \
  >"$kept/.gemini/config/mcp_config.json"
kept_before="$(sha256sum <"$kept/.gemini/config/mcp_config.json")"
run_install "$kept"
test "$kept_before" = "$(sha256sum <"$kept/.gemini/config/mcp_config.json")"

# 3b. Retired gpu-switch / agent-talk MCP entries are removed while keeping local entries.
retired_mcp="$test_root/retired-mcp"
mkdir -p "$retired_mcp/.gemini/config"
cat >"$retired_mcp/.gemini/config/mcp_config.json" <<'JSON'
{
  "mcpServers": {
    "gpu-switch": {
      "serverUrl": "http://127.0.0.1:5019/mcp"
    },
    "local": {
      "serverUrl": "http://example.invalid/mcp"
    }
  }
}
JSON
run_install "$retired_mcp"
python3 - "$retired_mcp/.gemini/config/mcp_config.json" <<'PY'
import json, pathlib, sys
servers = json.loads(pathlib.Path(sys.argv[1]).read_text())["mcpServers"]
assert set(servers) == {"local"}, servers
PY

# 3c. Non-object JSON in mcp_config.json does not crash bin/install.
non_obj="$test_root/non-obj"
mkdir -p "$non_obj/.gemini/config"
printf '[]\n' >"$non_obj/.gemini/config/mcp_config.json"
run_install "$non_obj"
test "$(cat "$non_obj/.gemini/config/mcp_config.json")" = '[]'

# 5. Retired symlinks ~/.gemini/config/{rules,agents} pointing to this checkout
# are removed, while user-managed directories are preserved.
retired="$test_root/retired"
mkdir -p "$retired/.gemini/config"
for retired_dir in rules agents; do
  ln -s "$repo_root/agent/antigravity/$retired_dir" "$retired/.gemini/config/$retired_dir"
done
run_install "$retired"
for retired_dir in rules agents; do
  if [ -L "$retired/.gemini/config/$retired_dir" ] || [ -e "$retired/.gemini/config/$retired_dir" ]; then
    echo "retired symlink $retired/.gemini/config/$retired_dir was not removed" >&2
    exit 1
  fi
done

custom="$test_root/custom"
for retired_dir in rules agents; do
  mkdir -p "$custom/.gemini/config/$retired_dir"
  printf 'custom\n' >"$custom/.gemini/config/$retired_dir/custom.md"
done
run_install "$custom"
for retired_dir in rules agents; do
  test -f "$custom/.gemini/config/$retired_dir/custom.md"
done

echo 'antigravity agent install test: pass'
