import gzip
import random
import time

import httpx
from fastapi.testclient import TestClient

from api.main import create_app
from configs.settings import build_settings
from dataforge.adapters.llm_client import LLMGateway, Provider


def hosted(tmp_path, make_pipeline, **env):
    s = build_settings({"VERCEL": "1", "LLM_ENABLED": "false", "RATE_LIMIT_PER_MIN": "1000", **env})
    return s, TestClient(create_app(s, pipeline=make_pipeline(max_rows=s.max_rows)))


def sales_csv(n):
    rng = random.Random(3)
    return ("id,customer,amount,city,date\n" + "\n".join(f"{i},C{rng.randint(1, 5000)},{rng.random() * 500:.2f},City{rng.randint(1, 40)},2025-0{rng.randint(1, 9)}-1{rng.randint(0, 9)}" for i in range(n))).encode()


def test_hosted_settings_match_platform_limits():
    s = build_settings({"VERCEL": "1", "MAX_UPLOAD_MB": "50", "MAX_ROWS": "900000"})
    assert (s.hosted, s.max_upload_mb, s.max_rows, s.audit_db_path) == (True, 4, 100_000, None)
    local = build_settings({})
    assert (local.hosted, local.max_upload_mb, local.max_rows) == (False, 25, 300_000)


def test_the_413_you_saw_is_fixed_for_a_realistic_big_file(tmp_path, make_pipeline):
    """A 5.5 MB CSV was rejected on the hosted limit; gzipped it is 1.7 MB and must now succeed."""
    s, c = hosted(tmp_path, make_pipeline)
    raw = sales_csv(150_000)
    assert len(raw) > 4 * 1024 * 1024
    assert c.post("/api/analyze", files=[("files", ("sales.csv", raw))]).status_code == 413  # raw upload still refused, with a clear message
    gz = gzip.compress(raw)
    t0 = time.perf_counter()
    r = c.post("/api/analyze", files=[("files", ("sales.csv.gz", gz))], data={"client_notes": '["compressed in the browser"]'})
    body = r.json()
    assert r.status_code == 200 and len(gz) < 4 * 1024 * 1024 and time.perf_counter() - t0 < 25
    assert body["rows_total"] == 100_000 and any("analysed 100,000 of 150,000 rows" in w for w in body["warnings"])
    assert any(w.startswith("Upload: compressed in the browser") for w in body["warnings"])
    assert any(w["id"] == "revenue_total" or w["kind"] == "bar" for w in body["widgets"])


def test_413_message_is_actionable(tmp_path, make_pipeline):
    _, c = hosted(tmp_path, make_pipeline)
    r = c.post("/api/analyze", files=[("files", ("x.csv", sales_csv(150_000)))])
    assert r.status_code == 413 and "fewer or smaller files" in r.json()["error"]["message"] or "exceeds" in r.json()["error"]["message"]


def test_gzip_upload_gives_the_same_answer_as_raw(client, sample_files):
    raw = client.post("/api/analyze", files=[("files", (n, b)) for n, b in sample_files]).json()
    zipped = client.post("/api/analyze", files=[("files", (n + ".gz", gzip.compress(b))) for n, b in sample_files]).json()
    assert [w["value"] for w in raw["widgets"]] == [w["value"] for w in zipped["widgets"]] and raw["run_id"] == zipped["run_id"]


def test_zip_bomb_is_refused_with_413(client):
    r = client.post("/api/analyze", files=[("files", ("bomb.csv.gz", gzip.compress(b"0" * 120_000_000)))])
    assert r.status_code == 413 and "expands" in r.json()["error"]["message"]


def test_bad_gzip_is_a_clean_400(client):
    r = client.post("/api/analyze", files=[("files", ("a.csv.gz", b"not gzip"))])
    assert r.status_code == 400 and r.json()["error"]["code"] == "upload_rejected"


def test_client_notes_are_sanitised(client, sample_files):
    r = client.post("/api/analyze", files=[("files", ("customers.csv", dict(sample_files)["customers.csv"]))], data={"client_notes": '["ok\\u0000note"]'})
    assert any(w.startswith("Upload: ok") and "\x00" not in w for w in r.json()["warnings"])


