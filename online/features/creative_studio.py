"""Confirmed, bounded cloud image/video generation with durable job recovery.

Current contract checked against official Gemini docs on 2026-10-22:
  https://ai.google.dev/gemini-api/docs/image-generation
  https://ai.google.dev/gemini-api/docs/omni
  https://ai.google.dev/gemini-api/docs/background-execution
  https://ai.google.dev/static/api/interactions.openapi.json

Media generation intentionally uses a fixed REST endpoint instead of the text
model ladder: retrying/falling back can create a second paid generation. Exactly
one POST follows each approved, previously unseen request. No SDK is imported.
"""
from __future__ import annotations

import os
import base64
import binascii
import hashlib
import http.client
import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib

from core import confirm
from core.outcome import ask, done, failed, untrusted, unverified
from memory.config_manager import get_gemini_key, get_plugin_config
from features import _media_jobs as jobs
from features._lab_common import fetch_bytes, relative_output, save_artifact
from features._workspace import get_workspace_root, resolve_workspace_path

API_ORIGIN = "https://generativelanguage.googleapis.com"
API_BASE = API_ORIGIN + "/v1beta"
IMAGE_MODELS = ("gemini-nano-banana-2.1", "gemini-3.1-flash-lite-image",
                "gemini-3.1-flash-image", "gemini-3-pro-image")
VIDEO_MODEL = "gemini-omni-1.1-flash"
MAX_IMAGE_BYTES = 20 * 1024 * 1024
MAX_VIDEO_BYTES = 64 * 1024 * 1024
# GET interactions can return inline base64 even when URI delivery was requested.
MAX_JSON_BYTES = 90 * 1024 * 1024
MAX_PROMPT_CHARS = 2000
_PROVIDER_ID = re.compile(r"[A-Za-z0-9_-]{1,512}\Z")
_FILE_ID = re.compile(r"[A-Za-z0-9_-]{1,100}\Z")
_POLL_LOCK = threading.RLock()

FEATURE_SETTINGS = {
    "namespace": "creative_studio",
    "title": "Creative studio — Google cloud, paid access required",
    "fields": [
        {"key": "image_model", "label": "Image model", "type": "choice",
         "options": list(IMAGE_MODELS), "default": IMAGE_MODELS[0]},
        {"key": "video_resolution", "label": "Video resolution", "type": "choice",
         "options": ["360p", "720p"], "default": "720p"},
    ],
}
TOOL = {
    "name": "creative_studio",
    "description": (
        "Create one image or one short video using Google's paid Gemini cloud API, "
        "only after the user presses the existing HUD confirmation button. Text prompts "
        "leave this machine and background interactions are stored by Google. Images "
        "use Nano Banana; videos use Gemini Omni (requested duration up to 8 seconds). Returns a durable "
        "job ID; use status later to retrieve/save the PNG or MP4, or jobs to list local "
        "jobs. Never claim generation is complete before a saved path is returned. "
        "Identical requests reuse their journal and are never automatically resubmitted."
    ),
    "brief": "Generate a confirmed cloud image/video, or check/list persisted media jobs.",
    "tier": "extra",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING", "enum": ["image", "video", "status", "jobs"]},
            "prompt": {"type": "STRING", "description": "Full visual prompt, 1–2000 characters; sent to Google only after HUD approval."},
            "aspect_ratio": {"type": "STRING", "enum": ["1:1", "16:9", "9:16"],
                             "description": "Default 1:1 for images, 16:9 for video. Video supports 16:9/9:16."},
            "duration_seconds": {"type": "INTEGER", "description": "Video only: 3–8 seconds, default 8."},
            "job_id": {"type": "STRING", "description": "32-character local job ID; required for status."},
        },
        "required": ["action"],
    },
}


class MediaError(ValueError):
    """A controlled diagnostic that never embeds provider input or credentials."""


class ApiError(MediaError):
    def __init__(self, message: str, *, uncertain: bool = False):
        super().__init__(message)
        self.uncertain = uncertain


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _key() -> str:
    key = get_gemini_key()
    if not isinstance(key, str) or not key.strip():
        raise MediaError("Configure the existing Gemini API key in Mark-LVI first; media also requires model access and billing.")
    if any(c in key for c in "\r\n"):
        raise MediaError("The configured Gemini API key is invalid.")
    return key.strip()


