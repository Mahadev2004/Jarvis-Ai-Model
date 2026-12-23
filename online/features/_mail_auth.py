"""Gmail read-only OAuth support with native-keyring persistence only.

Importing this module does not inspect accounts or start OAuth. Interactive
authorization belongs exclusively to the manually invoked setup CLI.
"""
from __future__ import annotations

import json
import re
import threading
from urllib.parse import urlencode

from features._lab_common import fetch_bytes

SCOPES = ("https://www.googleapis.com/auth/gmail.readonly",)
SERVICE = "Mark-LVI.Communications.Gmail.v1"
TOKEN_KEY = "readonly-account"
TOKEN_URI = "https://oauth2.googleapis.com/token"
MAX_STORED_BYTES = 24 * 1024
_LOCK = threading.RLock()
_NATIVE_BACKENDS = {
    "keyring.backends.Windows.WinVaultKeyring",
    "keyring.backends.macOS.Keyring",
    "keyring.backends.SecretService.Keyring",
    "keyring.backends.kwallet.DBusKeyring",
    "keyring.backends.kwallet.DBusKeyringKWallet4",
}


class MailAuthError(ValueError):
    pass


def secure_backend():
    """Use an allowlisted OS store, including a safe member of a keyring chain."""
    try:
        import keyring
        selected = keyring.get_keyring()
        name = type(selected).__module__ + "." + type(selected).__name__
        candidates = selected.backends if name == "keyring.backends.chainer.ChainerBackend" else [selected]
        for backend in candidates:
            qualified = type(backend).__module__ + "." + type(backend).__name__
            if qualified in _NATIVE_BACKENDS and backend.priority > 0:
                return backend
    except ImportError:
        raise MailAuthError("Install requirements-communications.txt in the same Python environment as Mark first.") from None
    except Exception:
        raise MailAuthError("The operating-system keyring is unavailable or locked. Unlock/configure it and try again; no file fallback is used.") from None
    raise MailAuthError("A supported native OS keyring is required. Plaintext, third-party and null keyring backends are not used.")


def _account(value):
    if (not isinstance(value, str) or not 3 <= len(value) <= 254
            or not re.fullmatch(r"[^\s@<>\x00-\x1f\x7f-\x9f]+@[^\s@<>\x00-\x1f\x7f-\x9f]+", value)):
        raise MailAuthError("Google did not return a usable account address.")
    return value


def _validate_record(value):
    if (not isinstance(value, dict) or set(value) != {"schema_version", "account", "credentials"}
            or type(value["schema_version"]) is not int or value["schema_version"] != 1):
        raise MailAuthError("Stored Gmail authorization is invalid. Connect again with the manual setup tool.")
    _account(value["account"])
    info = value["credentials"]
    if not isinstance(info, dict) or info.get("token_uri") != TOKEN_URI or info.get("scopes") != list(SCOPES):
        raise MailAuthError("Stored Gmail authorization is not this connector's read-only grant. Connect again manually.")
    for key, maximum in (("client_id", 512), ("client_secret", 1024), ("refresh_token", 8192)):
        item = info.get(key)
        if not isinstance(item, str) or not item or len(item) > maximum or any(ord(c) < 32 or ord(c) == 127 for c in item):
            raise MailAuthError("Stored Gmail authorization is incomplete. Connect again with the manual setup tool.")
    if not info["client_id"].endswith(".apps.googleusercontent.com"):
        raise MailAuthError("Stored Gmail client is unsupported. Connect again manually.")
    return value


def read_record():
    try:
        raw = secure_backend().get_password(SERVICE, TOKEN_KEY)
    except MailAuthError:
        raise
    except Exception:
        raise MailAuthError("The Gmail credential could not be read from the OS keyring. Unlock it and try again.") from None
    if raw is None:
        return None
    try:
        if not isinstance(raw, str) or len(raw.encode("utf-8")) > MAX_STORED_BYTES:
            raise ValueError
        return _validate_record(json.loads(raw))
    except MailAuthError:
        raise
    except Exception:
        raise MailAuthError("Stored Gmail authorization is invalid. Connect again with the manual setup tool.") from None


