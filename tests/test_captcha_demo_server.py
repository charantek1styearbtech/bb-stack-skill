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


def _get_status(url, headers=None):
    req = urllib.request.Request(url, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read() or b"{}")


def test_otp_tunnel_submit_poll_once_and_token_gate(demo_server):
    server, base = demo_server
    # operator submits a code through the tunnel page endpoint
    status, data, _ = _post(base + "/otp/submit", {"q_id": "T-0012", "code": "426913"})
    assert status == 200 and data["stored"] is True
    assert "426913" not in json.dumps(data)  # never echoed back
    # poll without token -> denied, code not leaked
    status, data = _get_status(base + "/otp/poll?q_id=T-0012")
    assert status == 403 and data["available"] is False
    # agent poll with token (loopback side) -> code once, then gone
    headers = {"X-Handoff-Token": server.handoff_token}
    status, data = _get_status(base + "/otp/poll?q_id=T-0012", headers)
    assert status == 200 and data == {"available": True, "code": "426913"}
    status, data = _get_status(base + "/otp/poll?q_id=T-0012", headers)
    assert status == 404 and data["available"] is False


def test_otp_expired_entry_is_dropped(demo_server):
    import time
    server, base = demo_server
    server.otp_store["T-9"] = {"code": "111111", "expires_at": time.time() - 1}
    status, data = _get_status(base + "/otp/poll?q_id=T-9",
                               {"X-Handoff-Token": server.handoff_token})
    assert status == 404 and data["available"] is False
    assert "T-9" not in server.otp_store


def test_otp_page_served(demo_server):
    _server, base = demo_server
    status, body = _get(base + "/otp?q_id=T-0012")
    assert status == 200 and "OTP entry" in body and "one-time-code" in body