def _api_request(method: str, path: str, *, body: dict | None = None,
                 max_bytes: int = MAX_JSON_BYTES, timeout: int = 30) -> dict:
    """One fixed-host request; no retries, redirects, or secret-bearing errors."""
    if not re.fullmatch(r"/(?:interactions(?:/[A-Za-z0-9_-]{1,512})?|files/[A-Za-z0-9_-]{1,100})", path):
        raise MediaError("Unsupported Gemini API resource.")
    if method not in {"GET", "POST"} or (method == "POST" and path != "/interactions"):
        raise MediaError("Unsupported Gemini API operation.")
    headers = {"x-goog-api-key": _key(), "Accept": "application/json",
               "Content-Type": "application/json", "Accept-Encoding": "identity",
               "Api-Revision": "2026-05-20"}
    data = json.dumps(body, ensure_ascii=False, allow_nan=False).encode("utf-8") if body is not None else None
    request = urllib.request.Request(API_BASE + path, data=data, headers=headers, method=method)
    opener = urllib.request.build_opener(_NoRedirect())
    deadline = time.monotonic() + timeout
    try:
        with opener.open(request, timeout=timeout) as response:
            if response.headers.get("Content-Encoding", "identity").lower() not in ("identity", ""):
                raise ApiError("Unexpected compressed Gemini response.", uncertain=method == "POST")
            size = response.headers.get("Content-Length")
            if size is not None:
                try:
                    declared_size = int(size)
                except (TypeError, ValueError):
                    raise ApiError("Gemini returned an invalid response size.", uncertain=method == "POST") from None
                if declared_size < 0:
                    raise ApiError("Gemini returned an invalid response size.", uncertain=method == "POST")
                if declared_size > max_bytes:
                    raise ApiError("Gemini response exceeds the media size limit.", uncertain=method == "POST")
            chunks, total = [], 0
            while True:
                if time.monotonic() > deadline:
                    raise TimeoutError
                chunk = response.read(min(65_536, max_bytes + 1 - total))
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise ApiError("Gemini response exceeds the media size limit.", uncertain=method == "POST")
                chunks.append(chunk)
            payload = json.loads(b"".join(chunks).decode("utf-8"))
        if not isinstance(payload, dict):
            raise ApiError("Gemini returned an unexpected response shape.", uncertain=method == "POST")
        return payload
    except urllib.error.HTTPError as exc:
        code = exc.code
        exc.close()
        raise ApiError(f"Gemini returned HTTP {code}; check billing, model access, quota and current API availability.",
                       uncertain=method == "POST" and code >= 500) from None
    except (urllib.error.URLError, TimeoutError, OSError, http.client.HTTPException):
        raise ApiError("Gemini could not be reached or the request timed out.", uncertain=method == "POST") from None
    except (UnicodeError, json.JSONDecodeError):
        raise ApiError("Gemini returned invalid JSON.", uncertain=method == "POST") from None


def _file_id(uri: str) -> str:
    """Accept documented Google Files names/URIs, never an arbitrary URL."""
    if not isinstance(uri, str) or len(uri) > 2000:
        raise MediaError("The provider returned an invalid media URI.")
    if uri.startswith("files/"):
        candidate = uri[6:]
    else:
        try:
            parsed = urllib.parse.urlsplit(uri)
        except ValueError:
            raise MediaError("The provider returned an invalid media URI.") from None
        if (parsed.scheme != "https" or parsed.netloc != "generativelanguage.googleapis.com"
                or parsed.fragment or parsed.username or parsed.password):
            raise MediaError("The provider media URI is not on the allowed Google API host.")
        match = re.fullmatch(r"/v1beta/files/([A-Za-z0-9_-]{1,100})(?::download)?", parsed.path)
        if not match or parsed.query not in ("", "alt=media"):
            raise MediaError("The provider returned an unsupported Google Files URI.")
        candidate = match.group(1)
    if not _FILE_ID.fullmatch(candidate):
        raise MediaError("The provider returned an invalid Google Files ID.")
    return candidate


