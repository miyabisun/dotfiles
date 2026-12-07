#!/usr/bin/env python3
"""Unit and end-to-end integration tests for bin/sec (SOPS + age secret manager)."""

import importlib.machinery
import importlib.util
import os
import pathlib
import stat
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
SEC_PATH = REPO_ROOT / "bin" / "sec"


def load_sec_module():
    loader = importlib.machinery.SourceFileLoader("sec_mod", str(SEC_PATH))
    spec = importlib.util.spec_from_loader("sec_mod", loader)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["sec_mod"] = mod
    spec.loader.exec_module(mod)
    return mod


class SecPureUnitTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sec = load_sec_module()

    def test_validate_name_accepts_safe_names_and_rejects_traversal(self):
        for ok in ("home-server", "sis.server_1", "a", "id_ed25519"):
            self.assertEqual(self.sec.validate_name(ok), ok)
        for bad in ("", ".", "..", "../evil", "a/../b", "a/b", ".hidden", "-flag", "bad space"):
            with self.assertRaises(self.sec.SecError, msg=bad):
                self.sec.validate_name(bad)

    def test_validate_env_key(self):
        for ok in ("API_KEY", "_PRIVATE", "A1"):
            self.assertEqual(self.sec.validate_env_key(ok), ok)
        for bad in ("", "1ABC", "FOO-BAR", "FOO BAR", "A=B", "sops_version", "sops_foo", "API_KEY_unencrypted"):
            with self.assertRaises(self.sec.SecError, msg=bad):
                self.sec.validate_env_key(bad)

    def test_validate_age_recipient(self):
        valid = "age1" + ("q" * 58)
        valid_pq = "age1pq1" + ("q" * 1950)
        self.assertEqual(self.sec.validate_age_recipient(valid), valid)
        self.assertEqual(self.sec.validate_age_recipient(valid_pq), valid_pq)
        for bad in ("", "age1short", "age1pq1short", "ssh-ed25519 AAAA", "age1" + ("b" * 58)):
            with self.assertRaises(self.sec.SecError, msg=bad):
                self.sec.validate_age_recipient(bad)

    def test_parse_and_diff_dotenv_handles_quotes_pem_and_withheld_chunks(self):
        stored = "\n".join(
            [
                "# comment",
                "SAME=ok",
                "CHANGED=old",
                "STORED_ONLY=gone",
                'MULTI="line1',
                'line2"',
                "EQ=a=b==",
            ]
        )
        local = "\n".join(
            [
                "export SAME=ok",
                "CHANGED=new",
                "LOCAL_ONLY=added",
                'MULTI="line1',
                'line2"',
                "EQ=a=b==",
                "WRAP=" + ("A" * 40),
                "tailfragment==",
            ]
        )
        code, out = self.sec.diff_dotenv(stored, local, "demo", "local.env", show_values=False)
        self.assertEqual(code, 1)
        self.assertIn("~ CHANGED", out)
        self.assertIn("- STORED_ONLY", out)
        self.assertIn("+ LOCAL_ONLY", out)
        self.assertIn("+ <withheld>", out)
        self.assertNotIn("tailfragment", out)
        self.assertNotIn("old", out)
        self.assertNotIn("added", out)
        self.assertIn("1 key name(s) withheld", out)
        self.assertIn("# demo vs local.env: 1 differ, 1 stored-only, 3 local-only, 3 identical", out)

        code_same, out_same = self.sec.diff_dotenv(stored, stored, "demo", "same.env", show_values=False)
        self.assertEqual(code_same, 0)
        self.assertEqual(
            out_same.strip(),
            "# demo vs same.env: 0 differ, 0 stored-only, 0 local-only, 5 identical",
        )

        code_val, out_val = self.sec.diff_dotenv(stored, local, "demo", "local.env", show_values=True)
        self.assertEqual(code_val, 1)
        self.assertIn("stored:    old", out_val)
        self.assertIn("local:     new", out_val)
        self.assertIn("+ tailfragment", out_val)

    def test_parse_dotenv_rejects_malformed_and_unterminated(self):
        for bad in ("BAD LINE", "KEY = val", 'UNCLOSED="abc\ndef', "PEM=-----BEGIN KEY-----\nabc"):
            with self.assertRaises(self.sec.SecError, msg=bad):
                self.sec.parse_dotenv(bad, "bad.env")

    def test_render_secrets_exports_escapes_for_posix_shells(self):
        rendered = self.sec.render_secrets_exports(
            {
                "PLAIN": "abc",
                "TRICKY": "it's $HOME `uname` \"quoted\" \\slash",
            }
        )
        for shell in ("sh", "bash"):
            out = subprocess.check_output(
                [shell, "-c", rendered + '\nprintf "%s|%s" "$PLAIN" "$TRICKY"'],
                text=True,
            )
            self.assertEqual(out, "abc|it's $HOME `uname` \"quoted\" \\slash")

    def test_sops_yaml_round_trip(self):
        r1 = ("age1" + ("q" * 58), "agent-hub")
        r2 = ("age1" + ("p" * 58), "homeserver")
        yaml_text = self.sec.render_sops_yaml([r1, r2])
        self.assertEqual(self.sec.parse_sops_recipients(yaml_text), [r1, r2])

    def test_verify_sops_encrypted_catches_leaks_and_bypasses(self):
        good_env = (
            "FOO=ENC[AES256_GCM,data:abc=,iv:def=,tag:ghi=,type:str]\n"
            "EMPTY=\n"
            "sops_mac=ENC[AES256_GCM,data:mac=,iv:iv=,tag:tag=,type:str]\n"
            "sops_unencrypted_suffix=_unencrypted\n"
            "sops_version=3.13.3\n"
        ).encode()
        self.sec.verify_sops_encrypted("env/app.env", good_env)
        self.sec.verify_sops_encrypted("cli.env", good_env)
        self.sec.verify_sops_encrypted("README.md", b"# docs\n")
        self.sec.verify_sops_encrypted("ssh-keys/id.pub", b"ssh-ed25519 AAAAC3Nza user@host\n")

        good_json = b'{"data":"ENC[AES256_GCM,data:x]","sops":{"mac":"ENC[AES256_GCM,data:y]"}}\n'
        self.sec.verify_sops_encrypted("files/token.json", good_json)

        bad_cases = [
            ("env/app.env", b"FOO=plaintext\n"),
            (
                "env/app.env",
                b"# API_KEY=commented-secret\n"
                b"FOO=ENC[AES256_GCM,data:abc=]\n"
                b"sops_mac=ENC[AES256_GCM,data:m]\n"
                b"sops_version=3.13.3\n",
            ),
            (
                "env/app.env",
                b"sops_custom_leak=plaintext\n"
                b"sops_mac=ENC[AES256_GCM,data:m]\n"
                b"sops_version=3.13.3\n",
            ),
            (
                "env/app.env",
                b"FOO_unencrypted=plaintext\n"
                b"sops_mac=ENC[AES256_GCM,data:m]\n"
                b"sops_version=3.13.3\n",
            ),
            ("env/app.env", b"FOO=ENC[AES256_GCM,data:x]\n"),  # missing sops_mac
            ("ssh-keys/id.pub", b"-----BEGIN OPENSSH PRIVATE KEY-----\nleak\n"),
            ("ssh-keys/id.pub", b"not-an-ssh-public-key\n"),
            ("files/token.json", b'{"data":"plaintext","sops":{"mac":"ENC[x]"}}'),
            ("files/token.json", b'{"data":"ENC[x]","extra":"leak","sops":{"mac":"ENC[y]"}}'),
            ("unexpected.txt", b"anything"),
        ]
        for path, payload in bad_cases:
            with self.assertRaises(self.sec.SecError, msg=path):
                self.sec.verify_sops_encrypted(path, payload)


class SecIntegrationTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)
        self.origin = self.root / "origin.git"
        subprocess.run(["git", "init", "--bare", "-b", "main", str(self.origin)], check=True, stdout=subprocess.DEVNULL)

        self.repo1 = self.root / "secrets1"
        self.home1 = self.root / "home1"
        self.home1.mkdir()
        self.key1 = self.home1 / ".config" / "age" / "keys.txt"
        self.secrets_out1 = self.home1 / ".config" / ".secrets"

        path_dirs = [str( pathlib.Path.home() / ".local" / "bin"), os.environ.get("PATH", "")]
        self.base_env = {
            **os.environ,
            "PATH": ":".join(path_dirs),
            "GIT_AUTHOR_NAME": "Test",
            "GIT_AUTHOR_EMAIL": "test@example.com",
            "GIT_COMMITTER_NAME": "Test",
            "GIT_COMMITTER_EMAIL": "test@example.com",
        }

    def tearDown(self):
        self.tmp.cleanup()

    def run_sec(self, *args, repo=None, home=None, key_file=None, secrets_file=None, check=True):
        h = home or self.home1
        env = {
            **self.base_env,
            "HOME": str(h),
            "SECRETS_REPO": str(repo or self.repo1),
            "SOPS_AGE_KEY_FILE": str(key_file or (h / ".config" / "age" / "keys.txt")),
            "SEC_SECRETS_FILE": str(secrets_file or (h / ".config" / ".secrets")),
            "SEC_SSH_DIR": str(h / ".ssh"),
        }
        proc = subprocess.run(
            [sys.executable, str(SEC_PATH), *args],
            env=env,
            text=True,
            capture_output=True,
        )
        if check and proc.returncode != 0:
            raise AssertionError(f"sec {args} failed ({proc.returncode}):\nstdout={proc.stdout}\nstderr={proc.stderr}")
        return proc

    def test_end_to_end_lifecycle_sync_rekey_and_guardrails(self):
        # 1. init generates 0600 age key, .sops.yaml, and pre-commit hook
        self.run_sec("init", "--label", "host-1")
        self.assertTrue(self.key1.is_file())
        self.assertEqual(stat.S_IMODE(self.key1.stat().st_mode), 0o600)
        self.assertTrue((self.repo1 / ".sops.yaml").is_file())
        self.assertTrue((self.repo1 / ".githooks" / "pre-commit").is_file())

        # Wire origin and push initial commit
        subprocess.run(["git", "-C", str(self.repo1), "branch", "-M", "main"], check=True)
        subprocess.run(["git", "-C", str(self.repo1), "remote", "add", "origin", str(self.origin)], check=True)
        subprocess.run(
            ["git", "-C", str(self.repo1), "push", "-u", "origin", "main"],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        # 2. Pre-commit hook rejects unencrypted secret file commits
        (self.repo1 / "env").mkdir(exist_ok=True)
        leak_file = self.repo1 / "env" / "leak.env"
        leak_file.write_text("API_KEY=plaintext-secret\n")
        subprocess.run(["git", "-C", str(self.repo1), "add", "env/leak.env"], check=True)
        bad_commit = subprocess.run(
            ["git", "-C", str(self.repo1), "commit", "-m", "leak"],
            env=self.base_env,
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(bad_commit.returncode, 0)
        subprocess.run(["git", "-C", str(self.repo1), "reset", "--hard", "HEAD"], check=True, stdout=subprocess.DEVNULL)
        leak_file.unlink(missing_ok=True)

        # 3. CLI secrets: set / get / list / rm / load (including unmatched quotes & -----BEGIN)
        self.run_sec("set", "API_TOKEN", "tok'123 $RAW")
        self.run_sec("set", "UNMATCHED_QUOTE", "'starts-with-quote")
        self.run_sec("set", "BEGIN_PREFIX", "-----BEGIN-NOT-PEM")
        self.assertEqual(self.run_sec("get", "API_TOKEN").stdout.strip(), "tok'123 $RAW")
        self.assertEqual(self.run_sec("get", "UNMATCHED_QUOTE").stdout.strip(), "'starts-with-quote")
        self.assertEqual(self.run_sec("get", "BEGIN_PREFIX").stdout.strip(), "-----BEGIN-NOT-PEM")
        self.assertEqual(
            self.run_sec("list").stdout.splitlines(),
            ["API_TOKEN", "BEGIN_PREFIX", "UNMATCHED_QUOTE"],
        )
        self.assertEqual(stat.S_IMODE(self.secrets_out1.stat().st_mode), 0o600)
        raw_cli = (self.repo1 / "cli.env").read_text()
        self.assertNotIn("tok'123", raw_cli)
        self.assertIn("API_TOKEN=ENC[", raw_cli)

        self.run_sec("rm", "UNMATCHED_QUOTE")
        self.run_sec("rm", "BEGIN_PREFIX")
        self.assertEqual(self.run_sec("list").stdout.splitlines(), ["API_TOKEN"])

        # Extra arguments to `sec load` must error rather than silently overwriting .secrets
        extra_load = self.run_sec("load", "unexpected-arg", check=False)
        self.assertNotEqual(extra_load.returncode, 0)

        # SOPS-incompatible dotenv input must fail without leaking raw secret content to stderr
        bad_dotenv = self.root / "bad-multiline.env"
        bad_dotenv.write_text('  # indented comment with SECRET_CANARY_VALUE\nFOO="line1\nSECRET_CANARY_2"\n')
        bad_save = self.run_sec("env", "save", "bad-env", str(bad_dotenv), check=False)
        self.assertNotEqual(bad_save.returncode, 0)
        self.assertNotIn("SECRET_CANARY", bad_save.stderr)
        self.assertNotIn("SECRET_CANARY", bad_save.stdout)

        # 4. Env files: save / load / diff / get / keys / list / rm
        src_env = self.root / "sample.env"
        src_env.write_text('# header\nDB_PASS="s3cr3t"\nPORT=5000\n')
        self.run_sec("env", "save", "demo-app", str(src_env))
        self.assertEqual(self.run_sec("env", "list").stdout.splitlines(), ["demo-app"])
        self.assertEqual(self.run_sec("env", "keys", "demo-app").stdout.splitlines(), ["DB_PASS", "PORT"])
        self.assertEqual(self.run_sec("env", "get", "demo-app", "PORT").stdout.strip(), "5000")

        loaded_env = self.root / "restored" / ".env"
        self.run_sec("env", "load", "demo-app", str(loaded_env))
        self.assertEqual(stat.S_IMODE(loaded_env.stat().st_mode), 0o600)
        self.assertEqual(loaded_env.read_text(), src_env.read_text())

        # Failed load must preserve an existing target file untouched
        existing = self.root / "keep.env"
        existing.write_text("KEEP=1\n")
        bad_load = self.run_sec("env", "load", "nonexistent", str(existing), check=False)
        self.assertNotEqual(bad_load.returncode, 0)
        self.assertEqual(existing.read_text(), "KEEP=1\n")

        # Diff exit codes: 0 when identical, 1 when changed, 2 on error
        d0 = self.run_sec("env", "diff", "demo-app", str(loaded_env), check=False)
        self.assertEqual(d0.returncode, 0)
        loaded_env.write_text('# header\nDB_PASS="changed"\nEXTRA=1\n')
        d1 = self.run_sec("env", "diff", "demo-app", str(loaded_env), check=False)
        self.assertEqual(d1.returncode, 1)
        self.assertNotIn("changed", d1.stdout)
        self.assertIn("~ DB_PASS", d1.stdout)
        self.assertIn("- PORT", d1.stdout)
        self.assertIn("+ EXTRA", d1.stdout)
        d2 = self.run_sec("env", "diff", "missing-app", str(loaded_env), check=False)
        self.assertEqual(d2.returncode, 2)

        # 5. SSH key generate / public / private / load / save
        gen = self.run_sec("ssh-key", "generate", "deploy-key")
        self.assertTrue(gen.stdout.startswith("ssh-ed25519 "))
        self.assertFalse((self.home1 / ".ssh" / "deploy-key").exists())
        # Duplicate generate refused
        dup = self.run_sec("ssh-key", "generate", "deploy-key", check=False)
        self.assertNotEqual(dup.returncode, 0)

        self.run_sec("ssh-key", "load", "deploy-key", "deploy_id")
        priv_path = self.home1 / ".ssh" / "deploy_id"
        pub_path = self.home1 / ".ssh" / "deploy_id.pub"
        self.assertEqual(stat.S_IMODE(priv_path.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(pub_path.stat().st_mode), 0o644)
        self.assertEqual(pub_path.read_text().strip(), gen.stdout.strip())

        # 6. SSH config save / load / load-all / cat
        conf_dir = self.home1 / ".ssh" / "conf.d"
        conf_dir.mkdir(parents=True, exist_ok=True)
        (conf_dir / "box.conf").write_text("# comment\nHost box\n  User miyabi\n")
        self.run_sec("ssh-config", "save", "box")
        (conf_dir / "box.conf").unlink()
        self.run_sec("ssh-config", "load", "box")
        self.assertEqual(stat.S_IMODE((conf_dir / "box.conf").stat().st_mode), 0o600)
        self.assertIn("Host box", (conf_dir / "box.conf").read_text())

        # 7. Arbitrary secret file save / load / cat
        tok = self.root / "cf.token"
        tok.write_text("cf-secret-token-value\n")
        self.run_sec("file", "save", "cf-token", str(tok))
        restored_tok = self.root / "cf.restored"
        self.run_sec("file", "load", "cf-token", str(restored_tok))
        self.assertEqual(stat.S_IMODE(restored_tok.stat().st_mode), 0o600)
        self.assertEqual(restored_tok.read_text(), "cf-secret-token-value\n")

        # 8. Multi-machine recipient add + rekey + clone from origin
        home2 = self.root / "home2"
        key2 = home2 / ".config" / "age" / "keys.txt"
        key2.parent.mkdir(parents=True)
        subprocess.run(["age-keygen", "-o", str(key2)], check=True, stderr=subprocess.DEVNULL)
        pub2 = subprocess.check_output(["age-keygen", "-y", str(key2)], text=True).strip()

        self.run_sec("recipient", "add", pub2, "host-2")
        repo2 = self.root / "secrets2"
        subprocess.run(
            ["git", "clone", str(self.origin), str(repo2)],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        # Host 2 decrypts everything using ONLY key2 (and keys.txt with multiple identities works)!
        extra_key = self.root / "extra.key"
        subprocess.run(["age-keygen", "-o", str(extra_key)], check=True, stderr=subprocess.DEVNULL)
        key2.write_text(key2.read_text() + "\n" + extra_key.read_text())
        os.chmod(key2, 0o600)

        self.run_sec("load", repo=repo2, home=home2)
        s2 = (home2 / ".config" / ".secrets").read_text()
        self.assertIn("API_TOKEN", s2)
        self.assertEqual(
            self.run_sec("env", "get", "demo-app", "DB_PASS", repo=repo2, home=home2).stdout.strip(),
            '"s3cr3t"',
        )
        self.assertEqual(
            self.run_sec("file", "cat", "cf-token", repo=repo2, home=home2).stdout,
            "cf-secret-token-value\n",
        )

        # Updating an env on Host 1 and running `sec env load` on Host 2 auto-pulls latest from origin!
        src_env.write_text('# header\nDB_PASS="rotated"\nPORT=5000\n')
        self.run_sec("env", "save", "demo-app", str(src_env))
        host2_env = self.root / "host2.env"
        self.run_sec("env", "load", "demo-app", str(host2_env), repo=repo2, home=home2)
        self.assertIn('DB_PASS="rotated"', host2_env.read_text())

        # Removing an unknown recipient fails cleanly
        unknown_rm = self.run_sec("recipient", "rm", "age1" + ("q" * 58), check=False)
        self.assertNotEqual(unknown_rm.returncode, 0)

        # 9. Path traversal rejected across subcommands
        for sub in (
            ("env", "load", "../pwn"),
            ("ssh-key", "public", "../pwn"),
            ("ssh-config", "cat", "../pwn"),
            ("file", "cat", "../pwn"),
        ):
            res = self.run_sec(*sub, check=False)
            self.assertNotEqual(res.returncode, 0, msg=sub)


if __name__ == "__main__":
    unittest.main()
