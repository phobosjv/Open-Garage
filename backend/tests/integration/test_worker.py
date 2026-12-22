"""El worker arranca y se detiene limpiamente (ARCH-R004)."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "src"


def test_worker_stops_cleanly_when_asked(tmp_path: Path) -> None:
    """AC-103."""
    env = os.environ | {
        "PYTHONPATH": str(SRC),
        "SECRET_KEY": "clave-de-pruebas-suficientemente-larga-000000",
        "LOG_LEVEL": "INFO",
    }
    worker = subprocess.Popen(
        [sys.executable, "-m", "app.worker.main"],
        cwd=tmp_path,
        env=env,
        stdout=subprocess.PIPE,
        text=True,
    )
    assert worker.stdout is not None
    assert "worker_started" in worker.stdout.readline()

    asked_at = time.monotonic()
    worker.send_signal(signal.SIGTERM)
    output, _ = worker.communicate(timeout=10)

    assert worker.returncode == 0
    assert "worker_stopped" in output
    assert time.monotonic() - asked_at < 2
