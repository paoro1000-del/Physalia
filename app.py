"""Start a local-only browser interface for generating decoy assets."""

from __future__ import annotations

import argparse
import base64
import errno
import html
import json
import io
import logging
import math
import os
import re
import secrets
import hashlib
import socket
import stat
import sys
import threading
import time
import zipfile
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path, PurePosixPath

from physalia.generators import GENERATORS, generate
from physalia.ransomware_decoys import create_sparse_file, create_sparse_tar
from physalia.i18n import translate
from physalia.database import public_templates
from physalia.app_logging import configure_logging
from physalia.interactive import VARIANTS as CHALLENGE_VARIANTS, interactive_page

STATIC = Path(__file__).parent / "web"
APP_VERSION = (STATIC.parent / "VERSION").read_text(encoding="utf-8").strip()
LOGGER = logging.getLogger("physalia")
DEVELOPMENT_METHODS = frozenset({
    "directory_maze", "encoding_maze", "stream", "ransomware_tripwire",
})
INTEGRATION_BUNDLE_FILES = (
    "LICENSE", "README.md", "README_en.md", "SECURITY.md",
    "docs/deployment_ja.md", "docs/deployment_en.md", "docs/legal_ja.md", "docs/legal_en.md",
    "docs/deception_evaluation.md",
    "docs/log-review-guide_ja.md", "docs/log-review-guide_en.md",
    "examples/nginx-decoy.conf", "examples/nginx-stream-proxy.conf",
    "examples/nginx-stream-token.conf.example", "examples/decoy_state.py",
    "examples/decoy-contact-sample.jsonl",
    "examples/agent-tool-approval-template.json",
    "examples/evaluate_deception.py", "examples/deception-evaluation-sample.json",
    "scripts/check_study_metadata_schema.py",
    "examples/deception-study-metadata-template.json",
    "examples/deception-study-metadata-template.schema.json",
    "examples/verify_inventory.py",
)
_INTEGRATION_BUNDLE_CACHE = None
_INTEGRATION_BUNDLE_LOCK = threading.Lock()
MAX_INTEGRATION_BUNDLE_BYTES = 64 * 1024 * 1024
# Covers the UI's bounded 30-column schema and up to 820,000 characters of
# canary URL assignments, including UTF-8 and JSON escaping overhead.
MAX_REQUEST = 4 * 1024 * 1024
SESSION_TOKEN = secrets.token_urlsafe(32)
GENERATION_SLOT = threading.BoundedSemaphore(1)
MAX_HTTP_WORKERS = 16
REQUEST_TIMEOUT_SECONDS = 10
REQUEST_HEADER_DEADLINE_SECONDS = 10
REQUEST_BODY_TIMEOUT_SECONDS = 30
REQUEST_BODY_CHUNK_BYTES = 64 * 1024
RESPONSE_WRITE_TIMEOUT_SECONDS = 120
MAX_CANARY_BROWSER_BYTES = 16 * 1024
CANARY_BROWSER_TOKEN_SECONDS = 120
CANARY_LOCATION_TOKEN_SECONDS = 300
MAX_CANARY_LOCATION_BYTES = 2048
CANARY_BROWSER_STRINGS = frozenset({
    "language", "languages", "platform", "vendor", "user_agent", "plugins", "mime_types",
    "do_not_track", "timezone", "screen_orientation",
    "ua_brands", "ua_platform", "ua_architecture", "ua_bitness", "ua_model",
    "ua_platform_version", "ua_full_versions", "ua_form_factors", "connection_type",
    "webgl_vendor", "webgl_renderer", "webgl_version", "gpu_vendor", "gpu_renderer",
})
CANARY_BROWSER_NUMBERS = frozenset({
    "screen_width", "screen_height", "screen_available_width", "screen_available_height",
    "viewport_width", "viewport_height", "color_depth", "pixel_ratio", "timezone_offset",
    "hardware_concurrency", "device_memory", "max_touch_points", "connection_downlink", "connection_rtt",
})
CANARY_BROWSER_BOOLEANS = frozenset({
    "webdriver", "cookies_enabled", "online", "pdf_viewer", "ua_mobile", "ua_wow64",
    "connection_save_data", "touch_capable", "reduced_motion", "dark_mode", "global_privacy_control",
})


def integration_bundle():
    """Build the fixed, secret-free integration bundle once per process."""
    global _INTEGRATION_BUNDLE_CACHE
    if _INTEGRATION_BUNDLE_CACHE is None:
        with _INTEGRATION_BUNDLE_LOCK:
            if _INTEGRATION_BUNDLE_CACHE is None:
                output = io.BytesIO()
                with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
                    root = STATIC.parent.resolve(strict=True)
                    total_size = 0
                    for name in INTEGRATION_BUNDLE_FILES:
                        relative = PurePosixPath(name)
                        if relative.is_absolute() or not relative.parts or any(
                                part in ("", ".", "..") for part in relative.parts):
                            raise ValueError("Invalid integration bundle path")
                        candidate = root
                        for part in relative.parts:
                            candidate = candidate / part
                            if candidate.is_symlink():
                                raise ValueError("Integration bundle files cannot be symbolic links")
                        resolved = candidate.resolve(strict=True)
                        if not resolved.is_relative_to(root):
                            raise ValueError("Integration bundle path escapes the project directory")
                        metadata = resolved.stat()
                        if not stat.S_ISREG(metadata.st_mode):
                            raise ValueError("Integration bundle entries must be regular files")
                        total_size += metadata.st_size
                        if total_size > MAX_INTEGRATION_BUNDLE_BYTES:
                            raise ValueError("Integration bundle exceeds its size limit")
                        archive.writestr(name, resolved.read_bytes())
                bundle = output.getvalue()
                if len(bundle) > MAX_INTEGRATION_BUNDLE_BYTES:
                    raise ValueError("Integration bundle exceeds its size limit")
                _INTEGRATION_BUNDLE_CACHE = bundle
    return _INTEGRATION_BUNDLE_CACHE


def canary_homepage_bundle():
    """Build the small standalone homepage kit without project secrets."""
    entries = (
        ("README_ja.md", "web/canary_homepage_readme_ja.md"),
        ("README_en.md", "web/canary_homepage_readme_en.md"),
        ("server.py", "web/canary_homepage_server.py"),
        ("site/index.html", "web/canary_homepage_index.html"),
        ("site/canary.js", "web/canary_homepage_client.js"),
        ("site/style.css", "web/canary_homepage_style.css"),
    )
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for archive_name, source_name in entries:
            source = (STATIC.parent / source_name).resolve(strict=True)
            if not source.is_relative_to(STATIC.parent.resolve(strict=True)) or not source.is_file():
                raise ValueError("Invalid canary kit entry")
            archive.writestr(archive_name, source.read_bytes())
    return output.getvalue()

def _reject_json_constant(language):
    raise ValueError(translate("invalid_input", language))


def _parse_finite_json_float(value, language):
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(translate("invalid_input", language))
    return number


