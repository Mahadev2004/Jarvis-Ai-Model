import json
import math
import unittest
from bridge_state import LabBridge, validate_intent, validate_snapshot
from mark_science_mcp import LocalLabClient, handle_message, TOOLS

SNAP = {"module": "physics", "playing": True,
        "parameters": {"gravity": 9.81}, "metrics": {"energy": -4.2}}


class BridgeContractTests(unittest.TestCase):
    def test_schema_rejects_unsupported_or_out_of_range_commands(self):
        with self.assertRaises(ValueError):
            validate_intent({"action": "shell", "code": "rm -rf x"})
        with self.assertRaises(ValueError):
            validate_intent({"action": "set_parameter", "module": "astronomy", "parameter": "starMass", "value": 999})
        with self.assertRaises(ValueError):
            validate_intent({"action": "set_parameter", "module": "physics", "parameter": "gravity", "value": math.nan})
        with self.assertRaises(ValueError):
            validate_intent({"action": "set_sequence", "sequence": "ATGN"})
        with self.assertRaises(ValueError):
            validate_intent({"action": "apply_gate", "gate": "CNOT"})
        with self.assertRaises(ValueError):
            validate_intent({"action": "set_parameter", "module": "quantum", "parameter": "shots", "value": 65})
        self.assertEqual(validate_intent({"action": "set_sequence", "sequence": "atgc"})["sequence"], "ATGC")

    def test_requires_live_browser_and_confirms_after_ack(self):
        bus = LabBridge()
        with self.assertRaises(RuntimeError):
            bus.enqueue("test", {"action": "pause"}, require_browser=True)
        bus.heartbeat("browser_abcdefgh", SNAP)
        event = bus.enqueue("test", {"action": "pause"}, require_browser=True)
        self.assertEqual(bus.result(event["id"])["status"], "queued")
        self.assertEqual(bus.after(0, "wrong_browser")["events"], [])
        self.assertEqual(len(bus.after(0, "browser_abcdefgh")["events"]), 1)
        with self.assertRaises(ValueError):
            bus.acknowledge(event["id"], "wrong_browser", True, SNAP)
        updated = {**SNAP, "playing": False}
        reply = bus.acknowledge(event["id"], "browser_abcdefgh", True, updated, {"test": 42})
        self.assertEqual(reply["status"], "applied")
        self.assertEqual(bus.status()["state"]["playing"], False)
        self.assertEqual(bus.result(event["id"])["details"]["test"], 42)

    def test_snapshot_requires_plain_valid_state(self):
        with self.assertRaises(ValueError):
            validate_snapshot({**SNAP, "playing": "true"})
        with self.assertRaises(ValueError):
            validate_snapshot({**SNAP, "module": "chemistry"})


class McpProtocolTests(unittest.TestCase):
    class FakeClient:
        def call(self, name, args):
            if name == "lab_status":
                return {"status": "ok"}
            raise ValueError("unknown")

    def test_legacy_handshake_and_tool_list(self):
        client = self.FakeClient()
        response = handle_message({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-11-25"}}, client)
        self.assertEqual(response["result"]["protocolVersion"], "2025-11-25")
        tools = handle_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, client)["result"]["tools"]
        self.assertTrue(any(t["name"] == "lab_quantum_measure" for t in tools))
        self.assertTrue(any(t["name"] == "lab_status" for t in tools))
        self.assertEqual(handle_message({"jsonrpc": "2.0", "method": "notifications/initialized"}, client), None)

    def test_modern_discovery_and_tool_call(self):
        client = self.FakeClient()
        meta = {"io.modelcontextprotocol/protocolVersion": "2026-07-28"}
        disc = handle_message({"jsonrpc": "2.0", "id": 1, "method": "server/discover", "params": {"_meta": meta}}, client)
        self.assertEqual(disc["result"]["supportedVersions"], ["2026-07-28"])
        call = handle_message({"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                               "params": {"_meta": meta, "name": "lab_status", "arguments": {}}}, client)
        self.assertEqual(call["result"]["resultType"], "complete")
        self.assertIn('"status": "ok"', call["result"]["content"][0]["text"])

    def test_local_http_target_is_restricted(self):
        with self.assertRaises(ValueError):
            LocalLabClient("https://example.com:8765")
        with self.assertRaises(ValueError):
            LocalLabClient("http://192.168.1.30:8765")
        with self.assertRaises(ValueError):
            LocalLabClient("http://localhost:8765/secret")


if __name__ == '__main__':
    unittest.main()
