"""Local demo host for the bb-stack CAPTCHA-handoff flow (NOT a real target).

Simulates the transport leg of the operator-solve flow end to end:
  loopback server -> Cloudflare quick tunnel -> operator's browser (phone OK)
  -> operator clicks the tiles -> server issues a session cookie -> /whoami
  verifies the session server-side (the bb-stack "session established" check).

The CAPTCHA here is fake (emoji grid, demo-only, fixed seed by default). It
proves the tunnel/browser/cookie plumbing only. Real targets cannot be
proxied this way (their CAPTCHA widget and cookies are target-origin) —
the production path serves the actual headed Playwright tab via
Xvfb + x11vnc/noVNC behind the same class of tunnel. See the bb-stack
SKILL.md Ground Rule 10 / CAPTCHA handoff notes.

Run:
    python3 bughunter/tools/captcha_demo_server.py --port 8765 --seed 42
    cloudflared tunnel --url http://127.0.0.1:8765
Binds 127.0.0.1 only. Stdlib only, no dependencies.
"""

import argparse
import html
import json
import random
import secrets
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

CATEGORIES = ("vehicles", "animals", "food")
_TILE_POOL = [
    ("\U0001f697", "vehicles"), ("\U0001f34e", "food"), ("\U0001f436", "animals"),
    ("\U0001f68c", "vehicles"), ("\U0001f355", "food"), ("\U0001f98a", "animals"),
    ("\U0001f6b2", "vehicles"), ("\U0001f34c", "food"), ("\U0001f431", "animals"),
]


def make_challenge(rng: random.Random) -> dict:
    """Deterministic demo challenge: pick a category, shuffle the 9 tiles."""
    category = rng.choice(CATEGORIES)
    tiles = list(_TILE_POOL)
    rng.shuffle(tiles)
    targets = {i for i, (_emoji, kind) in enumerate(tiles) if kind == category}
    return {
        "category": category,
        "tiles": [{"emoji": emoji, "kind": kind} for emoji, kind in tiles],
        "targets": targets,
    }


def verify(selected, targets) -> bool:
    try:
        return {int(i) for i in selected} == set(targets)
    except (TypeError, ValueError):
        return False


_PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>bb-stack CAPTCHA handoff — LOCAL DEMO</title>
<style>
  body{font-family:system-ui,sans-serif;margin:16px;max-width:480px}
  .grid{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin:16px 0}
  .tile{font-size:44px;padding:18px 0;border:2px solid #888;border-radius:12px;background:#fff;cursor:pointer}
  .tile.sel{border-color:#2563eb;background:#dbeafe}
  button#go{font-size:18px;padding:12px 24px;width:100%}
  #msg{font-weight:700;margin-top:12px}
</style></head><body>
<h2>bb-stack CAPTCHA handoff — LOCAL DEMO</h2>
<p><strong>Select all the <span id="cat"></span></strong> (fake demo CAPTCHA — no real target)</p>
<div class="grid" id="grid"></div>
<button id="go">Verify</button>
<p id="msg"></p>
<script>
let selected = new Set();
fetch('/challenge.json').then(r=>r.json()).then(ch=>{
  document.getElementById('cat').textContent = ch.category;
  const grid = document.getElementById('grid');
  ch.tiles.forEach((t,i)=>{
    const b=document.createElement('button'); b.className='tile'; b.textContent=t.emoji;
    b.onclick=()=>{ selected.has(i)?selected.delete(i):selected.add(i); b.classList.toggle('sel'); };
    grid.appendChild(b);
  });
});
document.getElementById('go').onclick=async()=>{
  const r=await fetch('/verify',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({selected:[...selected]})});
  const d=await r.json();
  document.getElementById('msg').textContent = d.solved
    ? 'SOLVED — session cookie set. Agent would now continue in this tab.'
    : 'Not quite — try again.';
};
</script></body></html>"""

_OTP_PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>bb-stack OTP entry — operator handoff</title>
<style>
  body{font-family:system-ui,sans-serif;margin:16px;max-width:480px}
  input{font-size:28px;letter-spacing:8px;width:100%;padding:14px;text-align:center}
  button{font-size:18px;padding:12px 24px;width:100%;margin-top:12px}
  #msg{font-weight:700;margin-top:12px}
</style></head><body>
<h2>bb-stack OTP entry</h2>
<p>Type the code from your email/SMS/app for task <strong>__QID__</strong>.
It is used once, immediately, and never stored.</p>
<form id="f">
  <input id="code" name="code" inputmode="numeric" autocomplete="one-time-code"
         maxlength="10" required placeholder="••••••">
  <button type="submit">Submit code</button>
</form>
<p id="msg"></p>
<script>
const qid = new URLSearchParams(location.search).get('q_id') || 'demo';
document.getElementById('f').onsubmit = async (e) => {
  e.preventDefault();
  const code = document.getElementById('code').value.trim();
  const r = await fetch('/otp/submit', {method:'POST',
    headers:{'Content-Type':'application/json'},
    body: JSON.stringify({q_id: qid, code})});
  const d = await r.json();
  document.getElementById('msg').textContent = d.stored
    ? 'Received — the agent will use it now. You can close this page.'
    : 'Rejected — check the code and retry.';
};
</script></body></html>"""



class _Handler(BaseHTTPRequestHandler):
    # challenge state lives on the server instance:
    #   server.captcha_category: str, server.captcha_tiles: list[dict],
    #   server.captcha_targets: set[int], server.sessions: set[str]

    def _json(self, code, obj, extra_headers=None):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        for k, v in (extra_headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _html(self, text):
        body = text.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urlparse(self.path)
        route, query = parsed.path, parse_qs(parsed.query)
        if route == "/":
            self._html(_PAGE)
        elif route == "/otp":
            q_id = html.escape(query.get("q_id", ["demo"])[0])
            self._html(_OTP_PAGE.replace("__QID__", q_id))
        elif route == "/otp/poll":
            # Agent-side retrieval (loopback + handoff token). Public submit
            # side is /otp/submit; the code is memory-only, single-use.
            if self.headers.get("X-Handoff-Token") != self.server.handoff_token:
                self._json(403, {"available": False, "error": "bad token"})
                return
            q_id = query.get("q_id", ["demo"])[0]
            entry = self.server.otp_store.get(q_id)
            if entry is None or entry["expires_at"] < time.time():
                self.server.otp_store.pop(q_id, None)
                self._json(404, {"available": False})
                return
            del self.server.otp_store[q_id]  # single-use: consume now
            self._json(200, {"available": True, "code": entry["code"]})
        elif route == "/challenge.json":
            self._json(200, {"category": self.server.captcha_category,
                             "tiles": self.server.captcha_tiles})
        elif route == "/whoami":
            cookie = self.headers.get("Cookie", "")
            authed = any(f"bb_demo_session={tok}" in cookie
                         for tok in self.server.sessions)
            self._json(200, {"authenticated": authed})
        else:
            self._json(404, {"error": "not found"})

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        try:
            payload = json.loads(self.rfile.read(length) or b"{}")
        except (ValueError, TypeError):
            payload = {}
        if self.path == "/otp/submit":
            # Operator typed the code in the tunnel page. Memory-only,
            # 5-minute TTL, single-use, never written to disk or logs;
            # the agent retrieves it once via /otp/poll (token-gated).
            q_id = str(payload.get("q_id") or "demo")
            code = str(payload.get("code") or "").strip()
            if not code or len(code) > 16:
                self._json(400, {"stored": False})
                return
            self.server.otp_store[q_id] = {
                "code": code, "expires_at": time.time() + 300}
            self._json(200, {"stored": True, "expires_in": 300})
            return
        if self.path != "/verify":
            self._json(404, {"error": "not found"})
            return
        if verify(payload.get("selected"), self.server.captcha_targets):
            token = secrets.token_hex(16)
            self.server.sessions.add(token)
            self._json(200, {"solved": True},
                       {"Set-Cookie": f"bb_demo_session={token}; Path=/; HttpOnly; SameSite=Lax"})
        else:
            self._json(400, {"solved": False})

    def log_message(self, *args):  # keep demo stdout clean
        pass


def make_server(host: str, port: int, seed: int) -> ThreadingHTTPServer:
    challenge = make_challenge(random.Random(seed))
    server = ThreadingHTTPServer((host, port), _Handler)
    server.captcha_category = challenge["category"]
    server.captcha_tiles = challenge["tiles"]
    server.captcha_targets = challenge["targets"]
    server.sessions = set()
    server.otp_store = {}  # q_id -> {"code": str, "expires_at": float}; memory-only
    server.handoff_token = secrets.token_urlsafe(24)
    return server


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--host", default="127.0.0.1", help="bind address (loopback only)")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--seed", type=int, default=42,
                    help="demo challenge seed (deterministic; demo only)")
    args = ap.parse_args(argv)
    if args.host not in ("127.0.0.1", "localhost", "::1"):
        raise SystemExit("demo server binds loopback only (127.0.0.1/localhost)")
    server = make_server(args.host, args.port, args.seed)
    print(f"captcha demo listening on http://{args.host}:{server.server_address[1]}/", flush=True)
    print(f"challenge category: {server.captcha_category}", flush=True)
    print(f"handoff_token={server.handoff_token}", flush=True)  # agent-side poll credential (terminal only)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
