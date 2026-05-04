from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def test_offline_smoke() -> None:
    root = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "scout.main",
            "--mode",
            "hourly",
            "--config",
            str(root / "config.example.yaml"),
            "--offline-sample",
            "--dry-run",
        ],
        cwd=root,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    assert '"ok": true' in result.stdout
