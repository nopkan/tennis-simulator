"""Tablet controller app: auth, pairing and what a tablet may NOT do. No bus or services needed."""

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from dropshot_gateway import controller, core
from dropshot_gateway.pairing import PairingStore


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(core, "pairing", PairingStore(tmp_path / "devices.json"))
    # TestClient connects from host "testclient", i.e. like a tablet on the LAN (not loopback)
    return TestClient(controller.app)


def paired_headers(client) -> dict[str, str]:
    resp = client.post("/api/pair", json={"pin": core.pairing.current_pin(), "name": "Court tablet"})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['token']}"}


def test_install_page_and_discovery_are_public(client):
    resp = client.get("/")
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/html")
    assert "intent://pair?" in resp.text and core.ANDROID_PACKAGE in resp.text
    found = client.get("/api/discover").json()
    assert found["app"] == "dropshot" and found["api"] == core.CONTROLLER_API_VERSION
    assert "pin" not in found and "token" not in found


def test_apk_download_only_when_built(client, tmp_path, monkeypatch):
    monkeypatch.setattr(core, "CONTROLLER_APK", tmp_path / "missing.apk")
    assert client.get("/download/DropShotController.apk").status_code == 404
    apk = tmp_path / "DropShotController.apk"
    apk.write_bytes(b"PK\x03\x04")
    monkeypatch.setattr(core, "CONTROLLER_APK", apk)
    resp = client.get("/download/DropShotController.apk")
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/vnd.android.package-archive"


def test_no_web_controller_or_game_visuals_on_the_lan(client):
    assert client.get("/app/app.js").status_code == 404
    assert client.get("/games/practice/web/controller.js").status_code == 404
    headers = paired_headers(client)
    assert client.get("/api/games/practice/state", headers=headers).status_code in (404, 405)


def test_strings_are_public(client):
    resp = client.get("/api/i18n/th")
    assert resp.status_code == 200
    assert resp.json()["machine.stop"]
    assert client.get("/api/i18n/xx").status_code == 404


def test_api_needs_pairing(client):
    assert client.get("/api/bootstrap").status_code == 401
    assert client.post("/api/machine/command", json={"action": "start"}).status_code == 401
    assert client.post("/api/games/practice/start").status_code == 401
    bad = {"Authorization": "Bearer forged"}
    assert client.get("/api/bootstrap", headers=bad).status_code == 401


def test_wrong_pin_is_refused(client):
    wrong = "000000" if core.pairing.current_pin() != "000000" else "111111"
    resp = client.post("/api/pair", json={"pin": wrong, "name": "x"})
    assert resp.status_code == 403
    assert resp.json()["detail"] == "invalid"


def test_bootstrap_after_pairing_hides_pin(client):
    headers = paired_headers(client)
    data = client.get("/api/bootstrap", headers=headers).json()
    assert data["ui"]["pairing_pin"] is None
    assert data["ui"]["language"] in data["ui"]["languages"]
    assert any(g["id"] == "practice" for g in data["games"])
    assert all(g["id"] != "sandbox" for g in data["games"])  # listed: false


def test_bootstrap_lists_the_game_controls_from_game_yaml(client):
    headers = paired_headers(client)
    practice = next(g for g in client.get("/api/bootstrap", headers=headers).json()["games"] if g["id"] == "practice")
    controls = practice["controls"]
    assert controls["machine_panel"] is True and controls["demo_shot"] is True
    assert controls["actions"] == [{"id": "reset", "label_key": "game.practice.reset", "confirm": True}]


def test_game_actions_are_checked(client, monkeypatch):
    headers = paired_headers(client)
    monkeypatch.setitem(core.state, "active_game", None)
    assert client.post("/api/games/practice/actions/reset", headers=headers).status_code == 409  # not active
    monkeypatch.setitem(core.state, "active_game", "practice")
    assert client.post("/api/games/practice/actions/format_disk", headers=headers).status_code == 404
    assert client.post("/api/games/sandbox/actions/reset", headers=headers).status_code == 404  # unlisted

    forwarded = []

    async def fake_proxy(method, base, path, body=None, timeout=15.0):
        forwarded.append((method, path))
        return {"ok": True}

    monkeypatch.setattr(core, "proxy", fake_proxy)
    assert client.post("/api/games/practice/actions/reset", headers=headers).status_code == 200
    assert forwarded == [("POST", "/actions/reset")]


def test_demo_shot_only_while_vision_is_synthetic(client, monkeypatch):
    headers = paired_headers(client)
    monkeypatch.setitem(core.state, "active_game", "practice")
    monkeypatch.setitem(core.health, "vision", {"details": {"source": "hikrobot"}})
    assert client.post("/api/games/practice/actions/demo_shot", headers=headers).status_code == 409


def test_tablet_cannot_send_unknown_machine_commands(client):
    headers = paired_headers(client)
    resp = client.post("/api/machine/command", json={"action": "self_destruct"}, headers=headers)
    assert resp.status_code == 400
    assert client.post("/api/machine/scan", headers=headers).status_code == 404
    assert client.post("/api/machine/disconnect", headers=headers).status_code == 404
    assert client.post("/api/machine/simulate", headers=headers).status_code == 404


def test_unlisted_game_cannot_be_started(client):
    headers = paired_headers(client)
    assert client.post("/api/games/sandbox/start", headers=headers).status_code == 404


def test_bad_language_is_rejected(client):
    headers = paired_headers(client)
    assert client.post("/api/ui", json={"language": "fr"}, headers=headers).status_code == 400


@pytest.mark.parametrize(
    "path", ["/art/shared/../../x.png", "/art/shared/..%2F..%2Fcore.py", "/art/games/practice/../../game.yaml"]
)
def test_no_path_traversal(client, path):
    assert client.get(path).status_code == 404


def test_websocket_needs_token(client):
    with pytest.raises(WebSocketDisconnect) as err:
        with client.websocket_connect("/ws") as ws:
            ws.receive_text()
    assert err.value.code == 4401


def test_websocket_accepts_the_bearer_header(client):
    headers = paired_headers(client)
    with client.websocket_connect("/ws", headers=headers) as ws:
        assert ws.receive_json()["subject"] == "controller.hello"


def test_websocket_hello_and_pin_never_reaches_tablets(client):
    token = paired_headers(client)["Authorization"][7:]
    with client.websocket_connect(f"/ws?token={token}") as ws:
        hello = ws.receive_json()
        assert hello["subject"] == "controller.hello"
        assert hello["data"]["ui"]["pairing_pin"] is None
        assert core.live_controllers() == 1
    assert controller.public_ui({"language": "en", "pairing_pin": "123456"}) == {"language": "en"}
