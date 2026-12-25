#!/usr/bin/env python3
"""Exercise dev-worker CLI config, interactive set/effort, opencode2 launch, and atomicity."""
from concurrent.futures import ThreadPoolExecutor
import json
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
                self.assertEqual(res.stdout, "model: neon\neffort: medium\n")
                self.assertEqual(res.stderr, "")
                self.assertFalse((self.home / ".config/dev-worker").exists())

    def test_xdg_paths_and_legacy_one_word_compat(self) -> None:
        res = self.run_cli("astra", xdg_config_home="relative/xdg")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stdout, "model: astra\neffort: medium\n")
        self.assertFalse((self.cwd / "relative/xdg").exists())
        self.assertTrue((self.home / ".config/dev-worker").is_file())

        xdg = self.tmp / "xdg/nested"
        cfg = xdg / "dev-worker"
        for model, default_effort in (("astra", "medium"), ("neon", "medium"), ("opencode2", "default")):
            res_set = self.run_cli(model, xdg_config_home=str(xdg))
            self.assertEqual(res_set.returncode, 0, res_set.stderr)
            self.assertEqual(res_set.stdout, f"model: {model}\neffort: {default_effort}\n")
            res_get = self.run_cli(xdg_config_home=str(xdg))
            self.assertEqual(res_get.returncode, 0, res_get.stderr)
            self.assertEqual(res_get.stdout, f"model: {model}\neffort: {default_effort}\n")
        self.assertEqual([p.name for p in xdg.iterdir()], ["dev-worker"])

        for raw, expected in (
            ("neon", "model: neon\neffort: medium\n"),
            ("astra\n", "model: astra\neffort: medium\n"),
            ("opencode2\n", "model: opencode2\neffort: default\n"),
        ):
            cfg.write_text(raw, encoding="utf-8")
            res_get = self.run_cli(xdg_config_home=str(xdg))
            self.assertEqual(res_get.returncode, 0, res_get.stderr)
            self.assertEqual(res_get.stdout, expected)

    def test_help_and_models_with_null_retry_and_secret_safety(self) -> None:
        cfg = self.home / ".config/dev-worker"
        for flag in ("-h", "--help"):
            res = self.run_cli(flag)
            self.assertEqual(res.returncode, 0, res.stderr)
            for token in ("dev-worker", "models", "effort", "set", "run-opencode2"):
                self.assertIn(token, res.stdout)
            self.assertFalse(cfg.exists())

        res_missing = self.run_cli("models")
        self.assertEqual(res_missing.returncode, 0, res_missing.stderr)
        for token in ("neon", "astra", "opencode2", "default"):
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
        self.assertEqual(res.stdout, "model: astra\neffort: ultra\n")

        self.assertEqual(self.run_cli("effort", stdin_text="1\n").returncode, 0)
        self.assertEqual(self.run_cli().stdout, "model: astra\neffort: low\n")

        self.assertEqual(self.run_cli("effort", stdin_text="persistent\n").returncode, 0)
        self.assertEqual(self.run_cli().stdout, "model: astra\neffort: persistent\n")

        self.assertNotEqual(self.run_cli("effort", "bogus").returncode, 0)
        self.assertEqual(self.run_cli().stdout, "model: astra\neffort: persistent\n")

        self.assertEqual(self.run_cli("opencode2").returncode, 0)
        self.assertEqual(self.run_cli("effort", "default").returncode, 0)
        self.assertNotEqual(self.run_cli("effort", "low").returncode, 0)
        self.assertEqual(self.run_cli().stdout, "model: opencode2\neffort: default\n")

        payload = json.dumps({
            "data": {
                "providerID": "example-prov",
                "modelID": "example-mod",
                "variants": [{"id": "low"}],
            }
        }).encode("utf-8")
        self.install_opencode2_stub(api_responses=[payload])
        self.assertEqual(self.run_cli("effort", "low", use_stub_path=True).returncode, 0)
        self.assertEqual(self.run_cli().stdout, "model: opencode2\neffort: low\n")

    def test_set_direct_partial_interactive_and_abort(self) -> None:
        res_pos = self.run_cli("set", "neon", "xhigh")
        self.assertEqual(res_pos.returncode, 0, res_pos.stderr)
        self.assertEqual(res_pos.stdout, "model: neon\neffort: xhigh\n")

        res_flags = self.run_cli("set", "--model", "astra", "--effort", "max")
        self.assertEqual(res_flags.returncode, 0, res_flags.stderr)
        self.assertEqual(res_flags.stdout, "model: astra\neffort: max\n")

        self.assertEqual(self.run_cli("set", "neon", stdin_text="high\n").returncode, 0)
        self.assertEqual(self.run_cli().stdout, "model: neon\neffort: high\n")

        self.assertEqual(self.run_cli("set", "--effort", "low", stdin_text="2\n").returncode, 0)
        self.assertEqual(self.run_cli().stdout, "model: astra\neffort: low\n")

        self.assertEqual(self.run_cli("set", stdin_text="1\n3\n").returncode, 0)
        self.assertEqual(self.run_cli().stdout, "model: neon\neffort: high\n")

        self.assertNotEqual(self.run_cli("set", "--effort", "ultra", stdin_text="neon\n").returncode, 0)
        self.assertEqual(self.run_cli().stdout, "model: neon\neffort: high\n")

        self.assertNotEqual(self.run_cli("set", stdin_text="").returncode, 0)
        self.assertEqual(self.run_cli().stdout, "model: neon\neffort: high\n")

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
        self.assertEqual(self.run_cli().stdout, "model: neon\neffort: high\n")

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
        for bad_args in (("carbon",), ("neon", "astra"), ("",), ("--unknown",), ("set", "neon", "--model", "astra")):
            with self.subTest(args=bad_args):
                res = self.run_cli(*bad_args)
                self.assertNotEqual(res.returncode, 0)
                self.assertEqual(self.run_cli().stdout, "model: astra\neffort: medium\n")

        cfg.unlink()
        cfg.mkdir()
        for args in ((), ("neon",)):
            res = self.run_cli(*args)
            self.assertNotEqual(res.returncode, 0)
        self.assertEqual([p.name for p in cfg.parent.iterdir()], ["dev-worker"])

    def test_concurrent_writes_and_reads_remain_atomic(self) -> None:
        self.assertEqual(self.run_cli("neon").returncode, 0)
        valid_outputs = {
            "model: neon\neffort: medium\n",
            "model: astra\neffort: medium\n",
            "model: opencode2\neffort: default\n",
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


if __name__ == "__main__":
    unittest.main()
