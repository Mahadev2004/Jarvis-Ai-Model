"""Manual Gmail read-only setup. OAuth tokens are saved only in the native OS keyring."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from plugins import _mail_auth as auth
from features._workspace import get_workspace_root


def read_client(path: Path):
    if not path.is_absolute():
        raise auth.MailAuthError("Provide an absolute path to the Desktop OAuth client JSON outside the Mark repository and workspace.")
    try:
        selected = path.expanduser().resolve(strict=True)
        roots = [REPO]
        try:
            roots.append(get_workspace_root())
        except ValueError:
            pass
        if any(selected == root or root in selected.parents for root in roots):
            raise auth.MailAuthError("Keep OAuth client JSON outside the Mark repository and research workspace, then select that private copy.")
        if not selected.is_file() or selected.stat().st_size > 16384:
            raise auth.MailAuthError("Select a regular Desktop OAuth client JSON smaller than 16 KiB.")
        with selected.open("rb") as stream:
            raw = stream.read(16385)
        if len(raw) > 16384:
            raise ValueError
        config = json.loads(raw)
        client = config.get("installed") if isinstance(config, dict) else None
        if not isinstance(client, dict):
            raise auth.MailAuthError("This must be Google's downloaded OAuth client JSON for application type Desktop app.")
        client_id, secret = client.get("client_id"), client.get("client_secret")
        if (not isinstance(client_id, str) or len(client_id) > 512
                or not re.fullmatch(r"[A-Za-z0-9_-]+\.apps\.googleusercontent\.com", client_id)
                or not isinstance(secret, str) or not secret or len(secret) > 1024
                or any(ord(c) < 32 or ord(c) == 127 for c in secret)):
            raise auth.MailAuthError("The OAuth client JSON is incomplete or unsupported.")
        if (client.get("auth_uri") not in {"https://accounts.google.com/o/oauth2/auth", "https://accounts.google.com/o/oauth2/v2/auth"}
                or client.get("token_uri") != auth.TOKEN_URI):
            raise auth.MailAuthError("Only Google's documented OAuth authorization and token endpoints are accepted.")
        return {"installed": {"client_id": client_id, "client_secret": secret,
                              "auth_uri": client["auth_uri"], "token_uri": auth.TOKEN_URI}}
    except auth.MailAuthError:
        raise
    except Exception:
        raise auth.MailAuthError("The selected OAuth client file could not be read as supported JSON. Its contents were not logged.") from None


def connect(path: Path):
    auth.secure_backend()  # Refuse before opening the browser when no secure store exists.
    config = read_client(path)
    try:
        from google_auth_oauthlib.flow import InstalledAppFlow
    except ImportError:
        raise auth.MailAuthError("Install requirements-communications.txt in the same Python environment as Mark.") from None
    try:
        flow = InstalledAppFlow.from_client_config(config, scopes=list(auth.SCOPES), autogenerate_code_verifier=True)
        credentials = flow.run_local_server(
            host="127.0.0.1", port=0, open_browser=True, timeout_seconds=180,
            authorization_prompt_message="Complete the read-only Gmail authorization directly in your browser.",
            success_message="Authorization returned to Mark's setup tool. You may close this browser tab; check the terminal for the result.",
            access_type="offline", prompt="consent select_account", include_granted_scopes="false",
        )
        profile = auth.gmail_get(credentials, "profile", {"fields": "emailAddress"}, maximum=16384)
        account = auth._account(profile.get("emailAddress"))
        auth.store_credentials(credentials, account)
        return {"credential_saved": True, "account": account, "scope": "Gmail read-only",
                "storage": "native OS keyring", "mailbox_messages_read": False, "can_send": False}
    except auth.MailAuthError:
        raise
    except Exception:
        raise auth.MailAuthError("Gmail authorization was cancelled, expired, or failed. No token file was created and no email was sent.") from None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    setup = commands.add_parser("connect", help="Open Google authorization in your browser; save read-only credentials in the OS keyring")
    setup.add_argument("--client-json", required=True, type=Path)
    commands.add_parser("status", help="Inspect the local keyring entry only; no Google request")
    commands.add_parser("disconnect", help="Delete the local keyring entry; separately revoke the Google grant in your account settings")
    args = parser.parse_args(argv)
    try:
        if args.action == "connect":
            result = connect(args.client_json)
        elif args.action == "disconnect":
            auth.disconnect()
            result = {"local_credential_removed": True, "remote_grant_revoked": False,
                      "revoke_url": "https://myaccount.google.com/connections"}
        else:
            record = auth.read_record()
            result = {"credential_present": record is not None, "connection_tested": False,
                      "account": record["account"] if record else None, "can_send": False}
        print(json.dumps(result, indent=2))
        return 0
    except auth.MailAuthError as exc:
        print("Gmail setup: " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
