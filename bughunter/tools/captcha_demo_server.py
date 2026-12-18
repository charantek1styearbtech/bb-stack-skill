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
import json
import random
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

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

    def do_GET(self):
        if self.path == "/":
            body = _PAGE.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/challenge.json":
            self._json(200, {"category": self.server.captcha_category,
                             "tiles": self.server.captcha_tiles})
        elif self.path == "/whoami":
            cookie = self.headers.get("Cookie", "")
            authed = any(f"bb_demo_session={tok}" in cookie
                         for tok in self.server.sessions)
            self._json(200, {"authenticated": authed})
        else:
            self._json(404, {"error": "not found"})

    def do_POST(self):
        if self.path != "/verify":
            self._json(404, {"error": "not found"})
            return
        length = int(self.headers.get("Content-Length") or 0)
        try:
            payload = json.loads(self.rfile.read(length) or b"{}")
        except (ValueError, TypeError):
            payload = {}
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
    print(f"captcha demo listening on http://{args.host}:{server.server_address[1]}/")
    print(f"challenge category: {server.captcha_category}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
