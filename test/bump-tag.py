#!/usr/bin/env python3
"""Isolated tests for agent/common/bin/bump-tag."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent
BUMP_TAG = REPO_ROOT / "agent/common/bin/bump-tag"


def run(cmd, cwd, env=None, check=True):
    merged_env = os.environ.copy()
    merged_env.update({
        "GIT_AUTHOR_NAME": "Test",
        "GIT_AUTHOR_EMAIL": "test@example.com",
        "GIT_COMMITTER_NAME": "Test",
        "GIT_COMMITTER_EMAIL": "test@example.com",
    })
    if env:
        merged_env.update(env)
    return subprocess.run(
        cmd,
        cwd=cwd,
        env=merged_env,
        text=True,
        capture_output=True,
        check=check,
    )


class BumpTagTest(unittest.TestCase):
    def make_repo(self, tmp: Path, branch="trunk", manifest_kind="package.json", version="0.1.0"):
        origin = tmp / "origin.git"
        work = tmp / "work"
        run(["git", "init", "--bare", f"--initial-branch={branch}", str(origin)], cwd=tmp)
        run(["git", "clone", str(origin), str(work)], cwd=tmp)
        run(["git", "checkout", "-B", branch], cwd=work)
        if manifest_kind == "package.json":
            (work / "package.json").write_text(
                f'{{\n  "name": "demo",\n  "version": "{version}",\n  "dependencies": {{\n    "foo": "1.2.3"\n  }}\n}}\n'
            )
        elif manifest_kind == "Cargo.toml":
            (work / "Cargo.toml").write_text(
                f'[package]\nname = "demo"\nversion = "{version}"\nedition = "2024"\n\n[dependencies]\nserde = {{ version = "1.0.0" }}\n'
            )
            (work / "Cargo.lock").write_text(
                f'version = 4\n\n[[package]]\nname = "demo"\nversion = "{version}"\n'
            )
        elif manifest_kind == "pyproject.toml":
            (work / "pyproject.toml").write_text(
                f'[project]\nname = "demo"\nversion = "{version}"\n'
            )
        elif manifest_kind == "Cargo.workspace":
            (work / "Cargo.toml").write_text(
                f'[workspace]\nmembers = ["."]\n\n[workspace.package]\nversion = "{version}"\nedition = "2024"\n\n[package]\nname = "demo"\nversion.workspace = true\n'
            )
        run(["git", "add", "."], cwd=work)
        run(["git", "commit", "-m", "feat: initial"], cwd=work)
        run(["git", "push", "-u", "origin", branch], cwd=work)
        run(["git", "--git-dir", str(origin), "symbolic-ref", "HEAD", f"refs/heads/{branch}"], cwd=tmp)
        run(["git", "remote", "set-head", "origin", "-a"], cwd=work)
        return origin, work

    def bump(self, work: Path, *args, env=None, check=False):
        return run([str(BUMP_TAG), "-C", str(work), *args], cwd=work, env=env, check=check)

    def test_initial_release_tags_head_without_bump_commit(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            origin, work = self.make_repo(Path(tmpdir), branch="trunk", version="0.1.0")
            head_before = run(["git", "rev-parse", "HEAD"], cwd=work).stdout.strip()

            res = self.bump(work, "patch", check=True)
            out = json.loads(res.stdout)
            self.assertEqual(out["branch"], "trunk")
            self.assertIsNone(out["baseline"])
            self.assertEqual(out["version"], "0.1.0")
            self.assertEqual(out["tag"], "v0.1.0")
            self.assertEqual(out["commit"], head_before)

            remote_tags = run(["git", "--git-dir", str(origin), "tag", "-l"], cwd=work).stdout.split()
            self.assertEqual(remote_tags, ["v0.1.0"])

    def test_initial_release_aborts_if_manifest_not_0_1_0(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            _, work = self.make_repo(Path(tmpdir), version="0.2.0")
            res = self.bump(work, "first")
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("0.1.0", res.stderr)

    def test_patch_minor_major_and_status(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            origin, work = self.make_repo(Path(tmpdir), branch="main", manifest_kind="Cargo.toml")
            self.bump(work, "--check", "true", "first", check=True)

            # Empty release with no commits since v0.1.0 is rejected.
            empty = self.bump(work, "--check", "true", "patch")
            self.assertNotEqual(empty.returncode, 0)

            (work / "README.md").write_text("hello\n")
            run(["git", "add", "README.md"], cwd=work)
            run(["git", "commit", "-m", "feat: add readme"], cwd=work)

            st = self.bump(work, "status", check=True)
            st_json = json.loads(st.stdout)
            self.assertEqual(st_json["baseline"], "0.1.0")
            self.assertEqual(len(st_json["unreleased_commits"]), 1)

            # Simulate cargo check updating Cargo.lock
            check_cmd = "python3 -c 'from pathlib import Path; p=Path(\"Cargo.lock\"); p.write_text(p.read_text().replace(\"0.1.0\", \"0.1.1\"))'"
            res = self.bump(work, "--check", check_cmd, "patch", check=True)
            out = json.loads(res.stdout)
            self.assertEqual(out["version"], "0.1.1")
            self.assertEqual(out["tag"], "v0.1.1")
            # Dependency version 1.0.0 must stay intact while package version becomes 0.1.1
            cargo_toml = (work / "Cargo.toml").read_text()
            self.assertIn('version = "0.1.1"', cargo_toml)
            self.assertIn('serde = { version = "1.0.0" }', cargo_toml)
            subject = run(["git", "log", "-1", "--format=%s"], cwd=work).stdout.strip()
            self.assertEqual(subject, "release: v0.1.1")

            # Minor bump
            (work / "README.md").write_text("breaking\n")
            run(["git", "commit", "-am", "feat!: breaking"], cwd=work)
            res_minor = self.bump(work, "--check", "true", "minor", check=True)
            self.assertEqual(json.loads(res_minor.stdout)["tag"], "v0.2.0")

            remote_tags = sorted(run(["git", "--git-dir", str(origin), "tag", "-l"], cwd=work).stdout.split())
            self.assertEqual(remote_tags, ["v0.1.0", "v0.1.1", "v0.2.0"])

    def test_aborts_on_wrong_branch_or_dirty_unrelated_files(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            _, work = self.make_repo(Path(tmpdir), branch="main")
            self.bump(work, "first", check=True)
            (work / "a.txt").write_text("1\n")
            run(["git", "add", "a.txt"], cwd=work)
            run(["git", "commit", "-m", "feat: a"], cwd=work)

            # Wrong branch: must abort without moving refs
            run(["git", "checkout", "-b", "feat/x"], cwd=work)
            wrong = self.bump(work, "patch")
            self.assertNotEqual(wrong.returncode, 0)
            run(["git", "checkout", "main"], cwd=work)

            # Unrelated dirty file: must abort
            (work / "dirty.txt").write_text("untracked\n")
            dirty = self.bump(work, "patch")
            self.assertNotEqual(dirty.returncode, 0)
            (work / "dirty.txt").unlink()

            # Unrelated edit inside package.json alongside version bump: must abort
            (work / "package.json").write_text(
                '{\n  "name": "hacked",\n  "version": "0.1.1",\n  "dependencies": {\n    "foo": "1.2.3"\n  }\n}\n'
            )
            mixed = self.bump(work, "patch")
            self.assertNotEqual(mixed.returncode, 0)

    def test_resumes_interrupted_release_commit_and_local_tag(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            origin, work = self.make_repo(Path(tmpdir), branch="main")
            self.bump(work, "first", check=True)
            (work / "a.txt").write_text("1\n")
            run(["git", "add", "a.txt"], cwd=work)
            run(["git", "commit", "-m", "feat: a"], cwd=work)

            # Simulate interrupted release: commit and local tag v0.1.1 already created, not pushed
            (work / "package.json").write_text(
                '{\n  "name": "demo",\n  "version": "0.1.1",\n  "dependencies": {\n    "foo": "1.2.3"\n  }\n}\n'
            )
            run(["git", "commit", "-am", "release: v0.1.1"], cwd=work)
            release_sha = run(["git", "rev-parse", "HEAD"], cwd=work).stdout.strip()
            run(["git", "tag", "v0.1.1"], cwd=work)

            res = self.bump(work, "patch", check=True)
            out = json.loads(res.stdout)
            self.assertEqual(out["commit"], release_sha)
            self.assertEqual(out["tag"], "v0.1.1")
            remote_tag_sha = run(
                ["git", "--git-dir", str(origin), "rev-parse", "refs/tags/v0.1.1"], cwd=work
            ).stdout.strip()
            self.assertEqual(remote_tag_sha, release_sha)

    def test_workspace_package_and_agent_test_receipt_refresh(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            _, work = self.make_repo(tmp, branch="main", manifest_kind="Cargo.workspace")
            self.bump(work, "--check", "true", "first", check=True)
            (work / "src.rs").write_text("pub fn ok() {}\n")
            run(["git", "add", "src.rs"], cwd=work)
            run(["git", "commit", "-m", "feat: src"], cwd=work)

            state_home = tmp / "state"
            agent_test = REPO_ROOT / "agent/common/bin/agent-test"
            env = {
                "XDG_STATE_HOME": str(state_home),
                "PATH": f"{REPO_ROOT / 'agent/common/bin'}:{os.environ.get('PATH', '')}",
            }
            run([str(agent_test), "run", "--", "true"], cwd=work, env=env, check=True)
            res = self.bump(work, "--check", "true", "patch", env=env, check=True)
            self.assertEqual(json.loads(res.stdout)["tag"], "v0.1.1")
            self.assertIn('version = "0.1.1"', (work / "Cargo.toml").read_text())

            # Stop hook for the same session must still pass after bump-tag updated Cargo.toml!
            stop = subprocess.run(
                [str(agent_test), "hook"],
                cwd=work,
                env={**os.environ, **env},
                input=json.dumps({"hook_event_name": "Stop", "session_id": ""}),
                text=True,
                capture_output=True,
                check=True,
            )
            self.assertEqual(json.loads(stop.stdout), {})

    def test_cargo_lock_mutation_with_agent_test_and_toml_edge_cases(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            _, work = self.make_repo(tmp, branch="main", manifest_kind="Cargo.toml")
            # Add [[bin]] after [package] with its own version key to ensure [[bin]] is not touched
            (work / "Cargo.toml").write_text(
                '[package]\nname = "demo"\nversion = "0.1.0"\nedition = "2024"\n\n'
                '[[package.metadata.items]]\nversion = "9.9.9"\n\n'
                '[dependencies]\nserde = { version = "1.0.0" }\n'
            )
            run(["git", "commit", "-am", "chore: add metadata array"], cwd=work)
            self.bump(work, "--check", "true", "first", check=True)

            (work / "lib.rs").write_text("pub fn v() {}\n")
            run(["git", "add", "lib.rs"], cwd=work)
            run(["git", "commit", "-m", "feat: add lib"], cwd=work)

            state_home = tmp / "state"
            agent_test = REPO_ROOT / "agent/common/bin/agent-test"
            env = {
                "XDG_STATE_HOME": str(state_home),
                "PATH": f"{REPO_ROOT / 'agent/common/bin'}:{os.environ.get('PATH', '')}",
            }

            # 1) A failed agent-test receipt must NOT be laundered; bump-tag must abort!
            run([str(agent_test), "run", "--", "false"], cwd=work, env=env, check=False)
            bad = self.bump(work, "--check", "true", "patch", env=env, check=False)
            self.assertNotEqual(bad.returncode, 0)

            # 2) Unrelated Cargo.lock edit before bump-tag must abort!
            run([str(agent_test), "run", "--", "true"], cwd=work, env=env, check=True)
            orig_lock = (work / "Cargo.lock").read_text()
            (work / "Cargo.lock").write_text(orig_lock + '\n[[package]]\nname = "extra"\nversion = "2.0.0"\n')
            dirty_lock = self.bump(work, "--check", "true", "patch", env=env, check=False)
            self.assertNotEqual(dirty_lock.returncode, 0)
            (work / "Cargo.lock").write_text(orig_lock)

            # 3) Passed agent-test receipt + check command that updates Cargo.lock must succeed!
            run([str(agent_test), "run", "--", "true"], cwd=work, env=env, check=True)
            lock_updater = (
                "python3 -c 'from pathlib import Path; p=Path(\"Cargo.lock\"); "
                "p.write_text(p.read_text().replace(\"0.1.0\", \"0.1.1\"))'"
            )
            ok = self.bump(work, "--check", lock_updater, "patch", env=env, check=True)
            self.assertEqual(json.loads(ok.stdout)["tag"], "v0.1.1")
            toml_after = (work / "Cargo.toml").read_text()
            self.assertIn('version = "0.1.1"', toml_after)
            self.assertIn('version = "9.9.9"', toml_after)

            # Stop hook must remain clean after Cargo.lock changed and was committed!
            stop = subprocess.run(
                [str(agent_test), "hook"],
                cwd=work,
                env={**os.environ, **env},
                input=json.dumps({"hook_event_name": "Stop", "session_id": ""}),
                text=True,
                capture_output=True,
                check=True,
            )
            self.assertEqual(json.loads(stop.stdout), {})

    def make_git_remote_shim(self, tmp: Path, remote_url: str) -> Path:
        real_git = shutil.which("git")
        assert real_git is not None
        shim_dir = tmp / "shim-bin"
        shim_dir.mkdir(exist_ok=True)
        shim = shim_dir / "git"
        shim.write_text(
            "#!/usr/bin/env bash\n"
            f'if [[ "$*" == *"remote get-url origin"* ]]; then\n'
            f'  printf "%s\\n" "{remote_url}"\n'
            "  exit 0\n"
            "fi\n"
            f'exec "{real_git}" "$@"\n'
        )
        shim.chmod(0o755)
        return shim_dir

    def test_verify_github_success_no_ci_failure_and_auth_error(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            _, work = self.make_repo(tmp, branch="main")
            self.bump(work, "first", check=True)
            head_sha = run(["git", "rev-parse", "HEAD"], cwd=work).stdout.strip()

            shim_dir = self.make_git_remote_shim(tmp, "git@github.com:octo/demo.git")
            gh_stub = shim_dir / "gh"
            gh_stub.write_text(
                "#!/usr/bin/env python3\n"
                "import json, os, sys\n"
                "mode = os.environ.get('GH_STUB_MODE', 'success')\n"
                "if mode == 'auth_error':\n"
                "    print('error: not logged into any GitHub hosts', file=sys.stderr)\n"
                "    sys.exit(1)\n"
                "if sys.argv[1:3] == ['run', 'list']:\n"
                "    if mode == 'no_ci':\n"
                "        print('[]')\n"
                "    elif mode == 'failure':\n"
                "        print(json.dumps([{\n"
                "            'databaseId': 202, 'workflowName': 'Release', 'status': 'completed',\n"
                "            'conclusion': 'failure', 'headBranch': 'v0.1.0',\n"
                f"            'headSha': '{head_sha}', 'event': 'push',\n"
                "            'url': 'https://github.com/octo/demo/actions/runs/202'\n"
                "        }]))\n"
                "    else:\n"
                "        print(json.dumps([{\n"
                "            'databaseId': 101, 'workflowName': 'Release', 'status': 'completed',\n"
                "            'conclusion': 'success', 'headBranch': 'v0.1.0',\n"
                f"            'headSha': '{head_sha}', 'event': 'push',\n"
                "            'url': 'https://github.com/octo/demo/actions/runs/101'\n"
                "        }]))\n"
                "    sys.exit(0)\n"
                "if sys.argv[1:3] == ['release', 'view']:\n"
                "    if mode == 'no_ci':\n"
                "        print('release not found', file=sys.stderr)\n"
                "        sys.exit(1)\n"
                "    print(json.dumps({\n"
                "        'tagName': 'v0.1.0',\n"
                "        'url': 'https://github.com/octo/demo/releases/tag/v0.1.0',\n"
                "        'isDraft': False, 'isPrerelease': False,\n"
                "        'assets': [{'name': 'demo-linux-x86_64.tar.gz', 'size': 42, 'url': 'https://github.com/octo/demo/releases/download/v0.1.0/demo-linux-x86_64.tar.gz'}]\n"
                "    }))\n"
                "    sys.exit(0)\n"
                "sys.exit(2)\n"
            )
            gh_stub.chmod(0o755)
            base_env = {"PATH": f"{shim_dir}:{os.environ.get('PATH', '')}"}

            # 1) Success
            ok = self.bump(work, "verify", "--tag", "v0.1.0", env={**base_env, "GH_STUB_MODE": "success"}, check=True)
            data = json.loads(ok.stdout)
            self.assertEqual(data["forge"], "github")
            self.assertEqual(data["owner"], "octo")
            self.assertEqual(data["repo"], "demo")
            self.assertEqual(data["ci_status"], "success")
            self.assertEqual(data["release"]["assets"][0]["name"], "demo-linux-x86_64.tar.gz")

            # 2) No CI runs & no release is not an error
            no_ci = self.bump(work, "verify", env={**base_env, "GH_STUB_MODE": "no_ci"}, check=True)
            no_ci_data = json.loads(no_ci.stdout)
            self.assertEqual(no_ci_data["ci_status"], "no_ci")
            self.assertIsNone(no_ci_data["release"])

            # 3) CI failure exits non-zero
            fail = self.bump(work, "verify", "--tag", "v0.1.0", env={**base_env, "GH_STUB_MODE": "failure"})
            self.assertNotEqual(fail.returncode, 0)
            self.assertIn("failed", fail.stderr.lower())

            # 4) Auth error exits non-zero with clear message
            auth = self.bump(work, "verify", "--tag", "v0.1.0", env={**base_env, "GH_STUB_MODE": "auth_error"})
            self.assertNotEqual(auth.returncode, 0)
            self.assertIn("authentication", auth.stderr.lower())

            # 5) Nonexistent tag exits non-zero
            missing = self.bump(work, "verify", "--tag", "v9.9.9", env={**base_env, "GH_STUB_MODE": "success"})
            self.assertNotEqual(missing.returncode, 0)
            self.assertIn("v9.9.9", missing.stderr)

    def test_verify_forgejo_api_wait_failure_and_auth_error(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            _, work = self.make_repo(tmp, branch="main")
            self.bump(work, "first", check=True)
            head_sha = run(["git", "rev-parse", "HEAD"], cwd=work).stdout.strip()

            state = {"mode": "success", "polls": 0, "auth_headers": []}

            class Handler(BaseHTTPRequestHandler):
                def log_message(self, fmt, *args):
                    pass

                def do_GET(self):
                    auth = self.headers.get("Authorization")
                    state["auth_headers"].append(auth)
                    if state["mode"] == "auth_error" or auth != "token secret-forgejo-tok":
                        self.send_response(401)
                        self.send_header("Content-Type", "application/json")
                        self.end_headers()
                        self.wfile.write(b'{"message":"token is required"}')
                        return
                    if self.path.startswith("/api/v1/repos/alice/app/actions/runs"):
                        state["polls"] += 1
                        if state["mode"] == "wait_then_success" and state["polls"] == 1:
                            status = "running"
                        elif state["mode"] == "failure":
                            status = "failure"
                        else:
                            status = "success"
                        body = json.dumps({
                            "total_count": 1,
                            "workflow_runs": [{
                                "id": 77,
                                "title": "release",
                                "workflow_id": "release.yml",
                                "status": status,
                                "prettyref": "v0.1.0",
                                "commit_sha": head_sha,
                                "html_url": f"http://127.0.0.1:{port}/alice/app/actions/runs/77",
                            }],
                        }).encode()
                        self.send_response(200)
                        self.send_header("Content-Type", "application/json")
                        self.end_headers()
                        self.wfile.write(body)
                        return
                    if self.path == "/api/v1/repos/alice/app/releases/tags/v0.1.0":
                        body = json.dumps({
                            "tag_name": "v0.1.0",
                            "html_url": f"http://127.0.0.1:{port}/alice/app/releases/tag/v0.1.0",
                            "draft": False,
                            "prerelease": False,
                            "assets": [{
                                "name": "app-linux-x86_64.tar.gz",
                                "size": 128,
                                "browser_download_url": f"http://127.0.0.1:{port}/alice/app/releases/download/v0.1.0/app-linux-x86_64.tar.gz",
                            }],
                        }).encode()
                        self.send_response(200)
                        self.send_header("Content-Type", "application/json")
                        self.end_headers()
                        self.wfile.write(body)
                        return
                    self.send_response(404)
                    self.end_headers()

            server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            port = server.server_address[1]
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                shim_dir = self.make_git_remote_shim(tmp, f"ssh://git@127.0.0.1:2222/alice/app.git")
                env = {
                    "PATH": f"{shim_dir}:{os.environ.get('PATH', '')}",
                    "FORGE_BASE_URL": f"http://127.0.0.1:{port}",
                    "FORGEJO_TOKEN": "secret-forgejo-tok",
                }

                # 1) --wait transitions running -> success
                state["mode"] = "wait_then_success"
                state["polls"] = 0
                ok = self.bump(work, "verify", "--tag", "v0.1.0", "--wait", "--interval", "0.05", env=env, check=True)
                data = json.loads(ok.stdout)
                self.assertEqual(data["forge"], "forgejo")
                self.assertEqual(data["ci_status"], "success")
                self.assertEqual(data["release"]["assets"][0]["name"], "app-linux-x86_64.tar.gz")
                self.assertGreaterEqual(state["polls"], 2)
                self.assertIn("token secret-forgejo-tok", state["auth_headers"])

                # 2) CI failure -> non-zero
                state["mode"] = "failure"
                fail = self.bump(work, "verify", "--tag", "v0.1.0", env=env)
                self.assertNotEqual(fail.returncode, 0)
                self.assertIn("failed", fail.stderr.lower())

                # 3) Auth failure (HTTP 401) -> non-zero with clear message
                state["mode"] = "auth_error"
                auth = self.bump(work, "verify", "--tag", "v0.1.0", env=env)
                self.assertNotEqual(auth.returncode, 0)
                self.assertIn("authentication", auth.stderr.lower())

                # 4) Nonexistent tag -> non-zero
                state["mode"] = "success"
                missing = self.bump(work, "verify", "--tag", "v9.9.9", env=env)
                self.assertNotEqual(missing.returncode, 0)
                self.assertIn("v9.9.9", missing.stderr)
            finally:
                server.shutdown()
                server.server_close()

    def test_verify_rejects_unsupported_hosts_and_local_remotes(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            _, work = self.make_repo(tmp, branch="main")
            self.bump(work, "first", check=True)

            # Local path remote (no shim)
            local_res = self.bump(work, "verify", "--tag", "v0.1.0")
            self.assertNotEqual(local_res.returncode, 0)
            self.assertIn("unsupported", local_res.stderr.lower())

            # Unknown host without FORGE_BASE_URL
            shim_gitlab = self.make_git_remote_shim(tmp, "https://gitlab.com/alice/app.git")
            env_unset = {
                "PATH": f"{shim_gitlab}:{os.environ.get('PATH', '')}",
                "FORGE_BASE_URL": "",
                "FORGEJO_URL": "",
            }
            gl_res = self.bump(work, "verify", "--tag", "v0.1.0", env=env_unset)
            self.assertNotEqual(gl_res.returncode, 0)
            self.assertIn("unsupported", gl_res.stderr.lower())

            # Mismatched FORGE_BASE_URL host
            env_mismatch = {
                "PATH": f"{shim_gitlab}:{os.environ.get('PATH', '')}",
                "FORGE_BASE_URL": "https://forge.example.test",
            }
            mm_res = self.bump(work, "verify", "--tag", "v0.1.0", env=env_mismatch)
            self.assertNotEqual(mm_res.returncode, 0)
            self.assertIn("unsupported", mm_res.stderr.lower())


if __name__ == "__main__":
    unittest.main()
