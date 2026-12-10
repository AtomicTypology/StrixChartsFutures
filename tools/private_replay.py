"""Single-user private replay server. Put it behind HTTPS for remote use."""
import argparse
import base64
import gzip
import io
import hashlib
import hmac
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import secrets
import time
from urllib.parse import parse_qs, urlsplit
from urllib.request import HTTPRedirectHandler, build_opener

LOGIN = b"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Rook replay sign in</title><h1>Rook replay</h1>
<form method="post" action="/login">
<label>Access key <input name="key" type="password" required autocomplete="current-password"></label>
<button>Sign in</button></form></html>"""
COOKIE = "rook_replay"
MAX_AGE = 3600
MAX_REPLAY_BYTES = 25 * 1024 * 1024


def create_handler(replay, access_key, secure):
    secret = secrets.token_bytes(32)
    cookie_flags = "; Path=/; HttpOnly; SameSite=Strict" + ("; Secure" if secure else "")

    def signature(value):
        return hmac.digest(secret, value.encode("ascii"), "sha256").hex()

    class Handler(BaseHTTPRequestHandler):
        def authenticated(self):
            for cookie in self.headers.get("Cookie", "").split(";"):
                name, _, value = cookie.strip().partition("=")
                if name != COOKIE:
                    continue
                expiry, _, digest = value.partition(".")
                return (expiry.isascii() and expiry.isdigit() and len(expiry) == 10
                        and digest.isascii() and len(digest) == 64
                        and int(expiry) > time.time()
                        and hmac.compare_digest(digest, signature(expiry)))
            return False

        def reply(self, code, body=b"", *, redirect=None, cookie=None, html=False):
            self.send_response(code)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Type", "text/html; charset=utf-8" if html else "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy",
                             "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'")
            if redirect:
                self.send_header("Location", redirect)
            if cookie:
                self.send_header("Set-Cookie", cookie)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def do_GET(self):
            if self.path == "/healthz":
                self.reply(200, b"ok")
            elif self.path == "/login":
                self.reply(200, LOGIN, html=True)
            elif self.path == "/":
                if self.authenticated():
                    self.reply(200, replay, html=True)
                else:
                    self.reply(303, redirect="/login")
            else:
                self.reply(404, b"Not found")

        do_HEAD = do_GET

        def do_POST(self):
            if self.path == "/logout":
                self.reply(303, redirect="/login", cookie=f"{COOKIE}=; Max-Age=0{cookie_flags}")
                return
            if self.path != "/login":
                self.reply(404, b"Not found")
                return
            length = self.headers.get("Content-Length", "")
            if not length.isascii() or not length.isdigit() or len(length) > 4 or int(length) > 1024:
                self.reply(400, b"Invalid form")
                return
            try:
                form = parse_qs(self.rfile.read(int(length)).decode("utf-8"), max_num_fields=4)
            except (UnicodeError, ValueError):
                self.reply(400, b"Invalid form")
                return
            key = form.get("key", [""])[0].encode("utf-8")
            if not hmac.compare_digest(key, access_key):
                self.reply(403, b"Access denied")
                return
            expiry = str(int(time.time()) + MAX_AGE)
            self.reply(303, redirect="/",
                       cookie=f"{COOKIE}={expiry}.{signature(expiry)}; Max-Age={MAX_AGE}{cookie_flags}")

    return Handler


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def load_replay(path, url, expected_hash):
    if path is not None:
        return path.read_bytes()
    chunks = sorted(key for key in os.environ if key.startswith("ROOK_REPLAY_PART_"))
    if chunks:
        if chunks != [f"ROOK_REPLAY_PART_{i:03d}" for i in range(len(chunks))] or not expected_hash:
            raise ValueError("Private replay parts or SHA-256 are incomplete")
        try:
            compressed = base64.b64decode("".join(os.environ[key] for key in chunks), validate=True)
            with gzip.GzipFile(fileobj=io.BytesIO(compressed)) as stream:
                replay = stream.read(MAX_REPLAY_BYTES + 1)
        except (OSError, EOFError, ValueError):
            raise ValueError("Private replay parts could not be decoded") from None
        return verify_replay(replay, expected_hash)
    if not url or urlsplit(url).scheme != "https" or not expected_hash:
        raise ValueError("Configure an HTTPS ROOK_REPLAY_URL and ROOK_REPLAY_SHA256")
    try:
        with build_opener(NoRedirect()).open(url, timeout=45) as response:
            replay = response.read(MAX_REPLAY_BYTES + 1)
    except (OSError, ValueError):
        raise ValueError("Private replay download failed. Check the URL and its expiration.") from None
    return verify_replay(replay, expected_hash)


def verify_replay(replay, expected_hash):
    if not replay or len(replay) > MAX_REPLAY_BYTES:
        raise ValueError("Private replay is empty or exceeds 25 MiB")
    if not hmac.compare_digest(hashlib.sha256(replay).hexdigest(), expected_hash.lower()):
        raise ValueError("Private replay failed its SHA-256 check")
    return replay


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("replay", type=Path, nargs="?")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=os.environ.get("PORT", "8080"))
    parser.add_argument("--localhost-http", action="store_true", help="Allow a non-Secure cookie for loopback testing")
    args = parser.parse_args()
    access_key = os.environ.get("ROOK_REPLAY_ACCESS_KEY", "").encode()
    if len(access_key) < 24:
        parser.error("ROOK_REPLAY_ACCESS_KEY must contain at least 24 bytes of a generated access key")
    if args.localhost_http and args.host != "127.0.0.1":
        parser.error("--localhost-http requires loopback binding")
    try:
        replay = load_replay(args.replay, os.environ.get("ROOK_REPLAY_URL"), os.environ.get("ROOK_REPLAY_SHA256"))
    except ValueError as error:
        parser.error(str(error))
    server = ThreadingHTTPServer((args.host, args.port),
                                 create_handler(replay, access_key, not args.localhost_http))
    print(f"Rook replay listening on port {server.server_port}", flush=True)
    with server:
        server.serve_forever()


if __name__ == "__main__":
    main()
