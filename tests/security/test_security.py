import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from configs.settings import build_settings
from dataforge.security.sanitize import UploadRejected, sanitize_prompt_text, safe_filename


def app_with(tmp_path, make_pipeline, **env):
    s = build_settings({"LLM_ENABLED": "false", "AUDIT_DB_PATH": str(tmp_path / "a.db"), "RATE_LIMIT_PER_MIN": "100", **env})
    return TestClient(create_app(s, pipeline=make_pipeline()))


@pytest.mark.parametrize("token_env,header,expected", [("", None, 403), ("", "x", 403), ("s3cret", None, 401), ("s3cret", "wrong", 401), ("s3cret", "s3cret", 200)])
def test_admin_matrix(tmp_path, make_pipeline, token_env, header, expected):
    c = app_with(tmp_path, make_pipeline, API_TOKEN=token_env)
    r = c.delete("/api/admin/runs", headers={"X-Admin-Token": header} if header else {})
    assert r.status_code == expected


def test_admin_disabled_message_does_not_leak_config(tmp_path, make_pipeline):
    r = app_with(tmp_path, make_pipeline).delete("/api/admin/runs")
    assert "API_TOKEN" in r.json()["error"]["message"] and r.json()["error"]["code"] == "admin_disabled"


@pytest.mark.parametrize("name", ["../../etc/passwd.csv", "..\\..\\win.csv", "/abs/path/data.csv", "a\x00b.csv", "<script>.csv"])
def test_filenames_are_sanitised(name):
    out = safe_filename(name)
    assert "/" not in out and "\\" not in out and ".." not in out and "\x00" not in out and "<" not in out and out.endswith(".csv")


@pytest.mark.parametrize("name", ["", "noext", "a.exe", "a.php", ".csv"])
def test_bad_filenames_rejected(name):
    with pytest.raises(UploadRejected):
        safe_filename(name)


def test_secrets_never_appear_in_responses(tmp_path, make_pipeline, sample_files):
    c = app_with(tmp_path, make_pipeline, OPENROUTER_API_KEY="sk-or-SECRET123", GROQ_API_KEY="gsk_SECRET456", API_TOKEN="tok-SECRET789")
    text = c.get("/api/health").text + c.get("/api/thresholds").text + c.get("/api/metrics").text + c.get("/api/runs").text
    r = c.post("/api/analyze", files=[("files", (n, b)) for n, b in sample_files[:1]])
    text += r.text
    assert not any(s in text for s in ("SECRET123", "SECRET456", "SECRET789"))


def test_tracebacks_are_never_returned(tmp_path, make_pipeline):
    pipe = make_pipeline()
    pipe.run = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("secret internal path /srv/app/x.py"))
    s = build_settings({"LLM_ENABLED": "false", "AUDIT_DB_PATH": str(tmp_path / "a.db")})
    c = TestClient(create_app(s, pipeline=pipe), raise_server_exceptions=False)
    r = c.post("/api/analyze", files=[("files", ("a.csv", b"a\n1\n2\n"))])
    assert r.status_code == 500 and "/srv/app" not in r.text and "Traceback" not in r.text and r.json()["error"]["correlation_id"]


def test_xml_entity_bombs_are_refused(client):
    bomb = b'<?xml version="1.0"?><!DOCTYPE lolz [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;&a;&a;">]><r><x>&b;</x></r>'
    r = client.post("/api/analyze", files=[("files", ("bomb.xml", bomb))])
    assert r.status_code == 422 and "DOCTYPE" in r.json()["error"]["message"]


def test_prompt_text_is_stripped_and_capped():
    assert "\x00" not in sanitize_prompt_text("a\x00b\x1b") and len(sanitize_prompt_text("x" * 9000)) == 500


def test_untrusted_column_names_cannot_inject_sql(th):
    from dataforge.services.pipeline import Pipeline
    csv = 'id,"amount"") ; DROP TABLE x;--",city\n' + "\n".join(f"{i},{i * 2},{'A' if i % 2 else 'B'}" for i in range(1, 50))
    r = Pipeline(th).run([("evil.csv", csv.encode())])
    assert r.rows_total == 49 and any(w.value is not None for w in r.widgets)


def test_pii_columns_are_masked_in_the_response(client, sample_files):
    body = client.post("/api/analyze", files=[("files", (n, b)) for n, b in sample_files if n == "customers.csv"]).json()
    email = next(c for t in body["tables"] for c in t["columns"] if c["name"] == "email")
    assert email["pii"] and not any("aarav.kulkarni" in s for s in email["samples"])
    assert "@example.com" not in body["report_markdown"].split("## Data sources")[0]