def _download_media(file_id: str, max_bytes: int) -> bytes:
    """First hop uses the key; an allowed storage redirect never receives it."""
    if not _FILE_ID.fullmatch(file_id):
        raise MediaError("Invalid media file ID.")
    url = API_BASE + f"/files/{file_id}:download?alt=media"
    # Disable automatic redirects so the key stays on the API host. A Google
    # Storage redirect uses a fresh request with no credential headers.
    request = urllib.request.Request(url, headers={"x-goog-api-key": _key(), "Accept-Encoding": "identity"})
    opener = urllib.request.build_opener(_NoRedirect())
    deadline = time.monotonic() + 60
    try:
        with opener.open(request, timeout=60) as response:
            if response.headers.get("Content-Encoding", "identity").lower() not in ("", "identity"):
                raise MediaError("Unexpected compressed media response.")
            chunks, size = [], 0
            while True:
                if time.monotonic() > deadline:
                    raise TimeoutError
                chunk = response.read(min(65_536, max_bytes + 1 - size))
                if not chunk:
                    break
                size += len(chunk)
                if size > max_bytes:
                    raise MediaError("Generated media exceeds the download size limit.")
                chunks.append(chunk)
            return b"".join(chunks)
    except urllib.error.HTTPError as exc:
        code = exc.code
        location = exc.headers.get("Location", "")
        exc.close()
        if code in (301, 302, 303, 307, 308):
            return fetch_bytes(location, allowed_hosts={"storage.googleapis.com"},
                               max_bytes=max_bytes, timeout=60)
        raise MediaError(f"Media download returned HTTP {code}; retry status, not generation.") from None
    except (urllib.error.URLError, TimeoutError, OSError, http.client.HTTPException):
        raise MediaError("Media download did not complete; retry status, not generation.") from None


def _media_block(response: dict, kind: str) -> dict:
    blocks = []
    for step in response.get("steps", []):
        if isinstance(step, dict) and step.get("type") == "model_output":
            for block in step.get("content", []):
                if isinstance(block, dict) and block.get("type") == kind:
                    blocks.append(block)
    if not blocks:
        raise MediaError("The completed response contains no requested media; check the provider's content-filter result in AI Studio.")
    if len(blocks) != 1:
        raise MediaError("The provider returned multiple media items; this adapter accepts exactly one.")
    return blocks[0]


def _validate_media(data: bytes, kind: str) -> str:
    """Check container framing, not image/video quality or decoder playback."""
    limit = MAX_IMAGE_BYTES if kind == "image" else MAX_VIDEO_BYTES
    if not data or len(data) > limit:
        raise MediaError("The generated media is empty or exceeds its size limit.")
    if kind == "image":
        if not data.startswith(b"\x89PNG\r\n\x1a\n"):
            raise MediaError("The provider did not return a complete PNG image.")
        offset, seen = 8, set()
        while offset < len(data):
            if offset + 12 > len(data):
                raise MediaError("The PNG image has a truncated chunk.")
            length = int.from_bytes(data[offset:offset + 4], "big")
            tag = data[offset + 4:offset + 8]
            end = offset + 12 + length
            if end > len(data) or zlib.crc32(data[offset + 4:end - 4]) != int.from_bytes(data[end - 4:end], "big"):
                raise MediaError("The PNG image is truncated or has an invalid checksum.")
            if not seen and (tag != b"IHDR" or length != 13):
                raise MediaError("The PNG image has an invalid header.")
            if tag == b"IHDR":
                width = int.from_bytes(data[offset + 8:offset + 12], "big")
                height = int.from_bytes(data[offset + 12:offset + 16], "big")
                if not 0 < width <= 4096 or not 0 < height <= 4096:
                    raise MediaError("The PNG dimensions exceed this adapter's limit.")
            seen.add(tag)
            if tag == b"IEND":
                if length or end != len(data):
                    raise MediaError("The PNG image has an invalid end marker.")
                break
            offset = end
        if not {b"IHDR", b"IDAT", b"IEND"}.issubset(seen):
            raise MediaError("The provider did not return a complete PNG image.")
        return ".png"
    if len(data) < 12 or data[4:8] != b"ftyp":
        raise MediaError("The provider did not return an MP4 file.")
    offset, seen = 0, set()
    while offset < len(data):
        if offset + 8 > len(data):
            raise MediaError("The MP4 file has a truncated box.")
        length = int.from_bytes(data[offset:offset + 4], "big")
        tag, header = data[offset + 4:offset + 8], 8
        if length == 1:
            if offset + 16 > len(data):
                raise MediaError("The MP4 file has a truncated extended box.")
            length, header = int.from_bytes(data[offset + 8:offset + 16], "big"), 16
        elif length == 0:
            length = len(data) - offset
        if length < header or offset + length > len(data):
            raise MediaError("The MP4 file has a truncated or invalid box.")
        seen.add(tag)
        offset += length
    if not {b"ftyp", b"moov", b"mdat"}.issubset(seen):
        raise MediaError("The MP4 file lacks its movie header or media data.")
    return ".mp4"


