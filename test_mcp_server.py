"""Local MCP regression checks; never send real birth data or call Google Maps."""
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from mcp_server import app, get_birth_info, validate_birth_data


class InputTests(unittest.IsolatedAsyncioTestCase):
    def test_missing_offset_rejected(self):
        with self.assertRaises(ValueError):
            validate_birth_data("2000/01/01", "08:00", "Austin, Texas, USA")

    def test_invalid_date_rejected(self):
        with self.assertRaises(ValueError):
            validate_birth_data("2000/02/30", "08:00-06:00", "Austin, Texas, USA")

    async def test_existing_calculation_and_output_preserved(self):
        expected = {"human_design": {"type": "example"}, "gene_keys": {}, "astrology": {}}
        with patch("mcp_server.hda_core.generate_details", return_value=expected) as calculate:
            result = await get_birth_info("2000/01/01", "08:00-06:00", "Austin, Texas, USA")
        self.assertEqual(result, expected)
        self.assertEqual(calculate.call_args.args[0].birthTime, "08:00-06:00")

    async def test_calculation_error_sanitized(self):
        with patch("mcp_server.hda_core.generate_details", side_effect=RuntimeError("private upstream detail")):
            with self.assertRaisesRegex(RuntimeError, "Chart calculation failed"):
                await get_birth_info("2000/01/01", "08:00-06:00", "Austin, Texas, USA")


class TransportTests(unittest.TestCase):
    def test_discovery_and_call(self):
        headers = {"Accept": "application/json, text/event-stream", "MCP-Protocol-Version": "2025-06-18"}
        with TestClient(app) as client:
            def rpc(method, params=None):
                payload = {"jsonrpc": "2.0", "id": 1, "method": method}
                if params is not None:
                    payload["params"] = params
                response = client.post("/mcp", headers=headers, json=payload)
                response.raise_for_status()
                result = response.json()
                self.assertNotIn("error", result, result)
                return result["result"]
            rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "test", "version": "1"}})
            tools = rpc("tools/list")["tools"]
            self.assertEqual([tool["name"] for tool in tools], ["GetBirthInfo"])
            self.assertEqual(set(tools[0]["inputSchema"]["required"]), {"birthDate", "birthTime", "birthPlace"})
            self.assertIn("/generate-details", client.get("/openapi.json").json()["paths"])
            expected = {"human_design": {}, "gene_keys": {}, "astrology": {}}
            with patch("mcp_server.hda_core.generate_details", return_value=expected):
                result = rpc("tools/call", {"name": "GetBirthInfo", "arguments": {"birthDate": "2000/01/01", "birthTime": "08:00-06:00", "birthPlace": "Austin, Texas, USA"}})
            self.assertFalse(result.get("isError", False), result)
            self.assertEqual(result["structuredContent"], expected)


if __name__ == "__main__":
    unittest.main()
