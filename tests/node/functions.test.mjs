import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { test, beforeEach } from "node:test";
const require = createRequire(import.meta.url);
const core = require("../../api/_lib/llm-core.js");
const llm = require("../../api/llm.js");
const diag = require("../../api/diagnostics.js");

const ok = (text) => ({ ok: true, status: 200, json: async () => ({ choices: [{ message: { content: text } }] }) });
const status = (n) => ({ ok: false, status: n, json: async () => ({}) });
const KEYS = { GROQ_API_KEY: "gsk_SECRETGROQ123", GROQ_MODEL: "openai/gpt-oss-120b", OPENROUTER_API_KEY: "sk-or-SECRETOR456" };
const res = () => { const r = { code: 0, body: null, headers: {}, status(c) { r.code = c; return r; }, json(b) { r.body = b; return r; }, setHeader(k, v) { r.headers[k] = v; } }; return r; };
const req = (o = {}) => ({ method: "POST", headers: { "x-atlas": "1", host: "site.example", origin: "https://site.example" }, body: { system: "s", user: "u", json: false }, query: {}, ...o });
let calls;
beforeEach(() => { calls = []; for (const k of Object.keys(process.env)) if (/^(GROQ|GROK|OPENROUTER|POLLINATIONS|LLM_)/.test(k)) delete process.env[k]; });
const withFetch = (fn) => { globalThis.fetch = async (url, init) => { calls.push({ url, init, body: JSON.parse(init.body) }); return fn(url, init, calls.length); }; };

test("the user's variables are read: GROQ_* and the GROK_* spelling, with gpt-oss-120b", () => {
  const d = core.describe({ GROK_API_KEY: "gsk_abc", GROK_MODEL: "openai/gpt-oss-120b" });
  const g = d.find((p) => p.name === "groq");
  assert.deepEqual([g.has_key, g.active, g.model, g.position], [true, true, "openai/gpt-oss-120b", 1]);
  assert.equal(d.find((p) => p.name === "openrouter").active, false);
  assert.equal(d.find((p) => p.name === "pollinations").active, true);  // no key needed
});

test("a key of the wrong kind is explained without revealing it", () => {
  const d = core.describe({ GROQ_API_KEY: "xai-SECRETXAI789" });
  assert.match(d.find((p) => p.name === "groq").key_hint, /xAI \(Grok\) key.*gsk_/);
  assert.ok(!JSON.stringify(d).includes("SECRETXAI789"));
  assert.equal(core.describe({ GROQ_API_KEY: "gsk_ok" }).find((p) => p.name === "groq").key_hint, null);
});

test("complete: Groq first, with the 120b model, a bearer key and short reasoning", async () => {
  withFetch(() => ok("hello"));
  const r = await core.complete(KEYS, { system: "s", user: "u", json: true });
  assert.deepEqual([r.text, r.provider, r.model], ["hello", "groq", "openai/gpt-oss-120b"]);
  assert.equal(calls[0].url, "https://api.groq.com/openai/v1/chat/completions");
  assert.equal(calls[0].init.headers.Authorization, "Bearer gsk_SECRETGROQ123");
  assert.equal(calls[0].body.reasoning_effort, "low");
  assert.equal(calls[0].body.model, "openai/gpt-oss-120b");
});

test("complete: falls through rejected keys, overloaded providers and empty answers", async () => {
  withFetch((url, _i, n) => (n === 1 ? status(401) : n === 2 ? status(503) : ok("from pollinations")));
  const r = await core.complete({ ...KEYS }, { system: "s", user: "u" });
  assert.equal(r.provider, "pollinations");
  assert.deepEqual(calls.map((c) => c.url.split("/")[2]), ["api.groq.com", "openrouter.ai", "text.pollinations.ai"]);
  assert.equal(calls[2].init.headers.Authorization, undefined);  // the keyless provider gets no key
  calls.length = 0; withFetch((url, _i, n) => (n === 1 ? ok("   ") : ok("second")));
  assert.equal((await core.complete(KEYS, { system: "s", user: "u" })).provider, "openrouter");
});

