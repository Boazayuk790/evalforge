"""Runs the dashboard's real UI code in Node against a mocked API (skipped when Node.js is not installed)."""
import pathlib
import shutil
import subprocess

import pytest

NODE = shutil.which("node")
HERE = pathlib.Path(__file__).resolve().parent


@pytest.mark.skipif(NODE is None, reason="Node.js is not installed")
def test_dashboard_ui_smoke():
    result = subprocess.run(
        [NODE, str(HERE / "js" / "dashboard_smoke.js"), str(HERE.parent / "app" / "static" / "dashboard.html")],
        capture_output=True, text=True, timeout=120,
    )
    assert result.returncode == 0, result.stdout + result.stderr