def render_quickstart(content: bytes, language: str) -> bytes:
    """Render the bundled quick-start Markdown without adding a dependency."""
    language = language if language in ("ja", "en") else "ja"
    detailed_guide = f"/guide/{language}"
    markdown = content.decode("utf-8")
    title_match = re.search(r"(?m)^#\s+(.+?)\s*$", markdown)

    def inline(text):
        parts, position = [], 0
        pattern = re.compile(
            r"`([^`]+)`|\*\*([^*]+)\*\*|"
            r"\[([^\]]+)\]\((https?://[^)\s]+|/guide/(?:ja|en)|/quickstart/(?:ja|en))\)"
        )
        for match in pattern.finditer(text):
            parts.append(html.escape(text[position:match.start()]))
            if match.group(1) is not None:
                value = match.group(1)
                if value == detailed_guide:
                    parts.append(f'<a href="{detailed_guide}">{html.escape(value)}</a>')
                else:
                    parts.append(f"<code>{html.escape(value)}</code>")
            elif match.group(2) is not None:
                parts.append(f"<strong>{html.escape(match.group(2))}</strong>")
            else:
                label, href = match.group(3), match.group(4)
                escaped_href = html.escape(href, quote=True)
                external = href.startswith(("https://", "http://"))
                target = ' target="_blank" rel="noopener noreferrer"' if external else ""
                parts.append(f'<a href="{escaped_href}"{target}>{html.escape(label)}</a>')
            position = match.end()
        parts.append(html.escape(text[position:]))
        return "".join(parts)

    lines = markdown.splitlines()
    blocks = []
    heading = re.compile(r"^(#{1,3})\s+(.+?)\s*#*\s*$")
    list_marker = re.compile(r"^(\s*)([-+*]|\d+[.)])\s+(.+)$")
    table_rule = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?\s*$")

    def cells(line):
        value = line.strip().strip("|")
        return [cell.strip() for cell in value.split("|")]

    index = 0
    while index < len(lines):
        line = lines[index].strip()
        if not line:
            index += 1
            continue

        if line.startswith("```"):
            language_hint = line[3:].strip().lower()
            index += 1
            code_lines = []
            while index < len(lines) and not lines[index].strip().startswith("```"):
                code_lines.append(lines[index])
                index += 1
            if index < len(lines):
                index += 1
            language_class = f' class="language-{html.escape(language_hint, quote=True)}"' if re.fullmatch(r"[a-z0-9_-]+", language_hint) else ""
            blocks.append(f"<pre><code{language_class}>{html.escape(chr(10).join(code_lines))}</code></pre>")
            continue

        heading_match = heading.match(line)
        if heading_match:
            level = len(heading_match.group(1))
            blocks.append(f"<h{level}>{inline(heading_match.group(2))}</h{level}>")
            index += 1
            continue

        if index + 1 < len(lines) and "|" in lines[index] and table_rule.match(lines[index + 1]):
            header_cells = cells(lines[index])
            index += 2
            row_html = []
            while index < len(lines) and lines[index].strip() and "|" in lines[index]:
                row_cells = cells(lines[index])
                row_cells += [""] * max(0, len(header_cells) - len(row_cells))
                row_html.append("<tr>" + "".join(f"<td>{inline(cell)}</td>" for cell in row_cells[:len(header_cells)]) + "</tr>")
                index += 1
            head_html = "<thead><tr>" + "".join(f"<th scope=\"col\">{inline(cell)}</th>" for cell in header_cells) + "</tr></thead>"
            blocks.append('<div class="guide-table-wrap"><table class="guide-table">' + head_html + "<tbody>" + "".join(row_html) + "</tbody></table></div>")
            continue

        marker = list_marker.match(lines[index])
        if marker:
            base_indent = len(marker.group(1).expandtabs(4))
            ordered = marker.group(2)[0].isdigit()
            items = []
            while index < len(lines):
                current = list_marker.match(lines[index])
                if not current or len(current.group(1).expandtabs(4)) != base_indent or current.group(2)[0].isdigit() != ordered:
                    break
                items.append(current.group(3).strip())
                index += 1
            tag = "ol" if ordered else "ul"
            blocks.append(f"<{tag}>" + "".join(f"<li>{inline(item)}</li>" for item in items) + f"</{tag}>")
            continue

        paragraph = [line]
        index += 1
        while index < len(lines) and lines[index].strip():
            next_line = lines[index].strip()
            if (heading.match(next_line) or next_line.startswith("```") or
                    list_marker.match(lines[index]) or
                    (index + 1 < len(lines) and "|" in lines[index] and table_rule.match(lines[index + 1]))):
                break
            paragraph.append(next_line)
            index += 1
        blocks.append("<p>" + inline(" ".join(paragraph)) + "</p>")
    title = title_match.group(1).strip() if title_match else ("Quick start" if language == "en" else "はじめに")
    page = f'''<!doctype html>
<html lang="{language}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="no-referrer"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'none'; style-src 'unsafe-inline'; object-src 'none'; base-uri 'none'; form-action 'none">
<title>{html.escape(title)}</title><style>*{{box-sizing:border-box}}body{{margin:0;background:#f3f6fa;color:#233247;font:16px/1.7 system-ui,-apple-system,"Segoe UI",sans-serif}}main{{max-width:900px;margin:32px auto;padding:32px;background:white;border:1px solid #dfe7eb;border-radius:10px}}h1{{margin-top:0;font-size:28px;line-height:1.35}}h2{{margin:34px 0 12px;font-size:21px;line-height:1.4;color:#214e4c;border-bottom:1px solid #e4ecec;padding-bottom:7px}}h3{{margin:26px 0 9px;font-size:17px;line-height:1.4;color:#214e4c}}p{{margin:12px 0 16px}}ul,ol{{margin:10px 0 18px;padding-left:28px}}li{{padding:3px 0 4px}}li+li{{margin-top:3px}}code{{padding:2px 5px;background:#f0f4f6;border-radius:4px;font-size:.92em;overflow-wrap:anywhere}}pre{{margin:14px 0;padding:14px 16px;overflow:auto;border-radius:7px;background:#f3f6f8;line-height:1.55}}pre code{{padding:0;background:transparent;white-space:pre}}a{{color:#126653}}a:focus-visible{{outline:3px solid #397ca7;outline-offset:3px}}.guide-table-wrap{{margin:14px 0 20px;overflow-x:auto}}.guide-table{{width:100%;border-collapse:collapse;font-size:14px;line-height:1.55}}.guide-table th,.guide-table td{{border:1px solid #dfe7eb;padding:9px 11px;text-align:left;vertical-align:top}}.guide-table th{{background:#edf4f5;color:#214e4c}}.guide-table td:first-child{{white-space:nowrap}}@media(max-width:820px){{main{{margin:12px;padding:20px;border-radius:0}}.guide-table td:first-child{{white-space:normal}}}}@media(max-width:600px){{main{{padding:17px}}body{{font-size:15px}}}}
</style></head><body><main>{''.join(blocks)}</main></body></html>'''
    return page.encode("utf-8")


