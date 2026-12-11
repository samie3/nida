import json
import threading
import urllib.error
import urllib.request

import sms_gateway as gw


def test_command_quotes_text_safely():
    cmd = gw.build_command("quectel0", "+966501234567", 'مرحبا "أحمد"\nموعدك غدًا')
    assert cmd == 'quectel sms quectel0 +966501234567 "مرحبا ”أحمد” موعدك غدًا"'


def test_parts():
    assert gw.sms_parts("a" * 160) == 1 and gw.sms_parts("a" * 161) == 2
    assert gw.sms_parts("م" * 70) == 1 and gw.sms_parts("م" * 71) == 2


def test_handle_send_validates_and_parses():
    calls = []

    def ok_cli(command):
        calls.append(command)
        return True, "[quectel0] SMS queued for send with id 0x55aa"

    code, data = gw.handle_send({"device": "quectel0", "to": "+966501234567", "text": "hi"}, cli=ok_cli)
    assert code == 200 and data == {"ok": True, "id": "0x55aa", "parts": 1}
    assert gw.handle_send({"device": "q; rm", "to": "+9665", "text": "x"}, cli=ok_cli)[0] == 400
    assert gw.handle_send({"device": "quectel0", "to": "abc", "text": "x"}, cli=ok_cli)[0] == 400
    assert gw.handle_send({"device": "quectel0", "to": "+966501234567", "text": ""}, cli=ok_cli)[0] == 400
    code, data = gw.handle_send(
        {"device": "quectel9", "to": "+966501234567", "text": "x"},
        cli=lambda c: (True, "Device quectel9 not found"),
    )
    assert code == 502 and data["error"] == "modem_refused"
    assert len(calls) == 1


def test_http_server_token(monkeypatch):
    monkeypatch.setattr(gw, "run_cli", lambda c: (True, "SMS queued for send with id 0x1"))
    srv = gw.make_server("tok", 0, "127.0.0.1")
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    port = srv.server_address[1]
    body = json.dumps({"device": "quectel0", "to": "+966501234567", "text": "hi"}).encode()

    def post(token):
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/sms/send", data=body, headers={"X-Internal-Token": token}, method="POST"
        )
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with opener.open(req, timeout=5) as r:  # noqa: S310 - local test server
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    try:
        assert post("wrong")[0] == 401
        code, data = post("tok")
        assert code == 200 and data["ok"] is True and data["id"] == "0x1"
    finally:
        srv.shutdown()
