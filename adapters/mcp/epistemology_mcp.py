#!/usr/bin/env python3
"""
epistemology_mcp.py — Zero-dependency stdio MCP Server for Multi-AI Shared Epistemology.

Connect Claude Desktop, Claude Code, Cursor, Windsurf, Codex, Cline, Trae, Antigravity,
or any MCP-compatible agent to ONE shared local experience pool (WORKSPACE_ROOT).

Pure Python standard library — works inside restricted sandboxes too (no loopback socket required).
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
EP_CLI = REPO_ROOT / "ep.py"
PROTOCOL_VERSION = "2024-11-05"

TOOLS = [
    {
        "name": "epistemology_search",
        "description": (
            "Search the shared AI Epistemology pool BEFORE debugging or retrying a failed action. "
            "Returns ranked historical experiences (perceptual entries + distilled rational rules)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Error message, symptom, or task topic"},
                "top_k": {"type": "integer", "default": 5, "minimum": 1, "maximum": 20},
                "categories": {"type": "string", "description": "Optional comma-separated category filter"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "epistemology_record",
        "description": (
            "Record a verified troubleshooting lesson or pitfall into the shared AI Epistemology pool "
            "(atomic cross-process file lock; safe for multiple AIs writing concurrently). "
            "NEVER store API keys, tokens, cookies, or passwords."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "component": {"type": "string", "description": "Category code or name, e.g. '00', '01', '07'"},
                "subcategory": {"type": "string", "default": ""},
                "error_type": {"type": "string", "description": "Short error/lesson category"},
                "condition": {"type": "string", "description": "Exact trigger condition and environment"},
                "solution": {"type": "string", "description": "Verified root cause and fix"},
                "result": {"type": "string", "enum": ["success", "fail"], "default": "success"},
            },
            "required": ["component", "error_type", "condition", "solution"],
        },
    },
    {
        "name": "epistemology_rules",
        "description": "Read distilled high-signal rational rules (理性.md) before starting a new project or risky operation.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "category": {"type": "string", "default": "", "description": "Optional category substring filter"},
            },
        },
    },
    {
        "name": "epistemology_pack",
        "description": (
            "Hot-plug or unplug composite author/domain experience packs (e.g. `diaomaonoble`, `windows-python`, `cdp-scraping`, "
            "or a local folder path). Installed packs live in isolated `memory/pack--<id>/` partitions and never overwrite personal lessons."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["list", "install", "remove"]},
                "pack": {"type": "string", "default": "", "description": "Pack id or local folder path (required for install/remove)"},
            },
            "required": ["action"],
        },
    },
    {
        "name": "epistemology_doctor",
        "description": "Inspect the shared epistemology pool path, categories, and health status.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def _run_ep(argv: list[str], timeout: int = 45) -> tuple[int, str]:
    env = os.environ.copy()
    env.setdefault("WORKSPACE_ROOT", str(REPO_ROOT))
    env["PYTHONIOENCODING"] = "utf-8"
    env.setdefault("EPISTEMOLOGY_BROADCAST", "0")
    proc = subprocess.run(
        [sys.executable, str(EP_CLI), *argv],
        capture_output=True,
        timeout=timeout,
        env=env,
        cwd=str(REPO_ROOT),
    )
    out = proc.stdout.decode("utf-8", errors="replace").strip()
    err = proc.stderr.decode("utf-8", errors="replace").strip()
    return proc.returncode, out or err


def _handle_tool_call(name: str, args: dict[str, Any]) -> dict[str, Any]:
    if name == "epistemology_search":
        argv = ["search", "--top-k", str(int(args.get("top_k", 5)))]
        if args.get("categories"):
            argv.extend(["--categories", str(args["categories"])])
        argv.append(str(args["query"]))
        code, text = _run_ep(argv)
    elif name == "epistemology_record":
        argv = [
            "record",
            "--component", str(args["component"]),
            "--error-type", str(args["error_type"]),
            "--condition", str(args["condition"]),
            "--solution", str(args["solution"]),
            "--result", str(args.get("result", "success")),
        ]
        if args.get("subcategory"):
            argv.extend(["--subcategory", str(args["subcategory"])])
        code, text = _run_ep(argv)
    elif name == "epistemology_rules":
        argv = ["rules"]
        if args.get("category"):
            argv.extend(["--category", str(args["category"])])
        code, text = _run_ep(argv)
    elif name == "epistemology_pack":
        act = str(args.get("action", "list"))
        argv = ["pack", act]
        if act in ("install", "remove"):
            argv.append(str(args.get("pack", "")))
        code, text = _run_ep(argv)
    elif name == "epistemology_doctor":
        code, text = _run_ep(["doctor"])
    else:
        return {"content": [{"type": "text", "text": f"Unknown tool: {name}"}], "isError": True}
    return {"content": [{"type": "text", "text": text}], "isError": code != 0}


def _send(msg: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(msg, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def main() -> int:
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    for raw in sys.stdin:
        raw = raw.strip()
        if not raw:
            continue
        try:
            req = json.loads(raw)
        except Exception:
            continue
        req_id = req.get("id")
        method = req.get("method", "")
        params = req.get("params") or {}
        if method == "initialize":
            _send({
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": PROTOCOL_VERSION,
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "ai-epistemology", "version": "1.0.0"},
                },
            })
        elif method == "notifications/initialized":
            continue
        elif method == "tools/list":
            _send({"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}})
        elif method == "tools/call":
            res = _handle_tool_call(params.get("name", ""), params.get("arguments") or {})
            _send({"jsonrpc": "2.0", "id": req_id, "result": res})
        elif req_id is not None:
            _send({
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32601, "message": f"Method not found: {method}"},
            })
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