class LocalThreadingHTTPServer(ThreadingHTTPServer):
    """Bound local client threads and slow-request resource use."""

    daemon_threads = True
    allow_reuse_address = False

    def __init__(self, server_address, handler):
        self.preview_methods = False
        self.worker_slots = threading.BoundedSemaphore(MAX_HTTP_WORKERS)
        self.canary_lock = threading.Lock()
        self.default_canary_token = secrets.token_urlsafe(32)
        self.canary_tokens = {
            self.default_canary_token: hashlib.sha256(
                self.default_canary_token.encode("ascii")).hexdigest()[:12]
        }
        self.canary_events = []
        self.canary_browser_tokens = {}
        self.canary_location_tokens = {}
        self.next_canary_event = 1
        super().__init__(server_address, handler)

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def handle_error(self, request, client_address):
        # Do not record request paths or peer addresses; they may contain tokens.
        error_type = sys.exc_info()[0]
        LOGGER.error("http_handler_error error_type=%s",
                     error_type.__name__ if error_type else "UnknownError")
        LOGGER.debug("http_handler_traceback", exc_info=True)

    def get_request(self):
        connection, address = super().get_request()
        # Covers slow headers and request bodies. This is an inactivity timeout,
        # not a limit on how long a normal response may take to finish.
        connection.settimeout(REQUEST_TIMEOUT_SECONDS)
        return connection, address

    def process_request(self, request, client_address):
        if not self.worker_slots.acquire(blocking=False):
            LOGGER.warning("http_worker_rejected reason=capacity_limit active_limit=%d", MAX_HTTP_WORKERS)
            request.close()
            return
        try:
            LOGGER.debug("http_worker_slot_acquired")
            super().process_request(request, client_address)
        except Exception:
            self.worker_slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.worker_slots.release()
            LOGGER.debug("http_worker_slot_released")


def default_sparse_destination():
    """Return the existing per-user Downloads folder, falling back to home."""
    try:
        home = Path.home().resolve(strict=True)
    except (OSError, RuntimeError):
        return ""
    downloads = home / "Downloads"
    if os.name == "nt":
        # Resolve the Windows known folder so localized or redirected Downloads
        # locations are honored instead of assuming USERPROFILE\Downloads.
        try:
            import ctypes
            from ctypes import wintypes

            class GUID(ctypes.Structure):
                _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD),
                            ("Data3", wintypes.WORD), ("Data4", ctypes.c_ubyte * 8)]

            downloads_id = GUID(0x374DE290, 0x123F, 0x4565,
                                (ctypes.c_ubyte * 8)(0x91, 0x64, 0x39, 0xC4, 0x92, 0x5E, 0x46, 0x7B))
            known_path = wintypes.LPWSTR()
            shell32 = ctypes.WinDLL("shell32", use_last_error=True)
            get_known_folder = shell32.SHGetKnownFolderPath
            get_known_folder.argtypes = [ctypes.POINTER(GUID), wintypes.DWORD, wintypes.HANDLE,
                                         ctypes.POINTER(wintypes.LPWSTR)]
            get_known_folder.restype = ctypes.c_long
            if get_known_folder(ctypes.byref(downloads_id), 0, None, ctypes.byref(known_path)) == 0:
                try:
                    downloads = Path(known_path.value)
                finally:
                    ctypes.WinDLL("ole32").CoTaskMemFree(ctypes.cast(known_path, ctypes.c_void_p))
        except (AttributeError, OSError, TypeError, ValueError):
            pass
    try:
        if downloads.is_dir():
            return str(downloads.resolve(strict=True))
        return str(home)
    except OSError:
        return str(home)


