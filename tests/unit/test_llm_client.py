import httpx
import pytest

from dataforge.adapters.llm_client import LLMGateway, LLMUnavailable, Provider


def gateway(handler, providers=None, **kw):
    client = httpx.Client(transport=httpx.MockTransport(handler))
    providers = providers or [Provider("p1", "http://p1.test/v1", "m1", "key1")]
    return LLMGateway(providers, timeout_s=5, sleep=lambda s: None, rng=lambda: 0.5, client=client, **kw)


def ok(text="hello"):
    return httpx.Response(200, json={"choices": [{"message": {"content": text}}]})


def test_success_returns_domain_object():
    r = gateway(lambda req: ok()).complete("s", "u")
    assert (r.text, r.provider, r.model, r.attempts) == ("hello", "p1", "m1", 1)


def test_retries_then_succeeds_with_backoff():
    calls, sleeps = [], []

    def handler(req):
        calls.append(1)
        return httpx.Response(503) if len(calls) < 3 else ok()

    g = gateway(handler, max_retries=2)
    g._sleep = sleeps.append
    assert g.complete("s", "u").attempts == 3 and len(sleeps) == 2 and all(0 <= s <= 4 for s in sleeps)


def test_client_errors_are_not_retried():
    calls = []

    def handler(req):
        calls.append(1)
        return httpx.Response(401)

    with pytest.raises(LLMUnavailable):
        gateway(handler, max_retries=3).complete("s", "u")
    assert len(calls) == 1


def test_falls_back_to_next_provider():
    def handler(req):
        return httpx.Response(500) if "p1.test" in str(req.url) else ok("from p2")

    g = gateway(handler, [Provider("p1", "http://p1.test/v1", "m1", "k"), Provider("p2", "http://p2.test/v1", "m2")], max_retries=0)
    r = g.complete("s", "u")
    assert (r.provider, r.text) == ("p2", "from p2")


def test_all_providers_failing_raises_unavailable():
    with pytest.raises(LLMUnavailable):
        gateway(lambda req: httpx.Response(500), max_retries=1).complete("s", "u")


def test_empty_and_malformed_replies_are_errors():
    with pytest.raises(LLMUnavailable):
        gateway(lambda req: httpx.Response(200, json={"choices": [{"message": {"content": ""}}]}), max_retries=0).complete("s", "u")
    with pytest.raises(LLMUnavailable):
        gateway(lambda req: httpx.Response(200, json={"nope": 1}), max_retries=0).complete("s", "u")


def test_timeout_is_clamped_and_key_sent_only_when_present():
    seen = {}

    def handler(req):
        seen["auth"] = req.headers.get("authorization")
        return ok()

    g = gateway(handler, [Provider("free", "http://f.test", "m", None)])
    g.complete("s", "u")
    assert seen["auth"] is None and LLMGateway([], timeout_s=99).timeout_s == 15.0


def test_total_deadline_stops_retries():
    g = gateway(lambda req: httpx.Response(503), max_retries=4, provider_budget_s=-1.0)
    with pytest.raises(LLMUnavailable, match="budget"):
        g.complete("s", "u")


def test_no_providers_configured():
    with pytest.raises(LLMUnavailable):
        LLMGateway([]).complete("s", "u")


def test_gateway_builder_orders_providers_and_passes_keys():
    from configs.settings import build_settings
    from dataforge.adapters.llm_client import build_gateway

    s = build_settings({"POLLINATIONS_API_KEY": "pk", "OPENROUTER_API_KEY": "ok", "GROQ_API_KEY": "gk", "GROQ_MODEL": "openai/gpt-oss-120b",
                        "LLM_PROVIDER_ORDER": "groq,openrouter,pollinations"})
    g = build_gateway(s)
    assert [(p.name, p.api_key) for p in g.providers] == [("groq", "gk"), ("openrouter", "ok"), ("pollinations", "pk")]
    assert g.providers[0].model == "openai/gpt-oss-120b" and g.providers[1].model == "openrouter/free"
    assert [p.name for p in build_gateway(build_settings({})).providers] == ["pollinations"]
    assert build_gateway(build_settings({"LLM_ENABLED": "false"})) is None


def test_slow_provider_cannot_starve_the_next_one():
    """Each provider has its own time window: Groq must still be tried after Pollinations burns its budget."""
    now = [0.0]

    def handler(req):
        if "slow.test" in str(req.url):
            now[0] += 30.0           # the first provider is very slow and then fails
            return httpx.Response(503)
        return ok("groq answered")

    g = gateway(handler, [Provider("slow", "http://slow.test", "m"), Provider("groq", "http://fast.test", "m2", "k")], max_retries=3, provider_budget_s=10.0)
    g._clock = lambda: now[0]
    r = g.complete("s", "u")
    assert r.provider == "groq" and r.text == "groq answered"


def test_default_order_puts_keyed_providers_before_keyless():
    from configs.settings import build_settings
    from dataforge.adapters.llm_client import build_gateway

    only_groq = build_gateway(build_settings({"GROQ_API_KEY": "gk"}))
    assert [p.name for p in only_groq.providers] == ["groq", "pollinations"]
    assert [p.name for p in build_gateway(build_settings({})).providers] == ["pollinations"]


@pytest.mark.parametrize("handler,ok_expected,needle", [
    (lambda req: httpx.Response(401), False, "key was rejected"),
    (lambda req: httpx.Response(404), False, "endpoint URL or model"),
    (lambda req: httpx.Response(429), False, "rate limited"),
    (lambda req: httpx.Response(503), False, "overloaded or down"),
    (lambda req: httpx.Response(200, json={"choices": [{"message": {"content": "OK"}}]}), True, "answered"),
    (lambda req: httpx.Response(200, json={"choices": [{"message": {"content": ""}}]}), False, "empty"),
    (lambda req: httpx.Response(200, json={"weird": 1}), False, "unexpected"),
])
def test_probe_explains_each_failure_in_plain_words(handler, ok_expected, needle):
    out = gateway(handler).probe()
    assert out[0]["ok"] is ok_expected and needle in out[0]["detail"] and "key1" not in str(out)


def test_probe_handles_network_failures():
    def boom(req):
        raise httpx.ConnectError("dns failure")

    def slow(req):
        raise httpx.ReadTimeout("slow")

    assert "cannot reach the provider" in gateway(boom).probe()[0]["detail"]
    assert "no answer within" in gateway(slow).probe()[0]["detail"]


def test_describe_providers_never_returns_secret_values():
    from configs.settings import build_settings
    from dataforge.adapters.llm_client import describe_providers

    s = build_settings({"GROQ_API_KEY": "gsk_SECRETVALUE", "LLM_PROVIDER_ORDER": "groq,pollinations"})
    rows = describe_providers(s)
    assert "SECRETVALUE" not in str(rows)
    groq = next(r for r in rows if r["name"] == "groq")
    assert groq["active"] and groq["has_key"] and groq["position"] == 1
    assert next(r for r in rows if r["name"] == "openrouter")["active"] is False
