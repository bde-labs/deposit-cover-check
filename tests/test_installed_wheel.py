"""The installed wheel must contain the pinned rules file."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _clean_build_debris():
    for name in ("build", "deposit_cover_check.egg-info", "deposit-cover-check.egg-info"):
        path = ROOT / name
        if path.exists():
            shutil.rmtree(path)
    for path in ROOT.rglob("__pycache__"):
        if path.is_dir():
            shutil.rmtree(path, ignore_errors=True)


class InstalledWheelTests(unittest.TestCase):
    def test_wheel_ships_rules_and_runs_sample(self):
        env = os.environ.copy()
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["PIP_DISABLE_PIP_VERSION_CHECK"] = "1"
        sample = ROOT / "samples" / "clean.json"
        try:
            with tempfile.TemporaryDirectory() as tmp:
                work = Path(tmp)
                wheel_dir = work / "wheels"
                site = work / "site"
                wheel_dir.mkdir()
                built = subprocess.run(
                    [
                        sys.executable, "-m", "pip", "wheel",
                        "--no-deps", "--no-build-isolation", "--no-cache-dir",
                        "-w", str(wheel_dir), str(ROOT),
                    ],
                    cwd=work,
                    env=env,
                    text=True,
                    capture_output=True,
                )
                self.assertEqual(built.returncode, 0, built.stderr[-500:])
                wheels = list(wheel_dir.glob("*.whl"))
                self.assertEqual(len(wheels), 1)
                with zipfile.ZipFile(wheels[0]) as archive:
                    names = archive.namelist()
                self.assertIn("deposit_cover_check/rules.json", names)
                installed = subprocess.run(
                    [
                        sys.executable, "-m", "pip", "install",
                        "--no-deps", "--no-index", "--no-cache-dir",
                        "--target", str(site), str(wheels[0]),
                    ],
                    cwd=work,
                    env=env,
                    text=True,
                    capture_output=True,
                )
                self.assertEqual(installed.returncode, 0, installed.stderr[-500:])
                run_env = env.copy()
                run_env["PYTHONPATH"] = str(site)
                ran = subprocess.run(
                    [
                        sys.executable, "-B", "-c",
                        "from deposit_cover_check.rules import load_rules\n"
                        "from deposit_cover_check.cli import main\n"
                        "rules = load_rules()\n"
                        "assert rules['as_of'] == '2026-11-30'\n"
                        "raise SystemExit(main([%r]))\n" % str(sample),
                    ],
                    cwd=work,
                    env=run_env,
                    text=True,
                    capture_output=True,
                )
                self.assertEqual(ran.returncode, 0, ran.stderr[-500:] + ran.stdout[-500:])
        finally:
            _clean_build_debris()


if __name__ == "__main__":
    unittest.main()