class Handler(BaseHTTPRequestHandler):
    server_version = "Physalia"
    sys_version = ""

    def _log_entry(self, handler_name):
        self.request_id = secrets.token_hex(8)
        self._request_started_at = time.monotonic()
        path = self.path.partition("?")[0]
        if re.fullmatch(r"/canary/[A-Za-z0-9_-]{32,64}", path):
            route = "canary_contact"
        elif path == "/api/generate":
            route = "api_generate"
        elif path == "/api/defaults":
            route = "api_defaults"
        elif path == "/api/database-templates":
            route = "api_database_templates"
        elif path == "/api/local-canary-browser":
            route = "api_canary_browser"
        elif path == "/api/local-canary-location":
            route = "api_canary_location"
        elif path == "/canary-client.js":
            route = "canary_client"
        elif path.startswith("/api/"):
            route = "api_other"
        elif path == "/":
            route = "home"
        elif path.startswith("/images/"):
            route = "image_asset"
        elif path.startswith("/guide"):
            route = "guide"
        elif path.startswith("/quickstart/"):
            route = "quickstart"
        elif path.startswith("/log-guide/"):
            route = "log_guide"
        elif path.startswith("/legal/"):
            route = "legal_guide"
        elif path in ("/favicon.ico", "/app.js", "/app.css"):
            route = "static_content"
        else:
            route = "other"
        self._request_route = route
        self._response_error = False
        LOGGER.debug("request_started id=%s method=%s route=%s handler=%s",
                     self.request_id, self.command, route, handler_name)
        LOGGER.debug("request_classified id=%s method=%s route=%s", self.request_id,
                     self.command, route)

    def __getattr__(self, name):
        # Record custom HTTP methods on the canary path as contacts too.
        path = self.__dict__.get("path", "").partition("?")[0]
        if name.startswith("do_") and re.fullmatch(r"/canary/[A-Za-z0-9_-]{32,64}", path):
            return self._other_canary_request
        raise AttributeError(name)

    def log_message(self, format, *args):
        # URLs and request bodies can contain sensitive token material.
        return

    def handle(self):
        # The socket timeout limits inactivity between bytes. Also bound the
        # complete request-line/header phase so a slow client cannot occupy a
        # worker indefinitely by dripping bytes before the body deadline starts.
        self._start_header_deadline()
        try:
            super().handle()
        except (OSError, socket.timeout):
            request_id = getattr(self, "request_id", "unclassified")
            if request_id != "unclassified":
                LOGGER.info("request_interrupted id=%s method=%s route=%s elapsed_ms=%d error_type=%s",
                            request_id, self.command, self._request_route,
                            max(0, round((time.monotonic() - self._request_started_at) * 1000)),
                            type(sys.exc_info()[1]).__name__)
            LOGGER.debug("request_connection_ended id=%s reason=transport_error",
                         request_id, exc_info=True)
            self.close_connection = True
        except Exception as exc:
            request_id = getattr(self, "request_id", "unclassified")
            LOGGER.error("request_failed id=%s method=%s route=%s elapsed_ms=%d error_type=%s",
                         request_id, getattr(self, "command", "unparsed"),
                         getattr(self, "_request_route", "unparsed"),
                         max(0, round((time.monotonic() - self._request_started_at) * 1000)),
                         type(exc).__name__)
            LOGGER.debug("request_failure_traceback id=%s", request_id, exc_info=True)
            self.close_connection = True
        finally:
            self._header_deadline_timer.cancel()

    def _start_header_deadline(self):
        # Reset per-request correlation fields before a keep-alive connection
        # begins reading the next request.
        self.request_id = "unclassified"
        self._request_route = "unparsed"
        self._request_started_at = time.monotonic()
        self._response_error = False
        self._request_headers_complete = False
        self._header_deadline_timer = threading.Timer(
            REQUEST_HEADER_DEADLINE_SECONDS, self._abort_incomplete_headers)
        self._header_deadline_timer.daemon = True
        self._header_deadline_timer.start()

    def _abort_incomplete_headers(self):
        if not self._request_headers_complete:
            try:
                self.connection.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def handle_one_request(self):
        # The base implementation reads the request line before parse_request.
        # Start each persistent-connection deadline before that read as well.
        if self._request_headers_complete:
            self._start_header_deadline()
        return super().handle_one_request()

    def parse_request(self):
        parsed = super().parse_request()
        self._request_headers_complete = True
        self._header_deadline_timer.cancel()
        return parsed

    def _headers(self, status: int, mime: str, body: bytes, csp: str | None = None,
                 permissions_policy: str | None = None):
        # Request parsing uses a short timeout to bound slow clients. Give
        # finite artifact responses a longer write window so large downloads
        # are not cut off by the request-header timeout.
        self.connection.settimeout(RESPONSE_WRITE_TIMEOUT_SECONDS)
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Cross-Origin-Opener-Policy", "same-origin")
        self.send_header("Permissions-Policy", permissions_policy or "camera=(), microphone=(), geolocation=(), payment=(), usb=()")
        self.send_header("Content-Security-Policy", csp or "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
        if self.close_connection:
            self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)
        LOGGER.debug("response_sent id=%s status=%d mime=%s bytes=%d",
                     getattr(self, "request_id", "unclassified"), status, mime, len(body))
        self._log_request_completed(status, len(body))

    def _log_request_completed(self, status, response_bytes):
        if self.request_id == "unclassified":
            return
        elapsed_ms = max(0, round((time.monotonic() - self._request_started_at) * 1000))
        outcome = "error" if self._response_error or status >= 400 else "ok"
        LOGGER.info("request_completed id=%s method=%s route=%s status=%d response_bytes=%d elapsed_ms=%d outcome=%s",
                    self.request_id, self.command, self._request_route, status, response_bytes, elapsed_ms, outcome)

    def _json(self, status: int, payload: dict):
        body = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
        self._response_error = isinstance(payload.get("error"), str)
        LOGGER.debug("json_response id=%s status=%d bytes=%d error=%s",
                     getattr(self, "request_id", "unclassified"), status, len(body),
                     isinstance(payload.get("error"), str))
        self._headers(status, "application/json; charset=utf-8", body)

    def _single_header(self, name):
        values = self.headers.get_all(name, [])
        return values[0] if len(values) == 1 else None

    def _read_body(self, size):
        LOGGER.debug("request_body_read_started id=%s expected_bytes=%d",
                     getattr(self, "request_id", "unclassified"), size)
        deadline = time.monotonic() + REQUEST_BODY_TIMEOUT_SECONDS
        body = bytearray()
        while len(body) < size:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError
            self.connection.settimeout(remaining)
            chunk = self.rfile.read1(min(REQUEST_BODY_CHUNK_BYTES, size - len(body)))
            if not chunk:
                break
            body.extend(chunk)
        self.connection.settimeout(REQUEST_TIMEOUT_SECONDS)
        LOGGER.debug("request_body_read_finished id=%s received_bytes=%d",
                     getattr(self, "request_id", "unclassified"), len(body))
        return body

    @staticmethod
    def _unique_json_object(pairs, language):
        result = {}
        normalized_keys = set()
        for key, value in pairs:
            normalized = key.casefold()
            if normalized in normalized_keys:
                raise ValueError(translate("invalid_input", language))
            result[key] = value
            normalized_keys.add(normalized)
        return result

    def _local_canaries_authorized(self, value):
        candidates = []
        def collect(item):
            if isinstance(item, dict):
                for key, child in item.items():
                    if key == "canary_url" and isinstance(child, str):
                        candidates.append(child)
                    elif key == "canary_urls" and isinstance(child, list):
                        candidates.extend(url for url in child if isinstance(url, str))
                    collect(child)
            elif isinstance(item, list):
                for child in item:
                    collect(child)
        collect(value)
        with self.server.canary_lock:
            known_tokens = set(self.server.canary_tokens)
        for url in candidates:
            if not url.startswith("http://127.0.0.1:"):
                continue
            match = re.fullmatch(
                rf"http://127\.0\.0\.1:{self.server.server_port}/canary/([A-Za-z0-9_-]{{32,64}})", url)
            if not match or match.group(1) not in known_tokens:
                return False
        return True

    def _valid_host(self):
        return self._single_header("Host") == f"127.0.0.1:{self.server.server_port}"

    def _language(self):
        language = self.headers.get("X-ADG-Language", "ja")
        return language if language in ("ja", "en") else "ja"

    def _record_canary_contact(self, token, method):
        # Record only bounded request metadata. Never retain the URL, query,
        # cookies, authorization, request body or referrer.
        header_names = {
            "user_agent": "User-Agent", "accept_language": "Accept-Language",
            "accept": "Accept", "accept_encoding": "Accept-Encoding",
            "client_hints_ua": "Sec-CH-UA", "client_hints_platform": "Sec-CH-UA-Platform",
            "client_hints_mobile": "Sec-CH-UA-Mobile", "client_hints_arch": "Sec-CH-UA-Arch",
            "client_hints_bitness": "Sec-CH-UA-Bitness", "client_hints_model": "Sec-CH-UA-Model",
            "client_hints_platform_version": "Sec-CH-UA-Platform-Version",
            "client_hints_full_version": "Sec-CH-UA-Full-Version-List", "fetch_site": "Sec-Fetch-Site",
            "fetch_mode": "Sec-Fetch-Mode", "fetch_dest": "Sec-Fetch-Dest",
        }
        environment = {"source_ip": self.client_address[0], "http_version": self.request_version}
        for key, header_name in header_names.items():
            values = self.headers.get_all(header_name, [])
            if values:
                value = ", ".join(part[:512] for part in values[:4])[:512]
                environment[key] = "".join(ch if ch.isprintable() else " " for ch in value)
        with self.server.canary_lock:
            canary_id = self.server.canary_tokens.get(token)
            if canary_id is None:
                return None
            method = "".join(ch if ch.isprintable() else " " for ch in method[:32])
            event = {"event_id": self.server.next_canary_event, "canary_id": canary_id,
                     "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                     "method": method, "environment": environment, "browser_environment": None,
                     "location": None}
            self.server.next_canary_event += 1
            self.server.canary_events.append(event)
            nonce = secrets.token_urlsafe(24) if method == "GET" else None
            location_nonce = secrets.token_urlsafe(24) if method == "GET" else None
            if nonce:
                self.server.canary_browser_tokens[event["event_id"]] = (nonce, time.monotonic())
                self.server.canary_location_tokens[event["event_id"]] = (location_nonce, time.monotonic(), 0)
            if len(self.server.canary_events) > 500:
                old = self.server.canary_events.pop(0)
                self.server.canary_browser_tokens.pop(old["event_id"], None)
                self.server.canary_location_tokens.pop(old["event_id"], None)
        return event, nonce, location_nonce

    def do_GET(self):
        self._log_entry("do_GET")
        language = self._language()
        if not self._valid_host():
            LOGGER.warning("request_rejected id=%s reason=invalid_host_header", self.request_id)
            return self._json(403, {"error": translate("forbidden_host", language)})
        token_match = re.fullmatch(r"/canary/([A-Za-z0-9_-]{32,64})", self.path.partition("?")[0])
        if token_match:
            recorded = self._record_canary_contact(token_match.group(1), "GET")
            if recorded is None:
                LOGGER.info("canary_contact_rejected id=%s reason=unknown_token", self.request_id)
                return self._json(404, {"error": translate("not_found", language)})
            event, nonce, location_nonce = recorded
            LOGGER.info("canary_contact_recorded request_id=%s event_id=%d method=GET",
                        self.request_id, event["event_id"])
            title = "ローカルカナリアへの接触を記録しました" if language == "ja" else "Local canary contact recorded"
            notice = ("このページはセキュリティ調査のため、ブラウザーが提供する環境情報と、許可された場合の位置情報を記録します。" if language == "ja"
                      else "For security investigation, this page records browser-provided environment information and, if permitted, your location.")
            location_button = "位置情報を送信" if language == "ja" else "Send location"
            body = (f'<!doctype html><html lang="{language}"><head><meta charset="utf-8">'
                    f'<meta name="viewport" content="width=device-width,initial-scale=1">'
                    f'<title>{html.escape(title)}</title><script defer src="/canary-client.js" '
                    f'data-event-id="{event["event_id"]}" data-nonce="{html.escape(nonce, quote=True)}" '
                    f'data-location-nonce="{html.escape(location_nonce, quote=True)}"></script>'
                    f'</head><body><main><h1>{html.escape(title)}</h1><p>{html.escape(event["time"])} '
                    f'· #{event["event_id"]}</p><p>{html.escape(notice)}</p>'
                    f'<p><button id="canary-location-request" type="button" hidden>{html.escape(location_button)}</button>'
                    f'<span id="canary-location-status" role="status"></span></p><p><a href="/">Physalia</a></p>'
                    f'</main></body></html>').encode("utf-8")
            return self._headers(200, "text/html; charset=utf-8", body,
                                 csp="default-src 'none'; script-src 'self'; connect-src 'self'; style-src 'unsafe-inline'; base-uri 'none'; frame-ancestors 'none'",
                                 permissions_policy="camera=(), microphone=(), geolocation=(self), payment=(), usb=()")
        preview = re.fullmatch(r"/challenge-preview/(ja|en)/([a-z_]{1,24})/([123])/([0-9]|1[0-2])", self.path)
        if preview and preview[2] in CHALLENGE_VARIANTS:
            page, policy = interactive_page({"variant": preview[2], "level": int(preview[3]),
                                       "rounds": int(preview[4])}, preview[1], preview=True)
            # The document adds its own script hash. Keep this preview in an
            # opaque origin, without forms, network requests or parent access.
            return self._headers(200, "text/html; charset=utf-8", page, csp=policy)
        if self.path == "/api/local-canary-events":
            session_token = self._single_header("X-ADG-Token") or ""
            if not session_token.isascii() or not secrets.compare_digest(session_token, SESSION_TOKEN):
                return self._json(403, {"error": translate("forbidden", language)})
            with self.server.canary_lock:
                events = [dict(event) for event in reversed(self.server.canary_events)]
            return self._json(200, {"events": events})
        if self.path == "/api/defaults":
            session_token = self._single_header("X-ADG-Token") or ""
            if not session_token.isascii() or not secrets.compare_digest(session_token, SESSION_TOKEN):
                return self._json(403, {"error": translate("forbidden", language)})
            return self._json(200, {"sparse_destination": default_sparse_destination()})
        if self.path == "/api/database-templates":
            return self._json(200, {"templates": public_templates(language)})
        if self.path == "/license":
            content = (STATIC.parent / "LICENSE").read_bytes()
            return self._headers(200, "text/plain; charset=utf-8", content)
        if self.path in ("/guide", "/guide/en", "/guide/ja"):
            suffix = "en" if self.path.endswith("/en") else "ja"
            content = (STATIC.parent / "docs" / f"deployment_{suffix}.md").read_bytes()
            return self._headers(200, "text/plain; charset=utf-8", content)
        if self.path in ("/quickstart/en", "/quickstart/ja"):
            suffix = "en" if self.path.endswith("/en") else "ja"
            content = (STATIC.parent / "docs" / f"quickstart_{suffix}.md").read_bytes()
            return self._headers(
                200, "text/html; charset=utf-8", render_quickstart(content, suffix),
                csp="default-src 'none'; script-src 'none'; style-src 'unsafe-inline'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'",
            )
        if self.path in ("/log-guide/en", "/log-guide/ja"):
            suffix = "en" if self.path.endswith("/en") else "ja"
            content = (STATIC.parent / "docs" / f"log-review-guide_{suffix}.md").read_bytes()
            return self._headers(
                200, "text/html; charset=utf-8", render_quickstart(content, suffix),
                csp="default-src 'none'; script-src 'none'; style-src 'unsafe-inline'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'",
            )
        if self.path in ("/legal/en", "/legal/ja"):
            suffix = "en" if self.path.endswith("/en") else "ja"
            content = (STATIC.parent / "docs" / f"legal_{suffix}.md").read_bytes()
            return self._headers(200, "text/plain; charset=utf-8", content)
        if self.path == "/integration-kit.zip":
            return self._headers(200, "application/zip", integration_bundle())
        if self.path == "/canary-homepage-kit.zip":
            return self._headers(200, "application/zip", canary_homepage_bundle())
        image_match = re.fullmatch(r"/images/(00-0001_Main\.jpg|01-000[1-9]_[a-z0-9_]+_(?:ja|en)\.jpg|01-001[0-3]_[a-z0-9_]+_(?:ja|en)\.jpg)", self.path)
        if image_match:
            image_path = STATIC.parent / "images" / image_match.group(1)
            if image_path.is_file():
                return self._headers(200, "image/jpeg", image_path.read_bytes())
        files = {"/": ("index.html", "text/html; charset=utf-8"),
                 "/app.js": ("app.js", "text/javascript; charset=utf-8"),
                 "/canary-client.js": ("canary-client.js", "text/javascript; charset=utf-8"),
                 "/json_utils.js": ("json_utils.js", "text/javascript; charset=utf-8"),
                 "/style.css": ("style.css", "text/css; charset=utf-8"),
                 }
        if self.path not in files:
            return self._json(404, {"error": translate("not_found", language)})
        name, mime = files[self.path]
        content = (STATIC / name).read_bytes()
        if name == "index.html":
            content = content.replace(b"__SESSION_TOKEN__", SESSION_TOKEN.encode("ascii"))
            content = content.replace(b"__PREVIEW_METHODS__", b"enabled" if self.server.preview_methods else b"disabled")
            local_canary_url = f"http://127.0.0.1:{self.server.server_port}/canary/{self.server.default_canary_token}"
            content = content.replace(b"__LOCAL_CANARY_URL__", local_canary_url.encode("ascii"))
            content = content.replace(b"__MAX_GENERATION_REQUEST_BYTES__", str(MAX_REQUEST).encode("ascii"))
            content = content.replace(b"__APP_VERSION__", html.escape(APP_VERSION).encode("utf-8"))
        # Generated HTML previews open as same-origin blob: documents and
        # inherit this page's CSP. Permit their self-contained inline styles
        # while keeping script execution restricted to the app's own files.
        app_csp = ("default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                   "connect-src 'self'; img-src 'self'; object-src 'none'; base-uri 'none'; "
                   "frame-ancestors 'none'; form-action 'self'") if name == "index.html" else None
        self._headers(200, mime, content, csp=app_csp)

    def do_HEAD(self):
        self._log_entry("do_HEAD")
        # Link scanners sometimes probe with HEAD. Record it as a contact too.
        language = self._language()
        if not self._valid_host():
            return self._json(403, {"error": translate("forbidden_host", language)})
        match = re.fullmatch(r"/canary/([A-Za-z0-9_-]{32,64})", self.path.partition("?")[0])
        if not match:
            return self._json(404, {"error": translate("not_found", language)})
        event = self._record_canary_contact(match.group(1), "HEAD")
        if event is None:
            return self._json(404, {"error": translate("not_found", language)})
        self.send_response(200)
        self.send_header("Content-Length", "0")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self._log_request_completed(200, 0)

    def _other_canary_request(self):
        self._log_entry("canary_other_method")
        # A client may send a request body; do not read or keep it, and do not
        # reuse the connection with unread bytes.
        self.close_connection = True
        language = self._language()
        if not self._valid_host():
            return self._json(403, {"error": translate("forbidden_host", language)})
        match = re.fullmatch(r"/canary/([A-Za-z0-9_-]{32,64})", self.path.partition("?")[0])
        if not match or self._record_canary_contact(match.group(1), self.command) is None:
            return self._json(404, {"error": translate("not_found", language)})
        return self._headers(200, "text/plain; charset=utf-8", b"OK\n")

    do_PUT = _other_canary_request
    do_PATCH = _other_canary_request
    do_DELETE = _other_canary_request
    do_OPTIONS = _other_canary_request
    do_TRACE = _other_canary_request

    def _receive_canary_browser(self):
        language = self._language()
        origin = f"http://127.0.0.1:{self.server.server_port}"
        if not self._valid_host() or self._single_header("Origin") != origin:
            return self._json(403, {"error": translate("forbidden", language)})
        content_types = self.headers.get_all("Content-Type", [])
        charset = self.headers.get_content_charset()
        if (len(content_types) != 1 or self.headers.get_content_type() != "application/json"
                or (charset is not None and charset.casefold() not in ("utf-8", "utf8"))):
            return self._json(415, {"error": translate("json_required", language)})
        try:
            lengths = self.headers.get_all("Content-Length", [])
            if self.headers.get_all("Transfer-Encoding") or len(lengths) != 1:
                raise ValueError()
            length = lengths[0]
            if not length.isascii() or not length.isdecimal() or not 0 < int(length) <= MAX_CANARY_BROWSER_BYTES:
                raise ValueError()
            raw = self._read_body(int(length))
            if len(raw) != int(length):
                raise ValueError()
            data = json.loads(raw.decode("utf-8"),
                              object_pairs_hook=lambda pairs: self._unique_json_object(pairs, language),
                              parse_constant=lambda value: _reject_json_constant(language),
                              parse_float=lambda value: _parse_finite_json_float(value, language))
            if not isinstance(data, dict) or set(data) != {"event_id", "nonce", "environment"}:
                raise ValueError()
            event_id, nonce, fields = data["event_id"], data["nonce"], data["environment"]
            if (type(event_id) is not int or event_id < 1 or not isinstance(nonce, str)
                    or not re.fullmatch(r"[A-Za-z0-9_-]{32}", nonce) or not isinstance(fields, dict)):
                raise ValueError()
            allowed = CANARY_BROWSER_STRINGS | CANARY_BROWSER_NUMBERS | CANARY_BROWSER_BOOLEANS
            if not set(fields).issubset(allowed):
                raise ValueError()
            environment = {}
            for key, value in fields.items():
                if key in CANARY_BROWSER_STRINGS:
                    if not isinstance(value, str) or len(value) > 512:
                        raise ValueError()
                    environment[key] = "".join(ch if ch.isprintable() else " " for ch in value)
                elif key in CANARY_BROWSER_NUMBERS:
                    if type(value) not in (int, float) or not math.isfinite(value) or abs(value) > 10000000:
                        raise ValueError()
                    environment[key] = value
                elif type(value) is bool:
                    environment[key] = value
                else:
                    raise ValueError()
            failure = None
            with self.server.canary_lock:
                pending = self.server.canary_browser_tokens.get(event_id)
                if (pending is None or time.monotonic() - pending[1] > CANARY_BROWSER_TOKEN_SECONDS
                        or not secrets.compare_digest(nonce, pending[0])):
                    failure = (403, "forbidden")
                else:
                    event = next((item for item in self.server.canary_events if item["event_id"] == event_id), None)
                    if event is None:
                        failure = (404, "not_found")
                    else:
                        event["browser_environment"] = environment
                        del self.server.canary_browser_tokens[event_id]
            if failure:
                return self._json(failure[0], {"error": translate(failure[1], language)})
            return self._json(200, {"ok": True})
        except TimeoutError:
            return self._json(408, {"error": translate("request_timeout", language)})
        except (ValueError, UnicodeDecodeError, json.JSONDecodeError, RecursionError, OverflowError):
            return self._json(400, {"error": translate("invalid_input", language)})

    def _receive_canary_location(self):
        language = self._language()
        origin = f"http://127.0.0.1:{self.server.server_port}"
        if not self._valid_host() or self._single_header("Origin") != origin:
            return self._json(403, {"error": translate("forbidden", language)})
        content_types = self.headers.get_all("Content-Type", [])
        charset = self.headers.get_content_charset()
        if (len(content_types) != 1 or self.headers.get_content_type() != "application/json"
                or (charset is not None and charset.casefold() not in ("utf-8", "utf8"))):
            return self._json(415, {"error": translate("json_required", language)})
        try:
            lengths = self.headers.get_all("Content-Length", [])
            if self.headers.get_all("Transfer-Encoding") or len(lengths) != 1:
                raise ValueError()
            length = lengths[0]
            if not length.isascii() or not length.isdecimal() or not 0 < int(length) <= MAX_CANARY_LOCATION_BYTES:
                raise ValueError()
            raw = self._read_body(int(length))
            if len(raw) != int(length):
                raise ValueError()
            data = json.loads(raw.decode("utf-8"),
                              object_pairs_hook=lambda pairs: self._unique_json_object(pairs, language),
                              parse_constant=lambda value: _reject_json_constant(language),
                              parse_float=lambda value: _parse_finite_json_float(value, language))
            if not isinstance(data, dict) or set(data) != {"event_id", "nonce", "status", "position"}:
                raise ValueError()
            event_id, nonce, status, position = data["event_id"], data["nonce"], data["status"], data["position"]
            if (type(event_id) is not int or event_id < 1 or not isinstance(nonce, str)
                    or not re.fullmatch(r"[A-Za-z0-9_-]{32}", nonce)
                    or not isinstance(status, str) or status not in {"granted", "denied", "unavailable", "timeout", "unsupported"}
                    or not isinstance(position, dict)):
                raise ValueError()
            limits = {"latitude": (-90, 90), "longitude": (-180, 180), "accuracy": (0, 40000000),
                      "altitude": (-12000, 10000000), "altitude_accuracy": (0, 10000000),
                      "heading": (0, 360), "speed": (0, 100000), "timestamp": (0, 1000000000000000)}
            if not set(position).issubset(limits):
                raise ValueError()
            if status == "granted":
                if not {"latitude", "longitude", "accuracy", "timestamp"}.issubset(position):
                    raise ValueError()
            elif position:
                raise ValueError()
            for key, value in position.items():
                minimum, maximum = limits[key]
                if type(value) not in (int, float) or not math.isfinite(value) or not minimum <= value <= maximum:
                    raise ValueError()
            failure = None
            with self.server.canary_lock:
                pending = self.server.canary_location_tokens.get(event_id)
                if (pending is None or time.monotonic() - pending[1] > CANARY_LOCATION_TOKEN_SECONDS
                        or not secrets.compare_digest(nonce, pending[0])):
                    failure = (403, "forbidden")
                else:
                    event = next((item for item in self.server.canary_events if item["event_id"] == event_id), None)
                    if event is None:
                        failure = (404, "not_found")
                    else:
                        event["location"] = {"status": status, **position}
                        if status == "granted" or pending[2] >= 3:
                            del self.server.canary_location_tokens[event_id]
                        else:
                            self.server.canary_location_tokens[event_id] = (pending[0], pending[1], pending[2] + 1)
            if failure:
                return self._json(failure[0], {"error": translate(failure[1], language)})
            return self._json(200, {"ok": True})
        except TimeoutError:
            return self._json(408, {"error": translate("request_timeout", language)})
        except (ValueError, UnicodeDecodeError, json.JSONDecodeError, RecursionError, OverflowError):
            return self._json(400, {"error": translate("invalid_input", language)})

    def do_POST(self):
        self._log_entry("do_POST")
        # Some validation failures happen before the request body is consumed.
        # Never reuse that HTTP/1.1 connection and parse leftover body bytes as
        # a second request.
        self.close_connection = True
        if self.path == "/api/local-canary-browser":
            return self._receive_canary_browser()
        if self.path == "/api/local-canary-location":
            return self._receive_canary_location()
        if re.fullmatch(r"/canary/([A-Za-z0-9_-]{32,64})", self.path.partition("?")[0]):
            return self._other_canary_request()
        language = self._language()
        origin = f"http://127.0.0.1:{self.server.server_port}"
        session_token = self._single_header("X-ADG-Token") or ""
        token_valid = session_token.isascii() and secrets.compare_digest(session_token, SESSION_TOKEN)
        if (not self._valid_host() or self._single_header("Origin") != origin
                or not token_valid):
            LOGGER.warning("generation_request_rejected id=%s reason=origin_or_session_validation",
                           getattr(self, "request_id", "unclassified"))
            return self._json(403, {"error": translate("forbidden", language)})
        if self.path != "/api/generate":
            return self._json(404, {"error": translate("not_found", language)})
        content_types = self.headers.get_all("Content-Type", [])
        charset = self.headers.get_content_charset()
        if (len(content_types) != 1 or self.headers.get_content_type() != "application/json"
                or (charset is not None and charset.casefold() not in ("utf-8", "utf8"))):
            return self._json(415, {"error": translate("json_required", language)})
        try:
            lengths = self.headers.get_all("Content-Length", [])
            if self.headers.get_all("Transfer-Encoding") or len(lengths) != 1:
                raise ValueError(translate("invalid_input", language))
            raw_length = lengths[0]
            if not raw_length.isascii() or not raw_length.isdecimal():
                raise ValueError(translate("invalid_input", language))
            size = int(raw_length)
            if not 0 < size <= MAX_REQUEST:
                raise ValueError(translate("request_size", language))
            body = self._read_body(size)
            if len(body) != size:
                raise ValueError(translate("invalid_input", language))
            # JSON exchanged by the browser UI is UTF-8. Decode explicitly
            # instead of allowing json.loads(bytes) to auto-detect UTF-16/32,
            # which can make different clients interpret the same request
            # under different encodings.
            data = json.loads(body.decode("utf-8"), object_pairs_hook=lambda pairs: self._unique_json_object(pairs, language),
                              parse_constant=lambda _value: _reject_json_constant(language),
                              parse_float=lambda value: _parse_finite_json_float(value, language))
            if not isinstance(data, dict):
                raise ValueError(translate("invalid_input", language))
            kind = data.get("kind")
            settings = data.get("settings")
            if not self.server.preview_methods and isinstance(kind, str) and kind in DEVELOPMENT_METHODS:
                raise ValueError(translate("method_in_development", language))
            LOGGER.debug("generation_payload_parsed id=%s kind=%s setting_count=%d has_destination=%s",
                         self.request_id, kind if isinstance(kind, str) and kind in GENERATORS else "invalid",
                         len(settings) if isinstance(settings, dict) else -1,
                         isinstance(data.get("destination"), str))
            if not self._local_canaries_authorized(data.get("settings")):
                LOGGER.warning("generation_request_rejected id=%s reason=unregistered_local_canary",
                               self.request_id)
                raise ValueError(translate("invalid_url", language))
            if not GENERATION_SLOT.acquire(blocking=False):
                LOGGER.warning("generation_request_rejected id=%s reason=generation_slot_busy", self.request_id)
                return self._json(429, {"error": translate("generation_in_progress", language)})
            try:
                started = time.monotonic()
                LOGGER.info("generation_started id=%s kind=%s", self.request_id,
                            kind if isinstance(kind, str) and kind in GENERATORS else "invalid")
                asset = generate(data.get("kind"), data.get("settings"), language)
                def encode(item):
                    return {"name": item.name, "mime": item.mime, "role": item.role,
                            "content": base64.b64encode(item.content).decode("ascii")}
                if asset.summary.get("kind") == "sparse_decoy":
                    sparse_mode = data.get("sparse_mode", "direct")
                    if sparse_mode not in ("direct", "tar"):
                        raise ValueError("Invalid sparse output mode")
                    if sparse_mode == "tar":
                        archive = create_sparse_tar(asset.name, asset.summary["size_bytes"], asset.content)
                        response = {"name": asset.name + ".tar", "mime": "application/x-tar",
                                    "role": "deployment", "content": base64.b64encode(archive).decode("ascii"),
                                    "companions": [encode(item) for item in asset.companions],
                                    "summary": {**asset.summary, "deployment_format": "pax_sparse_1.0"}}
                        LOGGER.info("sparse_tar_created id=%s logical_bytes=%d archive_bytes=%d format=pax_sparse_1.0",
                                    self.request_id, asset.summary["size_bytes"], len(archive))
                        LOGGER.info("generation_ready id=%s kind=%s primary_content_bytes=%d logical_gib=%.3f companions=%d generation_elapsed_ms=%d",
                                    self.request_id, kind, len(archive), asset.summary["size_gib"],
                                    len(asset.companions), max(0, round((time.monotonic() - started) * 1000)))
                        self._json(200, response)
                        return
                    destination = data.get("destination")
                    if (not isinstance(destination, str) or not destination.strip()
                            or len(destination) > 4096 or any(ord(c) < 32 for c in destination)):
                        raise ValueError("Specify an existing absolute destination directory" if language == "en"
                                         else "\u5b58\u5728\u3059\u308b\u4fdd\u5b58\u5148\u30d5\u30a9\u30eb\u30c0\u30fc\u3092\u7d76\u5bfe\u30d1\u30b9\u3067\u6307\u5b9a\u3057\u3066\u304f\u3060\u3055\u3044\u3002")
                    try:
                        saved_path = create_sparse_file(destination.strip(), asset.name,
                                                        asset.summary["size_bytes"], asset.content)
                    except (OSError, ValueError) as exc:
                        LOGGER.info("sparse_creation_failed error_type=%s", type(exc).__name__)
                        raise ValueError("Could not create a sparse file. Check the destination, permissions, and filesystem support; existing files are not overwritten." if language == "en" else "\u30b9\u30d1\u30fc\u30b9\u30d5\u30a1\u30a4\u30eb\u3092\u4f5c\u6210\u3067\u304d\u307e\u305b\u3093\u3002\u4fdd\u5b58\u5148\u3001\u66f8\u304d\u8fbc\u307f\u6a29\u9650\u3001\u5bfe\u5fdc\u30d5\u30a1\u30a4\u30eb\u30b7\u30b9\u30c6\u30e0\u3092\u78ba\u8a8d\u3057\u3066\u304f\u3060\u3055\u3044\u3002\u65e2\u5b58\u30d5\u30a1\u30a4\u30eb\u306f\u4e0a\u66f8\u304d\u3057\u307e\u305b\u3093\u3002") from exc
                    LOGGER.info("sparse_created requested_gib=%d actual_gib=%.3f logical_bytes=%d extension=%s",
                                asset.summary["requested_size_gib"], asset.summary["size_gib"],
                                asset.summary["size_bytes"], asset.summary["extension"])
                    response = {"name": asset.name, "mime": asset.mime, "role": asset.role,
                                "savedPath": saved_path,
                                "companions": [encode(item) for item in asset.companions],
                                "summary": asset.summary}
                else:
                    response = {**encode(asset),
                                "companions": [encode(item) for item in asset.companions],
                                "summary": asset.summary}
                LOGGER.info("generation_ready id=%s kind=%s primary_content_bytes=%d logical_gib=%s companions=%d generation_elapsed_ms=%d",
                            self.request_id, kind, len(asset.content),
                            asset.summary.get("size_gib", "not_applicable"), len(asset.companions),
                            max(0, round((time.monotonic() - started) * 1000)))
                # Keep the generation slot until the encoded response is sent;
                # otherwise another large artifact can multiply peak memory.
                self._json(200, response)
            finally:
                GENERATION_SLOT.release()
                LOGGER.debug("generation_slot_released id=%s", self.request_id)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            # The client may close while a large artifact response is being
            # written. Do not attempt to send a second error response.
            self.close_connection = True
            LOGGER.info("generation_response_interrupted id=%s reason=client_disconnected",
                        getattr(self, "request_id", "unclassified"))
        except (UnicodeDecodeError, json.JSONDecodeError, RecursionError):
            LOGGER.warning("generation_request_rejected id=%s reason=invalid_json",
                           getattr(self, "request_id", "unclassified"))
            self._json(400, {"error": translate("invalid_input", language)})
        except TimeoutError:
            LOGGER.warning("generation_request_rejected id=%s reason=request_timeout",
                           getattr(self, "request_id", "unclassified"))
            self._json(408, {"error": translate("request_timeout", language)})
        except ValueError as exc:
            LOGGER.warning("generation_rejected id=%s error_type=%s",
                           getattr(self, "request_id", "unclassified"), type(exc).__name__)
            LOGGER.debug("generation_rejection_detail id=%s",
                         getattr(self, "request_id", "unclassified"))
            self._json(400, {"error": str(exc)})
        except Exception:
            error_type = sys.exc_info()[0]
            LOGGER.error("generation_failed id=%s error_type=%s",
                         getattr(self, "request_id", "unclassified"),
                         error_type.__name__ if error_type else "UnknownError")
            LOGGER.debug("generation_failure_traceback id=%s",
                         getattr(self, "request_id", "unclassified"), exc_info=True)
            self._json(500, {"error": translate("generation_failed", language)})