def store_credentials(credentials, account: str):
    """Persist and verify the exact read-only credential; never print its value."""
    try:
        granted = getattr(credentials, "granted_scopes", None)
        if granted is not None and set(granted) != set(SCOPES):
            raise MailAuthError("Google granted a different scope set. Revoke this app's grant and connect with read-only access again.")
        record = {"schema_version": 1, "account": _account(account),
                  "credentials": json.loads(credentials.to_json())}
        _validate_record(record)
        raw = json.dumps(record, ensure_ascii=True)
        if len(raw.encode("utf-8")) > MAX_STORED_BYTES:
            raise MailAuthError("The credential exceeds this connector's storage limit; nothing was saved.")
        backend = secure_backend()
        backend.set_password(SERVICE, TOKEN_KEY, raw)
        if backend.get_password(SERVICE, TOKEN_KEY) != raw:
            raise MailAuthError("The OS keyring did not verify the saved credential. Gmail setup is incomplete.")
    except MailAuthError:
        raise
    except Exception:
        raise MailAuthError("The credential could not be stored in the OS keyring. No token file was created.") from None


def credentials_for_read():
    """Refresh in memory only; never restore a removed/replaced keyring grant.

    The setup CLI is the only credential writer. Once its saved access token
    expires, each plugin request refreshes the original grant in memory. A
    second keyring read catches disconnects/account switches during refresh.
    """
    with _LOCK:
        record = read_record()
        if record is None:
            raise MailAuthError("Gmail is not connected. Run tools/connect_gmail.py connect manually on your own computer.")
        try:
            from google.oauth2.credentials import Credentials
            from google.auth.transport.requests import Request
        except ImportError:
            raise MailAuthError("Install requirements-communications.txt in Mark's Python environment first.") from None
        try:
            credentials = Credentials.from_authorized_user_info(record["credentials"], scopes=list(SCOPES))
            if not credentials.valid:
                request = Request()
                def bounded_request(*args, **kwargs):
                    kwargs["timeout"] = 15
                    return request(*args, **kwargs)
                credentials.refresh(bounded_request)
            if not credentials.valid or not credentials.has_scopes(SCOPES):
                raise MailAuthError("The Gmail authorization is no longer valid. Connect again manually.")
            if read_record() != record:
                raise MailAuthError("The connected Gmail account changed during authorization. Run the read request again for the current account.")
            return record["account"], credentials
        except MailAuthError:
            raise
        except Exception:
            raise MailAuthError("Gmail authorization could not be refreshed. Check the connection or reconnect manually; no login was started.") from None


def gmail_get(credentials, resource: str, parameters=None, *, maximum=2 * 1024 * 1024):
    """Bounded GETs to the fixed authenticated user's profile or messages only."""
    if not re.fullmatch(r"(?:profile|messages(?:/[A-Za-z0-9_-]{1,128})?)", resource):
        raise MailAuthError("Unsupported Gmail read resource.")
    token = getattr(credentials, "token", None)
    if not isinstance(token, str) or not token or len(token) > 16384 or any(ord(c) < 32 or ord(c) == 127 for c in token):
        raise MailAuthError("The Gmail access credential is invalid; reconnect manually.")
    url = "https://gmail.googleapis.com/gmail/v1/users/me/" + resource
    if parameters:
        url += "?" + urlencode(parameters, doseq=True)
    try:
        raw = fetch_bytes(url, allowed_hosts={"gmail.googleapis.com"}, max_bytes=maximum, timeout=15,
                          headers={"Authorization": "Bearer " + token, "Accept": "application/json"})
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict) or "error" in data:
            raise ValueError
        return data
    except Exception:
        raise MailAuthError("Gmail read failed or exceeded the response limit. Check authorization, connectivity and the selected message; no mailbox changes were made.") from None


def disconnect():
    """Remove this connector's local keyring entry; no remote revocation request."""
    backend = secure_backend()
    try:
        if backend.get_password(SERVICE, TOKEN_KEY) is not None:
            backend.delete_password(SERVICE, TOKEN_KEY)
        if backend.get_password(SERVICE, TOKEN_KEY) is not None:
            raise MailAuthError("The OS keyring entry could not be removed.")
    except MailAuthError:
        raise
    except Exception:
        raise MailAuthError("The OS keyring entry could not be removed. No remote account changes were requested.") from None
