"""Official WhatsApp click-to-chat handoff; never reads chats or sends messages."""
from __future__ import annotations

import json
import re
from urllib.parse import quote
import webbrowser

from core.outcome import done, failed, untrusted, unverified
from features._communication_drafts import DraftStore, text_argument

TOOL = {
    "name": "whatsapp_connect",
    "description": (
        "Prepare, inspect or open an official WhatsApp click-to-chat draft for a supplied "
        "international phone number. The user reviews the recipient and presses Send in WhatsApp. "
        "This tool never sends, reads chats, verifies delivery, logs in, resolves contact names, "
        "or checks whether a number has WhatsApp. Use prepare with phone and message, then open "
        "with the returned draft_id. Drafts expire after 15 minutes and are lost on restart. "
        "Opening sends the number and encoded draft to wa.me and the user's browser/app. "
        "Use this handoff when manual sending is desired; the older send_message action is a separate workflow."
    ),
    "brief": "Prepare a WhatsApp draft and open it for the user to send manually.",
    "tier": "extra",
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "enum": ["status", "prepare", "draft", "open", "discard"]},
        "phone": {"type": "STRING", "description": "Full international number, '+' followed by 7–15 ASCII digits; include country code, no spaces or punctuation. No country is inferred."},
        "message": {"type": "STRING", "description": "Exact prefilled message; 1–1000 characters and at most 2000 UTF-8 bytes. Nothing is sent automatically."},
        "draft_id": {"type": "STRING", "description": "Exact draft_id returned by prepare; required for draft/open/discard."},
    }, "required": ["action"]},
}

_DRAFTS = DraftStore("whatsapp")
_SCOPE = ("Official click-to-chat handoff only. Number format is checked, but account ownership, "
          "WhatsApp registration, the open chat and delivery are not verified. Review the recipient "
          "and message in WhatsApp, then press Send yourself. This plugin does not use the Business Cloud API.")


def _link(draft):
    return "https://wa.me/" + draft["phone"][1:] + "?text=" + quote(draft["message"], safe="")


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        if not isinstance(parameters, dict):
            raise ValueError("Provide a WhatsApp connector action as an object.")
        action = parameters.get("action")
        fields = {"status": {"action"}, "prepare": {"action", "phone", "message"},
                  "draft": {"action", "draft_id"}, "open": {"action", "draft_id"},
                  "discard": {"action", "draft_id"}}
        if not isinstance(action, str) or action not in fields or set(parameters) != fields[action]:
            raise ValueError("Use status, prepare(phone, message), draft/open/discard(draft_id), with only those fields.")
        if action == "status":
            payload = {"mode": "official_click_to_chat", "account_connection_verified": False,
                       "active_local_drafts": _DRAFTS.count(), "can_read_chats": False, "can_send": False}
        elif action == "prepare":
            phone = parameters["phone"]
            if not isinstance(phone, str) or not re.fullmatch(r"\+[1-9][0-9]{6,14}", phone):
                raise ValueError("Provide '+' followed by 7–15 digits including the country code, with no spaces or punctuation.")
            message = text_argument(parameters["message"], "Message", 1000, multiline=True)
            if len(message.encode("utf-8")) > 2000:
                raise ValueError("The message exceeds this handoff's 2000-byte limit; shorten it.")
            payload = _DRAFTS.create({"phone": phone, "message": message})
        else:
            payload = _DRAFTS.get(parameters["draft_id"])
            if action == "discard":
                _DRAFTS.discard(parameters["draft_id"])
                payload = {"draft_id": parameters["draft_id"], "discarded": True}
            elif action == "open":
                try:
                    opened = webbrowser.open(_link(payload), new=2)
                except Exception:
                    raise ValueError("The default browser could not be asked to open WhatsApp. No message was sent.") from None
                if not opened:
                    raise ValueError("The default browser did not accept the handoff. No message was sent.")
                payload.update({"browser_handoff_requested": True, "sent": False, "scope": _SCOPE})
                return unverified("whatsapp_connect", "Browser handoff was requested; the chat was not inspected and no message was sent by this tool.",
                                  operation="open") + "\n" + untrusted("whatsapp_draft", json.dumps(payload, ensure_ascii=False))
        payload.update({"sent": False, "scope": _SCOPE})
        return done("whatsapp_connect", operation=action) + "\n" + untrusted("whatsapp_draft", json.dumps(payload, ensure_ascii=False))
    except (ValueError, TypeError, OSError, RuntimeError) as exc:
        return failed("whatsapp_connect", str(exc)[:500])


TOOL["handler"] = run