test("complete: when everything fails the message explains each reason in plain words", async () => {
  withFetch((url, _i, n) => { if (n === 1) throw Object.assign(new Error("x"), { name: "AbortError" }); if (n === 2) return status(429); throw new Error("dns"); });
  await assert.rejects(() => core.complete(KEYS, { system: "s", user: "u" }), (e) => {
    assert.equal(e.status, 502);
    assert.match(e.message, /groq \(no answer within 8s\)/); assert.match(e.message, /openrouter \(rate limited/); assert.match(e.message, /pollinations \(network error/);
    assert.ok(!e.message.includes("SECRET")); return true;
  });
});

test("complete: nothing configured and everything switched off gives a clear message", async () => {
  await assert.rejects(() => core.complete({ LLM_ENABLED: "false" }, { system: "s", user: "u" }), /No AI provider is active/);
  assert.deepEqual(core.describe({ LLM_PROVIDER_ORDER: "pollinations,groq", GROQ_API_KEY: "gsk_x" }).map((p) => p.name).slice(0, 2), ["pollinations", "groq"]);
});

test("handler: only POST, only from the app, only from the same site, only small bodies", async () => {
  Object.assign(process.env, KEYS); withFetch(() => ok("fine"));
  let r = res(); await llm(req({ method: "GET" }), r); assert.equal(r.code, 405);
  r = res(); await llm(req({ headers: { host: "site.example" } }), r); assert.equal(r.code, 403);
  r = res(); await llm(req({ headers: { "x-atlas": "1", host: "site.example", origin: "https://evil.example" } }), r); assert.equal(r.code, 403);
  r = res(); await llm(req({ body: { nope: 1 } }), r); assert.equal(r.code, 400);
  r = res(); await llm(req({ body: { system: "s", user: "x".repeat(25000) } }), r); assert.equal(r.code, 413);
  r = res(); await llm(req({ body: JSON.stringify({ system: "s", user: "u" }) }), r); assert.equal(r.code, 200); assert.equal(r.body.text, "fine");
  assert.equal(r.headers["Cache-Control"], "no-store");
});

test("handler: failures come back as 502 with reasons, and no secret ever appears in a response", async () => {
  Object.assign(process.env, KEYS); withFetch(() => status(500));
  const r = res(); await llm(req(), r);
  assert.equal(r.code, 502); assert.equal(r.body.error.code, "ai_unavailable");
  const text = JSON.stringify(r.body); assert.ok(!/SECRET/.test(text) && !text.includes("gsk_"));
  const none = res(); delete process.env.GROQ_API_KEY; delete process.env.OPENROUTER_API_KEY; process.env.LLM_ENABLED = "false"; await llm(req(), none); assert.equal(none.code, 503);
});

test("diagnostics: status is open to read, the live test needs the app header, and no secret is shown", async () => {
  Object.assign(process.env, KEYS);
  let r = res(); await diag(req({ method: "GET", headers: { host: "site.example" } }), r);
  assert.equal(r.code, 200); assert.equal(r.body.engine, "browser"); assert.equal(r.body.llm.providers[0].name, "groq");
  assert.ok(!JSON.stringify(r.body).includes("SECRET"));
  r = res(); await diag(req({ method: "GET", query: { probe: "1" }, headers: { host: "site.example" } }), r); assert.equal(r.code, 403);
  withFetch((url) => (url.includes("groq") ? ok("OK") : status(401)));
  r = res(); await diag(req({ method: "GET", query: { probe: "1" } }), r);
  assert.equal(r.code, 200);
  assert.deepEqual(r.body.probe.results.map((x) => [x.provider, x.ok]), [["groq", true], ["openrouter", false], ["pollinations", false]]);
  assert.match(r.body.probe.results[1].detail, /key was rejected/);
  assert.ok(!JSON.stringify(r.body).includes("SECRET"));
});