def _finish(job: dict, response: dict) -> dict:
    state = response.get("status")
    if state in {"in_progress", "queued"}:
        return jobs.update(job["job_id"], state="in_progress")
    if state in {"failed", "cancelled", "requires_action", "incomplete"}:
        # Do not copy arbitrary provider text into durable logs (it may echo
        # sensitive inputs). The provider ID lets the user inspect its details.
        return jobs.update(job["job_id"], state="failed", reason=f"Provider status: {state}.")
    if state != "completed":
        raise MediaError("Gemini returned an unknown interaction status.")
    block = _media_block(response, job["kind"])
    expected = "image/png" if job["kind"] == "image" else "video/mp4"
    if block.get("mime_type") != expected:
        raise MediaError("The provider returned an unexpected media MIME type.")
    limit = MAX_IMAGE_BYTES if job["kind"] == "image" else MAX_VIDEO_BYTES
    if block.get("data"):
        encoded = block["data"]
        if not isinstance(encoded, str) or len(encoded) > ((limit + 2) // 3) * 4:
            raise MediaError("Encoded media exceeds the size limit.")
        try:
            data = base64.b64decode(encoded, validate=True)
        except (ValueError, binascii.Error):
            raise MediaError("The provider returned invalid base64 media.") from None
    elif block.get("uri"):
        file_id = _file_id(block["uri"])
        job = jobs.update(job["job_id"], state="file_processing", file_id=file_id)
        return _finish_file(job)
    else:
        raise MediaError("The provider returned media without bytes or a file URI.")
    suffix = _validate_media(data, job["kind"])
    path = save_artifact("creative", job["kind"] + "-" + job["job_id"][:8], suffix, data)
    return jobs.update(job["job_id"], state="completed", output=relative_output(path),
                       bytes=len(data), sha256=hashlib.sha256(data).hexdigest())


def _finish_file(job: dict) -> dict:
    file_id = job.get("file_id")
    if not isinstance(file_id, str) or not _FILE_ID.fullmatch(file_id):
        raise MediaError("The stored provider file ID is invalid.")
    info = _api_request("GET", "/files/" + file_id, max_bytes=64 * 1024)
    if info.get("state") == "PROCESSING":
        return job
    if info.get("state") != "ACTIVE":
        return jobs.update(job["job_id"], state="failed", reason="The provider media file is unavailable or failed processing.")
    expected = "image/png" if job["kind"] == "image" else "video/mp4"
    if info.get("mimeType", expected) != expected:
        raise MediaError("Google Files reported an unexpected media MIME type.")
    limit = MAX_IMAGE_BYTES if job["kind"] == "image" else MAX_VIDEO_BYTES
    try:
        raw_size = info.get("sizeBytes", 0)
        if isinstance(raw_size, bool) or not isinstance(raw_size, (str, int)):
            raise ValueError
        declared_size = int(raw_size)
    except (ValueError, TypeError, OverflowError):
        raise MediaError("Google Files reported an invalid media size.") from None
    if declared_size < 0:
        raise MediaError("Google Files reported an invalid media size.")
    if declared_size > limit:
        raise MediaError("The generated media exceeds its size limit.")
    data = _download_media(file_id, limit)
    if declared_size and declared_size != len(data):
        raise MediaError("The downloaded media size does not match Google Files metadata; retry status.")
    suffix = _validate_media(data, job["kind"])
    path = save_artifact("creative", job["kind"] + "-" + job["job_id"][:8], suffix, data)
    return jobs.update(job["job_id"], state="completed", output=relative_output(path),
                       bytes=len(data), sha256=hashlib.sha256(data).hexdigest())


def _result(job: dict) -> str:
    jobs.validate(job)
    state, job_id = job.get("state"), job["job_id"]
    public = {key: job[key] for key in ("job_id", "kind", "model", "state", "operation_id", "output", "bytes",
                                      "duration_seconds", "resolution") if key in job}
    if state != "completed" and job.get("reason"):
        public["reason"] = job["reason"]
    if state == "completed":
        path = resolve_workspace_path(job.get("output", ""))
        if path.stat().st_size != job.get("bytes"):
            raise MediaError("The saved media has changed; the original completion cannot be verified.")
        digest, total = hashlib.sha256(), 0
        with path.open("rb") as stream:
            while chunk := stream.read(65_536):
                total += len(chunk)
                if total > job["bytes"]:
                    raise MediaError("The saved media has changed; the original completion cannot be verified.")
                digest.update(chunk)
        if total != job["bytes"] or digest.hexdigest() != job["sha256"]:
            raise MediaError("The saved media checksum has changed; the original completion cannot be verified.")
        header = done("creative_studio", job_id=job_id, saved=True)
    elif state == "failed":
        header = failed("creative_studio", "The media job failed; no successful output is available.", job_id=job_id)
    elif state in {"unknown", "submitting"} and not job.get("operation_id"):
        header = unverified("creative_studio", "Submission outcome is unknown. Check Google AI Studio before making another generation request; this job will not be automatically resubmitted.", job_id=job_id)
    else:
        header = unverified("creative_studio", "The media is not saved yet. Use status with this job ID later; checking status never starts a new generation.", job_id=job_id)
    return header + "\n" + untrusted("creative_job", json.dumps(public, ensure_ascii=False))


def _notify(player, text: str) -> None:
    if player is not None:
        try:
            player.request_say(text)
        except Exception:
            pass  # core.confirm also places the callback result in the HUD log.


def _diagnostic(exc: Exception) -> str:
    # Generic Python parsing, filesystem and helper errors can embed raw input.
    # Only diagnostics authored in this module may enter the durable journal.
    if isinstance(exc, MediaError):
        return str(exc)[:300]
    return "Media retrieval or local saving could not be validated. Check the workspace and use status to retry retrieval; generation was not replayed."


def _submit(job_id: str, request: dict, metadata: dict, workspace: str, player=None) -> str:
    if str(get_workspace_root()) != workspace:
        return failed("creative_studio", "The Workspace folder changed while approval was pending; nothing was submitted.")
    _key()  # Fail before the journal transition if no key is currently configured.
    job, new = jobs.reserve(job_id, metadata)
    if not new:
        return _result(job)
    try:
        response = _api_request("POST", "/interactions", body=request)
        operation_id = response.get("id")
        if not isinstance(operation_id, str) or not _PROVIDER_ID.fullmatch(operation_id):
            raise ApiError("The provider response did not contain a valid interaction ID.", uncertain=True)
        with _POLL_LOCK:
            job = jobs.update(job_id, state="in_progress", operation_id=operation_id)
            job = _finish(job, response)
    except ApiError as exc:
        # A retrieval failure after an accepted POST must remain recoverable.
        state = "retrieval_error" if job.get("operation_id") else ("unknown" if exc.uncertain else "failed")
        job = jobs.update(job_id, state=state, reason=str(exc))
    except (ValueError, OSError, TypeError) as exc:
        # Once an ID is known, status can recover a download/parsing failure
        # without ever replaying the billable POST.
        job = jobs.update(job_id, state="retrieval_error" if job.get("operation_id") else "unknown", reason=_diagnostic(exc))
    result = _result(job)
    _notify(player, result)
    return result


def _status(job_id: str) -> str:
    with _POLL_LOCK:
        job = jobs.load(job_id)
        if job is None:
            raise MediaError("Unknown local media job ID. Use jobs to list jobs for this workspace.")
        if job.get("state") in {"completed", "failed", "unknown", "submitting"}:
            return _result(job)
        operation_id = job.get("operation_id")
        if not isinstance(operation_id, str) or not _PROVIDER_ID.fullmatch(operation_id):
            raise MediaError("The job has no valid provider ID; it was not resubmitted.")
        try:
            if job.get("file_id"):
                job = _finish_file(job)
            else:
                response = _api_request("GET", "/interactions/" + operation_id)
                if response.get("id") != operation_id:
                    raise MediaError("Provider response ID does not match this media job.")
                job = _finish(job, response)
        except (ValueError, OSError, TypeError) as exc:
            job = jobs.update(job_id, state="retrieval_error", reason=_diagnostic(exc))
        return _result(job)


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        if not isinstance(parameters, dict):
            raise MediaError("Tool arguments must be an object.")
        action = parameters.get("action")
        if action == "jobs":
            public = [{key: job[key] for key in ("job_id", "kind", "state", "model", "output") if key in job}
                      for job in jobs.recent()]
            return done("creative_studio", operation="jobs", count=len(public)) + "\n" + untrusted("creative_jobs", json.dumps(public))
        if action == "status":
            return _status(parameters.get("job_id", ""))
        if action not in {"image", "video"}:
            raise MediaError("action must be image, video, status, or jobs.")
        if os.getenv("JARVIS_PAID_MEDIA") != "1":
            return failed("creative_studio", "Paid image and video generation is off in this installation.")
        prompt = parameters.get("prompt")
        if not isinstance(prompt, str) or not 1 <= len(prompt.strip()) <= MAX_PROMPT_CHARS:
            raise MediaError("Provide a visual prompt between 1 and 2000 characters.")
        prompt = prompt.strip()
        aspect = parameters.get("aspect_ratio", "1:1" if action == "image" else "16:9")
        if aspect not in ({"1:1", "16:9", "9:16"} if action == "image" else {"16:9", "9:16"}):
            raise MediaError("Choose a supported aspect ratio: image 1:1/16:9/9:16; video 16:9/9:16.")
        config = get_plugin_config("creative_studio")
        model = config.get("image_model", IMAGE_MODELS[0]) if action == "image" else VIDEO_MODEL
        if action == "image" and model not in IMAGE_MODELS:
            raise MediaError("Select a supported image model in Creative studio settings.")
        response_format = {"type": action, "aspect_ratio": aspect}
        metadata = {"kind": action, "model": model, "aspect_ratio": aspect}
        if action == "image":
            response_format.update(mime_type="image/png", image_size="1K")
            summary = "one PNG image, 1K"
        else:
            duration = parameters.get("duration_seconds", 8)
            if isinstance(duration, bool) or not isinstance(duration, int) or not 3 <= duration <= 8:
                raise MediaError("Video duration_seconds must be an integer from 3 to 8.")
            resolution = config.get("video_resolution", "720p")
            if resolution not in {"360p", "720p"}:
                raise MediaError("Select 360p or 720p in Creative studio settings.")
            response_format.update(duration=f"{duration}s", resolution=resolution, delivery="uri")
            metadata.update(duration_seconds=duration, resolution=resolution)
            summary = f"one MP4 video, requested {duration} seconds, {resolution}"
        request = {"model": model, "input": prompt, "response_format": response_format,
                   "background": True, "store": True, "stream": False}
        job_id = hashlib.sha256(json.dumps(request, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:32]
        workspace = str(get_workspace_root())
        old = jobs.load(job_id)
        if old is not None:
            return _result(old)
        _key()
        if confirm.pending_title():
            return ask("creative_studio", "Please confirm or cancel the existing HUD request before starting this media generation.")
        detail = (f"Google Gemini cloud • {model}\n{summary} • aspect {aspect}\n"
                  "This paid API request may incur charges. The prompt is sent to Google; "
                  "background generation stores the interaction under Google's retention policy.\n"
                  f"Local job: {job_id}\nPrompt:\n{prompt}")
        return confirm.request("creative-" + job_id, "Generate cloud " + action, detail,
                               lambda: _submit(job_id, request, metadata, workspace, player))
    except (ValueError, OSError, TypeError) as exc:
        return failed("creative_studio", "The media request could not be completed.") + "\n" + untrusted("creative_error", str(exc)[:800])


TOOL["handler"] = run
