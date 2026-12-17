"""Exercise codex-worker CLI handcuffs and schema validation with stubs."""
import json
import os
from pathlib import Path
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
        self.root = Path(self.tmp.name)
        self.worktree = self.root / "worktree"
        self.worktree.mkdir()
        self.artifacts = self.root / "artifacts"
        self.artifacts.mkdir()
        self.knowledge = self.root / "knowledge"
        self.knowledge.mkdir()
        (self.knowledge / "projects").mkdir()
        self.result = self.artifacts / "worker-result.json"
        self.capture = self.root / "capture.json"
        self.stub = self.root / "codex-stub"
        self.stub.write_text('''#!/usr/bin/env python3
import json, os, pathlib, sys, time
a = sys.argv
schema = json.loads(pathlib.Path(a[a.index("--output-schema") + 1]).read_text())
prompt = sys.stdin.read()
pathlib.Path(os.environ["CAPTURE"]).write_text(json.dumps(dict(
    schema=schema, prompt=prompt, args=a, cwd=os.getcwd()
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
            CODEX_WORKER_CODEX=str(self.stub),
            CAPTURE=str(self.capture),
            KNOWLEDGE_REPO=str(self.knowledge),
        )
        self.env.pop("CODEX_WORKER_MODEL", None)
        self.env.pop("CODEX_WORKER_EFFORT", None)

    def run_worker(self, *extra_args, reply=None, stdin="Implement task #1\n", **env):
        run_env = dict(self.env, **env)
        run_env["REPLY"] = json.dumps(READY if reply is None else reply)
        return subprocess.run(
            [str(WORKER), str(self.worktree), "--result", str(self.result), "--timeout", "2", *extra_args],
            input=stdin,
            text=True,
            capture_output=True,
            env=run_env,
        )

    def test_handcuff_flags_schema_and_quiet_logs(self):
        run = self.run_worker("--add-dir", str(self.artifacts))
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(run.stdout, "")
        self.assertLess(len(run.stderr), 500)
        self.assertIn("ready_for_review", run.stderr)

        capture = json.loads(self.capture.read_text())
        args = capture["args"]
        self.assertEqual(args[1], "exec")
        self.assertIn("--strict-config", args)
        self.assertIn("--ignore-user-config", args)
        self.assertIn("--ephemeral", args)
        self.assertEqual(args[args.index("-C") + 1], str(self.worktree.resolve()))
        self.assertEqual(args[args.index("-s") + 1], "workspace-write")
        self.assertEqual(args[args.index("-m") + 1], "gpt-6.3-astra")
        self.assertIn('model_reasoning_effort="high"', args)
        self.assertIn('approval_policy="never"', args)
        self.assertIn("sandbox_workspace_write.network_access=false", args)
        self.assertEqual(args[args.index("--add-dir") + 1], str(self.artifacts.resolve()))
        self.assertEqual(set(capture["schema"]["required"]), set(READY))
        self.assertTrue(capture["prompt"].endswith("Implement task #1\n"))
        self.assertIn("git commit", capture["prompt"])
        self.assertIn("KNOWLEDGE_REPO", capture["prompt"])
        self.assertIn("verbose worker log", Path(str(self.result) + ".log").read_text())
        self.assertEqual(json.loads(self.result.read_text()), READY)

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

    def test_rejects_knowledge_repo_targets_and_symlinks(self):
        link = self.root / "knowledge-link"
        link.symlink_to(self.knowledge / "projects")
        cases = [
            [str(self.knowledge), "--result", str(self.result)],
            [str(self.knowledge / "projects"), "--result", str(self.result)],
            [str(link), "--result", str(self.result)],
            [str(self.worktree), "--result", str(self.result), "--add-dir", str(self.knowledge)],
            [str(self.worktree), "--result", str(self.result), "--add-dir", str(link)],
        ]
        for argv in cases:
            with self.subTest(argv=argv):
                self.capture.unlink(missing_ok=True)
                run = subprocess.run([str(WORKER), *argv], input="task", text=True,
                                     capture_output=True, env=self.env)
                self.assertEqual(run.returncode, 2)
                self.assertFalse(self.capture.exists())

    def test_usage_errors_fail_before_spawning(self):
        cases = [
            [str(self.worktree)],
            [str(self.root / "missing"), "--result", str(self.result)],
            [str(self.worktree), "--result", str(self.root / "missing/out.json")],
            [str(self.worktree), "--result", str(self.result), "--add-dir", str(self.root / "missing")],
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

    def test_model_and_effort_overrides(self):
        run = self.run_worker("--model", "gpt-6-astra", "--effort", "medium")
        self.assertEqual(run.returncode, 0, run.stderr)
        args = json.loads(self.capture.read_text())["args"]
        self.assertEqual(args[args.index("-m") + 1], "gpt-6-astra")
        self.assertIn('model_reasoning_effort="medium"', args)

        run2 = self.run_worker(CODEX_WORKER_MODEL="custom-model", CODEX_WORKER_EFFORT="low")
        self.assertEqual(run2.returncode, 0, run2.stderr)
        args2 = json.loads(self.capture.read_text())["args"]
        self.assertEqual(args2[args2.index("-m") + 1], "custom-model")
        self.assertIn('model_reasoning_effort="low"', args2)


if __name__ == "__main__":
    unittest.main()
