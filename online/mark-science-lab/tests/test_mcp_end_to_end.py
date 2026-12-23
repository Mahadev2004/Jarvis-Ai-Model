"""Full local network integration: MCP adapter -> HTTP -> simulated browser -> ack.

This exercises the complete local command pipeline without headless Chrome;
actual Canvas rendering is not verified by this test.
"""
from copy import deepcopy
from http.server import ThreadingHTTPServer
from threading import Event, Thread
import tempfile
import time
import unittest
from urllib.parse import urlencode

import server as lab_server
from bridge_state import LabBridge
from mark_science_mcp import LocalLabClient
from mark_science_gemini import dispatch_science_function


class McpEndToEnd(unittest.TestCase):
    def setUp(self):
        self.original_bus = lab_server.COMMAND_BUS
        lab_server.COMMAND_BUS = LabBridge()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), lab_server.LabHandler)
        self.server.daemon_threads = True
        self.worker = Thread(target=self.server.serve_forever, daemon=True)
        self.worker.start()
        self.client = LocalLabClient(f"http://127.0.0.1:{self.server.server_port}")
        self.stop = Event()
        self.state = {"module": "physics", "playing": True, "parameters": {"gravity": 9.81}, "metrics": {"energy": -15.0}}
        self.browser_id = "fake_browser_123"
        self.browser = Thread(target=self.pseudo_browser, daemon=True)
        self.browser.start()
        for _ in range(30):
            if self.client.call("lab_status", {})["browser_connected"]:
                break
            time.sleep(.02)
        else:
            self.fail("Mock dashboard did not register.")

    def tearDown(self):
        self.stop.set()
        self.browser.join(timeout=2)
        self.server.shutdown()
        self.server.server_close()
        self.worker.join(timeout=2)
        lab_server.COMMAND_BUS = self.original_bus

    def pseudo_browser(self):
        cursor = 0
        while not self.stop.is_set():
            try:
                self.client.request("POST", "/api/mark/state", {"client_id": self.browser_id, "state": self.state})
                events = self.client.request("GET", "/api/mark/events?" + urlencode({"after": cursor, "client_id": self.browser_id}))
                for event in events["events"]:
                    intent = event["intent"]
                    action = intent["action"]
                    if action == "select_module":
                        self.state["module"] = intent["module"]
                        self.state["parameters"] = {}
                        self.state["metrics"] = {}
                    elif action == "set_parameter":
                        self.state["module"] = intent["module"]
                        self.state["parameters"][intent["parameter"]] = intent["value"]
                    elif action == "pause":
                        self.state["playing"] = False
                    elif action == "play":
                        self.state["playing"] = True
                    elif action == "set_sequence":
                        self.state["module"] = "dna"
                        self.state["parameters"]["sequence"] = intent["sequence"]
                    elif action == "apply_gate":
                        self.state["module"] = "quantum"
                        self.state["metrics"]["last_gate"] = intent["gate"]
                    details = {"ack": "simulated dashboard"}
                    self.client.request("POST", "/api/mark/ack", {
                        "event_id": event["id"], "client_id": self.browser_id,
                        "ok": True, "state": deepcopy(self.state), "details": details})
                    cursor = event["id"]
                cursor = max(cursor, events["latest"])
            except Exception:
                # Test failure will surface in timed-out tool call.
                pass
            self.stop.wait(.04)

    def test_mcp_can_control_and_read_applied_state(self):
        state = self.client.call("lab_status", {})
        self.assertEqual(state["state"]["module"], "physics")
        receipt = self.client.call("lab_select", {"module": "astronomy"})
        self.assertEqual(receipt["status"], "applied")
        self.assertEqual(receipt["state"]["module"], "astronomy")
        receipt = self.client.call("lab_set_parameter", {
            "module": "astronomy", "parameter": "starMass", "value": 1.3})
        self.assertEqual(receipt["status"], "applied")
        self.assertEqual(receipt["state"]["parameters"]["starMass"], 1.3)
        receipt = self.client.call("lab_playback", {"action": "pause"})
        self.assertFalse(receipt["state"]["playing"])
        receipt = self.client.call("lab_set_dna_sequence", {"sequence": "ACGT"})
        self.assertEqual(receipt["state"]["parameters"]["sequence"], "ACGT")
        self.assertEqual(self.client.call("lab_status", {})["state"]["module"], "dna")

    def test_gemini_plugin_adapter_uses_existing_command_pipeline(self):
        result = dispatch_science_function("lab_select", {"module": "quantum"}, client=self.client)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["result"]["status"], "applied")
        self.assertEqual(result["result"]["state"]["module"], "quantum")
        status = dispatch_science_function("lab_status", {}, client=self.client)
        self.assertTrue(status["ok"])
        self.assertEqual(status["result"]["state"]["module"], "quantum")
        reject = dispatch_science_function("lab_set_parameter", {
            "module": "quantum", "parameter": "shots", "value": 65
        }, client=self.client)
        self.assertFalse(reject["ok"])
        self.assertIn("64", reject["error"])


if __name__ == "__main__":
    unittest.main()
