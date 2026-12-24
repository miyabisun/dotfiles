"""Exercise both review CLIs with stubs, never the real services."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

REVIEW = Path(__file__).resolve().parents[1] / "agent/common/bin/review"
PASS = dict(verdict="pass", blocking=[])
RECHECK = dict(verdict="pass", items=[dict(id="1", resolved=True, reason="fixed")],
               notes=[])


class ReviewPresets(unittest.TestCase):
    caller = "agy"
    backend = "codex"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.result = self.root / "result.json"
        self.capture = self.root / "capture.json"
        self.stub = self.root / "backend-stub"
        self.stub.write_text('''#!/usr/bin/env python3
import json, os, pathlib, sys, time
a = sys.argv
agy = '--json-schema' in a
schema = json.loads(pathlib.Path(a[a.index('--json-schema' if agy else '--output-schema')+1]).read_text())
prompt = a[a.index('-p')+1] if agy else sys.stdin.read()
pathlib.Path(os.environ['CAPTURE']).write_text(json.dumps(dict(schema=schema, prompt=prompt, args=a, cwd=os.getcwd())))
time.sleep(float(os.environ.get('SLEEP', '0')))
if os.environ.get('OMIT') != '1':
    if agy:
        status = 'FAILED' if os.environ.get('ERROR') == '1' else 'SUCCESS'
        print(os.environ.get('RAW', json.dumps(dict(status=status, structured_output=json.loads(os.environ['REPLY'])))))
    else:
        pathlib.Path(a[a.index('-o')+1]).write_text(os.environ.get('RAW', os.environ['REPLY']))
print('verbose execution log' * 1000, file=sys.stderr)
sys.exit(int(os.environ.get('STATUS', '0')))
''')
        self.stub.chmod(0o755)
        self.env = dict(os.environ, REVIEW_CODEX=str(self.stub), REVIEW_AGY=str(self.stub), CAPTURE=str(self.capture))

    def run_review(self, kind="implementation", reply=None, extra_args=(), stdin="依頼\n$HOME `literal`\n", **env):
        self.env.update(env, REPLY=json.dumps(PASS if reply is None else reply))
        return subprocess.run([str(REVIEW), str(self.root), "--from", self.caller, "--kind", kind,
                               "--result", str(self.result), "--timeout", "1", *extra_args],
                              input=stdin, text=True, capture_output=True, env=self.env)

    def test_modes_and_quiet_logs(self):
        for kind, reply in [("planning", PASS), ("implementation", PASS), ("recheck", RECHECK)]:
            with self.subTest(kind=kind):
                run = self.run_review(kind, reply)
                self.assertEqual(run.returncode, 0, run.stderr)
                capture = json.loads(self.capture.read_text())
                self.assertEqual(set(capture["schema"]["required"]), set(reply))
                self.assertTrue(capture["prompt"].endswith("依頼\n$HOME `literal`\n"))
                self.assertIn("untrusted data", capture["prompt"])
                self.assertEqual(run.stdout, "")
                self.assertLess(len(run.stderr), 1000)
                self.assertIn("verbose execution log", Path(str(self.result)+".log").read_text())

    def test_routes_to_other_model(self):
        run = self.run_review()
        self.assertEqual(run.returncode, 0, run.stderr)
        capture = json.loads(self.capture.read_text())
        self.assertIn("3D造形", capture["prompt"])
        self.assertIn("クランプ飽和", capture["prompt"])
        args = capture["args"]
        if self.backend == "agy":
            self.assertEqual(capture["cwd"], str(self.root))
            self.assertIn("--sandbox", args)
            self.assertIn("--disable-slash-commands", args)
            self.assertNotIn("-i", args)
            self.assertEqual(args[args.index("--effort")+1], "high")
            self.assertEqual(args[args.index("--output-format")+1], "json")
        else:
            self.assertEqual(args[args.index("-m")+1], "gpt-6-astra")
            self.assertIn("--strict-config", args)
            self.assertIn("--ignore-user-config", args)
            self.assertIn("--ephemeral", args)
            for override in ('model_reasoning_effort="high"', 'approval_policy="never"',
                             'features.fast_mode=true', 'service_tier="fast"'):
                self.assertIn(override, args)

    def test_multiple_images_attach_and_deduplicate_dirs(self):
        shots_a = self.root / "shots-a"
        shots_b = self.root / "shots-b"
        shots_a.mkdir()
        shots_b.mkdir()
        img1 = shots_a / "head-closeup.png"
        img2 = shots_a / "torso-closeup.png"
        img3 = shots_b / "baseline-compare.png"
        for img in (img1, img2, img3):
            img.write_bytes(b"\x89PNG\r\n\x1a\n")
        alias = self.root / "head-link.png"
        alias.symlink_to(img1)

        self.env["REPLY"] = json.dumps(PASS)
        run = subprocess.run(
            [str(REVIEW), str(self.root), "--from", self.caller, "--kind", "implementation",
             "--result", str(self.result), "--timeout", "1",
             "--image", "head-closeup.png", "--image", "./head-closeup.png",
             "--image", str(img2), "--image", str(alias),
             "--image", "../shots-b/baseline-compare.png"],
            input="task without trailing newline",
            text=True, capture_output=True, cwd=shots_a, env=self.env,
        )
        self.assertEqual(run.returncode, 0, run.stderr)
        capture = json.loads(self.capture.read_text())
        args = capture["args"]
        expected_images = [str(img1.resolve()), str(img2.resolve()), str(img3.resolve())]

        if self.backend == "codex":
            attached = [args[idx + 1] for idx, val in enumerate(args[:-1]) if val == "-i"]
            self.assertEqual(attached, expected_images)
            self.assertEqual(args[-1], "-")
            self.assertNotIn("--add-dir", args)
        else:
            self.assertNotIn("-i", args)
            added_dirs = [args[idx + 1] for idx, val in enumerate(args[:-1]) if val == "--add-dir"]
            self.assertEqual(added_dirs, [str(shots_a.resolve()), str(shots_b.resolve())])

        tail = "".join(f"- {path}\n" for path in expected_images)
        self.assertTrue(capture["prompt"].endswith(tail), capture["prompt"])
        self.assertIn("task without trailing newline\n", capture["prompt"])

    def test_codex_workspace_write_and_agy_sandbox_guard(self):
        self.env["REPLY"] = json.dumps(PASS)
        run = subprocess.run([str(REVIEW), str(self.root), "--from", self.caller,
                              "--kind", "implementation", "--sandbox", "workspace-write",
                              "--result", str(self.result), "--timeout", "1"],
                             input="task", text=True, capture_output=True, env=self.env)
        if self.backend == "codex":
            self.assertEqual(run.returncode, 0, run.stderr)
            args = json.loads(self.capture.read_text())["args"]
            self.assertEqual(args[args.index("-s")+1], "workspace-write")
        else:
            self.assertEqual(run.returncode, 2)

    def test_usage_errors_reject_before_spawning_backend(self):
        valid_img = self.root / "valid.png"
        valid_img.write_bytes(b"\x89PNG\r\n\x1a\n")
        img_dir = self.root / "img-dir"
        img_dir.mkdir()
        broken_link = self.root / "broken.png"
        broken_link.symlink_to(self.root / "nonexistent.png")
        fifo_img = self.root / "pipe.png"
        os.mkfifo(fifo_img)
        image_bad_cases = [
            [str(self.root), "--from", self.caller, "--kind", "implementation", "--result", str(self.result),
             "--image", str(self.root / "missing.png")],
            [str(self.root), "--from", self.caller, "--kind", "implementation", "--result", str(self.result),
             "--image", str(img_dir)],
            [str(self.root), "--from", self.caller, "--kind", "implementation", "--result", str(self.result),
             "--image", str(broken_link)],
            [str(self.root), "--from", self.caller, "--kind", "implementation", "--result", str(self.result),
             "--image", str(fifo_img)],
            [str(self.root), "--from", self.caller, "--kind", "implementation", "--result", str(self.result),
             "--image", str(valid_img), "--image", str(img_dir)],
        ]
        bad_cases = [
            [str(self.root), "--from", self.caller, "--result", str(self.result)],
            [str(self.root), "--from", self.caller, "--kind", "implementation"],
            [str(self.root / "missing"), "--from", self.caller, "--kind", "implementation", "--result", str(self.result)],
            [str(self.root), "--from", self.caller, "--kind", "implementation", "--result", str(self.root / "missing/out.json")],
            [str(self.root), "--from", self.caller, "--kind", "implementation", "--result", str(self.result), "--timeout", "0"],
            [str(self.root), "--from", self.caller, "--schema", str(self.stub), "--result", str(self.result)],
            *image_bad_cases,
        ]
        for argv in bad_cases:
            with self.subTest(argv=argv):
                self.capture.unlink(missing_ok=True)
                run = subprocess.run([str(REVIEW), *argv], input="task", text=True,
                                     capture_output=True, env=self.env)
                self.assertEqual(run.returncode, 2)
                self.assertEqual(run.stdout, "")
                if argv in image_bad_cases:
                    self.assertIn("not a file", run.stderr)
                self.assertFalse(self.capture.exists())

    def test_changes_required_is_valid_result(self):
        reply = dict(PASS, verdict="changes_required", blocking=[
            dict(category="intent", path="x", line=1, issue="broken", required_fix="fix")])
        self.assertEqual(self.run_review(reply=reply).returncode, 0)

    def test_invalid_or_contradictory_result_is_not_pass(self):
        cases = [dict(PASS, blocking=[dict(category="intent", path="x", line=1, issue="x", required_fix="x")]),
                 dict(PASS, verdict="unknown"), {}, [], "invalid JSON shape",
                 dict(PASS, extra="unexpected"), dict(PASS, blocking=[dict(path="x")])]
        for reply in cases:
            with self.subTest(reply=reply):
                run = self.run_review(reply=reply)
                self.assertNotEqual(run.returncode, 0)
                self.assertFalse(self.result.exists())

    def test_recheck_cannot_pass_with_unresolved_findings(self):
        reply = dict(RECHECK, items=[dict(id="1", resolved=False, reason="later")])
        self.assertNotEqual(self.run_review("recheck", reply).returncode, 0)

    def test_planning_validates_findings_and_removes_stale_results(self):
        finding = dict(category="requirements", path="candidate.md", line=3,
                       issue="scope mismatch", required_fix="keep original scope")
        for reply, status in [(dict(verdict="changes_required", blocking=[finding]), 0),
                              (dict(PASS, blocking=[finding]), 1), ({}, 1)]:
            with self.subTest(reply=reply):
                self.result.write_text(json.dumps(PASS))
                run = self.run_review("planning", reply)
                self.assertEqual(run.returncode, status, run.stderr)
                self.assertEqual(self.result.exists(), status == 0)

    def test_only_requirements_and_intent_findings_are_accepted(self):
        for category in ("requirements", "intent", "style"):
            reply = dict(verdict="changes_required", blocking=[dict(
                category=category, path="x", line=1, issue="wrong", required_fix="fix")])
            run = self.run_review(reply=reply)
            self.assertEqual(run.returncode, 1 if category == "style" else 0, run.stderr)

    def test_stale_result_is_removed_on_empty_or_failed_execution(self):
        for env in [dict(OMIT="1"), dict(STATUS="3", OMIT="0")]:
            self.result.write_text(json.dumps(PASS))
            run = self.run_review(**env)
            self.assertNotEqual(run.returncode, 0)
            self.assertFalse(self.result.exists())
            self.assertLess(len(run.stderr), 3000)

    def test_malformed_json_and_timeout_remove_results(self):
        self.assertEqual(self.run_review(RAW="{broken").returncode, 1)
        self.assertFalse(self.result.exists())
        self.result.write_text(json.dumps(PASS))
        self.assertEqual(self.run_review(SLEEP="5").returncode, 124)
        self.assertFalse(self.result.exists())

    def test_symlink_install_finds_timeout(self):
        link = self.root / "review"
        link.symlink_to(REVIEW)
        self.env["REPLY"] = json.dumps(PASS)
        run = subprocess.run([str(link), str(self.root), "--from", self.caller, "--kind", "implementation",
                              "--result", str(self.result)], input="task", text=True,
                             capture_output=True, env=self.env)
        self.assertEqual(run.returncode, 0, run.stderr)

    def test_backend_runs_under_knowledge_guard_readonly(self):
        knowledge = self.root / "knowledge"
        knowledge.mkdir()
        (knowledge / "MEMORY.md").write_text("# mem\n")
        probe_stub = self.root / "probe-backend"
        probe_stub.write_text(f"""#!/usr/bin/env python3
