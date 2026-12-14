"""Non-LLM: Pi extension turn_id must use only ECOM_OPS_TURN_ID."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from ecommerce_ops_agent.config import REPO_ROOT


def test_resolve_bound_turn_id_via_node():
    script = Path(REPO_ROOT) / "pi_ext" / "turn_id.test.mjs"
    assert script.is_file()
    proc = subprocess.run(
        ["node", str(script)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "turn_id_resolve_ok" in proc.stdout
