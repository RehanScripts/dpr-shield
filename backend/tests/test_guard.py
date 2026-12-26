import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

import pytest

from app.ai import guard, llm, reviewer
from app.analysis.extract import extract
from app.config import settings

from .conftest import SAMPLES

SRC = guard.Source([(1, "The total project cost is ₹48.60 crore."), (1, "The clearance is pending with the state authority."),
                    (2, "The road is 14.6 km long and serves 31 villages near Bokakhat.")])


@pytest.mark.parametrize("claim,verdict", [
    ("The total project cost is ₹48.60 crore.", "supported"), ("The project cost is ₹4,860 lakh in total.", "supported"),
    ("The total project cost is ₹58.60 crore.", "contradicted"), ("The clearance is not pending with the state authority.", "contradicted"),
    ("The road serves 31 villages near Guwahati.", "unsupported"), ("A solar plant will power the pumps.", "unsupported")])
def test_verdicts(claim, verdict):
    assert guard.verify_claim(claim, SRC)["verdict"] == verdict


def test_bad_sentences_are_removed():
    r = guard.review("The total project cost is ₹48.60 crore. The road is 99 km long.", SRC)
    assert r["action"] == "rewrite_answer" and r["text"] == "The total project cost is ₹48.60 crore." and r["flagged"] == 1
    assert guard.review("Aliens built it.", SRC)["action"] == "reject"


@pytest.fixture
def fake_ai(monkeypatch):
    """A local server that speaks the chat API, so the real client is tested over HTTP."""
    state = {"replies": [], "calls": []}

    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["content-length"])))
            state["calls"].append(body)
            code, text = state["replies"].pop(0) if len(state["replies"]) > 1 else state["replies"][0]
            data = json.dumps({"choices": [{"message": {"content": text}}]}).encode()
            self.send_response(code)
            self.send_header("content-length", str(len(data)))
            self.send_header("retry-after", "0")
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *a):
            pass

    server = HTTPServer(("127.0.0.1", 0), H)
    Thread(target=server.serve_forever, daemon=True).start()
    for k, v in (("llm_api_key", "test"), ("llm_base_url", f"http://127.0.0.1:{server.server_port}"), ("llm_model", "fake")):
        monkeypatch.setattr(settings, k, v)
    yield state
    server.shutdown()


def reader():
    return reviewer.Reader(extract(SAMPLES / "1_water_supply_with_errors.pdf")["pages"])


def test_ai_answer_is_checked(fake_ai):
    fake_ai["replies"] = [(200, "The scheme will serve 42,600 people. The implementing agency is the World Bank.")]
    r = reviewer.answer(reader(), "Who benefits?")
    assert r["mode"] == "ai" and r["text"] == "The scheme will serve 42,600 people." and r["flagged"] == 1


def test_ai_retries_when_busy(fake_ai):
    fake_ai["replies"] = [(429, ""), (200, "ok")]
    assert llm.chat("s", "u") == "ok" and len(fake_ai["calls"]) == 2


@pytest.mark.parametrize("reply", [(401, ""), (404, ""), (200, "not json")])
def test_ai_failure_falls_back_to_quotes(fake_ai, reply):
    fake_ai["replies"] = [reply]
    r = reviewer.commentary(reader(), "x")
    assert r["mode"] == "quotes" and r["error"] and r["summary"]["claims"]


def test_ai_commentary(fake_ai):
    fake_ai["replies"] = [(200, json.dumps({"summary": "The scheme will serve 42,600 people. It costs ₹90 crore.", "notes": ["The design period is 30 years.", "The dam is 80 metres high."]}))]
    r = reviewer.commentary(reader(), "x")
    assert r["mode"] == "ai" and r["summary"]["flagged"] == 1 and len(r["notes"]) == 4
    assert all(n["text"] == "The design period is 30 years." for n in r["notes"])


def test_quotes_without_ai():
    r = reviewer.answer(reader(), "What is the total project cost?")
    assert r["mode"] == "quotes" and "48.60" in r["text"] and r["claims"][0]["evidence"]["page"] == 1
    assert reviewer.answer(reader(), "zebra quantum helicopter")["mode"] == "none"
