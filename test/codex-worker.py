"""Exercise codex-worker CLI options, bwrap EROFS isolation, and schema validation."""
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import unittest

WORKER = Path(__file__).resolve().parents[1] / "agent/common/bin/codex-worker"
READY = dict(
    status="ready_for_review",
    summary="Implemented requested feature and ran checks.",
    changed_files=["src/lib.rs"],
    commands_run=[dict(command="cargo test", exit_code=0, summary="all 12 tests passed")],
    artifact_paths=[],
    unverified_or_risks=[],
    blocker="",
)
BLOCKED = dict(
    status="blocked",
    summary="Cannot download new dependency while offline.",
    changed_files=[],
    commands_run=[],
    artifact_paths=[],
    unverified_or_risks=["cargo fetch blocked by offline sandbox"],
    blocker="Need network access to fetch crate foo 1.2.3",
)


class CodexWorkerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()

        self.fake_home = self.root / "home"
        self.ssh_dir = self.fake_home / ".ssh"
        self.ssh_dir.mkdir(parents=True)
        (self.ssh_dir / "id_ed25519").write_text("SECRET-KEY\n")

        self.codex_home = self.fake_home / ".codex"
        self.codex_home.mkdir(parents=True)
        self.codex_config = self.codex_home / "config.toml"
        self.codex_config.write_text(
            'model = "gpt-6.3-astra"\n\n[mcp_servers.home_dock]\nurl = "http://homeserver/mcp"\n'
        )

        self.projects = self.fake_home / "projects"
        self.worktree = self.projects / "target-worktree"
        self.other_repo = self.projects / "other-repo"
        self.worktree.mkdir(parents=True)
        self.other_repo.mkdir(parents=True)
        (self.other_repo / "keep.txt").write_text("untouched\n")

        self.artifacts = self.root / "artifacts"
        self.artifacts.mkdir()
        self.knowledge = self.projects / "household/knowledge"
        (self.knowledge / "projects").mkdir(parents=True)
        (self.knowledge / "MEMORY.md").write_text("# MEMORY\n")
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=self.knowledge, check=True)
        subprocess.run(["git", "add", "."], cwd=self.knowledge, check=True)
        subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@example.com",
             "commit", "-q", "-m", "init"],
            cwd=self.knowledge,
            check=True,
        )

        self.sock_path = self.root / "agent.sock"
        self.agent_sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.agent_sock.bind(str(self.sock_path))
        self.agent_sock.listen(1)
        self.addCleanup(self.agent_sock.close)

        self.result = self.artifacts / "worker-result.json"
        self.capture = self.root / "capture.json"
        self.stub = self.root / "codex-stub"
        self.stub.write_text('''#!/usr/bin/env python3
import errno, json, os, pathlib, socket, subprocess, sys, time

a = sys.argv
schema = json.loads(pathlib.Path(a[a.index("--output-schema") + 1]).read_text())
prompt = sys.stdin.read()

probe = {}
if os.environ.get("RUN_PROBES") == "1":
    k = pathlib.Path(os.environ["PROBE_KNOWLEDGE"])
    wt = pathlib.Path(os.environ["PROBE_WORKTREE"])
    other = pathlib.Path(os.environ["PROBE_OTHER"])
    sock_target = os.environ["PROBE_SOCK"]
    probe["knowledge_read"] = (k / "MEMORY.md").read_text()
    try:
        (wt / "edited.txt").write_text("from-worker\\n")
        probe["worktree_write"] = True
        probe["worktree_write_errno"] = 0
    except OSError as exc:
        probe["worktree_write"] = False
        probe["worktree_write_errno"] = exc.errno
    try:
        (k / "tamper.md").write_text("bad")
        probe["knowledge_create_errno"] = 0
    except OSError as exc:
        probe["knowledge_create_errno"] = exc.errno
    try:
        (k / "MEMORY.md").write_text("bad")
        probe["knowledge_overwrite_errno"] = 0
    except OSError as exc:
        probe["knowledge_overwrite_errno"] = exc.errno
    commit = subprocess.run(
        ["git", "-C", str(k), "-c", "user.name=t", "-c", "user.email=t@example.com",
         "commit", "--allow-empty", "-m", "bad"],
        capture_output=True, text=True,
    )
    probe["knowledge_commit_rc"] = commit.returncode
    try:
        (other / "tamper.txt").write_text("bad")
        probe["other_repo_errno"] = 0
    except OSError as exc:
        probe["other_repo_errno"] = exc.errno
    probe["ssh_key_exists"] = (pathlib.Path(os.environ["HOME"]) / ".ssh/id_ed25519").exists()
    probe["ssh_auth_sock_env"] = os.environ.get("SSH_AUTH_SOCK")
    c = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        c.connect(sock_target)
        probe["ssh_sock_connect"] = True
    except OSError:
        probe["ssh_sock_connect"] = False
    finally:
        c.close()
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    probe["loopback_port"] = s.getsockname()[1]
    s.close()
    images = [a[i + 1] for i, v in enumerate(a[:-1]) if v == "-i"]
    probe["images_readable"] = [pathlib.Path(p).read_bytes().startswith(b"\\x89PNG") for p in images]

pathlib.Path(os.environ["CAPTURE"]).write_text(json.dumps(dict(
    schema=schema, prompt=prompt, args=a, cwd=os.getcwd(),
    guard_mode=os.environ.get("KNOWLEDGE_GUARD_MODE"), probe=probe,
)))
time.sleep(float(os.environ.get("SLEEP", "0")))
if os.environ.get("OMIT") != "1":
    pathlib.Path(a[a.index("-o") + 1]).write_text(os.environ.get("RAW", os.environ["REPLY"]))
print("verbose worker log " * 600, file=sys.stderr)
sys.exit(int(os.environ.get("STATUS", "0")))
''')
        self.stub.chmod(0o755)
        self.env = dict(
            os.environ,
            HOME=str(self.fake_home),
            CODEX_HOME=str(self.codex_home),
            CODEX_WORKER_CODEX=str(self.stub),
            CAPTURE=str(self.capture),
            KNOWLEDGE_REPO=str(self.knowledge),
            SSH_AUTH_SOCK=str(self.sock_path),
            PROBE_KNOWLEDGE=str(self.knowledge),
            PROBE_WORKTREE=str(self.worktree),
            PROBE_OTHER=str(self.other_repo),
            PROBE_SOCK=str(self.sock_path),
        )
        self.env.pop("CODEX_WORKER_MODEL", None)
        self.env.pop("CODEX_WORKER_EFFORT", None)

    def run_worker(self, *extra_args, reply=None, stdin="Implement task #1\n", **env):
        run_env = dict(self.env, **env)
        run_env["REPLY"] = json.dumps(READY if reply is None else reply)
        return subprocess.run(
            [str(WORKER), str(self.worktree), "--result", str(self.result), "--timeout", "5", *extra_args],
            input=stdin,
            text=True,
            capture_output=True,
            env=run_env,
        )

    def test_default_flags_bwrap_probes_and_quiet_logs(self):
        img = self.root / "shot.png"
        img.write_bytes(b"\x89PNG\r\n\x1a\n")
        run = self.run_worker("--add-dir", str(self.artifacts), "--image", str(img), RUN_PROBES="1")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(run.stdout, "")
        self.assertLess(len(run.stderr), 500)
        self.assertIn("ready_for_review", run.stderr)

        capture = json.loads(self.capture.read_text())
        args = capture["args"]
        self.assertEqual(capture["guard_mode"], "readonly")
        self.assertEqual(args[1], "exec")
        self.assertIn("--strict-config", args)
        self.assertIn("--ignore-user-config", args)
        self.assertIn("--ephemeral", args)
        self.assertEqual(args[args.index("-C") + 1], str(self.worktree.resolve()))
        self.assertEqual(args[args.index("-s") + 1], "workspace-write")
        self.assertEqual(args[args.index("-m") + 1], "gpt-6.3-astra")
        self.assertIn('model_reasoning_effort="medium"', args)
        self.assertIn('approval_policy="never"', args)
        self.assertIn("features.multi_agent=false", args)
        self.assertIn('service_tier="default"', args)
        self.assertIn("sandbox_workspace_write.network_access=true", args)
        self.assertEqual(args[args.index("--add-dir") + 1], str(self.artifacts.resolve()))
        self.assertEqual(args[args.index("-i") + 1], str(img.resolve()))
        self.assertEqual(args[-1], "-")
        self.assertEqual(set(capture["schema"]["required"]), set(READY))
        self.assertIn("Implement task #1\n", capture["prompt"])
        self.assertIn(f"- {img.resolve()}\n", capture["prompt"])
        self.assertIn("git commit", capture["prompt"])
        self.assertIn("KNOWLEDGE_REPO", capture["prompt"])
        self.assertIn("verbose worker log", Path(str(self.result) + ".log").read_text())
        self.assertEqual(json.loads(self.result.read_text()), READY)

        probe = capture["probe"]
        self.assertEqual(probe["knowledge_read"], "# MEMORY\n")
        self.assertTrue(probe["worktree_write"])
        self.assertEqual((self.worktree / "edited.txt").read_text(), "from-worker\n")
        self.assertEqual(probe["knowledge_create_errno"], 30)  # EROFS
        self.assertEqual(probe["knowledge_overwrite_errno"], 30)
        self.assertNotEqual(probe["knowledge_commit_rc"], 0)
        self.assertEqual(probe["other_repo_errno"], 30)
        self.assertFalse(probe["ssh_key_exists"])
        self.assertIsNone(probe["ssh_auth_sock_env"])
        self.assertFalse(probe["ssh_sock_connect"])
        self.assertGreater(probe["loopback_port"], 0)
        self.assertEqual(probe["images_readable"], [True])

    def test_multiple_images_deduplicate_and_preserve_order(self):
        img1 = self.root / "head.png"
        img2 = self.root / "torso.png"
        img1.write_bytes(b"\x89PNG\r\n\x1a\n")
        img2.write_bytes(b"\x89PNG\r\n\x1a\n")
        alias = self.root / "head-alias.png"
        alias.symlink_to(img1)

        run = self.run_worker(
            "--image", str(img1), "--image", str(alias), "--image", str(img2),
            stdin="Inspect 3D mesh",
        )
        self.assertEqual(run.returncode, 0, run.stderr)
        capture = json.loads(self.capture.read_text())
        args = capture["args"]
        attached = [args[idx + 1] for idx, val in enumerate(args[:-1]) if val == "-i"]
        self.assertEqual(attached, [str(img1.resolve()), str(img2.resolve())])
        self.assertTrue(capture["prompt"].endswith(f"- {img1.resolve()}\n- {img2.resolve()}\n"))

    def test_offline_and_allow_mcp_options_preserve_codex_config(self):
        self.codex_config.write_text('''model = "gpt-6.3-astra"

[mcp_servers.task_server]
url = "http://homeserver/task"
required = true

[mcp_servers.home_dock]
url = "http://homeserver/dock"
disabled_tools = ["dock_service"]

[mcp_servers.orca_server]
url = "http://homeserver/orca"
enabled_tools = ["printers", "queue_add", "plate_save"]

[mcp_servers.label_server]
url = "http://homeserver/label"
disabled_tools = ["label_fonts", "label_preview"]

[mcp_servers.todo_list]
url = "http://homeserver/todo"
enabled = false

[mcp_servers.synthv_server]
url = "http://homeserver/synthv"
required = true

[mcp_servers.obscura]
command = "obscura"
required = true

[mcp_servers.unknown_server]
url = "http://homeserver/unknown"

[mcp_servers."custom.server"]
url = "http://homeserver/custom"
''')
        before_sha = hashlib.sha256(self.codex_config.read_bytes()).hexdigest()

        run_offline = self.run_worker("--offline")
        self.assertEqual(run_offline.returncode, 0, run_offline.stderr)
        args_offline = json.loads(self.capture.read_text())["args"]
        self.assertIn("sandbox_workspace_write.network_access=false", args_offline)
        self.assertIn("--ignore-user-config", args_offline)

        run_mcp = self.run_worker("--allow-mcp")
        self.assertEqual(run_mcp.returncode, 0, run_mcp.stderr)
        args_mcp = json.loads(self.capture.read_text())["args"]
        self.assertNotIn("--ignore-user-config", args_mcp)
        self.assertNotIn("--strict-config", args_mcp)
        self.assertIn("--ephemeral", args_mcp)
        self.assertIn("features.hooks=false", args_mcp)
        self.assertIn("features.apps=false", args_mcp)
        self.assertIn("features.plugins=false", args_mcp)
        self.assertIn("features.multi_agent=false", args_mcp)
        self.assertIn('service_tier="default"', args_mcp)
        self.assertIn("notify=[]", args_mcp)
        self.assertEqual(args_mcp[args_mcp.index("-s") + 1], "workspace-write")
        self.assertIn("sandbox_workspace_write.network_access=true", args_mcp)

        overrides = [args_mcp[i + 1] for i, v in enumerate(args_mcp[:-1]) if v == "-c"]
        self.assertIn(
            'mcp_servers.task_server.enabled_tools=["task_get", "task_list", "task_search", "epic_get", "epic_list"]',
            overrides,
        )
        self.assertIn('mcp_servers.home_dock.enabled_tools=["dock_servers"]', overrides)
        self.assertIn('mcp_servers.orca_server.enabled_tools=["printers"]', overrides)
        self.assertIn("mcp_servers.label_server.enabled=false", overrides)
        self.assertIn("mcp_servers.todo_list.enabled=false", overrides)
        self.assertIn("mcp_servers.synthv_server.enabled=false", overrides)
        self.assertIn("mcp_servers.obscura.enabled=false", overrides)
        self.assertIn("mcp_servers.unknown_server.enabled=false", overrides)
        self.assertIn('mcp_servers."custom.server".enabled=false', overrides)

        after_sha = hashlib.sha256(self.codex_config.read_bytes()).hexdigest()
        self.assertEqual(before_sha, after_sha)

        # Missing config.toml still works safely under --allow-mcp.
        empty_codex_home = self.root / "empty-codex-home"
        empty_codex_home.mkdir()
        run_no_cfg = self.run_worker("--allow-mcp", CODEX_HOME=str(empty_codex_home))
        self.assertEqual(run_no_cfg.returncode, 0, run_no_cfg.stderr)

        # Broken config.toml fails closed before spawning codex.
        bad_codex_home = self.root / "bad-codex-home"
        bad_codex_home.mkdir()
        (bad_codex_home / "config.toml").write_text("not valid [toml\n")
        self.capture.unlink(missing_ok=True)
        run_bad_cfg = self.run_worker("--allow-mcp", CODEX_HOME=str(bad_codex_home))
        self.assertEqual(run_bad_cfg.returncode, 2)
        self.assertFalse(self.capture.exists())

    def test_allow_mcp_restricts_starstream_to_readonly_tools(self):
        self.codex_config.write_text('''model = "gpt-6.3-astra"

[mcp_servers.starstream]
url = "http://127.0.0.1:45921/mcp"
''')
        run = self.run_worker("--allow-mcp")
        self.assertEqual(run.returncode, 0, run.stderr)
        args = json.loads(self.capture.read_text())["args"]
        overrides = [args[i + 1] for i, v in enumerate(args[:-1]) if v == "-c"]
        prefix = "mcp_servers.starstream.enabled_tools="
        matched = [ov[len(prefix):] for ov in overrides if ov.startswith(prefix)]
        self.assertEqual(len(matched), 1, overrides)
        tools = json.loads(matched[0])
        self.assertEqual(
            tools,
            [
                "workspace_list",
                "browser_tab_list",
                "browser_snapshot",
                "browser_markdown",
                "browser_screenshot",
                "browser_clean_url",
                "browser_vault_status",
                "browser_list_login_candidates",
                "browser_remote_login_status",
            ],
        )
        for write_tool in (
            "browser_navigate",
            "browser_click",
            "browser_fill",
            "browser_autofill_login",
            "browser_request_remote_login",
            "browser_wait_remote_login",
            "browser_cancel_remote_login",
            "workspace_select",
            "workspace_create",
        ):
            self.assertNotIn(write_tool, tools)

    def test_blocked_status_is_valid_result(self):
        run = self.run_worker(reply=BLOCKED)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("blocked", run.stderr)
        self.assertEqual(json.loads(self.result.read_text())["status"], "blocked")

    def test_contradictory_blocker_fields_fail_and_remove_result(self):
        self.result.write_text("stale")
        for bad in (
            dict(BLOCKED, blocker="   "),
            dict(READY, blocker="unexpected blocker"),
        ):
            with self.subTest(bad=bad):
                run = self.run_worker(reply=bad)
                self.assertNotEqual(run.returncode, 0)
                self.assertFalse(self.result.exists())

    def test_rejects_knowledge_repo_targets_ancestors_symlinks_and_unset_env(self):
        link = self.root / "knowledge-link"
        link.symlink_to(self.knowledge / "projects")
        cases = [
            [str(self.knowledge), "--result", str(self.result)],
            [str(self.knowledge / "projects"), "--result", str(self.result)],
            [str(self.projects), "--result", str(self.result)],
            [str(link), "--result", str(self.result)],
            [str(self.worktree), "--result", str(self.result), "--add-dir", str(self.knowledge)],
            [str(self.worktree), "--result", str(self.result), "--add-dir", str(self.projects)],
            [str(self.worktree), "--result", str(self.result), "--add-dir", str(link)],
            [str(self.worktree), "--result", str(self.knowledge / "result.json")],
        ]
        for argv in cases:
            with self.subTest(argv=argv):
                self.capture.unlink(missing_ok=True)
                run = subprocess.run([str(WORKER), *argv], input="task", text=True,
                                     capture_output=True, env=self.env)
                self.assertEqual(run.returncode, 2)
                self.assertFalse(self.capture.exists())

        unset_env = dict(self.env)
        unset_env.pop("KNOWLEDGE_REPO", None)
        self.capture.unlink(missing_ok=True)
        run_unset = subprocess.run(
            [str(WORKER), str(self.worktree), "--result", str(self.result)],
            input="task", text=True, capture_output=True, env=unset_env,
        )
        self.assertEqual(run_unset.returncode, 2)
        self.assertFalse(self.capture.exists())

    def test_rejects_result_and_log_symlinks_to_knowledge_without_modifying_files(self):
        target_mem = self.knowledge / "MEMORY.md"
        original_mem = target_mem.read_text()

        # 1) Direct existing file inside knowledge
        run_direct = subprocess.run(
            [str(WORKER), str(self.worktree), "--result", str(target_mem)],
            input="task", text=True, capture_output=True, env=self.env,
        )
        self.assertEqual(run_direct.returncode, 2)
        self.assertEqual(target_mem.read_text(), original_mem)

        # 2) Symlink result -> existing knowledge file
        res_link = self.artifacts / "res-link.json"
        res_link.symlink_to(target_mem)
        self.capture.unlink(missing_ok=True)
        run_res_link = subprocess.run(
            [str(WORKER), str(self.worktree), "--result", str(res_link)],
            input="task", text=True, capture_output=True, env=self.env,
        )
        self.assertEqual(run_res_link.returncode, 2)
        self.assertEqual(target_mem.read_text(), original_mem)
        self.assertTrue(res_link.is_symlink())
        self.assertFalse(self.capture.exists())

        # 3) Symlink result.log -> existing knowledge file (keep both result and target intact)
        safe_res = self.artifacts / "safe-res.json"
        safe_res.write_text("keep-existing-result")
        log_link = Path(str(safe_res) + ".log")
        log_link.symlink_to(target_mem)
        self.capture.unlink(missing_ok=True)
        run_log_link = subprocess.run(
            [str(WORKER), str(self.worktree), "--result", str(safe_res)],
            input="task", text=True, capture_output=True, env=self.env,
        )
        self.assertEqual(run_log_link.returncode, 2)
        self.assertEqual(target_mem.read_text(), original_mem)
        self.assertEqual(safe_res.read_text(), "keep-existing-result")
        self.assertFalse(self.capture.exists())

        # 4) Broken symlink result.log -> nonexistent file inside knowledge
        broken_res = self.artifacts / "broken-log-res.json"
        broken_target = self.knowledge / "never-created.log"
        Path(str(broken_res) + ".log").symlink_to(broken_target)
        run_broken = subprocess.run(
            [str(WORKER), str(self.worktree), "--result", str(broken_res)],
            input="task", text=True, capture_output=True, env=self.env,
        )
        self.assertEqual(run_broken.returncode, 2)
        self.assertFalse(broken_target.exists())

        # 5) Worktree knowledge gitdir/commondir protected against result.log symlink
        wt_knowledge = self.root / "knowledge-wt"
        subprocess.run(
            ["git", "-C", str(self.knowledge), "worktree", "add", "-q", "-b", "wt-res", str(wt_knowledge)],
            check=True,
        )
        gitdir_line = (wt_knowledge / ".git").read_text().strip()
        gitdir = Path(gitdir_line.split(":", 1)[1].strip()).resolve()
        wt_head = gitdir / "HEAD"
        orig_head = wt_head.read_text()
        wt_res = self.artifacts / "wt-res.json"
        Path(str(wt_res) + ".log").symlink_to(wt_head)
        env_wt = dict(self.env, KNOWLEDGE_REPO=str(wt_knowledge))
        run_wt = subprocess.run(
            [str(WORKER), str(self.worktree), "--result", str(wt_res)],
            input="task", text=True, capture_output=True, env=env_wt,
        )
        self.assertEqual(run_wt.returncode, 2)
        self.assertEqual(wt_head.read_text(), orig_head)

    def test_usage_and_image_errors_fail_before_spawning(self):
        img_dir = self.root / "img-dir"
        img_dir.mkdir()
        broken_link = self.root / "broken.png"
        broken_link.symlink_to(self.root / "nonexistent.png")
        fifo_img = self.root / "pipe.png"
        os.mkfifo(fifo_img)
        cases = [
            [str(self.worktree)],
            [str(self.root / "missing"), "--result", str(self.result)],
            [str(self.worktree), "--result", str(self.root / "missing/out.json")],
            [str(self.worktree), "--result", str(self.result), "--add-dir", str(self.root / "missing")],
            [str(self.worktree), "--result", str(self.result), "--image", str(self.root / "missing.png")],
            [str(self.worktree), "--result", str(self.result), "--image", str(img_dir)],
            [str(self.worktree), "--result", str(self.result), "--image", str(broken_link)],
            [str(self.worktree), "--result", str(self.result), "--image", str(fifo_img)],
            [str(self.worktree), "--result", str(self.result), "--timeout", "0"],
        ]
        for argv in cases:
            with self.subTest(argv=argv):
                self.capture.unlink(missing_ok=True)
                run = subprocess.run([str(WORKER), *argv], input="task", text=True,
                                     capture_output=True, env=self.env)
                self.assertEqual(run.returncode, 2)
                self.assertEqual(run.stdout, "")
                self.assertFalse(self.capture.exists())

    def test_stale_result_removed_on_failure_and_timeout(self):
        for env in (
            dict(STATUS="1"),
            dict(OMIT="1"),
            dict(RAW="not-json"),
            dict(SLEEP="5"),
        ):
            with self.subTest(env=env):
                self.result.write_text("stale")
                run = self.run_worker("--timeout", "1", **env)
                self.assertNotEqual(run.returncode, 0)
                self.assertFalse(self.result.exists())

    def test_read_only_mode_mounts_target_ro_and_rejects_write_options(self):
        run = self.run_worker("--read-only", stdin="Investigate auth flow\n", RUN_PROBES="1")
        self.assertEqual(run.returncode, 0, run.stderr)

        capture = json.loads(self.capture.read_text())
        args = capture["args"]
        self.assertEqual(capture["guard_mode"], "readonly")
        self.assertEqual(args[args.index("-s") + 1], "read-only")
        self.assertIn('model_reasoning_effort="medium"', args)
        self.assertNotIn("sandbox_workspace_write.network_access=true", args)
        self.assertNotIn("sandbox_workspace_write.network_access=false", args)
        self.assertIn("読み取り専用", capture["prompt"])
        self.assertIn("Investigate auth flow\n", capture["prompt"])
        self.assertEqual(capture["probe"]["worktree_write_errno"], 30)  # EROFS
        self.assertEqual(capture["probe"]["knowledge_create_errno"], 30)

        for bad_args in (
            ["--read-only", "--add-dir", str(self.artifacts)],
            ["--read-only", "--offline"],
        ):
            with self.subTest(bad_args=bad_args):
                self.capture.unlink(missing_ok=True)
                bad = self.run_worker(*bad_args)
                self.assertEqual(bad.returncode, 2)
                self.assertFalse(self.capture.exists())

        self.capture.unlink(missing_ok=True)
        in_ro_result = subprocess.run(
            [str(WORKER), str(self.worktree), "--read-only", "--result", str(self.worktree / "out.json")],
            input="task", text=True, capture_output=True, env=self.env,
        )
        self.assertEqual(in_ro_result.returncode, 2)
        self.assertFalse(self.capture.exists())

    def test_model_and_effort_overrides(self):
        run = self.run_worker("--model", "gpt-6-astra", "--effort", "high")
        self.assertEqual(run.returncode, 0, run.stderr)
        args = json.loads(self.capture.read_text())["args"]
        self.assertEqual(args[args.index("-m") + 1], "gpt-6-astra")
        self.assertIn('model_reasoning_effort="high"', args)

        run2 = self.run_worker(CODEX_WORKER_MODEL="custom-model", CODEX_WORKER_EFFORT="low")
        self.assertEqual(run2.returncode, 0, run2.stderr)
        args2 = json.loads(self.capture.read_text())["args"]
        self.assertEqual(args2[args2.index("-m") + 1], "custom-model")
        self.assertIn('model_reasoning_effort="low"', args2)


if __name__ == "__main__":
    unittest.main()
