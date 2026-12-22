"""Offline portable end-to-end tests for AI Epistemology CLI, Pluggable Packs, and MCP server."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
EP_CLI = REPO_ROOT / "ep.py"
MCP_SERVER = REPO_ROOT / "adapters" / "mcp" / "epistemology_mcp.py"


class TestEpistemologyPortable(unittest.TestCase):
    def test_init_record_search_pluggable_packs_and_mcp(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ep_test_") as td:
            pool = Path(td) / "shared_pool"
            env = os.environ.copy()
            env["WORKSPACE_ROOT"] = str(pool)
            env["PYTHONIOENCODING"] = "utf-8"
            env["EPISTEMOLOGY_BROADCAST"] = "0"

            def run_ep(*argv: str) -> subprocess.CompletedProcess:
                return subprocess.run(
                    [sys.executable, str(EP_CLI), *argv],
                    env=env, capture_output=True, text=True, encoding="utf-8",
                )

            # 1. init & record personal experience
            self.assertEqual(run_ep("init").returncode, 0)
            r = run_ep(
                "record",
                "--component", "07",
                "--error-type", "SocketPairBlockedInSandbox",
                "--condition", "Running Python asyncio MCP SDK inside Windows Sandboxie with loopback blocked",
                "--solution", "Use pure stdlib JSON-RPC 2.0 over stdio without asyncio ProactorEventLoop socketpair",
                "--result", "success",
                "--skip-vector",
            )
            self.assertEqual(r.returncode, 0, r.stderr)

            # 2. Hot-plug composite author pack `diaomaonoble` (52 cross-domain lessons)
            inst = run_ep("pack", "install", "diaomaonoble")
            self.assertEqual(inst.returncode, 0, inst.stderr)
            inst_data = json.loads(inst.stdout)
            self.assertEqual(inst_data["pack_id"], "diaomaonoble")
            self.assertEqual(inst_data["lesson_count"], 52)
            self.assertTrue((pool / "memory" / "pack--diaomaonoble" / "理性.md").is_file())

            # 3. Search hits BOTH personal memory AND hot-plugged pack lessons!
            s_pack = run_ep("search", "--json", "Get-AuthenticodeSignature -Content PE")
            self.assertEqual(s_pack.returncode, 0, s_pack.stderr)
            s_pack_data = json.loads(s_pack.stdout)
            self.assertTrue(
                any("pack--diaomaonoble" in str(x.get("category", "")) for x in s_pack_data.get("ranked_results", [])),
                s_pack_data,
            )

            # 4. MCP stdio handshake + tools/list (5 tools) + epistemology_pack list + search
            reqs = "\n".join([
                json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}),
                json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}),
                json.dumps({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "epistemology_pack", "arguments": {"action": "list"}}}),
                json.dumps({"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "epistemology_search", "arguments": {"query": "socketpair"}}}),
            ]) + "\n"
            proc = subprocess.run(
                [sys.executable, str(MCP_SERVER)],
                input=reqs, env=env, capture_output=True, text=True, encoding="utf-8", timeout=30,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            lines = [json.loads(line) for line in proc.stdout.strip().splitlines() if line.strip()]
            self.assertEqual(len(lines), 4)
            self.assertEqual(len(lines[1]["result"]["tools"]), 5)
            self.assertIn("diaomaonoble", lines[2]["result"]["content"][0]["text"])
            self.assertIn("Sandboxie", lines[3]["result"]["content"][0]["text"])

            # 5. Unplug `diaomaonoble` cleanly — ZERO residue & personal memory untouched!
            rm = run_ep("pack", "remove", "diaomaonoble")
            self.assertEqual(rm.returncode, 0, rm.stderr)
            self.assertFalse((pool / "memory" / "pack--diaomaonoble").exists())
            s_personal = run_ep("search", "--json", "Sandboxie socketpair")
            self.assertTrue(len(json.loads(s_personal.stdout).get("ranked_results", [])) >= 1)


if __name__ == "__main__":
    unittest.main()
