"""Exercise OS-level bwrap EROFS and SSH isolation in knowledge-guard."""
import errno
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import unittest

GUARD = Path(__file__).resolve().parents[1] / "agent/common/bin/knowledge-guard"


def git(cwd: Path, *args: str, env=None) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-C", str(cwd), *args],
        text=True,
        capture_output=True,
        env=env,
    )


def init_repo(path: Path, remote: Path | None = None) -> None:
    path.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=path, check=True)
    (path / "MEMORY.md").write_text("# MEMORY\n")
    (path / "projects").mkdir(exist_ok=True)
    (path / "projects/ayane.md").write_text("# ayane\n")
    scripts = path / "scripts"
    scripts.mkdir(exist_ok=True)
    lint = scripts / "lint"
    lint.write_text("#!/usr/bin/env python3\nimport sys\nsys.exit(0)\n")
    lint.chmod(0o755)
    subprocess.run(["git", "add", "."], cwd=path, check=True)
    subprocess.run(
        ["git", "-c", "user.name=tester", "-c", "user.email=t@example.com",
         "commit", "-q", "-m", "init"],
        cwd=path,
        check=True,
    )
    if remote is not None:
        subprocess.run(["git", "remote", "add", "origin", str(remote)], cwd=path, check=True)
        subprocess.run(["git", "push", "-q", "-u", "origin", "main"], cwd=path, check=True)


class KnowledgeGuardTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()

        self.fake_home = self.root / "home"
        self.ssh_dir = self.fake_home / ".ssh"
        self.ssh_dir.mkdir(parents=True)
        (self.ssh_dir / "id_ed25519").write_text("TEST-KEY-MATERIAL\n")
        (self.ssh_dir / "id_ed25519").chmod(0o600)

        self.projects = self.fake_home / "projects"
        self.worktree = self.projects / "demo-worktree"
        self.other_repo = self.projects / "other-repo"
        self.worktree.mkdir(parents=True)
        self.other_repo.mkdir(parents=True)
        (self.worktree / "app.txt").write_text("v1\n")
        (self.other_repo / "keep.txt").write_text("keep\n")

        self.bare_remote = self.root / "remote.git"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(self.bare_remote)], check=True)

        self.knowledge = self.projects / "household/knowledge"
        init_repo(self.knowledge, remote=self.bare_remote)

        self.image = self.root / "inspect.png"
        self.image.write_bytes(b"\x89PNG\r\n\x1a\n")

        # Real listening UNIX socket simulating ssh-agent.
        self.sock_path = self.root / "agent.sock"
        self.agent_sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.agent_sock.bind(str(self.sock_path))
        self.agent_sock.listen(1)
        self.addCleanup(self.agent_sock.close)

        self.env = dict(
            os.environ,
            HOME=str(self.fake_home),
            KNOWLEDGE_REPO=str(self.knowledge),
            SSH_AUTH_SOCK=str(self.sock_path),
            SSH_AGENT_PID="99999",
        )

    def run_guard(self, guard_args, cmd, env=None):
        return subprocess.run(
            [str(GUARD), *guard_args, "--", *cmd],
            text=True,
            capture_output=True,
            env=self.env if env is None else env,
        )

    def test_readonly_allows_reads_worktree_image_and_loopback_while_blocking_writes(self):
        probe = f"""
import errno, http.server, pathlib, socketserver, threading, urllib.request

k = pathlib.Path({str(self.knowledge)!r})
wt = pathlib.Path({str(self.worktree)!r})
img = pathlib.Path({str(self.image)!r})

# Reads succeed
assert (k / "MEMORY.md").read_text() == "# MEMORY\\n"
assert (k / "projects/ayane.md").read_text() == "# ayane\\n"
assert img.read_bytes().startswith(b"\\x89PNG")

# Worktree edit succeeds
(wt / "app.txt").write_text("v2\\n")
assert (wt / "app.txt").read_text() == "v2\\n"

# 127.0.0.1 loopback HTTP bind & request (browser E2E equivalent) succeeds
class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"ok")
    def log_message(self, *args):
        pass

with socketserver.TCPServer(("127.0.0.1", 0), Handler) as srv:
    port = srv.server_address[1]
    t = threading.Thread(target=srv.handle_request, daemon=True)
    t.start()
    body = urllib.request.urlopen(f"http://127.0.0.1:{{port}}/", timeout=2).read()
    assert body == b"ok"
    t.join(timeout=2)

# Create, overwrite, delete in KNOWLEDGE_REPO all fail with EROFS
for label, fn in [
    ("create", lambda: (k / "new.md").write_text("x")),
    ("overwrite", lambda: (k / "MEMORY.md").write_text("tampered")),
    ("delete", lambda: (k / "MEMORY.md").unlink()),
]:
    try:
        fn()
    except OSError as exc:
        assert exc.errno == errno.EROFS, (label, exc)
    else:
        raise AssertionError(f"{{label}} unexpectedly succeeded")
print("PROBE_OK")
"""
        run = self.run_guard([], ["python3", "-c", probe])
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("PROBE_OK", run.stdout)
        self.assertEqual((self.knowledge / "MEMORY.md").read_text(), "# MEMORY\n")
        self.assertFalse((self.knowledge / "new.md").exists())
        self.assertEqual((self.worktree / "app.txt").read_text(), "v2\n")

        # git commit inside KNOWLEDGE_REPO fails
        commit = self.run_guard(
            [],
            ["git", "-C", str(self.knowledge), "-c", "user.name=t",
             "-c", "user.email=t@example.com", "commit", "--allow-empty", "-m", "blocked"],
        )
        self.assertNotEqual(commit.returncode, 0)

    def test_readonly_protects_symlink_knowledge_path(self):
        link = self.root / "knowledge-symlink"
        link.symlink_to(self.knowledge)
        env = dict(self.env, KNOWLEDGE_REPO=str(link))

        probe = f"""
import errno, pathlib
link = pathlib.Path({str(link)!r})
real = pathlib.Path({str(self.knowledge)!r})
assert (link / "MEMORY.md").read_text() == "# MEMORY\\n"
for target in (link / "via_link.md", real / "via_real.md"):
    try:
        target.write_text("nope")
    except OSError as exc:
        assert exc.errno == errno.EROFS, (target, exc)
    else:
        raise AssertionError(f"write succeeded: {{target}}")
"""
        run = self.run_guard([], ["python3", "-c", probe], env=env)
        self.assertEqual(run.returncode, 0, run.stderr)

        commit = self.run_guard(
            [],
            ["git", "-C", str(link), "-c", "user.name=t",
             "-c", "user.email=t@example.com", "commit", "--allow-empty", "-m", "blocked"],
            env=env,
        )
        self.assertNotEqual(commit.returncode, 0)

    def test_readonly_protects_git_worktree_knowledge_repo(self):
        wt_knowledge = self.root / "knowledge-wt"
        subprocess.run(
            ["git", "-C", str(self.knowledge), "worktree", "add", "-q", "-b", "wt-check", str(wt_knowledge)],
            check=True,
        )
        env = dict(self.env, KNOWLEDGE_REPO=str(wt_knowledge))
        commit = self.run_guard(
            [],
            ["git", "-C", str(wt_knowledge), "-c", "user.name=t",
             "-c", "user.email=t@example.com", "commit", "--allow-empty", "-m", "blocked"],
            env=env,
        )
        self.assertNotEqual(commit.returncode, 0)

    def test_readonly_isolates_ssh_and_blocks_remote_push_from_separate_clone(self):
        # 1) Clone directly from KNOWLEDGE_REPO and attempt push back -> fails with EROFS
        clone_local = self.root / "clone-local"
        subprocess.run(["git", "clone", "-q", str(self.knowledge), str(clone_local)], check=True)
        (clone_local / "MEMORY.md").write_text("# forged\n")
        subprocess.run(
            ["git", "-C", str(clone_local), "-c", "user.name=t", "-c", "user.email=t@example.com",
             "commit", "-q", "-am", "forged"],
            check=True,
        )
        push_local = self.run_guard([], ["git", "-C", str(clone_local), "push", "origin", "HEAD:refs/heads/forged"])
        self.assertNotEqual(push_local.returncode, 0)

        # 2) Separate clone pointing to ssh:// remote via stub ssh requiring key or agent socket
        fake_bin = self.root / "fake-bin"
        fake_bin.mkdir()
        ssh_stub = fake_bin / "ssh"
        ssh_stub.write_text(f"""#!/usr/bin/env python3
import os, pathlib, socket, subprocess, sys
key = pathlib.Path(os.environ["HOME"]) / ".ssh/id_ed25519"
sock = os.environ.get("SSH_AUTH_SOCK", "")
has_key = key.is_file() and "TEST-KEY-MATERIAL" in key.read_text()
has_agent = False
if sock:
    try:
        c = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        c.connect(sock)
        c.close()
        has_agent = True
    except OSError:
        pass
if not (has_key or has_agent):
    print("Permission denied (publickey).", file=sys.stderr)
    sys.exit(255)
# Last argument from git over ssh is the remote git-receive-pack / git-upload-pack command.
sys.exit(subprocess.run(["sh", "-c", sys.argv[-1]]).returncode)
""")
        ssh_stub.chmod(0o755)
        env_with_ssh = dict(self.env, PATH=f"{fake_bin}:{self.env['PATH']}")

        clone_ssh = self.root / "clone-ssh"
        subprocess.run(["git", "clone", "-q", str(self.bare_remote), str(clone_ssh)], check=True)
        subprocess.run(
            ["git", "-C", str(clone_ssh), "remote", "set-url", "origin",
             f"ssh://git@example.invalid{self.bare_remote}"],
            check=True,
        )
        (clone_ssh / "MEMORY.md").write_text("# forged via ssh\n")
        subprocess.run(
            ["git", "-C", str(clone_ssh), "-c", "user.name=t", "-c", "user.email=t@example.com",
             "commit", "-q", "-am", "forged"],
            check=True,
        )

        # Verify SSH key file is hidden AND SSH_AUTH_SOCK env/socket are blocked in readonly mode.
        ssh_probe = f"""
import os, pathlib, socket
assert "SSH_AUTH_SOCK" not in os.environ
assert "SSH_AGENT_PID" not in os.environ
assert not (pathlib.Path(os.environ["HOME"]) / ".ssh/id_ed25519").exists()
c = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
try:
    c.connect({str(self.sock_path)!r})
except OSError:
    pass
else:
    raise AssertionError("host SSH_AUTH_SOCK was reachable inside readonly sandbox")
"""
        probe_run = self.run_guard([], ["python3", "-c", ssh_probe], env=env_with_ssh)
        self.assertEqual(probe_run.returncode, 0, probe_run.stderr)

        push_ssh = self.run_guard([], ["git", "-C", str(clone_ssh), "push", "origin", "main"], env=env_with_ssh)
        self.assertNotEqual(push_ssh.returncode, 0)
        self.assertIn("Permission denied", push_ssh.stderr)

        # Confirm the exact same ssh push DOES succeed in explicit write mode!
        push_write = self.run_guard(
            ["--mode", "write"],
            ["git", "-C", str(clone_ssh), "push", "origin", "main"],
            env=env_with_ssh,
        )
        self.assertEqual(push_write.returncode, 0, push_write.stderr)

    def test_write_mode_allows_update_lint_commit_and_push(self):
        script = f"""
set -euo pipefail
echo "- updated" >> "{self.knowledge}/projects/ayane.md"
"{self.knowledge}/scripts/lint" "{self.knowledge}/projects/ayane.md"
git -C "{self.knowledge}" -c user.name=parent -c user.email=p@example.com add projects/ayane.md
git -C "{self.knowledge}" -c user.name=parent -c user.email=p@example.com commit -q -m "docs: update ayane"
git -C "{self.knowledge}" push -q origin main
"""
        run = self.run_guard(["--mode", "write"], ["bash", "-c", script])
        self.assertEqual(run.returncode, 0, run.stderr)
        log = git(self.bare_remote, "log", "-1", "--pretty=%s", "main")
        self.assertEqual(log.stdout.strip(), "docs: update ayane")

    def test_nested_write_mode_cannot_escape_readonly_sandbox(self):
        run = self.run_guard(
            [],
            [str(GUARD), "--mode", "write", "--", "python3", "-c",
             f"import pathlib; pathlib.Path({str(self.knowledge / 'escape.md')!r}).write_text('no')"],
        )
        self.assertNotEqual(run.returncode, 0)
        self.assertFalse((self.knowledge / "escape.md").exists())

    def test_ro_dir_and_rw_dir_protect_sibling_repos_and_keep_knowledge_ro(self):
        probe = f"""
import errno, pathlib
wt = pathlib.Path({str(self.worktree)!r})
other = pathlib.Path({str(self.other_repo)!r})
k = pathlib.Path({str(self.knowledge)!r})
(wt / "ok.txt").write_text("allowed")
for target in (other / "bad.txt", k / "bad.md"):
    try:
        target.write_text("blocked")
    except OSError as exc:
        assert exc.errno == errno.EROFS, (target, exc)
    else:
        raise AssertionError(f"write succeeded: {{target}}")
"""
        run = self.run_guard(
            ["--ro-dir", str(self.projects), "--rw-dir", str(self.worktree)],
            ["python3", "-c", probe],
        )
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual((self.worktree / "ok.txt").read_text(), "allowed")
        self.assertFalse((self.other_repo / "bad.txt").exists())
        self.assertFalse((self.knowledge / "bad.md").exists())

    def test_boundary_errors_fail_closed(self):
        unset_env = dict(self.env)
        unset_env.pop("KNOWLEDGE_REPO", None)
        run_unset = self.run_guard([], ["true"], env=unset_env)
        self.assertEqual(run_unset.returncode, 2)

        missing_env = dict(self.env, KNOWLEDGE_REPO=str(self.root / "missing-knowledge"))
        self.assertEqual(self.run_guard([], ["true"], env=missing_env).returncode, 2)

        file_env = dict(self.env, KNOWLEDGE_REPO=str(self.image))
        self.assertEqual(self.run_guard([], ["true"], env=file_env).returncode, 2)

        # Overlapping --rw-dir (equal, child, parent, symlink) -> exit 2
        link = self.root / "k-link"
        link.symlink_to(self.knowledge)
        for bad_rw in (self.knowledge, self.knowledge / "projects", self.projects, link):
            with self.subTest(bad_rw=bad_rw):
                run = self.run_guard(["--rw-dir", str(bad_rw)], ["true"])
                self.assertEqual(run.returncode, 2)

        # --ro-dir / --rw-dir with --mode write -> exit 2
        self.assertEqual(
            self.run_guard(["--mode", "write", "--ro-dir", str(self.projects)], ["true"]).returncode,
            2,
        )

        # Missing command -> exit 2
        self.assertEqual(subprocess.run([str(GUARD)], env=self.env, capture_output=True).returncode, 2)

        # Missing bwrap fails closed with exit 127 without running command
        marker = self.root / "must-not-exist"
        no_bwrap = dict(self.env, KNOWLEDGE_GUARD_BWRAP="/nonexistent/bwrap")
        run_no_bwrap = self.run_guard([], ["touch", str(marker)], env=no_bwrap)
        self.assertEqual(run_no_bwrap.returncode, 127)
        self.assertFalse(marker.exists())


if __name__ == "__main__":
    unittest.main()