def data_directory():
    if not getattr(sys, "frozen", False):
        return STATIC.parent
    directory = Path(os.environ["LOCALAPPDATA"]) / "Physalia"
    directory.mkdir(parents=True, exist_ok=True)
    try:
        with (directory / "app_config.json").open("x", encoding="utf-8") as config:
            json.dump({"port": 8765, "log_level": "INFO"}, config, indent=2)
    except FileExistsError:
        pass
    return directory


def main():
    language_parser = argparse.ArgumentParser(add_help=False)
    language_parser.add_argument("--lang", choices=("ja", "en"), default="ja")
    language = language_parser.parse_known_args()[0].lang
    parser = argparse.ArgumentParser(description=translate("server_description", language), parents=[language_parser])
    parser.add_argument("--port", type=int, default=None)
    parser.add_argument("--preview-methods", action="store_true",
                        help="隔離評価用に開発中の4対策を有効にします。" if language == "ja"
                        else "Enable four preview methods for isolated evaluation.")
    parser.add_argument("--open", action=argparse.BooleanOptionalAction,
                        default=getattr(sys, "frozen", False), help=translate("open_help", language))
    args = parser.parse_args()
    directory = data_directory()
    config_path = directory / "app_config.json"
    try:
        app_config = json.loads(config_path.read_text(encoding="utf-8"))
        if not isinstance(app_config, dict):
            raise ValueError("configuration root must be an object")
    except FileNotFoundError:
        app_config = {}
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        parser.error(f"Invalid app_config.json ({type(exc).__name__}).")
    configured_port = app_config.get("port", 8765)
    if (isinstance(configured_port, bool) or not isinstance(configured_port, int)
            or not 0 <= configured_port <= 65535):
        parser.error("app_config.json port must be an integer between 0 and 65535.")
    port = configured_port if args.port is None else args.port
    if not 0 <= port <= 65535:
        parser.error(translate("port_error", language))
    configure_logging(config_path, directory / "logs")
    try:
        server = LocalThreadingHTTPServer(("127.0.0.1", port), Handler)
        server.preview_methods = args.preview_methods
    except OSError as exc:
        LOGGER.error("server_bind_failed host=%s port=%s error_type=%s errno=%s",
                     "127.0.0.1", port, type(exc).__name__, exc.errno)
        if exc.errno == errno.EADDRINUSE:
            parser.exit(1, translate("port_in_use", language, port=port) + "\n")
        raise
    url = f"http://127.0.0.1:{server.server_port}/"
    LOGGER.info("app_started port=%s", server.server_port)
    print(translate("server_started", language, url=url), flush=True)
    if args.open:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        LOGGER.info("app_stopped")


if __name__ == "__main__":
    if getattr(sys, "frozen", False) and len(sys.argv) == 1:
        try:
            main()
        except (OSError, SystemExit) as error:
            if isinstance(error, OSError):
                print(error, file=sys.stderr)
            print(r"設定 / Settings: %LOCALAPPDATA%\Physalia\app_config.json")
            if sys.stdin.isatty():
                input("Enter で閉じる / Press Enter to close")
            raise SystemExit(1) from error
    else:
        main()
