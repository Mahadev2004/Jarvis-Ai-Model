"""Tiny command-line bridge for existing local MARK agents and automation scripts.

Example: python mark_bridge_client.py "open quantum"
"""
import argparse
import json
import urllib.error
import urllib.request


def dispatch(command, module="physics", url="http://127.0.0.1:8765"):
    payload = json.dumps({"command": command, "current_module": module}).encode("utf-8")
    request = urllib.request.Request(
        url.rstrip("/") + "/api/mark/dispatch",
        data=payload,
        method="POST",
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=5) as response:
        return json.loads(response.read().decode("utf-8"))


def main():
    parser = argparse.ArgumentParser(description="Send an allowed command to the running MARK Science Lab dashboard")
    parser.add_argument("command", help='e.g. "open astronomy" or "set gravity to 8.5"')
    parser.add_argument("--module", default="physics", choices=["physics", "dna", "astronomy", "quantum"])
    parser.add_argument("--url", default="http://127.0.0.1:8765", help="Local lab URL")
    args = parser.parse_args()
    try:
        reply = dispatch(args.command, args.module, args.url)
        print(json.dumps(reply, indent=2))
    except urllib.error.HTTPError as error:
        try:
            details=json.loads(error.read()).get("error", str(error))
        except (ValueError, UnicodeDecodeError):
            details=str(error)
        parser.exit(1, f"Command rejected: {details}\n")
    except urllib.error.URLError as error:
        parser.exit(1, f"Could not connect to the local lab: {error.reason}\n")


if __name__ == "__main__":
    main()