def test_nothing_is_written_to_disk_when_hosted(tmp_path, make_pipeline, sample_files, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _, c = hosted(tmp_path, make_pipeline)
    assert c.post("/api/analyze", files=[("files", (n, b)) for n, b in sample_files]).status_code == 200
    assert list(tmp_path.iterdir()) == []


def test_diagnostics_report_config_without_secrets(tmp_path, make_pipeline):
    s = build_settings({"LLM_ENABLED": "true", "GROQ_API_KEY": "gsk_TOPSECRET", "OPENROUTER_API_KEY": "sk-or-TOPSECRET", "AUDIT_DB_PATH": str(tmp_path / "a.db")})
    d = TestClient(create_app(s, pipeline=make_pipeline())).get("/api/diagnostics").json()
    assert "TOPSECRET" not in str(d) and d["status"] == "ok" and d["checks"]["analytics_engine"]
    names = [p["name"] for p in d["llm"]["providers"]]
    assert names[:2] == ["groq", "openrouter"] and next(p for p in d["llm"]["providers"] if p["name"] == "groq")["active"]
    assert d["limits"]["max_rows_per_table"] == 300_000


def test_diagnostics_without_any_llm_says_so(client):
    r = client.post("/api/diagnostics/llm").json()
    assert r["tested"] is False and "GROQ_API_KEY" in r["message"]


def test_live_probe_reports_each_provider(settings, make_pipeline):
    def handler(req):
        return httpx.Response(200, json={"choices": [{"message": {"content": "OK"}}]}) if "good.test" in str(req.url) else httpx.Response(503)

    gw = LLMGateway([Provider("groq", "http://good.test", "m", "k"), Provider("pollinations", "http://bad.test", "m")], client=httpx.Client(transport=httpx.MockTransport(handler)))
    pipe = make_pipeline(llm=gw)
    c = TestClient(create_app(settings, pipeline=pipe))
    out = c.post("/api/diagnostics/llm").json()
    assert out["tested"] and out["any_ok"] and [(r["provider"], r["ok"]) for r in out["results"]] == [("groq", True), ("pollinations", False)]
    assert "overloaded or down" in out["results"][1]["detail"] and "k" != out["results"][0].get("key")


def test_analysis_succeeds_when_every_provider_is_down(settings, make_pipeline, sample_files):
    """The pollinations 503 / no-internet case: the user gets a complete result, not an error."""
    def down(req):
        raise httpx.ConnectError("no internet")

    gw = LLMGateway([Provider("pollinations", "http://p.test", "m"), Provider("groq", "http://g.test", "m", "k")], max_retries=1, sleep=lambda s: None,
                    client=httpx.Client(transport=httpx.MockTransport(down)))
    c = TestClient(create_app(settings, pipeline=make_pipeline(llm=gw)))
    t0 = time.perf_counter()
    r = c.post("/api/analyze", files=[("files", (n, b)) for n, b in sample_files])
    body = r.json()
    assert r.status_code == 200 and body["narrative"]["source"] == "template" and body["narrative"]["grounded_fraction"] == 1.0 and time.perf_counter() - t0 < 20
    assert any(e["agent"] == "requirements" and "fallback" in e["details"] for e in body["trace"])


def test_llm_route_is_guarded_and_uses_the_provider_chain(settings, make_pipeline):
    def handler(req):
        return httpx.Response(200, json={"choices": [{"message": {"content": "hello there"}}]})

    gw = LLMGateway([Provider("groq", "http://g.test", "openai/gpt-oss-120b", "k")], client=httpx.Client(transport=httpx.MockTransport(handler)))
    c = TestClient(create_app(settings, pipeline=make_pipeline(llm=gw)))
    body = {"system": "s", "user": "u", "json": False}
    assert c.post("/api/llm", json=body).status_code == 403
    r = c.post("/api/llm", json=body, headers={"x-atlas": "1"})
    assert r.status_code == 200 and r.json()["text"] == "hello there" and r.json()["model"] == "openai/gpt-oss-120b" and "k" != r.json().get("key")
    assert c.post("/api/llm", json={"system": "s"}, headers={"x-atlas": "1"}).status_code == 422


def test_llm_route_reports_unavailable_providers_clearly(client):
    r = client.post("/api/llm", json={"system": "s", "user": "u"}, headers={"x-atlas": "1"})
    assert r.status_code == 503 and "GROQ_API_KEY" in r.json()["error"]["message"]


def test_cors_preflight_allows_the_app_header_for_the_ai_route(client):
    r = client.options("/api/llm", headers={"Origin": "http://127.0.0.1:3000", "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "content-type,x-atlas"})
    assert r.status_code == 200 and "x-atlas" in r.headers["access-control-allow-headers"].lower()
    assert client.options("/api/llm", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"}).status_code == 400
