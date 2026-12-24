"""Observe the user-level test gate with isolated repositories and hook events."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

TOOL = Path(__file__).resolve().parents[1] / "agent/common/bin/agent-test"


class AgentTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.env = dict(os.environ, XDG_STATE_HOME=str(self.root / "state"),
                        GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull,
                        GIT_AUTHOR_NAME="test", GIT_AUTHOR_EMAIL="test@example.invalid",
                        GIT_COMMITTER_NAME="test", GIT_COMMITTER_EMAIL="test@example.invalid")
        for key in subprocess.check_output(["git", "rev-parse", "--local-env-vars"], text=True).split():
            self.env.pop(key, None)
        self.git("init", "-q")
        (self.repo / "value").write_text("good")
        self.git("add", ".")
        self.git("commit", "-qm", "init")

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.repo, env=self.env,
                              check=True, capture_output=True, text=True)

    def invoke(self, *args, event=None, cwd=None):
        return subprocess.run(["python3", str(TOOL), *args], cwd=cwd or self.repo, env=self.env,
                              input=json.dumps(event) if event else None, text=True,
                              capture_output=True)

    def hook(self, command="git commit -m test", stop=False, session="one"):
        result = self.invoke("hook", event=dict(hook_event_name="Stop" if stop else "PreToolUse",
            cwd=str(self.repo), session_id=session, tool_name="Bash",
            tool_input=dict(command=command)))
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout or "{}")

    def run_tests(self, code="assert True"):
        self.hook("agent-test run -- python3 -c test")
        return self.invoke("run", "--", "python3", "-c", code)

    def test_verify_matches_exact_invocation_without_running_or_writing(self):
        sub = self.repo / "sub dir"
        sub.mkdir()
        log = self.root / "runs"
        args = ("--", "python3", "-c", "import sys; open(sys.argv[1], 'a').write('x')",
                str(log), "--", "private argument", "")
        state = self.root / "state" / "agent-test"
        self.assertNotEqual(self.invoke("verify", *args, cwd=sub).returncode, 0)
        self.assertFalse(state.exists())
        for _ in range(2):
            self.assertEqual(self.invoke("run", *args, cwd=sub).returncode, 0)
        receipt, = state.glob("*.json")
        original = receipt.read_bytes()
        self.assertNotIn(b"private argument", original)
        stat = receipt.stat()
        self.assertEqual(self.invoke("verify", *args, cwd=sub).returncode, 0)
        self.assertNotEqual(self.invoke("verify", *args).returncode, 0)
        for other in (args[:-1], (*args[:-2], "private", "argument", ""), ("--",), args[1:]):
            self.assertNotEqual(self.invoke("verify", *other, cwd=sub).returncode, 0)
        self.assertEqual(log.read_text(), "xx")
        self.assertEqual(receipt.read_bytes(), original)
        self.assertEqual(receipt.stat().st_ino, stat.st_ino)
        self.assertEqual(receipt.stat().st_mtime_ns, stat.st_mtime_ns)

    def test_verify_requires_latest_complete_success(self):
        full = ("--", "python3", "-c", "assert True")
        self.assertEqual(self.run_tests().returncode, 0)
        self.assertEqual(self.invoke("verify", *full).returncode, 0)
        self.assertNotEqual(self.invoke("run", "--", "false").returncode, 0)
        self.assertNotEqual(self.invoke("verify", *full).returncode, 0)
        self.assertEqual(self.invoke("run", "--", "true").returncode, 0)
        self.assertNotEqual(self.invoke("verify", *full).returncode, 0)
        self.assertEqual(self.invoke("pause").returncode, 0)
        self.assertNotEqual(self.invoke("verify", "--", "true").returncode, 0)
        self.hook("agent-test run -- pending")
        self.assertNotEqual(self.invoke("verify", *full).returncode, 0)
        self.assertEqual(self.hook(stop=True)["decision"], "block")

    def test_verify_rejects_other_worktree_changed_files_and_legacy_receipts(self):
        args = ("--", "true")
        self.assertEqual(self.invoke("run", *args).returncode, 0)
        self.assertEqual(self.invoke("verify", *args).returncode, 0)
        other = self.root / "other"
        self.git("worktree", "add", "--detach", str(other))
        self.assertNotEqual(self.invoke("verify", *args, cwd=other).returncode, 0)
        (self.repo / "value").write_text("changed")
        self.assertNotEqual(self.invoke("verify", *args).returncode, 0)
        (self.repo / "value").write_text("good")
        receipt, = (self.root / "state" / "agent-test").glob("*.json")
        saved = json.loads(receipt.read_text())
        receipt.write_text(json.dumps({k: saved[k] for k in ("root", "status", "digest")}))
        self.assertNotEqual(self.invoke("verify", *args).returncode, 0)
        self.assertEqual(self.hook(), {})

    def test_failed_tests_block_commit_and_completion(self):
        self.assertNotEqual(self.run_tests("assert False").returncode, 0)
        self.assertEqual(self.hook()["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertEqual(self.hook(stop=True)["decision"], "block")

    def test_success_then_edit_requires_retest(self):
        self.assertEqual(self.run_tests().returncode, 0)
        self.assertEqual(self.hook(), {})
        self.assertEqual(self.hook(stop=True), {})
        (self.repo / "value").write_text("changed")
        self.assertEqual(self.hook()["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertEqual(self.hook(stop=True)["decision"], "block")

    def test_staging_and_commit_do_not_invalidate_tested_contents(self):
        (self.repo / "value").write_text("changed")
        self.assertEqual(self.run_tests().returncode, 0)
        self.git("add", ".")
        self.assertEqual(self.hook(), {})
        self.git("commit", "-qm", "change")
        self.assertEqual(self.hook(stop=True), {})

    def test_partial_staging_is_not_the_tested_content(self):
        (self.repo / "value").write_text("bad staged")
        self.git("add", ".")
        (self.repo / "value").write_text("fixed but unstaged")
        self.assertEqual(self.run_tests().returncode, 0)
        self.assertEqual(self.hook()["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_staging_deletions_preserves_tested_contents(self):
        (self.repo / "value").unlink()
        self.assertEqual(self.run_tests().returncode, 0)
        self.git("add", "-u")
        self.assertEqual(self.hook(), {})
        self.git("commit", "-qm", "delete")
        self.assertEqual(self.hook(stop=True), {})

    def test_untracked_edits_and_changes_during_tests_invalidate_result(self):
        self.assertEqual(self.run_tests().returncode, 0)
        (self.repo / "new.py").write_text("x=1")
        self.assertEqual(self.hook()["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertNotEqual(self.run_tests('from pathlib import Path; Path("value").write_text("mutated")').returncode, 0)

    def test_pause_allows_incomplete_report_but_not_commit(self):
        self.run_tests("assert False")
        self.assertEqual(self.invoke("pause").returncode, 0)
        self.assertEqual(self.hook(stop=True), {})
        self.assertEqual(self.hook()["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_unrelated_sessions_and_read_only_commands_are_unaffected(self):
        self.assertEqual(self.hook(stop=True), {})
        self.run_tests("assert False")
        self.assertEqual(self.hook(stop=True, session="other"), {})
        self.assertEqual(self.hook("git status"), {})
        self.assertEqual(self.hook("echo 'git commit -m test'"), {})
        self.assertEqual(self.hook("python3 - <<'PY'\n# user's script\nprint(1)\nPY"), {})
        self.assertEqual(self.hook("cat <<'EOF'\nThis isn't a commit.\nEOF"), {})

    def test_finished_worktree_can_be_removed_after_merge(self):
        main = self.repo
        feature = self.root / "feature"
        self.git("worktree", "add", "-b", "feature", str(feature))
        self.repo = feature
        (feature / "value").write_text("tested change")
        self.assertEqual(self.run_tests().returncode, 0)
        self.git("add", ".")
        self.git("commit", "-qm", "change")
        self.repo = main
        self.git("merge", "--ff-only", "feature")
        self.repo = feature
        self.assertEqual(self.invoke("finish").returncode, 0)
        self.assertEqual(self.hook(stop=True), {})
        self.assertEqual(self.hook()["hookSpecificOutput"]["permissionDecision"], "deny")
        self.repo = main
        self.git("worktree", "remove", str(feature))
        self.assertEqual(self.hook(stop=True), {})
        self.run_tests("assert False")
        self.assertEqual(self.hook(stop=True)["decision"], "block")

    def test_finish_requires_current_passing_tests_and_a_clean_commit(self):
        self.assertNotEqual(self.invoke("finish").returncode, 0)
        self.hook("agent-test run -- pending")
        self.assertNotEqual(self.invoke("finish").returncode, 0)
        self.run_tests("assert False")
        self.assertNotEqual(self.invoke("finish").returncode, 0)
        (self.repo / "value").write_text("uncommitted")
        self.assertEqual(self.run_tests().returncode, 0)
        self.assertNotEqual(self.invoke("finish").returncode, 0)
        self.git("add", ".")
        self.assertNotEqual(self.invoke("finish").returncode, 0)
        self.git("commit", "-qm", "change")
        self.assertEqual(self.invoke("finish").returncode, 0)
        (self.repo / "value").write_text("changed after finish")
        self.assertEqual(self.hook(stop=True)["decision"], "block")
        self.assertNotEqual(self.invoke("finish").returncode, 0)
        self.assertEqual(self.run_tests().returncode, 0)
        self.git("add", ".")
        self.assertEqual(self.hook(), {})

    def test_removed_worktree_allows_passed_and_blocks_failed(self):
        main = self.repo
        passed = self.root / "passed"
        self.git("worktree", "add", "-b", "passed", str(passed))
        self.repo = passed
        self.assertEqual(self.run_tests().returncode, 0)
        self.repo = main
        self.git("worktree", "remove", str(passed))
        self.assertEqual(self.hook(stop=True), {})

        failed = self.root / "failed"
        self.git("worktree", "add", "-b", "failed", str(failed))
        self.repo = failed
        self.assertNotEqual(self.run_tests("assert False").returncode, 0)
        self.repo = main
        self.git("worktree", "remove", str(failed))
        result = self.hook(stop=True)
        self.assertEqual(result["decision"], "block")
        self.assertNotIn("git worktree add --detach", result["reason"])
        self.assertNotIn("exit status", result["reason"])

    def test_worktree_remove_is_not_denied(self):
        main = self.repo
        feature = self.root / "feature"
        self.git("worktree", "add", "-b", "feature", str(feature))
        self.repo = feature
        self.assertEqual(self.run_tests().returncode, 0)
        self.repo = main
        for command in (f'git worktree remove "{feature}"', f'git -C "{main}" worktree remove ../feature',
                        f'cd "{self.root}" && git -C repo worktree remove --force ../feature'):
            self.assertEqual(self.hook(command), {}, command)

    def test_git_c_and_cd_resolve_the_actual_repository(self):
        other = self.root / "other repo"
        other.mkdir()
        subprocess.run(["git", "init", "-q", str(other)], env=self.env, check=True)
        self.assertEqual(self.run_tests().returncode, 0)
        for command in (f'git -C "{other}" commit -m test', f'cd "{other}" && git commit -m test'):
            self.assertEqual(self.hook(command)["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_compound_mutation_and_missing_executable_do_not_pass(self):
        self.assertEqual(self.run_tests().returncode, 0)
        self.assertEqual(self.hook("git add . && git commit -m test")["hookSpecificOutput"]["permissionDecision"], "deny")
        self.hook("agent-test run -- no-such-test-command")
        self.assertNotEqual(self.invoke("run", "--", "no-such-test-command").returncode, 0)
        self.assertEqual(self.hook(stop=True)["decision"], "block")

    def test_registered_hooks_in_codex(self):
        home = self.root / "home"
        bindir = home / ".local/bin"
        bindir.mkdir(parents=True)
        (bindir / "agent-test").symlink_to(TOOL)
        self.run_tests("assert False")
        config = "agent/codex/hooks.json"
        hooks = json.loads((TOOL.parents[3] / config).read_text())["hooks"]
        for event in ("PreToolUse", "Stop"):
            commands = [h["command"] for group in hooks.get(event, [])
                        for h in group["hooks"] if "agent-test" in h["command"]]
            self.assertEqual(len(commands), 1, (config, event))
            result = subprocess.run(["bash", "-c", commands[0]], cwd=self.repo,
                env=dict(self.env, HOME=str(home)), text=True, capture_output=True,
                input=json.dumps(dict(hook_event_name=event, session_id="one",
                    cwd=str(self.repo), tool_input=dict(command="git commit -m test"))))
            self.assertEqual(result.returncode, 0, result.stderr)
            value = json.loads(result.stdout)
            self.assertEqual(value.get("decision") or value["hookSpecificOutput"]["permissionDecision"],
                             "block" if event == "Stop" else "deny")


if __name__ == "__main__":
    unittest.main()
