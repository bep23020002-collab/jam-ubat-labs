"""Hands the page's calendar file back to the phone from a web address, for iPhones.

The page builds the alarms (.ics) itself. Android and computers save it straight from the page. On an iPhone a file
made in the page goes to the Files app instead of Calendar, and Chrome on an iPhone downloads a file by fetching
its address a second time (a plain GET, seen in the trial's request log on 15 Dec). So on an iPhone the page posts
the file here (start), and gets a short-lived address back (303) that serves the same file to any GET (serve).

The file travels inside that address, sealed with a key made from the server's secret: request logs show only
scrambled text, not the medicine names, and nobody can make an address that serves their own content. Nothing is
stored on the server and no AI is called. Addresses work for 15 minutes.

Sealing uses only the standard library: HMAC-SHA256 as the keystream (counter mode) and as the tag, with separate
keys (encrypt, then authenticate).
"""

import base64
import hashlib
import hmac
import os
import struct
import time
import zlib
from urllib.parse import parse_qs

MAX_BYTES = 200_000   # a 30-day clock with every medicine is a few kilobytes
MINUTES = 15
FILENAME = "jam-ubat-alarms.ics"
PREFIX = "/api/calendar/"
TEXT = "text/plain; charset=utf-8"


def _keys(secret):
    root = hmac.new(secret.encode("utf-8"), b"jamubat calendar address v1", hashlib.sha256).digest()
    return (hmac.new(root, b"encrypt", hashlib.sha256).digest(), hmac.new(root, b"authenticate", hashlib.sha256).digest())


def _xor(key, nonce, data):
    stream = bytearray()
    counter = 0
    while len(stream) < len(data):
        stream += hmac.new(key, nonce + struct.pack(">I", counter), hashlib.sha256).digest()
        counter += 1
    return bytes(a ^ b for a, b in zip(data, stream))


def seal(ics, secret, now=None):
    enc, mac = _keys(secret)
    nonce = os.urandom(16)
    plain = struct.pack(">Q", int(time.time() if now is None else now)) + zlib.compress(ics, 9)
    cipher = _xor(enc, nonce, plain)
    tag = hmac.new(mac, nonce + cipher, hashlib.sha256).digest()[:16]
    return base64.urlsafe_b64encode(nonce + cipher + tag).decode("ascii").rstrip("=")


def unseal(token, secret, now=None):
    """The calendar file, or None if the address was changed, made elsewhere, or is older than MINUTES."""
    try:
        raw = base64.urlsafe_b64decode(token + "=" * (-len(token) % 4))
    except (ValueError, TypeError):
        return None
    if len(raw) < 16 + 8 + 16:
        return None
    nonce, cipher, tag = raw[:16], raw[16:-16], raw[-16:]
    enc, mac = _keys(secret)
    if not hmac.compare_digest(tag, hmac.new(mac, nonce + cipher, hashlib.sha256).digest()[:16]):
        return None
    plain = _xor(enc, nonce, cipher)
    age = (time.time() if now is None else now) - struct.unpack(">Q", plain[:8])[0]
    if not 0 <= age <= MINUTES * 60:
        return None
    unzip = zlib.decompressobj()
    try:
        ics = unzip.decompress(plain[8:], MAX_BYTES)
    except zlib.error:
        return None
    return None if unzip.unconsumed_tail else ics


def _calendar_text(body):
    """The ics field of a form post, with CRLF line ends, or None if it isn't a calendar file."""
    try:
        fields = parse_qs(body.decode("ascii"), keep_blank_values=True)
    except UnicodeDecodeError:
        return None
    text = (fields.get("ics") or [""])[0]
    lines = text.replace("\r\n", "\n").replace("\r", "\n").strip("\n").split("\n")
    if lines[0] != "BEGIN:VCALENDAR" or lines[-1] != "END:VCALENDAR":
        return None
    return ("\r\n".join(lines) + "\r\n").encode("utf-8")


def start(body, secret, base=PREFIX):
    """POST /api/calendar (form: ics=...). Returns (status, content type, bytes, extra headers): 303 to the address.
    base: where the addresses live, ending in "/" (here /api/calendar/; on AWS /prod/calendar/)."""
    if len(body) > MAX_BYTES:
        return 413, TEXT, b"Calendar file too large.", []
    ics = _calendar_text(body)
    if ics is None:
        return 400, TEXT, b"Not a calendar file.", []
    return 303, TEXT, b"", [("Location", f"{base}{seal(ics, secret)}/{FILENAME}"), ("Cache-Control", "no-store")]


def serve(path, secret):
    """GET /api/calendar/<sealed>/jam-ubat-alarms.ics: the calendar file. No cookie needed: the address is the key."""
    return serve_token(path[len(PREFIX):].split("/")[0], secret)


def serve_token(token, secret):
    """The calendar file for one sealed address (token = the part after the base)."""
    ics = unseal(token, secret) if 0 < len(token or "") < 40_000 else None
    if ics is None:
        return 410, TEXT, ("This alarm link has expired. Go back to Jam Ubat and tap the alarm button again.\n"
                           "Pautan ini sudah tamat. Kembali ke Jam Ubat dan tekan butang peringatan sekali lagi.\n"
                           "这个链接已过期，请回到 Jam Ubat 再按一次闹钟按钮。\n").encode("utf-8"), []
    return 200, "text/calendar; charset=utf-8", ics, [
        ("Content-Disposition", f'inline; filename="{FILENAME}"'), ("Cache-Control", "no-store"),
        ("X-Content-Type-Options", "nosniff")]
