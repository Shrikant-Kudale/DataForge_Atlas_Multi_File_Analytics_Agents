from __future__ import annotations

import pytest

from configs.settings import build_settings, load_thresholds
from dataforge.adapters.llm_client import LLMReply
from dataforge.services.pipeline import Pipeline
from eval.synth import generate


@pytest.fixture(scope="session")
def th():
    return load_thresholds("configs/thresholds.yaml")


@pytest.fixture(scope="session")
def sample():
    return generate(7, n_orders=300, style="explicit", with_notes=True, orphan_rate=0.01)


@pytest.fixture(scope="session")
def sample_files(sample):
    return list(sample.files.items())


class FakeLLM:
    """Scripted replies; records every call so tests can assert on prompts and call counts."""

    def __init__(self, replies):
        self.replies, self.calls = list(replies), []

    def complete(self, system, user, json_mode=False):
        self.calls.append((system, user, json_mode))
        r = self.replies.pop(0)
        if isinstance(r, Exception):
            raise r
        return LLMReply(r, "fake", "fake-model", 1.0, 1)


@pytest.fixture
def fake_llm():
    return FakeLLM


@pytest.fixture
def make_pipeline(th):
    def _make(llm=None, prefer="langgraph", **kw):
        return Pipeline(th, llm=llm, prefer=prefer, **kw)
    return _make


@pytest.fixture
def settings(tmp_path):
    return build_settings({"LLM_ENABLED": "false", "AUDIT_DB_PATH": str(tmp_path / "audit.db"), "API_TOKEN": "", "RATE_LIMIT_PER_MIN": "1000",
                           "CORS_ORIGINS": "http://127.0.0.1:3000"})


@pytest.fixture
def client(settings, make_pipeline):
    from fastapi.testclient import TestClient
    from api.main import create_app
    return TestClient(create_app(settings, pipeline=make_pipeline()))
