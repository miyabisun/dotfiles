#!/usr/bin/env python3
"""Exercise dev-worker CLI default, XDG path handling, validation, and atomicity."""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
DEV_WORKER = REPO_ROOT / "agent/common/bin/dev-worker"


class DevWorkerTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.home = self.tmp / "home"
        self.home.mkdir()
        self.cwd = self.tmp / "cwd"
        self.cwd.mkdir()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def run_cli(
        self,
        *args: str,
        xdg_config_home: str | None = None,
    ) -> subprocess.CompletedProcess[str]:
        env = {
            "HOME": str(self.home),
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        }
        if xdg_config_home is not None:
            env["XDG_CONFIG_HOME"] = xdg_config_home
        return subprocess.run(
            [str(DEV_WORKER), *args],
            env=env,
            cwd=self.cwd,
            text=True,
            capture_output=True,
            check=False,
        )

    def test_unset_defaults_to_neon_without_creating_file(self) -> None:
        for xdg in (None, ""):
            with self.subTest(xdg=xdg):
                res = self.run_cli(xdg_config_home=xdg)
                self.assertEqual(res.returncode, 0, res.stderr)
                self.assertEqual(res.stdout, "neon\n")
                self.assertEqual(res.stderr, "")
                self.assertFalse((self.home / ".config/dev-worker").exists())

    def test_relative_xdg_config_home_falls_back_to_home_config(self) -> None:
        for rel in ("relative/xdg", "./xdg"):
            with self.subTest(xdg=rel):
                res_set = self.run_cli("astra", xdg_config_home=rel)
                self.assertEqual(res_set.returncode, 0, res_set.stderr)
                self.assertEqual(res_set.stdout, "astra\n")
                self.assertFalse((self.cwd / rel).exists())
                self.assertEqual(
                    (self.home / ".config/dev-worker").read_text(encoding="utf-8"),
                    "astra\n",
                )
                res_get = self.run_cli(xdg_config_home=rel)
                self.assertEqual(res_get.returncode, 0, res_get.stderr)
                self.assertEqual(res_get.stdout, "astra\n")

    def test_set_and_get_roundtrip_under_absolute_xdg_config_home(self) -> None:
        xdg = self.tmp / "xdg/nested"
        cfg = xdg / "dev-worker"

        for worker in ("astra", "neon"):
            res_set = self.run_cli(worker, xdg_config_home=str(xdg))
            self.assertEqual(res_set.returncode, 0, res_set.stderr)
            self.assertEqual(res_set.stdout, f"{worker}\n")
            self.assertEqual(cfg.read_text(encoding="utf-8"), f"{worker}\n")

            res_get = self.run_cli(xdg_config_home=str(xdg))
            self.assertEqual(res_get.returncode, 0, res_get.stderr)
            self.assertEqual(res_get.stdout, f"{worker}\n")

        self.assertFalse((self.home / ".config/dev-worker").exists())
        self.assertEqual([p.name for p in xdg.iterdir()], ["dev-worker"])

    def test_accepts_single_word_without_trailing_newline(self) -> None:
        cfg = self.home / ".config/dev-worker"
        cfg.parent.mkdir(parents=True)
        cfg.write_text("astra", encoding="utf-8")

        res = self.run_cli()
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stdout, "astra\n")

    def test_rejects_corrupt_config_values_without_fallback(self) -> None:
        cfg = self.home / ".config/dev-worker"
        cfg.parent.mkdir(parents=True)
        bad_payloads = (
            b"",
            b"\n",
            b"carbon\n",
            b"NEON\n",
            b" neon\n",
            b"neon \n",
            b"neon astra\n",
            b"neon\nastra\n",
            b"neon\n\n",
            b"\xff\xfe\n",
        )
        for payload in bad_payloads:
            with self.subTest(payload=payload):
                cfg.write_bytes(payload)
                res = self.run_cli()
                self.assertNotEqual(res.returncode, 0)
                self.assertEqual(res.stdout, "")
                self.assertNotEqual(res.stderr.strip(), "")

        res_fix = self.run_cli("astra")
        self.assertEqual(res_fix.returncode, 0, res_fix.stderr)
        self.assertEqual(cfg.read_text(encoding="utf-8"), "astra\n")

    def test_rejects_directory_at_config_path(self) -> None:
        cfg_dir = self.home / ".config/dev-worker"
        cfg_dir.mkdir(parents=True)

        for args in ((), ("neon",)):
            with self.subTest(args=args):
                res = self.run_cli(*args)
                self.assertNotEqual(res.returncode, 0)
                self.assertEqual(res.stdout, "")
                self.assertNotEqual(res.stderr.strip(), "")

        self.assertEqual([p.name for p in cfg_dir.parent.iterdir()], ["dev-worker"])

    def test_rejects_invalid_cli_arguments_without_modifying_config(self) -> None:
        cfg = self.home / ".config/dev-worker"
        for bad_args in (("carbon",), ("neon", "astra"), ("",), ("--unknown",)):
            with self.subTest(args=bad_args):
                res = self.run_cli(*bad_args)
                self.assertNotEqual(res.returncode, 0)
                self.assertEqual(res.stdout, "")
                self.assertNotEqual(res.stderr.strip(), "")
                self.assertFalse(cfg.exists())

        for help_flag in ("-h", "--help"):
            res_help = self.run_cli(help_flag)
            self.assertEqual(res_help.returncode, 0, res_help.stderr)
            self.assertIn("dev-worker", res_help.stdout)
            self.assertFalse(cfg.exists())

        self.assertEqual(self.run_cli("astra").returncode, 0)
        res_bad = self.run_cli("invalid")
        self.assertNotEqual(res_bad.returncode, 0)
        self.assertEqual(cfg.read_text(encoding="utf-8"), "astra\n")

    def test_concurrent_writes_and_reads_remain_atomic(self) -> None:
        self.assertEqual(self.run_cli("neon").returncode, 0)

        def writer(seq: list[str]) -> None:
            for val in seq:
                res = self.run_cli(val)
                if res.returncode != 0:
                    raise AssertionError(f"write {val} failed: {res.stderr}")

        def reader(count: int) -> None:
            for _ in range(count):
                res = self.run_cli()
                if res.returncode != 0 or res.stdout not in ("neon\n", "astra\n"):
                    raise AssertionError(
                        f"corrupt read: rc={res.returncode} out={res.stdout!r} err={res.stderr!r}"
                    )

        with ThreadPoolExecutor(max_workers=4) as pool:
            futures = [
                pool.submit(writer, ["astra", "neon"] * 4),
                pool.submit(writer, ["neon", "astra"] * 4),
                pool.submit(reader, 12),
                pool.submit(reader, 12),
            ]
            for fut in futures:
                fut.result()

        self.assertEqual([p.name for p in (self.home / ".config").iterdir()], ["dev-worker"])


if __name__ == "__main__":
    unittest.main()
