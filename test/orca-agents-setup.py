#!/usr/bin/env python3
"""Tests for agent/orca/setup: dedicated Orca HOME setup, hooks merge, and RPC config."""
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import threading
import tomllib

REPO = Path(__file__).resolve().parents[1]
SETUP_PATH = REPO / "agent/orca/setup"


def load_module():
    loader = importlib.machinery.SourceFileLoader("orca_agents_setup", str(SETUP_PATH))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    assert spec is not None
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


def run_unit_tests(mod):
    # 1. merge_codex_hooks keeps Orca hooks at index 0, appends dotfiles dev hooks,
    # excludes Herdr-only hooks, and is idempotent across repeated runs.
    source_hooks = json.loads((REPO / "agent/codex/hooks.json").read_text())
    orca_hook_cmd = ': orca-agent-hook-form=2; /bin/sh "$HOME/.orca/agent-hooks/codex-hook.sh"'
    existing = {
        "hooks": {
            "SessionStart": [{"hooks": [{"type": "command", "command": orca_hook_cmd, "timeout": 10}]}],
            "PreToolUse": [{"hooks": [{"type": "command", "command": orca_hook_cmd, "timeout": 10}]}],
            "PostToolUse": [{"hooks": [{"type": "command", "command": orca_hook_cmd, "timeout": 10}]}],
            "Stop": [{"hooks": [{"type": "command", "command": orca_hook_cmd, "timeout": 10}]}],
        }
    }
    merged1 = mod.merge_codex_hooks(existing, source_hooks)
    merged2 = mod.merge_codex_hooks(merged1, source_hooks)
    assert merged1 == merged2, "merge_codex_hooks must be idempotent"

    # Orca hooks stay at index 0 so Orca's [hooks.state."...:0:0"] trust hashes remain valid.
    for event in ("SessionStart", "PreToolUse", "PostToolUse", "Stop"):
        assert merged1["hooks"][event][0]["hooks"][0]["command"] == orca_hook_cmd

    # Herdr-only SessionStart hook must not be imported into Orca HOME.
    session_cmds = [h["command"] for g in merged1["hooks"]["SessionStart"] for h in g["hooks"]]
    assert not any("herdr-agent-state.sh" in c for c in session_cmds), session_cmds

    # Dotfiles dev hooks are present once each (no PostToolUse dev hook).
    pre_cmds = [h["command"] for g in merged1["hooks"]["PreToolUse"] for h in g["hooks"]]
    post_cmds = [h["command"] for g in merged1["hooks"]["PostToolUse"] for h in g["hooks"]]
    stop_cmds = [h["command"] for g in merged1["hooks"]["Stop"] for h in g["hooks"]]
    assert sum("agent-test" in c for c in pre_cmds) == 1
    assert post_cmds == [orca_hook_cmd], post_cmds
    assert sum("agent-test" in c for c in stop_cmds) == 1
    assert mod.count_duplicate_hooks(merged1) == 0

    # 1b. merge_codex_hooks idempotently strips retired yomiyasu-lint-markdown.sh hooks and
    # any groups/events emptied by their removal, while keeping Orca index 0 and user/agent-test hooks.
    stale_yomiyasu_cmd = 'bash "$HOME/.codex/hooks/yomiyasu-lint-markdown.sh"'
    stale_existing = {
        "hooks": {
            "SessionStart": [{"hooks": [{"type": "command", "command": orca_hook_cmd, "timeout": 10}]}],
            "PreToolUse": [
                {"hooks": [{"type": "command", "command": orca_hook_cmd, "timeout": 10}]},
                {"matcher": "^Bash$", "hooks": [{"type": "command", "command": 'python3 "$HOME/.local/bin/agent-test" hook', "timeout": 30}]},
            ],
            "PostToolUse": [
                {"hooks": [{"type": "command", "command": orca_hook_cmd, "timeout": 10}]},
                {
                    "matcher": "^apply_patch$",
                    "hooks": [
                        {
                            "type": "command",
                            "command": stale_yomiyasu_cmd,
                            "timeout": 60,
                            "statusMessage": "Markdown の日本語 lint (yomiyasu)",
                        }
                    ],
                },
            ],
            "Stop": [{"hooks": [{"type": "command", "command": orca_hook_cmd, "timeout": 10}]}],
        }
    }
    pruned1 = mod.merge_codex_hooks(stale_existing, source_hooks)
    pruned2 = mod.merge_codex_hooks(pruned1, source_hooks)
    assert pruned1 == pruned2, "pruning retired hooks must be idempotent"
    assert pruned1["hooks"]["PostToolUse"] == [
        {"hooks": [{"type": "command", "command": orca_hook_cmd, "timeout": 10}]}
    ]
    assert pruned1["hooks"]["PreToolUse"][0]["hooks"][0]["command"] == orca_hook_cmd
    assert pruned1["hooks"]["Stop"][0]["hooks"][0]["command"] == orca_hook_cmd
    assert not any(
        "yomiyasu-lint-markdown.sh" in h.get("command", "")
        for groups in pruned1["hooks"].values()
        for g in groups
        for h in g.get("hooks", [])
    )

    # Event emptied solely by retired hook pruning is removed; mixed groups retain sibling hooks.
    only_stale = {
        "hooks": {
            "PostToolUse": [
                {"matcher": "^apply_patch$", "hooks": [{"type": "command", "command": stale_yomiyasu_cmd}]},
            ]
        }
    }
    pruned_only = mod.merge_codex_hooks(only_stale, source_hooks)
    assert "PostToolUse" not in pruned_only["hooks"], pruned_only["hooks"]

    mixed_group = {
        "hooks": {
            "PostToolUse": [
                {
                    "matcher": "^apply_patch$",
                    "hooks": [
                        {"type": "command", "command": "echo keep-user-hook"},
                        {"type": "command", "command": stale_yomiyasu_cmd},
                    ],
                }
            ]
        }
    }
    pruned_mixed = mod.merge_codex_hooks(mixed_group, source_hooks)
    assert pruned_mixed["hooks"]["PostToolUse"] == [
        {"matcher": "^apply_patch$", "hooks": [{"type": "command", "command": "echo keep-user-hook"}]}
    ]

    # 2. update_codex_config_toml preserves Orca hooks.state and adds safe defaults & features.
    existing_toml = (
        '[hooks.state."/tmp/orca/.codex/hooks.json:session_start:0:0"]\n'
        'enabled = true\n'
        'trusted_hash = "sha256:abc123"\n'
    )
    updated1 = mod.update_codex_config_toml(existing_toml)
    updated2 = mod.update_codex_config_toml(updated1)
    assert updated1 == updated2, "update_codex_config_toml must be idempotent"
    parsed = tomllib.loads(updated1)
    assert parsed["approval_policy"] == "never"
    assert parsed["sandbox_mode"] == "danger-full-access"
    assert parsed["model_reasoning_effort"] == "medium"
    assert parsed["service_tier"] == "default"
    assert parsed["features"]["hooks"] is True
    assert parsed["features"]["multi_agent"] is False
    assert parsed["hooks"]["state"]["/tmp/orca/.codex/hooks.json:session_start:0:0"]["trusted_hash"] == "sha256:abc123"

    # Existing user choices in top-level keys or custom tables are preserved,
    # while hooks = true and multi_agent = false are enforced idempotently.
    custom_toml = (
        'approval_policy = "untrusted"\n'
        'sandbox_mode = "workspace-write"\n'
        'model_reasoning_effort = "low"\n'
        '\n'
        '[features]\n'
        'hooks = false\n'
        'multi_agent = true\n'
        'custom_flag = true\n'
        '\n'
        '[mcp_servers.custom]\n'
        'command = "keep-me"\n'
    )
    updated_custom = mod.update_codex_config_toml(custom_toml)
    parsed_custom = tomllib.loads(updated_custom)
    assert parsed_custom["approval_policy"] == "untrusted"
    assert parsed_custom["sandbox_mode"] == "workspace-write"
    assert parsed_custom["model_reasoning_effort"] == "low"
    assert parsed_custom["service_tier"] == "default"
    assert parsed_custom["features"]["hooks"] is True
    assert parsed_custom["features"]["multi_agent"] is False
    assert parsed_custom["features"]["custom_flag"] is True
    assert parsed_custom["mcp_servers"]["custom"]["command"] == "keep-me"
    assert mod.update_codex_config_toml(updated_custom) == updated_custom

    # 3. update_managed_block inserts, replaces idempotently, and rejects broken markers.
    block = mod.render_shell_env_block()
    rc1 = mod.update_managed_block("# user line\n", block)
    assert "# user line\n" in rc1
    assert mod.update_managed_block(rc1, block) == rc1
    try:
        mod.update_managed_block("# DOTFILES_ORCA_START\nbroken\n", block)
        raise AssertionError("expected ValueError on unmatched marker")
    except ValueError:
        pass


