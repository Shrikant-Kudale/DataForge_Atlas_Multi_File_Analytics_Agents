import io

import pytest
from fastapi.testclient import TestClient

from api.main import create_app


def files_payload(sample_files, names=None):
    return [("files", (n, io.BytesIO(b), "application/octet-stream")) for n, b in sample_files if names is None or n in names]


def test_health_and_ready(client):
    h = client.get("/api/health").json()
    assert h["status"] == "ok" and h["runtime"] == "local" and h["orchestrator"] == "langgraph" and h["llm"]["enabled"] is False
    r = client.get("/api/ready")
    assert r.status_code == 200 and all(r.json()["checks"].values())


def test_ready_reports_unhealthy_dependency(settings, make_pipeline):
    class Dead:
        enabled = True
        def ping(self): return False
        def record_run(self, r): pass
    c = TestClient(create_app(settings, pipeline=make_pipeline(), audit=Dead()))
    r = c.get("/api/ready")
    assert r.status_code == 503 and r.json()["checks"]["audit_store"] is False


def test_analyze_happy_path_matches_response_schema(client, sample_files):
    r = client.post("/api/analyze", files=files_payload(sample_files), data={"goal": "revenue by category", "persona": "finance"})
    body = r.json()
    assert r.status_code == 200 and body["persona"] == "finance" and body["orchestrator"] == "langgraph"
    assert {"tables", "links", "unified", "widgets", "narrative", "report_markdown", "trace", "thresholds"} <= set(body)
    assert body["narrative"]["grounded_fraction"] == 1.0 and r.headers["x-request-id"]
    assert client.get("/api/runs").json()["runs"][0]["run_id"] == body["run_id"]


@pytest.mark.parametrize("data,field", [({"persona": "wizard"}, "persona"), ({"decisions": "not json"}, "options"), ({"decisions": '{"a": "maybe"}'}, "options"),
                                       ({"goal": "x" * 501}, "options")])
def test_invalid_options_return_422_with_envelope(client, sample_files, data, field):
    r = client.post("/api/analyze", files=files_payload(sample_files, ["customers.csv"]), data=data)
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_request" and "Traceback" not in r.text


def test_missing_files_is_422(client):
    assert client.post("/api/analyze", data={}).status_code == 422


def test_too_many_files_is_422(client):
    many = [("files", (f"f{i}.csv", b"a\n1\n2\n")) for i in range(7)]
    assert client.post("/api/analyze", files=many).status_code == 422


def test_unsupported_extension_and_empty_file_are_400(client):
    r = client.post("/api/analyze", files=[("files", ("evil.exe", b"MZ"))])
    assert r.status_code == 400 and r.json()["error"]["code"] == "upload_rejected"
    assert client.post("/api/analyze", files=[("files", ("a.csv", b""))]).status_code == 400


def test_oversize_upload_is_413(settings, make_pipeline):
    from configs.settings import build_settings
    tiny = build_settings({"LLM_ENABLED": "false", "AUDIT_DB_PATH": settings.audit_db_path, "MAX_UPLOAD_MB": "1", "RATE_LIMIT_PER_MIN": "100"})
    c = TestClient(create_app(tiny, pipeline=make_pipeline()))
    big = b"a,b\n" + b"1,2\n" * 400_000
    r = c.post("/api/analyze", files=[("files", ("big.csv", big))])
    assert r.status_code == 413 and r.json()["error"]["code"] == "payload_too_large"


def test_unparseable_file_is_a_422_analysis_error(client):
    r = client.post("/api/analyze", files=[("files", ("a.json", b"{oops"))])
    assert r.status_code == 422 and r.json()["error"]["code"] == "analysis_failed"


def test_rate_limit_returns_429(settings, make_pipeline):
    from configs.settings import build_settings
    s = build_settings({"LLM_ENABLED": "false", "AUDIT_DB_PATH": settings.audit_db_path, "RATE_LIMIT_PER_MIN": "2"})
    c = TestClient(create_app(s, pipeline=make_pipeline()))
    csv = ("id,v\n" + "\n".join(f"{i},{i}" for i in range(1, 30))).encode()
    codes = [c.post("/api/analyze", files=[("files", ("a.csv", csv))]).status_code for _ in range(3)]
    assert codes == [200, 200, 429]


def test_thresholds_and_metrics_endpoints(client, sample_files):
    t = client.get("/api/thresholds").json()
    assert t["scoring"]["accept"] > t["scoring"]["review"] and "personas" in t
    client.post("/api/analyze", files=files_payload(sample_files, ["customers.csv"]))
    assert "dataforge_analyze_requests_total" in client.get("/api/metrics").text


def test_cors_allows_only_listed_origins(client):
    ok = client.get("/api/health", headers={"Origin": "http://127.0.0.1:3000"})
    bad = client.get("/api/health", headers={"Origin": "https://evil.example"})
    assert ok.headers.get("access-control-allow-origin") == "http://127.0.0.1:3000"
    assert "access-control-allow-origin" not in bad.headers


def test_audit_failure_never_blocks_the_result(settings, make_pipeline, sample_files):
    class Broken:
        enabled = True
        def ping(self): return True
        def record_run(self, r): raise RuntimeError("disk full")
        def list_runs(self, n): return []
    c = TestClient(create_app(settings, pipeline=make_pipeline(), audit=Broken()))
    assert c.post("/api/analyze", files=files_payload(sample_files, ["customers.csv"])).status_code == 200
