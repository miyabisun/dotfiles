#!/usr/bin/env python3
"""Exercise dev-worker CLI config, session, herdr helpers, opencode2 launch, and atomicity."""
from concurrent.futures import ThreadPoolExecutor
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import signal
import stat
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
DEV_WORKER = REPO_ROOT / "agent/common/bin/dev-worker"


def make_executable(path: Path, body: str) -> Path:
    path.write_text(body, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return path


class DevWorkerTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.home = self.tmp / "home"
        self.home.mkdir()
        self.cwd = self.tmp / "cwd"
        self.cwd.mkdir()
        self.stub_bin = self.tmp / "bin"
        self.stub_bin.mkdir()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def install_opencode2_stub(
        self,
        *,
        api_responses: list[bytes] | None = None,
        api_stderr: bytes = b"",
        api_rc: int = 0,
        capture_file: Path | None = None,
    ) -> Path:
        responses = api_responses if api_responses is not None else [b""]
        state_file = self.tmp / "oc-api-count"
        if state_file.exists():
            state_file.unlink()
        capture = str(capture_file) if capture_file is not None else ""
        script = f"""#!{sys.executable}
import json, pathlib, sys
args = sys.argv[1:]
if args[:3] == ["api", "GET", "/api/model/default"]:
    state = pathlib.Path({str(state_file)!r})
    idx = int(state.read_text()) if state.exists() else 0
    state.write_text(str(idx + 1))
    resps = {responses!r}
    sys.stdout.buffer.write(resps[min(idx, len(resps) - 1)])
    sys.stderr.buffer.write({api_stderr!r})
    raise SystemExit({api_rc})
if {capture!r}:
    pathlib.Path({capture!r}).write_text(json.dumps(args), encoding="utf-8")
raise SystemExit(0)
"""
        return make_executable(self.stub_bin / "opencode2", script)

    def install_guard_stub(self, capture_file: Path) -> Path:
        script = f"""#!{sys.executable}
import json, os, pathlib, sys
args = sys.argv[1:]
pathlib.Path({str(capture_file)!r}).write_text(json.dumps(args), encoding="utf-8")
sep = args.index("--")
cmd = args[sep + 1:]
os.environ["KNOWLEDGE_GUARD_MODE"] = "readonly"
os.execv(cmd[0], cmd)
"""
        return make_executable(self.stub_bin / "knowledge-guard", script)

    def run_cli(
        self,
        *args: str,
        xdg_config_home: str | None = None,
        stdin_text: str | None = None,
        use_stub_path: bool = False,
        extra_env: dict[str, str] | None = None,
    ) -> subprocess.CompletedProcess[str]:
        env = {
            "HOME": str(self.home),
            "PATH": str(self.stub_bin) if use_stub_path else "",
        }
        if xdg_config_home is not None:
            env["XDG_CONFIG_HOME"] = xdg_config_home
        if extra_env:
            env.update(extra_env)
        kwargs: dict[str, object] = {}
        if stdin_text is None:
            kwargs["stdin"] = subprocess.DEVNULL
        else:
            kwargs["input"] = stdin_text
        return subprocess.run(
            [sys.executable, str(DEV_WORKER), *args],
            env=env,
            cwd=self.cwd,
            text=True,
            capture_output=True,
            check=False,
            **kwargs,
        )

    def test_unset_defaults_to_neon_medium_without_creating_file(self) -> None:
        for xdg in (None, ""):
            with self.subTest(xdg=xdg):
                res = self.run_cli(xdg_config_home=xdg)
                self.assertEqual(res.returncode, 0, res.stderr)
                self.assertEqual(res.stdout, "model: neon\neffort: medium\nsession: task-worker\n")
                self.assertEqual(res.stderr, "")
                self.assertFalse((self.home / ".config/dev-worker").exists())

                res_sess = self.run_cli("session", xdg_config_home=xdg)
                self.assertEqual(res_sess.returncode, 0, res_sess.stderr)
                self.assertEqual(res_sess.stdout, "task-worker\n")
                self.assertEqual(res_sess.stderr, "")
                self.assertFalse((self.home / ".config/dev-worker").exists())

    def test_xdg_paths_and_legacy_one_word_compat(self) -> None:
        res = self.run_cli("astra", xdg_config_home="relative/xdg")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stdout, "model: astra\neffort: high\nsession: task-worker\n")
        self.assertFalse((self.cwd / "relative/xdg").exists())
        self.assertTrue((self.home / ".config/dev-worker").is_file())

        xdg = self.tmp / "xdg/nested"
        cfg = xdg / "dev-worker"
        for model, default_effort in (("astra", "high"), ("neon", "medium"), ("opencode2", "default")):
            res_set = self.run_cli(model, xdg_config_home=str(xdg))
            self.assertEqual(res_set.returncode, 0, res_set.stderr)
            self.assertEqual(
                res_set.stdout, f"model: {model}\neffort: {default_effort}\nsession: task-worker\n"
            )
            res_get = self.run_cli(xdg_config_home=str(xdg))
            self.assertEqual(res_get.returncode, 0, res_get.stderr)
            self.assertEqual(
                res_get.stdout, f"model: {model}\neffort: {default_effort}\nsession: task-worker\n"
            )
        self.assertEqual([p.name for p in xdg.iterdir()], ["dev-worker"])

        for raw, expected in (
            ("neon", "model: neon\neffort: medium\nsession: task-worker\n"),
            ("astra\n", "model: astra\neffort: high\nsession: task-worker\n"),
            ("opencode2\n", "model: opencode2\neffort: default\nsession: task-worker\n"),
            ("model=neon\neffort=high\n", "model: neon\neffort: high\nsession: task-worker\n"),
            ("model=astra\neffort=ultra", "model: astra\neffort: ultra\nsession: task-worker\n"),
        ):
            cfg.write_text(raw, encoding="utf-8")
            res_get = self.run_cli(xdg_config_home=str(xdg))
            self.assertEqual(res_get.returncode, 0, res_get.stderr)
            self.assertEqual(res_get.stdout, expected)
            res_sess = self.run_cli("session", xdg_config_home=str(xdg))
            self.assertEqual(res_sess.returncode, 0, res_sess.stderr)
            self.assertEqual(res_sess.stdout, "task-worker\n")

    def test_help_and_models_with_null_retry_and_secret_safety(self) -> None:
        cfg = self.home / ".config/dev-worker"
        for flag in ("-h", "--help"):
            res = self.run_cli(flag)
            self.assertEqual(res.returncode, 0, res.stderr)
            for token in (
                "dev-worker",
                "models",
                "effort",
                "session",
                "set",
                "run-opencode2",
                "herdr-open",
                "herdr-close",
            ):
                self.assertIn(token, res.stdout)
            self.assertFalse(cfg.exists())

        res_missing = self.run_cli("models")
        self.assertEqual(res_missing.returncode, 0, res_missing.stderr)
        for token in ("neon: low, medium (default)", "astra: low, medium, high (default)", "opencode2", "default"):
            self.assertIn(token, res_missing.stdout)

        # First call returns data: null (initial startup), retry returns live variants; secrets never leak.
        payload = json.dumps({
            "data": {
                "providerID": "example-provider-secret",
                "modelID": "internal-model-id",
                "settings": {"apiKey": "sk-secret-token"},
                "variants": [{"id": "low"}, {"id": "high"}],
            }
        }).encode("utf-8")
        self.install_opencode2_stub(
            api_responses=[b'{"data": null}', payload],
            api_stderr=b"Bearer super-secret-stderr\n",
        )
        res_live = self.run_cli("models", use_stub_path=True)
        self.assertEqual(res_live.returncode, 0, res_live.stderr)
        self.assertIn("low", res_live.stdout)
        self.assertIn("high", res_live.stdout)
        combined = res_live.stdout + res_live.stderr
        for secret in ("example-provider-secret", "internal-model-id", "sk-secret-token", "super-secret-stderr"):
            self.assertNotIn(secret, combined)

        # Corrupt non-UTF-8 API output degrades safely without throwing or leaking bytes.
        self.install_opencode2_stub(api_responses=[b"\xff\xfe\x00"], api_stderr=b"\xffsecret")
        res_bad_bytes = self.run_cli("models", use_stub_path=True)
        self.assertEqual(res_bad_bytes.returncode, 0, res_bad_bytes.stderr)
        self.assertIn("opencode2: default (variants unavailable)", res_bad_bytes.stdout)
        self.assertEqual(res_bad_bytes.stderr, "")

    def test_effort_direct_and_interactive_preserves_model_and_on_error(self) -> None:
        self.assertEqual(self.run_cli("astra").returncode, 0)
        res = self.run_cli("effort", "ultra")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stdout, "model: astra\neffort: ultra\nsession: task-worker\n")

        self.assertEqual(self.run_cli("effort", stdin_text="1\n").returncode, 0)
        self.assertEqual(self.run_cli().stdout, "model: astra\neffort: low\nsession: task-worker\n")

        self.assertEqual(self.run_cli("effort", stdin_text="persistent\n").returncode, 0)
        self.assertEqual(
            self.run_cli().stdout, "model: astra\neffort: persistent\nsession: task-worker\n"
        )

        self.assertNotEqual(self.run_cli("effort", "bogus").returncode, 0)
        self.assertEqual(
            self.run_cli().stdout, "model: astra\neffort: persistent\nsession: task-worker\n"
        )

        self.assertEqual(self.run_cli("opencode2").returncode, 0)
        self.assertEqual(self.run_cli("effort", "default").returncode, 0)
        self.assertNotEqual(self.run_cli("effort", "low").returncode, 0)
        self.assertEqual(
            self.run_cli().stdout, "model: opencode2\neffort: default\nsession: task-worker\n"
        )

        payload = json.dumps({
            "data": {
                "providerID": "example-prov",
                "modelID": "example-mod",
                "variants": [{"id": "low"}],
            }
        }).encode("utf-8")
        self.install_opencode2_stub(api_responses=[payload])
        self.assertEqual(self.run_cli("effort", "low", use_stub_path=True).returncode, 0)
        self.assertEqual(
            self.run_cli().stdout, "model: opencode2\neffort: low\nsession: task-worker\n"
        )

    def test_set_direct_partial_interactive_and_abort(self) -> None:
        res_pos = self.run_cli("set", "neon", "xhigh")
        self.assertEqual(res_pos.returncode, 0, res_pos.stderr)
        self.assertEqual(res_pos.stdout, "model: neon\neffort: xhigh\nsession: task-worker\n")

        res_flags = self.run_cli("set", "--model", "astra", "--effort", "max")
        self.assertEqual(res_flags.returncode, 0, res_flags.stderr)
        self.assertEqual(res_flags.stdout, "model: astra\neffort: max\nsession: task-worker\n")

        self.assertEqual(self.run_cli("set", "neon", stdin_text="high\n").returncode, 0)
        self.assertEqual(self.run_cli().stdout, "model: neon\neffort: high\nsession: task-worker\n")

        self.assertEqual(self.run_cli("set", "--effort", "low", stdin_text="2\n").returncode, 0)
        self.assertEqual(self.run_cli().stdout, "model: astra\neffort: low\nsession: task-worker\n")

        self.assertEqual(self.run_cli("set", stdin_text="1\n3\n").returncode, 0)
        self.assertEqual(self.run_cli().stdout, "model: neon\neffort: high\nsession: task-worker\n")

        self.assertNotEqual(self.run_cli("set", "--effort", "ultra", stdin_text="neon\n").returncode, 0)
        self.assertEqual(self.run_cli().stdout, "model: neon\neffort: high\nsession: task-worker\n")

        self.assertNotEqual(self.run_cli("set", stdin_text="").returncode, 0)
        self.assertEqual(self.run_cli().stdout, "model: neon\neffort: high\nsession: task-worker\n")

        proc = subprocess.Popen(
            [sys.executable, str(DEV_WORKER), "set"],
            env={"HOME": str(self.home), "PATH": ""},
            cwd=self.cwd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        assert proc.stderr is not None
        self.assertIn("Select model:", proc.stderr.readline())
        proc.send_signal(signal.SIGINT)
        proc.communicate(timeout=5)
        self.assertNotEqual(proc.returncode, 0)
        self.assertEqual(self.run_cli().stdout, "model: neon\neffort: high\nsession: task-worker\n")

    def test_run_opencode2_uses_guard_resolves_effort_and_separates_prompt(self) -> None:
        oc_capture = self.tmp / "oc-args.json"
        guard_capture = self.tmp / "guard-args.json"
        payload = json.dumps({
            "data": {
                "providerID": "example-prov",
                "modelID": "example-mod",
                "variants": [{"id": "low"}, {"id": "high"}],
            }
        }).encode("utf-8")
        oc_stub = self.install_opencode2_stub(
            api_responses=[payload],
            api_stderr=b"secret-api-stderr\n",
            capture_file=oc_capture,
        )
        self.install_guard_stub(guard_capture)

        self.assertEqual(self.run_cli("opencode2").returncode, 0)
        res_def = self.run_cli("run-opencode2", "--", "--auto", "hello", use_stub_path=True)
        self.assertEqual(res_def.returncode, 0, res_def.stderr)
        self.assertEqual(
            json.loads(guard_capture.read_text(encoding="utf-8")),
            ["--", str(oc_stub), "--standalone", "run", "--", "--auto", "hello"],
        )
        self.assertEqual(
            json.loads(oc_capture.read_text(encoding="utf-8")),
            ["--standalone", "run", "--", "--auto", "hello"],
        )

        self.assertEqual(self.run_cli("effort", "low", use_stub_path=True).returncode, 0)
        res_low = self.run_cli("run-opencode2", "--", "task prompt", use_stub_path=True)
        self.assertEqual(res_low.returncode, 0, res_low.stderr)
        self.assertEqual(
            json.loads(oc_capture.read_text(encoding="utf-8")),
            ["--standalone", "run", "-m", "example-prov/example-mod#low", "--", "task prompt"],
        )

        # Explicit --effort overrides saved model and still enforces knowledge-guard
        # even when KNOWLEDGE_GUARD_MODE=readonly is inherited from an interactive parent.
        self.assertEqual(self.run_cli("neon").returncode, 0)
        self.assertNotEqual(self.run_cli("run-opencode2", "--", "prompt", use_stub_path=True).returncode, 0)
        guard_capture.unlink()
        res_override = self.run_cli(
            "run-opencode2", "--effort", "high", "--", "prompt",
            use_stub_path=True,
            extra_env={"KNOWLEDGE_GUARD_MODE": "readonly"},
        )
        self.assertEqual(res_override.returncode, 0, res_override.stderr)
        self.assertEqual(
            json.loads(guard_capture.read_text(encoding="utf-8")),
            ["--", str(oc_stub), "--standalone", "run", "-m", "example-prov/example-mod#high", "--", "prompt"],
        )
        self.assertEqual(
            json.loads(oc_capture.read_text(encoding="utf-8")),
            ["--standalone", "run", "-m", "example-prov/example-mod#high", "--", "prompt"],
        )

        self.assertNotEqual(
            self.run_cli("run-opencode2", "--effort", "default", use_stub_path=True).returncode, 0
        )
        self.install_opencode2_stub(api_rc=1, api_stderr=b"Bearer leak-check\n")
        res_err = self.run_cli("run-opencode2", "--effort", "low", "--", "prompt", use_stub_path=True)
        self.assertNotEqual(res_err.returncode, 0)
        self.assertNotIn("leak-check", res_err.stdout + res_err.stderr)

    def test_rejects_corrupt_config_directory_and_invalid_cli_args(self) -> None:
        cfg = self.home / ".config/dev-worker"
        cfg.parent.mkdir(parents=True)
        bad_payloads = (
            b"",
            b"\n",
            b"carbon\n",
            b"NEON\n",
            b" neon\n",
            b"neon astra\n",
            b"model=neon\n",
            b"model=neon\neffort=ultra\n",
            b"model=neon\neffort=medium\nextra=1\n",
            b"model=neon\neffort=medium\nsession=..\n",
            b"model=neon\neffort=medium\nsession=bad name\n",
            b"model=neon\neffort=medium\nsession=" + b"a" * 65 + b"\n",
            b"\xff\xfe\n",
        )
        for payload in bad_payloads:
            with self.subTest(payload=payload):
                cfg.write_bytes(payload)
                res = self.run_cli()
                self.assertNotEqual(res.returncode, 0)
                self.assertEqual(res.stdout, "")
                self.assertNotEqual(res.stderr.strip(), "")

        self.assertEqual(self.run_cli("astra").returncode, 0)
        for bad_args in (
            ("carbon",),
            ("neon", "astra"),
            ("",),
            ("--unknown",),
            ("set", "neon", "--model", "astra"),
        ):
            with self.subTest(args=bad_args):
                res = self.run_cli(*bad_args)
                self.assertNotEqual(res.returncode, 0)
                self.assertEqual(
                    self.run_cli().stdout, "model: astra\neffort: high\nsession: task-worker\n"
                )

        cfg.unlink()
        cfg.mkdir()
        for args in ((), ("neon",)):
            res = self.run_cli(*args)
            self.assertNotEqual(res.returncode, 0)
        self.assertEqual([p.name for p in cfg.parent.iterdir()], ["dev-worker"])

    def test_concurrent_writes_and_reads_remain_atomic(self) -> None:
        self.assertEqual(self.run_cli("neon").returncode, 0)
        valid_outputs = {
            "model: neon\neffort: medium\nsession: task-worker\n",
            "model: astra\neffort: high\nsession: task-worker\n",
            "model: opencode2\neffort: default\nsession: task-worker\n",
        }

        def writer(seq: list[str]) -> None:
            for val in seq:
                res = self.run_cli(val)
                if res.returncode != 0:
                    raise AssertionError(f"write {val} failed: {res.stderr}")

        def reader(count: int) -> None:
            for _ in range(count):
                res = self.run_cli()
                if res.returncode != 0 or res.stdout not in valid_outputs:
                    raise AssertionError(f"corrupt read: rc={res.returncode} out={res.stdout!r}")

        with ThreadPoolExecutor(max_workers=4) as pool:
            futures = [
                pool.submit(writer, ["astra", "neon", "opencode2"] * 3),
                pool.submit(writer, ["opencode2", "astra", "neon"] * 3),
                pool.submit(reader, 12),
                pool.submit(reader, 12),
            ]
            for fut in futures:
                fut.result()

        self.assertEqual([p.name for p in (self.home / ".config").iterdir()], ["dev-worker"])

    def install_herdr_stub(
        self,
        responses: dict[str, list[tuple[int, str, str]]],
        *,
        server_sleep: float = 0.0,
    ) -> tuple[Path, Path]:
        """Install a minimal herdr stub that logs argv and serves queued JSON responses."""
        queue_file = self.tmp / "herdr-responses.json"
        log_file = self.tmp / "herdr-calls.jsonl"
        server_file = self.tmp / "herdr-server.json"
        queue_file.write_text(json.dumps(responses), encoding="utf-8")
        for p in (log_file, server_file):
            if p.exists():
                p.unlink()
        script = f"""#!{sys.executable}
import json, os, pathlib, sys, time

queue_path = pathlib.Path({str(queue_file)!r})
log_path = pathlib.Path({str(log_file)!r})
server_path = pathlib.Path({str(server_file)!r})
args = sys.argv[1:]
with log_path.open("a", encoding="utf-8") as fh:
    fh.write(json.dumps(args) + "\\n")

sub = args[2:] if args[:1] == ["--session"] else (args[1:] if args[:1] and args[0].startswith("--session=") else args)
if sub == ["server"]:
    devnull_rdev = os.stat("/dev/null").st_rdev
    server_path.write_text(json.dumps({{
        "is_session_leader": os.getsid(0) == os.getpid(),
        "stdio_devnull": all(os.fstat(fd).st_rdev == devnull_rdev for fd in (0, 1, 2)),
    }}), encoding="utf-8")
    if {server_sleep!r} > 0:
        time.sleep({server_sleep!r})
    raise SystemExit(0)

key = " ".join(sub[:2])
data = json.loads(queue_path.read_text(encoding="utf-8"))
seq = data.get(key) or [(1, "", json.dumps({{"error": {{"code": "unexpected", "message": key}}}}))]
rc, out, err = seq.pop(0) if len(seq) > 1 else seq[0]
queue_path.write_text(json.dumps(data), encoding="utf-8")
if out:
    sys.stdout.write(out)
if err:
    sys.stderr.write(err)
raise SystemExit(rc)
"""
        make_executable(self.stub_bin / "herdr", script)
        return server_file, log_file

    def _read_herdr_calls(self, log_file: Path) -> list[list[str]]:
        if not log_file.exists():
            return []
        return [json.loads(line) for line in log_file.read_text(encoding="utf-8").splitlines()]

    def test_session_command_validation_and_cross_field_preservation(self) -> None:
        # Setting session keeps model and effort, and does not invoke herdr.
        _, log_file = self.install_herdr_stub({})
        self.assertEqual(self.run_cli("set", "astra", "high", use_stub_path=True).returncode, 0)
        res = self.run_cli("session", "my.work_1-test", use_stub_path=True)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stdout, "model: astra\neffort: high\nsession: my.work_1-test\n")
        self.assertEqual(self.run_cli("session").stdout, "my.work_1-test\n")
        self.assertEqual(self._read_herdr_calls(log_file), [])

        # Boundary valid names: 1 byte and 64 bytes.
        for valid in ("a", "A" * 64, "a.b_c-1"):
            with self.subTest(valid=valid):
                r = self.run_cli("session", valid)
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertEqual(self.run_cli("session").stdout, f"{valid}\n")

        # Invalid session names rejected without overwriting saved config.
        self.assertEqual(self.run_cli("session", "keep-me").returncode, 0)
        for invalid in ("", ".", "..", "a" * 65, "has space", "a/b", "日本語", "a\nb"):
            with self.subTest(invalid=invalid):
                r = self.run_cli("session", invalid)
                self.assertNotEqual(r.returncode, 0)
                self.assertEqual(self.run_cli("session").stdout, "keep-me\n")
                r_set = self.run_cli("set", "--session", invalid)
                self.assertNotEqual(r_set.returncode, 0)
                self.assertEqual(self.run_cli("session").stdout, "keep-me\n")

        # Effort, shorthand model switch, and set without --session preserve session without prompting for it.
        self.assertEqual(self.run_cli("effort", "low").returncode, 0)
        self.assertEqual(self.run_cli().stdout, "model: astra\neffort: low\nsession: keep-me\n")

        self.assertEqual(self.run_cli("neon").returncode, 0)
        self.assertEqual(self.run_cli().stdout, "model: neon\neffort: medium\nsession: keep-me\n")

        self.assertEqual(self.run_cli("set", stdin_text="2\n3\n").returncode, 0)
        self.assertEqual(self.run_cli().stdout, "model: astra\neffort: high\nsession: keep-me\n")

        # set --session NAME works alone (keeping model/effort) and combined with model/effort.
        r_only = self.run_cli("set", "--session", "solo-sess")
        self.assertEqual(r_only.returncode, 0, r_only.stderr)
        self.assertEqual(r_only.stdout, "model: astra\neffort: high\nsession: solo-sess\n")

        r_all = self.run_cli("set", "neon", "xhigh", "--session", "combo-sess")
        self.assertEqual(r_all.returncode, 0, r_all.stderr)
        self.assertEqual(r_all.stdout, "model: neon\neffort: xhigh\nsession: combo-sess\n")

    def test_herdr_open_headless_start_existing_label_stop_and_session_override(self) -> None:
        not_running = json.dumps({"error": {"code": "server_not_running", "message": "not running"}}) + "\n"
        empty_list = json.dumps({"result": {"workspaces": []}}) + "\n"
        created = json.dumps({
            "result": {
                "workspace": {"workspace_id": "w1", "label": "task-1"},
                "root_pane": {"pane_id": "w1:p1", "terminal_id": "term-1"},
            }
        }) + "\n"

        # Case 1: server_not_running -> spawns headless server, waits, creates workspace.
        server_file, log_file = self.install_herdr_stub({
            "workspace list": [(1, "", not_running), (0, empty_list, "")],
            "workspace create": [(0, created, "")],
        })
        res = self.run_cli("herdr-open", "task-1", "--cwd", str(self.cwd), use_stub_path=True)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(
            json.loads(res.stdout),
            {"session": "task-worker", "workspace_id": "w1", "pane_id": "w1:p1", "terminal_id": "term-1"},
        )
        spawned = json.loads(server_file.read_text(encoding="utf-8"))
        self.assertTrue(spawned["is_session_leader"])
        self.assertTrue(spawned["stdio_devnull"])
        calls = self._read_herdr_calls(log_file)
        self.assertTrue(all(c[:2] == ["--session", "task-worker"] for c in calls))
        self.assertIn(["--session", "task-worker", "server"], calls)
        self.assertIn(
            ["--session", "task-worker", "workspace", "create", "--label", "task-1", "--no-focus", "--cwd", str(self.cwd)],
            calls,
        )

        # Case 2: existing same-named workspace -> refuses to create or claim ownership, stops with reason.
        self.assertEqual(self.run_cli("session", "custom-workers").returncode, 0)
        dup_list = json.dumps({
            "result": {"workspaces": [{"workspace_id": "w1", "label": "dup-name"}]}
        }) + "\n"
        _, log_file = self.install_herdr_stub({"workspace list": [(0, dup_list, "")]})
        res_dup = self.run_cli("herdr-open", "dup-name", "--cwd", str(self.cwd), use_stub_path=True)
        self.assertNotEqual(res_dup.returncode, 0)
        self.assertEqual(res_dup.stdout, "")
        self.assertIn("w1", res_dup.stderr)
        self.assertEqual(
            self._read_herdr_calls(log_file),
            [["--session", "custom-workers", "workspace", "list"]],
        )

        # Case 3: explicit --session overrides saved config without modifying saved config.
        _, log_file = self.install_herdr_stub({
            "workspace list": [(0, empty_list, "")],
            "workspace create": [(0, created, "")],
        })
        res_pin = self.run_cli("herdr-open", "job-x", "--session", "pinned-sess", use_stub_path=True)
        self.assertEqual(res_pin.returncode, 0, res_pin.stderr)
        self.assertEqual(json.loads(res_pin.stdout)["session"], "pinned-sess")
        self.assertEqual(self.run_cli("session").stdout, "custom-workers\n")

    def test_herdr_open_errors_never_start_server_or_fallback_and_timeout_works(self) -> None:
        # Non-server_not_running error must NOT spawn server or fall back to another session.
        other_err = json.dumps({"error": {"code": "permission_denied", "message": "denied"}}) + "\n"
        _, log_file = self.install_herdr_stub({"workspace list": [(1, "", other_err)]})
        res = self.run_cli("herdr-open", "job-1", use_stub_path=True)
        self.assertNotEqual(res.returncode, 0)
        self.assertEqual(res.stdout, "")
        self.assertEqual(
            self._read_herdr_calls(log_file),
            [["--session", "task-worker", "workspace", "list"]],
        )

        # Invalid session fails without invoking herdr.
        log_file.unlink()
        res_bad = self.run_cli("herdr-open", "job-1", "--session", "..", use_stub_path=True)
        self.assertNotEqual(res_bad.returncode, 0)
        self.assertEqual(self._read_herdr_calls(log_file), [])

        # Timeout when headless server never becomes ready (unit-tested with short timeout).
        not_running = json.dumps({"error": {"code": "server_not_running", "message": "not running"}}) + "\n"
        self.install_herdr_stub({"workspace list": [(1, "", not_running)]}, server_sleep=0.4)
        loader = importlib.machinery.SourceFileLoader("dev_worker_mod", str(DEV_WORKER))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        assert spec is not None
        mod = importlib.util.module_from_spec(spec)
        loader.exec_module(mod)
        with self.assertRaises(ValueError):
            mod.ensure_herdr_server(
                str(self.stub_bin / "herdr"),
                "slow-sess",
                timeout=0.15,
                poll_interval=0.02,
            )

    def test_herdr_close_verifies_ownership_and_post_close_absence(self) -> None:
        ws_present = json.dumps({"result": {"workspaces": [{"workspace_id": "w1", "label": "worker-1"}]}}) + "\n"
        ws_empty = json.dumps({"result": {"workspaces": []}}) + "\n"
        one_tab = json.dumps({"result": {"tabs": [{"tab_id": "w1:t1", "workspace_id": "w1"}]}}) + "\n"
        two_tabs = json.dumps({
            "result": {"tabs": [{"tab_id": "w1:t1", "workspace_id": "w1"}, {"tab_id": "w1:t2", "workspace_id": "w1"}]}
        }) + "\n"
        one_pane = json.dumps({
            "result": {"panes": [{"pane_id": "w1:p1", "workspace_id": "w1", "terminal_id": "term-1"}]}
        }) + "\n"
        two_panes = json.dumps({
            "result": {
                "panes": [
                    {"pane_id": "w1:p1", "workspace_id": "w1", "terminal_id": "term-1"},
                    {"pane_id": "w1:p2", "workspace_id": "w1", "terminal_id": "term-2"},
                ]
            }
        }) + "\n"
        ok_close = json.dumps({"result": {"type": "ok"}}) + "\n"
        not_running = json.dumps({"error": {"code": "server_not_running", "message": "not running"}}) + "\n"

        # Happy path: verifies ownership, closes workspace (no --group / no server stop), verifies absence.
        _, log_file = self.install_herdr_stub({
            "workspace list": [(0, ws_present, ""), (0, ws_empty, "")],
            "tab list": [(0, one_tab, "")],
            "pane list": [(0, one_pane, "")],
            "workspace close": [(0, ok_close, "")],
        })
        res_close = self.run_cli("herdr-close", "task-worker", "w1", "term-1", use_stub_path=True)
        self.assertEqual(res_close.returncode, 0, res_close.stderr)
        self.assertEqual(
            json.loads(res_close.stdout),
            {"closed": True, "session": "task-worker", "workspace_id": "w1", "terminal_id": "term-1"},
        )
        calls = self._read_herdr_calls(log_file)
        self.assertIn(["--session", "task-worker", "workspace", "close", "w1"], calls)
        self.assertFalse(any("stop" in c or "--group" in c for c in calls))

        # Refuses to close on terminal mismatch, extra pane, extra tab, missing workspace, or server_not_running.
        refusal_cases = [
            ("wrong_terminal", {"workspace list": [(0, ws_present, "")], "tab list": [(0, one_tab, "")], "pane list": [(0, one_pane, "")]}, "other-term"),
            ("extra_pane", {"workspace list": [(0, ws_present, "")], "tab list": [(0, one_tab, "")], "pane list": [(0, two_panes, "")]}, "term-1"),
            ("extra_tab", {"workspace list": [(0, ws_present, "")], "tab list": [(0, two_tabs, "")], "pane list": [(0, one_pane, "")]}, "term-1"),
            ("missing_workspace", {"workspace list": [(0, ws_empty, "")]}, "term-1"),
            ("server_not_running", {"workspace list": [(1, "", not_running)]}, "term-1"),
        ]
        for case_name, resp, term_id in refusal_cases:
            with self.subTest(case=case_name):
                _, log_file = self.install_herdr_stub(resp)
                res = self.run_cli("herdr-close", "task-worker", "w1", term_id, use_stub_path=True)
                self.assertNotEqual(res.returncode, 0)
                calls = self._read_herdr_calls(log_file)
                self.assertFalse(any(c[2:4] == ["workspace", "close"] for c in calls))
                self.assertFalse(any(c[2:] == ["server"] for c in calls))

        # Fails if workspace still remains in workspace list after workspace close.
        self.install_herdr_stub({
            "workspace list": [(0, ws_present, ""), (0, ws_present, "")],
            "tab list": [(0, one_tab, "")],
            "pane list": [(0, one_pane, "")],
            "workspace close": [(0, ok_close, "")],
        })
        res_stuck = self.run_cli("herdr-close", "task-worker", "w1", "term-1", use_stub_path=True)
        self.assertNotEqual(res_stuck.returncode, 0)


if __name__ == "__main__":
    unittest.main()