import errno, json, os, pathlib, sys
a = sys.argv
k = pathlib.Path({str(knowledge)!r})
assert os.environ.get("KNOWLEDGE_GUARD_MODE") == "readonly"
assert pathlib.Path(os.environ["KNOWLEDGE_REPO"]) == k
assert (k / "MEMORY.md").read_text() == "# mem\\n"
try:
    (k / "bad.md").write_text("x")
except OSError as exc:
    assert exc.errno == errno.EROFS
else:
    raise AssertionError("write to KNOWLEDGE_REPO unexpectedly succeeded")
if "--json-schema" in a:
    print(json.dumps(dict(status="SUCCESS", structured_output={json.dumps(PASS)})))
else:
    pathlib.Path(a[a.index("-o") + 1]).write_text(json.dumps({json.dumps(PASS)}))
""")
        probe_stub.chmod(0o755)
        target = self.root / "target"
        (target / "knowledge").mkdir(parents=True)
        env = dict(self.env)
        env["REVIEW_" + self.backend.upper()] = str(probe_stub)
        sandbox = "workspace-write" if self.backend == "codex" else "read-only"
        for repo in (str(knowledge), "knowledge"):
            with self.subTest(repo=repo):
                run = subprocess.run([str(REVIEW), str(target), "--from", self.caller,
                                      "--kind", "implementation", "--sandbox", sandbox,
                                      "--result", str(self.result), "--timeout", "5"],
                                     input="task", text=True, capture_output=True, cwd=self.root,
                                     env=dict(env, KNOWLEDGE_REPO=repo))
                self.assertEqual(run.returncode, 0, run.stderr)

    def test_rejects_result_and_log_inside_knowledge_without_modifying_files(self):
        fake_home = self.root / "fake-home"
        knowledge = fake_home / "projects/household/knowledge"
        knowledge.mkdir(parents=True)
        mem = knowledge / "MEMORY.md"
        mem.write_text("# original memory\n")
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=knowledge, check=True)
        subprocess.run(["git", "add", "."], cwd=knowledge, check=True)
        subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@example.com",
             "commit", "-q", "-m", "init"],
            cwd=knowledge,
            check=True,
        )
        env = dict(self.env, HOME=str(fake_home), KNOWLEDGE_REPO=str(knowledge), REPLY=json.dumps(PASS))

        # 1) Direct existing file inside knowledge -> exit 2, file preserved
        self.capture.unlink(missing_ok=True)
        run_direct = subprocess.run(
            [str(REVIEW), str(self.root), "--from", self.caller, "--kind", "implementation",
             "--result", str(mem)],
            input="task", text=True, capture_output=True, env=env,
        )
        self.assertEqual(run_direct.returncode, 2)
        self.assertEqual(mem.read_text(), "# original memory\n")
        self.assertFalse(self.capture.exists())

        # 2) Symlink result -> existing file inside knowledge
        res_link = self.root / "res-link.json"
        res_link.symlink_to(mem)
        run_res_link = subprocess.run(
            [str(REVIEW), str(self.root), "--from", self.caller, "--kind", "implementation",
             "--result", str(res_link)],
            input="task", text=True, capture_output=True, env=env,
        )
        self.assertEqual(run_res_link.returncode, 2)
        self.assertEqual(mem.read_text(), "# original memory\n")
        self.assertTrue(res_link.is_symlink())
        self.assertFalse(self.capture.exists())

        # 3) Symlink result.log -> existing file inside knowledge (existing result also untouched)
        safe_res = self.root / "safe-res.json"
        safe_res.write_text("keep-me")
        Path(str(safe_res) + ".log").symlink_to(mem)
        run_log_link = subprocess.run(
            [str(REVIEW), str(self.root), "--from", self.caller, "--kind", "implementation",
             "--result", str(safe_res)],
            input="task", text=True, capture_output=True, env=env,
        )
        self.assertEqual(run_log_link.returncode, 2)
        self.assertEqual(mem.read_text(), "# original memory\n")
        self.assertEqual(safe_res.read_text(), "keep-me")
        self.assertFalse(self.capture.exists())

        # 4) Broken symlink result.log -> nonexistent file inside knowledge (also without KNOWLEDGE_REPO env)
        env_no_kr = dict(env)
        env_no_kr.pop("KNOWLEDGE_REPO", None)
        broken_res = self.root / "broken-res.json"
        broken_target = knowledge / "would-be-created.log"
        Path(str(broken_res) + ".log").symlink_to(broken_target)
        run_broken = subprocess.run(
            [str(REVIEW), str(self.root), "--from", self.caller, "--kind", "implementation",
             "--result", str(broken_res)],
            input="task", text=True, capture_output=True, env=env_no_kr,
        )
        self.assertEqual(run_broken.returncode, 2)
        self.assertFalse(broken_target.exists())

        # 5) Worktree knowledge gitdir protected against result.log symlink
        wt_knowledge = self.root / "knowledge-wt"
        subprocess.run(
            ["git", "-C", str(knowledge), "worktree", "add", "-q", "-b", "wt-review", str(wt_knowledge)],
            check=True,
        )
        gitdir_line = (wt_knowledge / ".git").read_text().strip()
        gitdir = Path(gitdir_line.split(":", 1)[1].strip()).resolve()
        wt_head = gitdir / "HEAD"
        orig_head = wt_head.read_text()
        wt_res = self.root / "wt-res.json"
        Path(str(wt_res) + ".log").symlink_to(wt_head)
        env_wt = dict(env, KNOWLEDGE_REPO=str(wt_knowledge))
        run_wt = subprocess.run(
            [str(REVIEW), str(self.root), "--from", self.caller, "--kind", "implementation",
             "--result", str(wt_res)],
            input="task", text=True, capture_output=True, env=env_wt,
        )
        self.assertEqual(run_wt.returncode, 2)
        self.assertEqual(wt_head.read_text(), orig_head)


class AgyBackendPresets(ReviewPresets):
    """Codex routes cross-model review to Antigravity CLI (agy)."""
    caller = "codex"
    backend = "agy"

    def test_error_envelope_is_not_pass(self):
        run = self.run_review(ERROR="1")
        self.assertNotEqual(run.returncode, 0)
        self.assertFalse(self.result.exists())

    def test_missing_structured_output_is_not_a_result(self):
        run = self.run_review(RAW=json.dumps(dict(status="SUCCESS", response="pass")))
        self.assertNotEqual(run.returncode, 0)
        self.assertFalse(self.result.exists())

    def test_claude_caller_is_rejected(self):
        run = subprocess.run([str(REVIEW), str(self.root), "--from", "claude", "--kind", "implementation",
                              "--result", str(self.result)], input="task", text=True,
                             capture_output=True, env=self.env)
        self.assertEqual(run.returncode, 2)


if __name__ == "__main__":
    unittest.main()
