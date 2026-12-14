"""Pi package verification and RPC command builder.

Verified at implementation time:
- package: @earendil-works/pi-coding-agent
- version installed under tools/: 1.10.0
- close builtins: --no-builtin-tools (-nbt)
- keep only extension tools; also pass --tools with the four business names
- RPC: --mode rpc --no-session
- no MCP: --no-mcp
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from ecommerce_ops_agent.agent_loop.constants import (
    BUSINESS_TOOLS,
    BUILTIN_PI_TOOLS,
    PI_PACKAGE_NAME,
    PI_VERIFIED_VERSION,
)
from ecommerce_ops_agent.config import REPO_ROOT

TOOLS_DIR = REPO_ROOT / "tools"
EXT_PATH = REPO_ROOT / "pi_ext" / "business_tools.ts"


def resolve_pi_bin() -> Path | None:
    env = os.environ.get("PI_BIN")
    if env:
        p = Path(env)
        return p if p.exists() else None
    candidates = [
        TOOLS_DIR / "node_modules" / ".bin" / "pi.cmd",
        TOOLS_DIR / "node_modules" / ".bin" / "pi",
        TOOLS_DIR / "node_modules" / "@earendil-works" / "pi-coding-agent" / "dist" / "bundle" / "cli.js",
    ]
    for c in candidates:
        if c.exists():
            return c
    return None


def read_installed_pi_version() -> dict[str, Any]:
    pkg = TOOLS_DIR / "node_modules" / "@earendil-works" / "pi-coding-agent" / "package.json"
    if not pkg.exists():
        return {
            "package": PI_PACKAGE_NAME,
            "planned_latest": PI_VERIFIED_VERSION,
            "installed": None,
            "pi_bin": str(resolve_pi_bin()) if resolve_pi_bin() else None,
            "supports_no_builtin_tools": True,
            "note": "not installed in tools/; planned flags documented for 1.10.0",
        }
    data = json.loads(pkg.read_text(encoding="utf-8"))
    return {
        "package": data.get("name") or PI_PACKAGE_NAME,
        "installed": data.get("version"),
        "planned_latest": PI_VERIFIED_VERSION,
        "pi_bin": str(resolve_pi_bin()) if resolve_pi_bin() else None,
        "supports_no_builtin_tools": True,
        "flags": {
            "no_builtin_tools": "--no-builtin-tools",
            "tools_allowlist": "--tools",
            "exclude_tools": "--exclude-tools",
            "extension": "--extension",
            "rpc": "--mode rpc",
            "no_session": "--no-session",
            "no_mcp": "--no-mcp",
        },
        "builtin_tools": list(BUILTIN_PI_TOOLS),
        "business_tools": list(BUSINESS_TOOLS),
    }



def resolve_pi_model_arg() -> str | None:
    """Model for Pi --model. ECOM_OPS_PI_MODEL overrides; else LLM_MODEL with provider prefix.

    Without an explicit model, Pi may silently pick another catalog default (observed:
    deepseek-v4-pro). Product default must follow configured LLM_MODEL.
    """
    override = (os.environ.get("ECOM_OPS_PI_MODEL") or "").strip()
    if override:
        return override
    try:
        from ecommerce_ops_agent.config import get_settings

        settings = get_settings()
    except Exception:
        return None
    model = (getattr(settings, "llm_model", None) or "").strip()
    if not model:
        return None
    if "/" in model:
        return model
    base = (getattr(settings, "llm_api_base", None) or "").lower()
    if "deepseek" in base or model.startswith("deepseek"):
        return f"deepseek/{model}"
    # Project's verified Pi provider path for the configured chat model.
    return f"deepseek/{model}"


def build_pi_rpc_command(*, extension_path: Path | None = None) -> list[str]:
    """Build argv to start Pi with only business tools."""
    pi = resolve_pi_bin()
    if pi is None:
        raise FileNotFoundError("Pi binary not found; install under tools/ or set PI_BIN")
    ext = extension_path or EXT_PATH
    if not ext.exists():
        raise FileNotFoundError(f"Pi extension missing: {ext}")

    allow = ",".join(BUSINESS_TOOLS)
    exclude = ",".join(BUILTIN_PI_TOOLS)
    if pi.suffix.lower() == ".js":
        cmd = ["node", str(pi)]
    else:
        cmd = [str(pi)]
    cmd.extend(
        [
            "--mode",
            "rpc",
            "--no-session",
            "--no-builtin-tools",
            "--no-mcp",
            "--no-extensions",
            "--extension",
            str(ext),
            "--tools",
            allow,
            "--exclude-tools",
            exclude,
        ]
    )
    # Real-model path: always pass --model. Override via ECOM_OPS_PI_MODEL;
    # otherwise fall back to configured LLM_MODEL with provider prefix.
    model = resolve_pi_model_arg()
    if model:
        cmd.extend(["--model", model])
    agent_dir = (os.environ.get("PI_CODING_AGENT_DIR") or "").strip()
    if agent_dir:
        cmd.extend(["--agent-dir", agent_dir])
    return cmd
