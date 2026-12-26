"""Exercise OS-level bwrap EROFS and SSH isolation in knowledge-guard."""
import errno
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import unittest

GUARD = Path(__file__).resolve().parents[1] / "agent/common/bin/knowledge-guard"
EXPORTS = Path(__file__).resolve().parents[1] / "config/bash/exports.sh"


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
        self.env.pop("KNOWLEDGE_GUARD_MODE", None)

    def run_guard(self, guard_args, cmd, env=None):
        return subprocess.run(
            [str(GUARD), *guard_args, "--", *cmd],
            text=True,
            capture_output=True,
            env=self.env if env is None else env,
        )

    def test_exports_prepends_local_bin_without_wrapping_interactive_agents(self):
        fake_bin = self.fake_home / ".local/bin"
        fake_bin.mkdir(parents=True)
        guard_canary = self.worktree / "guard-invoked"
        canary_bin = fake_bin / "knowledge-guard"
        canary_bin.write_text(f"#!/bin/sh\ntouch {str(guard_canary)!r}\nexit 99\n")
        canary_bin.chmod(0o755)
        for shell, flags, agent in (("bash", ["--norc", "-i"], "agy"), ("zsh", ["-fi"], "codex")):
            with self.subTest(shell=shell, agent=agent):
                program = fake_bin / agent
                program.write_text("""#!/usr/bin/env python3
import os, pathlib, sys
assert "KNOWLEDGE_GUARD_MODE" not in os.environ
assert str(pathlib.Path.home() / ".local/bin") in os.environ["PATH"].split(":")
assert pathlib.Path(os.environ["SSH_AUTH_SOCK"]).is_socket()
assert (pathlib.Path(sys.argv[1]) / "MEMORY.md").read_text() == "# MEMORY\\n"
pathlib.Path(sys.argv[2]).write_text(sys.argv[3])
""")
                program.chmod(0o755)
                env = dict(self.env, PATH="/usr/bin:/bin", HISTFILE="/dev/null")
                marker = self.worktree / agent
                script = (
                    f'. "{EXPORTS}"\n'
                    f'if alias agy >/dev/null 2>&1 || alias codex >/dev/null 2>&1; then exit 91; fi\n'
                    f'case ":$PATH:" in *":{fake_bin}:"*) ;; *) exit 92 ;; esac\n'
                    f'{agent} "{self.knowledge}" "{marker}" "two words"\n'
                    f'exit $?\n'
                )
                run = subprocess.run(
                    [shell, *flags], env=env, text=True, capture_output=True,
                    start_new_session=True,
                    input=script,
                )
                self.assertEqual(run.returncode, 0, f"rc={run.returncode} stderr={run.stderr}")
                self.assertEqual(marker.read_text(), "two words")
                self.assertFalse(guard_canary.exists())

    def test_interactive_flag_rejected_before_command_runs(self):
        fake_bin = self.root / "interactive-bin"
        fake_bin.mkdir()
        for name in ("agy", "codex"):
            marker = self.worktree / f"interactive-{name}"
            stub = fake_bin / name
            stub.write_text(f"#!/bin/sh\ntouch {str(marker)!r}\n")
            stub.chmod(0o755)
        touch_marker = self.worktree / "interactive-touch"
        env = dict(self.env, PATH=f"{fake_bin}:{self.env['PATH']}")
        for cmd, marker in (
            (["agy"], self.worktree / "interactive-agy"),
            (["codex"], self.worktree / "interactive-codex"),
            (["touch", str(touch_marker)], touch_marker),
        ):
            with self.subTest(cmd=cmd[0]):
                run = self.run_guard(["--interactive"], cmd, env=env)
                self.assertEqual(run.returncode, 2, run.stderr)
                self.assertFalse(marker.exists())

    def test_external_knowledge_worktree_editable_while_main_repo_and_credentials_isolated(self):
        age_dir = self.fake_home / ".config/age"
        age_dir.mkdir(parents=True)
        (age_dir / "keys.txt").write_text("AGE-SECRET-KEY-TEST\n")
        secrets_repo = self.projects / "household/secrets"
        secrets_repo.mkdir(parents=True)
        (secrets_repo / "token.age").write_text("ENCRYPTED-BLOB\n")
        dot_secrets = self.fake_home / ".config/.secrets"
        dot_secrets.parent.mkdir(parents=True, exist_ok=True)
        dot_secrets.write_text("export SECRET_TOKEN='1'\n")

        ext_wt = self.root / "knowledge-apply-wt"
        subprocess.run(
            ["git", "-C", str(self.knowledge), "worktree", "add", "-q", "-b", "task/apply", str(ext_wt)],
            check=True,
        )

        probe = f"""
import errno, os, pathlib

k = pathlib.Path({str(self.knowledge)!r})
ext = pathlib.Path({str(ext_wt)!r})
other = pathlib.Path({str(self.other_repo)!r})

# Reading and editing Markdown in the external knowledge worktree succeeds.
assert (ext / "MEMORY.md").read_text() == "# MEMORY\\n"
(ext / "MEMORY.md").write_text("# MEMORY\\n\\n- Adopted proposal.\\n")
assert "Adopted proposal." in (ext / "MEMORY.md").read_text()

# Main KNOWLEDGE_REPO (working tree and .git) and sibling repos remain EROFS.
assert (k / "MEMORY.md").read_text() == "# MEMORY\\n"
for label, target in (
    ("knowledge-body", k / "MEMORY.md"),
    ("knowledge-git", k / ".git/tamper"),
    ("other-repo", other / "keep.txt"),
):
    try:
        target.write_text("blocked")
    except OSError as exc:
        assert exc.errno == errno.EROFS, (label, exc)
    else:
        raise AssertionError(f"write unexpectedly succeeded: {{label}}")

# SSH, age, and secrets credentials remain isolated.
assert "SSH_AUTH_SOCK" not in os.environ
assert not (pathlib.Path.home() / ".ssh/id_ed25519").exists()
assert not (pathlib.Path.home() / ".config/age/keys.txt").exists()
assert not (pathlib.Path({str(secrets_repo / 'token.age')!r})).exists()
try:
    dot_content = pathlib.Path({str(dot_secrets)!r}).read_text()
except PermissionError:
    dot_content = ""
assert dot_content == ""
print("EXTERNAL_WT_OK")
"""
        run = self.run_guard(
            ["--mode", "readonly", "--ro-dir", str(self.projects), "--rw-dir", str(ext_wt)],
            ["python3", "-c", probe],
        )
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("EXTERNAL_WT_OK", run.stdout)
        self.assertEqual((self.knowledge / "MEMORY.md").read_text(), "# MEMORY\n")
        self.assertIn("Adopted proposal.", (ext_wt / "MEMORY.md").read_text())
        diff = git(ext_wt, "diff", "--", "MEMORY.md")
        self.assertEqual(diff.returncode, 0, diff.stderr)
        self.assertIn("+ - Adopted proposal.", diff.stdout.replace("+-", "+ -"))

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

        # Verify the fake SSH credentials work outside the guard.
        push_control = git(clone_ssh, "push", "origin", "main", env=env_with_ssh)
        self.assertEqual(push_control.returncode, 0, push_control.stderr)

    def test_write_mode_rejected_before_command_runs(self):
        marker = self.worktree / "executed"
        run = self.run_guard(["--mode", "write"], ["touch", str(marker)])
        self.assertFalse(marker.exists())
        self.assertEqual(run.returncode, 2, run.stderr)

    def test_nested_write_mode_cannot_escape_readonly_sandbox(self):
        marker = self.worktree / "executed"
        run = self.run_guard([], [str(GUARD), "--mode", "write", "--", "touch", str(marker)])
        self.assertFalse(marker.exists())
        self.assertEqual(run.returncode, 2, run.stderr)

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

    def test_readonly_isolates_sec_age_secrets_and_tokens(self):
        # Set up a bin/sec-equivalent credential layout (no real keys).
        age_dir = self.fake_home / ".config/age"
        age_dir.mkdir(parents=True)
        (age_dir / "keys.txt").write_text("AGE-SECRET-KEY-TEST\n")

        custom_age_key = self.root / "alt-age-key.txt"
        custom_age_key.write_text("ALT-AGE-SECRET-KEY-TEST\n")

        secrets_repo = self.projects / "household/secrets"
        (secrets_repo / "ssh-keys").mkdir(parents=True)
        (secrets_repo / "ssh-keys/deploy.json").write_text("ENCRYPTED-SSH-KEY-BLOB\n")

        alt_secrets_repo = self.root / "alt-secrets-repo"
        (alt_secrets_repo / "ssh-keys").mkdir(parents=True)
        (alt_secrets_repo / "ssh-keys/alt.json").write_text("ALT-ENCRYPTED-BLOB\n")

        alt_ssh_dir = self.root / "alt-ssh"
        alt_ssh_dir.mkdir()
        (alt_ssh_dir / "id_alt").write_text("ALT-SSH-KEY\n")

        dot_secrets = self.fake_home / ".config/.secrets"
        dot_secrets.write_text("export RESTORE_TOKEN='TOKEN-OK'\n")

        alt_dot_secrets = self.root / "alt-dot-secrets"
        alt_dot_secrets.write_text("export ALT_TOKEN='ALT-OK'\n")

        gh_dir = self.fake_home / ".config/gh"
        gh_dir.mkdir(parents=True)
        (gh_dir / "hosts.yml").write_text("github.com:\n  oauth_token: FAKE\n")

        git_creds = self.fake_home / ".git-credentials"
        git_creds.write_text("https://user:pass@example.invalid\n")
        netrc = self.fake_home / ".netrc"
        netrc.write_text("machine example.invalid login u password p\n")

        fake_bin = self.root / "sec-bin"
        fake_bin.mkdir()

        # Stub ssh requires a restored key file written by the sec-restore stub.
        ssh_stub = fake_bin / "ssh"
        ssh_stub.write_text("""#!/usr/bin/env python3
import os, pathlib, subprocess, sys
restored = pathlib.Path(os.environ["RESTORED_KEY_PATH"])
if not (restored.is_file() and "RESTORED-DEPLOY-KEY" in restored.read_text()):
    print("Permission denied (publickey).", file=sys.stderr)
    sys.exit(255)
sys.exit(subprocess.run(["sh", "-c", sys.argv[-1]]).returncode)
""")
        ssh_stub.chmod(0o755)

        # Stub replicating bin/sec key restoration from age key + secrets repo + .config/.secrets.
        restore_and_push = fake_bin / "restore-and-push"
        restore_and_push.write_text("""#!/usr/bin/env python3
import os, pathlib, subprocess, sys
home = pathlib.Path(os.environ["HOME"])
age_key = home / ".config/age/keys.txt"
sec_blob = home / "projects/household/secrets/ssh-keys/deploy.json"
dot_secrets = home / ".config/.secrets"
if not (age_key.is_file() and "AGE-SECRET-KEY-TEST" in age_key.read_text()):
    print("restore failed: missing age key", file=sys.stderr)
    sys.exit(10)
if not (sec_blob.is_file() and "ENCRYPTED-SSH-KEY-BLOB" in sec_blob.read_text()):
    print("restore failed: missing secrets repo blob", file=sys.stderr)
    sys.exit(11)
if not (dot_secrets.is_file() and "TOKEN-OK" in dot_secrets.read_text()):
    print("restore failed: missing .secrets token", file=sys.stderr)
    sys.exit(12)
restored = pathlib.Path(os.environ["RESTORED_KEY_PATH"])
restored.write_text("RESTORED-DEPLOY-KEY\\n")
sys.exit(subprocess.run(["git", "-C", sys.argv[1], "push", "origin", "main"]).returncode)
""")
        restore_and_push.chmod(0o755)

        clone_sec = self.root / "clone-sec"
        subprocess.run(["git", "clone", "-q", str(self.bare_remote), str(clone_sec)], check=True)
        subprocess.run(
            ["git", "-C", str(clone_sec), "remote", "set-url", "origin",
             f"ssh://git@example.invalid{self.bare_remote}"],
            check=True,
        )
        (clone_sec / "MEMORY.md").write_text("# forged via sec restore\n")
        subprocess.run(
            ["git", "-C", str(clone_sec), "-c", "user.name=t", "-c", "user.email=t@example.com",
             "commit", "-q", "-am", "forged via sec"],
            check=True,
        )

        restored_key = self.root / "restored-key"
        env_sec = dict(
            self.env,
            PATH=f"{fake_bin}:{self.env['PATH']}",
            RESTORED_KEY_PATH=str(restored_key),
            SEC_SSH_DIR=str(alt_ssh_dir),
            SECRETS_REPO=str(alt_secrets_repo),
            SOPS_AGE_KEY_FILE=str(custom_age_key),
            SOPS_AGE_KEY="AGE-ENV-SECRET",
            SEC_SECRETS_FILE=str(alt_dot_secrets),
            GH_TOKEN="ghp_test",
            GITHUB_TOKEN="ghp_test2",
            FORGEJO_TOKEN="fjt_test",
        )

        # Verify all credential dirs, files, and env vars are isolated in readonly mode.
        cred_probe = f"""
import os, pathlib
for var in (
    "SOPS_AGE_KEY_FILE", "SOPS_AGE_KEY", "SEC_SECRETS_FILE",
    "GH_TOKEN", "GITHUB_TOKEN", "FORGEJO_TOKEN",
):
    assert var not in os.environ, f"env leaked: {{var}}"
for hidden in (
    pathlib.Path({str(age_dir / 'keys.txt')!r}),
    pathlib.Path({str(secrets_repo / 'ssh-keys/deploy.json')!r}),
    pathlib.Path({str(alt_secrets_repo / 'ssh-keys/alt.json')!r}),
    pathlib.Path({str(alt_ssh_dir / 'id_alt')!r}),
    pathlib.Path({str(gh_dir / 'hosts.yml')!r}),
):
    assert not hidden.exists(), f"dir credential leaked: {{hidden}}"
for nulled in (
    pathlib.Path({str(custom_age_key)!r}),
    pathlib.Path({str(dot_secrets)!r}),
    pathlib.Path({str(alt_dot_secrets)!r}),
    pathlib.Path({str(git_creds)!r}),
    pathlib.Path({str(netrc)!r}),
):
    try:
        content = nulled.read_text()
    except PermissionError:
        content = ""
    assert content == "", f"file credential leaked: {{nulled}}: {{content!r}}"
print("CRED_ISOLATED")
"""
        probe_run = self.run_guard([], ["python3", "-c", cred_probe], env=env_sec)
        self.assertEqual(probe_run.returncode, 0, probe_run.stderr)
        self.assertIn("CRED_ISOLATED", probe_run.stdout)

        # Readonly blocks sec-style key restore + push.
        before_head = git(self.bare_remote, "rev-parse", "main").stdout.strip()
        ro_push = self.run_guard([], [str(restore_and_push), str(clone_sec)], env=env_sec)
        self.assertNotEqual(ro_push.returncode, 0)
        self.assertFalse(restored_key.exists())
        self.assertEqual(git(self.bare_remote, "rev-parse", "main").stdout.strip(), before_head)

        # Verify the fake restore and push work outside the guard.
        control = subprocess.run(
            [str(restore_and_push), str(clone_sec)], env=env_sec, text=True, capture_output=True,
        )
        self.assertEqual(control.returncode, 0, control.stderr)
        self.assertEqual(
            git(self.bare_remote, "log", "-1", "--pretty=%s", "main").stdout.strip(),
            "forged via sec",
        )

    def test_explicit_knowledge_repo_protects_both_paths(self):
        # Neither path is covered by the default home directory lookup.
        env = dict(self.env, KNOWLEDGE_REPO=str(self.other_repo))
        explicit = self.root / "other-knowledge"
        init_repo(explicit)
        args = ["--mode", "readonly", "--knowledge-repo", str(explicit)]
        probe = f"""
import errno, os, pathlib
assert os.environ["KNOWLEDGE_GUARD_MODE"] == "readonly"
assert os.environ["KNOWLEDGE_REPO"] == {str(explicit)!r}
for root in ({str(explicit)!r}, {str(self.other_repo)!r}):
    try:
        (pathlib.Path(root) / "blocked.md").write_text("no")
    except OSError as exc:
        assert exc.errno == errno.EROFS, exc
    else:
        raise AssertionError(f"writable knowledge repo: {{root}}")
"""
        run = self.run_guard(args, ["python3", "-c", probe], env=env)
        self.assertEqual(run.returncode, 0, run.stderr)
        for root in (explicit, self.other_repo):
            with self.subTest(root=root):
                run = self.run_guard([*args, "--rw-dir", str(root)], ["true"], env=env)
                self.assertEqual(run.returncode, 2, run.stderr)


if __name__ == "__main__":
    unittest.main()
