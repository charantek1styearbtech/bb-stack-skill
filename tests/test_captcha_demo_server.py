"""CAPTCHA-handoff demo server: loopback page + solve sets a session cookie.

This pins the transport contract the bb-stack CAPTCHA handoff relies on:
the page is served locally, a correct operator solve issues an HttpOnly
session cookie, and /whoami verifies it server-side. The CAPTCHA itself is
fake demo data — see bughunter/tools/captcha_demo_server.py.
"""

import json
import threading
import urllib.error
import urllib.request

import pytest

from captcha_demo_server import make_challenge, make_server, verify


@pytest.fixture()
def demo_server():
    server = make_server("127.0.0.1", 0, seed=42)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield server, f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


def _get(url, headers=None):
    req = urllib.request.Request(url, headers=headers or {})
    with urllib.request.urlopen(req, timeout=5) as resp:
        return resp.status, resp.read().decode()


def _post(url, payload):
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read()), resp.headers.get("Set-Cookie")
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read()), exc.headers.get("Set-Cookie")


def test_challenge_is_deterministic_and_solvable():
    import random
    ch = make_challenge(random.Random(42))
    assert len(ch["tiles"]) == 9
    assert len(ch["targets"]) == 3
    assert all(ch["tiles"][i]["kind"] == ch["category"] for i in ch["targets"])
    assert verify(sorted(ch["targets"]), ch["targets"])
    assert not verify([], ch["targets"])
    assert not verify(["x"], ch["targets"])


def test_page_and_challenge_served(demo_server):
    server, base = demo_server
    status, body = _get(base + "/")
    assert status == 200 and "LOCAL DEMO" in body
    status, body = _get(base + "/challenge.json")
    data = json.loads(body)
    assert data["category"] == server.captcha_category
    assert len(data["tiles"]) == 9


def test_wrong_solve_rejected_correct_solve_sets_session(demo_server):
    server, base = demo_server
    wrong = [i for i in range(9) if i not in server.captcha_targets][:1]
    status, data, _ = _post(base + "/verify", {"selected": wrong})
    assert status == 400 and data["solved"] is False

    status, data, cookie = _post(base + "/verify",
                                 {"selected": sorted(server.captcha_targets)})
    assert status == 200 and data["solved"] is True
    assert cookie and "bb_demo_session=" in cookie and "HttpOnly" in cookie

    token = cookie.split(";")[0]
    printable = token.split("=", 1)[1]
    _, body = _get(base + "/whoami", {"Cookie": token})
    assert json.loads(body)["authenticated"] is True
    _, body = _get(base + "/whoami")
    assert json.loads(body)["authenticated"] is False