def run_integration_test():
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        host_home = root / "host-home"
        orca_home = host_home / ".local/share/orca-ide/home"
        user_data = orca_home / ".config/orca"
        fake_bin = root / "fake-bin"
        for d in (
            host_home / ".codex",
            host_home / ".gemini/config",
            host_home / ".local/bin",
            orca_home / ".codex",
            orca_home / ".gemini/config",
            user_data,
            fake_bin,
        ):
            d.mkdir(parents=True, exist_ok=True)

        # Host files (including symlinked ~/.codex/hooks.json) must remain completely untouched.
        host_codex_hooks = host_home / ".codex/hooks.json"
        host_codex_hooks.symlink_to(REPO / "agent/codex/hooks.json")
        host_codex_cfg = host_home / ".codex/config.toml"
        host_codex_cfg.write_text('approval_policy = "never"\n')
        host_gemini_hooks = host_home / ".gemini/config/hooks.json"
        host_gemini_hooks.write_text('{"herdr":{"PreInvocation":[]}}\n')
        host_snapshots = {
            host_codex_cfg: host_codex_cfg.read_bytes(),
            host_gemini_hooks: host_gemini_hooks.read_bytes(),
            REPO / "agent/codex/hooks.json": (REPO / "agent/codex/hooks.json").read_bytes(),
        }

        # Seed a symlinked hooks.json inside orca_home containing a stale yomiyasu hook to verify
        # it gets converted to a regular file (without mutating the target) and strips retired hooks.
        sentinel_target = root / "sentinel-hooks.json"
        sentinel_initial = json.dumps(
            {
                "hooks": {
                    "PostToolUse": [
                        {
                            "matcher": "^apply_patch$",
                            "hooks": [
                                {
                                    "type": "command",
                                    "command": 'bash "$HOME/.codex/hooks/yomiyasu-lint-markdown.sh"',
                                    "timeout": 60,
                                }
                            ],
                        }
                    ]
                }
            }
        ) + "\n"
        sentinel_target.write_text(sentinel_initial)
        (orca_home / ".codex/hooks.json").symlink_to(sentinel_target)
        (orca_home / ".gemini/config/hooks.json").write_text('{"orca-status":{"Stop":[]}}\n')
        (orca_home / ".local/bin").mkdir(parents=True, exist_ok=True)
        (orca_home / ".local/bin/review").symlink_to(REPO / "agent/common/bin/review")
        (orca_home / ".local/bin/yomiyasu-lint").symlink_to(REPO / "agent/common/bin/yomiyasu-lint")

        # Fake orca-ide CLI that installs Orca's codex hook idempotently on `agent hooks on`.
        orca_stub = fake_bin / "orca-ide"
        orca_stub.write_text(
            "#!/usr/bin/env python3\n"
            "import json, os, sys\n"
            "from pathlib import Path\n"
            "args = sys.argv[1:]\n"
            "home = Path(os.environ['ORCA_IDE_HOME'])\n"
            "if args == ['agent', 'hooks', 'on']:\n"
            "    p = home / '.codex/hooks.json'\n"
            "    data = json.loads(p.read_text()) if p.exists() else {'hooks': {}}\n"
            "    cmd = ': orca-agent-hook-form=2; /bin/sh \"$HOME/.orca/agent-hooks/codex-hook.sh\"'\n"
            "    for ev in ('SessionStart', 'PreToolUse', 'PostToolUse', 'Stop'):\n"
            "        groups = data.setdefault('hooks', {}).setdefault(ev, [])\n"
            "        if not any(h.get('command') == cmd for g in groups for h in g.get('hooks', [])):\n"
            "            groups.insert(0, {'hooks': [{'type': 'command', 'command': cmd, 'timeout': 10}]})\n"
            "    p.write_text(json.dumps(data, indent=2) + '\\n')\n"
            "    sys.exit(0)\n"
            "if args == ['agent', 'hooks', 'status']:\n"
            "    print('agentStatusHooksEnabled: true')\n"
            "    print(f'codex: installed ({home}/.codex/hooks.json)')\n"
            "    print(f'antigravity: installed ({home}/.gemini/config/hooks.json)')\n"
            "    sys.exit(0)\n"
            "sys.exit(1)\n"
        )
        orca_stub.chmod(0o755)

        # Fake codex and agy binaries for non-secret auth status checks.
        (fake_bin / "codex").write_text("#!/bin/sh\necho 'Not logged in'\nexit 1\n")
        (fake_bin / "codex").chmod(0o755)
        (fake_bin / "agy").write_text(
            "#!/bin/sh\n"
            "if [ \"${AGY_CLI_FORCE_FILE_TOKEN_STORAGE:-}\" != '1' ]; then\n"
            "  echo 'Error: missing AGY_CLI_FORCE_FILE_TOKEN_STORAGE=1' >&2\n"
            "  exit 1\n"
            "fi\n"
            "echo 'Signed in as user@example.com (Google OAuth).'\n"
            "exit 0\n"
        )
        (fake_bin / "agy").chmod(0o755)

        # Fake local orcad Unix socket server tracking settings RPC mutations.
        sock_path = user_data / "test-orcad.sock"
        secret_token = "test-runtime-secret-token-never-print"
        (user_data / "orca-runtime.json").write_text(
            json.dumps({
                "runtimeId": "test-rt",
                "pid": os.getpid(),
                "authToken": secret_token,
                "transports": [{"kind": "unix", "endpoint": str(sock_path)}],
            })
        )

        rpc_state = {
            "settings": {
                "agentDefaultSurface": "terminal",
                "agentStatusHooksEnabled": False,
                "nativeChatPermissionMode": "ask",
                "antigravityGoogleSignIn": "auto",
            },
            "agentPermissionDefault": "ask",
            "agentDefaultEnv": {},
            "calls": [],
        }
        stop_event = threading.Event()

        def serve():
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as srv:
                srv.bind(str(sock_path))
                srv.listen(16)
                srv.settimeout(0.2)
                while not stop_event.is_set():
                    try:
                        conn, _ = srv.accept()
                    except TimeoutError:
                        continue
                    with conn:
                        conn.settimeout(2)
                        line = conn.makefile().readline()
                        if not line:
                            continue
                        req = json.loads(line)
                        assert req["authToken"] == secret_token
                        method = req["method"]
                        params = req.get("params") or {}
                        rpc_state["calls"].append((method, params))
                        if method == "settings.mutateAgentLaunch":
                            if params.get("type") == "permission":
                                rpc_state["agentPermissionDefault"] = params["choice"]
                            elif params.get("type") == "environment-set":
                                env_map = rpc_state["agentDefaultEnv"].setdefault(params["agent"], {})
                                env_map[params["name"]] = params["value"]
                            resp = {"id": req["id"], "ok": True, "result": {"settings": {}}}
                        elif method == "settings.update":
                            rpc_state["settings"].update(params)
                            resp = {"id": req["id"], "ok": True, "result": {"settings": rpc_state["settings"]}}
                        elif method == "settings.get":
                            resp = {
                                "id": req["id"],
                                "ok": True,
                                "result": {
                                    "settings": {
                                        **rpc_state["settings"],
                                        "agentDefaultEnv": rpc_state["agentDefaultEnv"],
                                    }
                                },
                            }
                        elif method == "settings.getAgentLaunch":
                            choice = rpc_state["agentPermissionDefault"]
                            codex_args = (
                                "-a on-request -s read-only -c approvals_reviewer=user"
                                if choice == "ask"
                                else "--dangerously-bypass-approvals-and-sandbox"
                            )
                            agy_args = "" if choice == "ask" else "--dangerously-skip-permissions"
                            resp = {
                                "id": req["id"],
                                "ok": True,
                                "result": {
                                    "settings": {
                                        "permissionMode": "manual" if choice == "ask" else "yolo",
                                        "agentPermission": {"default": choice, "overrides": {}},
                                        "agentDefaultArgs": {"codex": codex_args, "antigravity": agy_args},
                                        "environmentNames": {
                                            k: sorted(v.keys()) for k, v in rpc_state["agentDefaultEnv"].items()
                                        },
                                    }
                                },
                            }
                        else:
                            resp = {"id": req["id"], "ok": False, "error": {"code": "unknown", "message": method}}
                        conn.sendall((json.dumps(resp) + "\n").encode())

        thread = threading.Thread(target=serve, daemon=True)
        thread.start()
        try:
            env = {
                "HOME": str(host_home),
                "ORCA_HOST_HOME": str(host_home),
                "ORCA_IDE_HOME": str(orca_home),
                "ORCA_USER_DATA_PATH": str(user_data),
                "PATH": f"{fake_bin}:/usr/bin:/bin",
            }

            # Safety guard: refusing when ORCA_IDE_HOME == ORCA_HOST_HOME.
            bad_env = dict(env, ORCA_IDE_HOME=str(host_home))
            bad = subprocess.run([str(SETUP_PATH), "apply"], env=bad_env, capture_output=True, text=True)
            assert bad.returncode != 0, "setup must refuse when ORCA_IDE_HOME resolves to host HOME"

            # First apply + repeated apply must be idempotent and emit valid JSON on --json.
            for run_idx in range(3):
                res = subprocess.run(
                    [str(SETUP_PATH), "apply", "--orca-bin", str(orca_stub), "--json"],
                    env=env,
                    capture_output=True,
                    text=True,
                )
                assert res.returncode == 0, (run_idx, res.stdout, res.stderr)
                assert secret_token not in res.stdout + res.stderr
                parsed_apply = json.loads(res.stdout)
                assert parsed_apply["ok"] is True
                assert parsed_apply["runtime_applied"] is True

            # Verify symlinked hooks.json in orca_home became a regular file and sentinel stayed untouched.
            orca_hooks_path = orca_home / ".codex/hooks.json"
            assert orca_hooks_path.is_file() and not orca_hooks_path.is_symlink()
            assert sentinel_target.read_text() == sentinel_initial

            # Verify host files stayed byte-for-byte unchanged and symlink stayed intact.
            assert host_codex_hooks.is_symlink()
            assert os.readlink(host_codex_hooks) == str(REPO / "agent/codex/hooks.json")
            for p, content in host_snapshots.items():
                assert p.read_bytes() == content, f"host/repo file modified: {p}"

            # Verify shared rules, skills, hooks dir, and helper bins are linked in orca_home,
            # while checkout-targeted retired symlinks were removed.
            assert os.readlink(orca_home / ".agents/skills") == str(REPO / "agent/common/skills")
            assert os.readlink(orca_home / ".codex/AGENTS.md") == str(REPO / "agent/common/rules/GLOBAL.md")
            assert os.readlink(orca_home / ".gemini/AGENTS.md") == str(REPO / "agent/common/rules/GLOBAL.md")
            assert os.readlink(orca_home / ".codex/hooks") == str(REPO / "agent/codex/hooks")
            assert os.readlink(orca_home / ".local/bin/agent-test") == str(REPO / "agent/common/bin/agent-test")
            for retired_bin in ("review", "yomiyasu-lint"):
                assert not (orca_home / ".local/bin" / retired_bin).exists()
                assert not (orca_home / ".local/bin" / retired_bin).is_symlink()

            # User-owned symlinks pointing elsewhere must stay untouched across apply.
            (orca_home / ".local/bin/review").symlink_to("/opt/elsewhere/review")
            (orca_home / ".local/bin/yomiyasu-lint").symlink_to("/opt/elsewhere/yomiyasu-lint")
            res_ext = subprocess.run(
                [str(SETUP_PATH), "apply", "--orca-bin", str(orca_stub), "--skip-runtime"],
                env=env,
                capture_output=True,
                text=True,
            )
            assert res_ext.returncode == 0, res_ext.stderr
            assert os.readlink(orca_home / ".local/bin/review") == "/opt/elsewhere/review"
            assert os.readlink(orca_home / ".local/bin/yomiyasu-lint") == "/opt/elsewhere/yomiyasu-lint"
            (orca_home / ".local/bin/review").unlink()
            (orca_home / ".local/bin/yomiyasu-lint").unlink()

            # Verify RPC applied full-access permission, Terminal default, status hooks, and headless agy env.
            assert rpc_state["agentPermissionDefault"] == "full-access"
            assert rpc_state["settings"]["agentDefaultSurface"] == "terminal"
            assert rpc_state["settings"]["agentStatusHooksEnabled"] is True
            assert rpc_state["settings"]["nativeChatPermissionMode"] == "full-access"
            assert rpc_state["agentDefaultEnv"]["antigravity"]["AGY_CLI_FORCE_FILE_TOKEN_STORAGE"] == "1"

            # Verify bash and zsh rc/profile files all carry the managed block with file token storage.
            for rc_name in (".bashrc", ".profile", ".zshrc", ".zprofile"):
                rc_text = (orca_home / rc_name).read_text(encoding="utf-8")
                assert "AGY_CLI_FORCE_FILE_TOKEN_STORAGE=1" in rc_text, rc_name

            # Verify every dotfiles dev hook in orca_home/.codex/hooks.json executes cleanly with HOME=orca_home,
            # and retired PostToolUse yomiyasu hook was stripped while Orca's hook stayed at index 0.
            hooks_data = json.loads(orca_hooks_path.read_text())
            post_dev_cmds = [
                h["command"]
                for g in hooks_data["hooks"]["PostToolUse"]
                for h in g["hooks"]
                if "orca-agent-hook-form" not in h["command"]
            ]
            assert post_dev_cmds == [], post_dev_cmds
            assert "orca-agent-hook-form=" in hooks_data["hooks"]["PostToolUse"][0]["hooks"][0]["command"]
            hook_env = dict(env, HOME=str(orca_home), XDG_STATE_HOME=str(orca_home / ".local/state"))
            for event in ("PreToolUse", "Stop"):
                dev_cmds = [
                    h["command"]
                    for g in hooks_data["hooks"][event]
                    for h in g["hooks"]
                    if "orca-agent-hook-form" not in h["command"]
                ]
                assert len(dev_cmds) == 1, (event, dev_cmds)
                payload = {"hook_event_name": event, "tool_input": {"command": "echo ok"}}
                hook_res = subprocess.run(
                    ["sh", "-c", dev_cmds[0]],
                    input=json.dumps(payload),
                    text=True,
                    capture_output=True,
                    env=hook_env,
                    cwd=str(orca_home),
                    timeout=15,
                )
                assert hook_res.returncode == 0, (event, hook_res.stderr)

            # Verify status --json reports modes, effective args, hooks, and auth without leaking tokens.
            status_res = subprocess.run(
                [str(SETUP_PATH), "status", "--json", "--orca-bin", str(orca_stub), "--repo-root", str(REPO)],
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
            assert secret_token not in status_res.stdout + status_res.stderr
            status = json.loads(status_res.stdout)
            assert ".local/bin/review" not in status["links"]
            assert ".local/bin/yomiyasu-lint" not in status["links"]
            assert status["codex_hooks"]["dev_events"] == ["PreToolUse", "Stop"]
            assert status["codex_config"]["model_reasoning_effort"] == "medium"
            assert status["codex_config"]["service_tier"] == "default"
            assert status["codex_config"]["features_hooks"] is True
            assert status["codex_config"]["features_multi_agent"] is False
            assert status["codex_hooks"]["is_symlink"] is False
            assert status["codex_hooks"]["duplicates"] == 0
            assert status["orca_settings"]["agentPermissionDefault"] == "full-access"
            assert status["orca_settings"]["nativeChatPermissionMode"] == "full-access"
            assert status["orca_settings"]["agentDefaultSurface"] == "terminal"
            assert status["orca_settings"]["effectiveArgs"]["codex"] == "--dangerously-bypass-approvals-and-sandbox"
            assert status["orca_settings"]["effectiveArgs"]["antigravity"] == "--dangerously-skip-permissions"
            assert status["orca_settings"]["effectiveEnv"]["antigravity"] == {
                "AGY_CLI_FORCE_FILE_TOKEN_STORAGE": "1"
            }
            assert status["auth"]["codex"]["signed_in"] is False
            assert status["auth"]["antigravity"]["signed_in"] is True
            assert "user@example.com" not in status_res.stdout
            assert "<email>" in status["auth"]["antigravity"]["detail"]

            # Verify explicit --permission override switches both agent and chat permission modes.
            subprocess.run(
                [str(SETUP_PATH), "apply", "--orca-bin", str(orca_stub), "--permission", "ask"],
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
            assert rpc_state["agentPermissionDefault"] == "ask"
            assert rpc_state["settings"]["nativeChatPermissionMode"] == "ask"

            # Verify collect_status captures missing runtime metadata in runtime_error without failing.
            missing_data = root / "missing-user-data"
            missing_status = subprocess.run(
                [str(SETUP_PATH), "status", "--json", "--repo-root", str(REPO)],
                env=dict(env, ORCA_USER_DATA_PATH=str(missing_data)),
                capture_output=True,
                text=True,
                check=True,
            )
            missing_parsed = json.loads(missing_status.stdout)
            assert missing_parsed["orca_settings"] is None
            assert missing_parsed["runtime_error"] is not None
        finally:
            stop_event.set()
            thread.join(timeout=2)


if __name__ == "__main__":
    assert SETUP_PATH.exists(), f"missing {SETUP_PATH}"
    mod = load_module()
    run_unit_tests(mod)
    run_integration_test()
    print("orca agents setup test: pass")
