"use strict";
/** AI-provider logic shared by the Vercel functions. Keys come only from environment variables and are never returned. */

const DEFAULT_ORDER = ["groq", "openrouter", "pollinations"];
const BUDGET_MS = 8000;
const MAX_INPUT_CHARS = 20000;

const first = (env, ...names) => { for (const n of names) { const v = env[n]; if (v && String(v).trim()) return String(v).trim(); } return null; };

function settings(env) {
  return {
    enabled: String(env.LLM_ENABLED ?? "true").toLowerCase() !== "false",
    order: (env.LLM_PROVIDER_ORDER ? String(env.LLM_PROVIDER_ORDER).split(",") : DEFAULT_ORDER).map((s) => s.trim().toLowerCase()).filter(Boolean),
    groq: { key: first(env, "GROQ_API_KEY", "GROK_API_KEY"), model: first(env, "GROQ_MODEL", "GROK_MODEL") || "openai/gpt-oss-20b", url: first(env, "GROQ_URL") || "https://api.groq.com/openai/v1/chat/completions", envKey: "GROQ_API_KEY" },
    openrouter: { key: first(env, "OPENROUTER_API_KEY"), model: first(env, "LLM_MODEL") || "openrouter/free", url: first(env, "OPENROUTER_URL") || "https://openrouter.ai/api/v1/chat/completions", envKey: "OPENROUTER_API_KEY" },
    pollinations: { key: first(env, "POLLINATIONS_API_KEY"), model: first(env, "POLLINATIONS_MODEL") || "openai", url: first(env, "POLLINATIONS_URL") || "https://text.pollinations.ai/openai", envKey: "POLLINATIONS_API_KEY" },
  };
}

const NEEDS_KEY = { groq: true, openrouter: true, pollinations: false };

/** A wrong kind of key is the most common setup mistake; say so without ever revealing the key. */
function keyHint(name, key) {
  if (!key) return null;
  if (name === "groq" && key.startsWith("xai-")) return "This looks like an xAI (Grok) key. Groq keys start with gsk_ and come from console.groq.com.";
  if (name === "groq" && !key.startsWith("gsk_")) return "Groq keys normally start with gsk_. Check that you copied the whole key from console.groq.com.";
  if (name === "openrouter" && !key.startsWith("sk-or-")) return "OpenRouter keys normally start with sk-or-.";
  return null;
}

function describe(env) {
  const s = settings(env);
  const rows = ["groq", "openrouter", "pollinations"].map((name) => {
    const p = s[name], pos = s.order.indexOf(name);
    const hasKey = !!p.key;
    return { name, model: p.model, needs_key: NEEDS_KEY[name], has_key: hasKey, env_key: p.envKey, active: s.enabled && pos >= 0 && (hasKey || !NEEDS_KEY[name]), position: pos >= 0 ? pos + 1 : null, key_hint: keyHint(name, p.key) };
  });
  return rows.sort((a, b) => (a.position === null) - (b.position === null) || (a.position || 0) - (b.position || 0));
}

const active = (env) => describe(env).filter((p) => p.active).map((p) => ({ ...settings(env)[p.name], name: p.name }));

function body(p, system, user, json) {
  const b = { model: p.model, temperature: 0.2, max_tokens: 900, messages: [{ role: "system", content: system }, { role: "user", content: user }] };
  if (/gpt-oss/i.test(p.model) && p.name === "groq") b.reasoning_effort = "low";  // keep the thinking short so the answer fits
  if (json && p.name !== "pollinations") b.response_format = { type: "json_object" };
  return b;
}

async function post(p, payload, fetchImpl, budgetMs) {
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), budgetMs);
  try {
    const headers = { "Content-Type": "application/json" };
    if (p.key) headers.Authorization = `Bearer ${p.key}`;
    if (p.name === "openrouter") { headers["HTTP-Referer"] = "https://dataforge-atlas.vercel.app"; headers["X-Title"] = "DataForge Atlas"; }
    return await fetchImpl(p.url, { method: "POST", headers, body: JSON.stringify(payload), signal: ctl.signal });
  } finally { clearTimeout(timer); }
}

function explainStatus(status) {
  if (status === 401 || status === 403) return "the key was rejected";
  if (status === 404) return "the endpoint or model name is wrong";
  if (status === 429) return "rate limited or out of free quota";
  if (status >= 500) return "the provider is overloaded or down";
  return `HTTP ${status}`;
}

const explainError = (e) => (e && e.name === "AbortError" ? `no answer within ${BUDGET_MS / 1000}s` : "network error reaching the provider");

async function complete(env, { system, user, json }, fetchImpl = globalThis.fetch) {
  const providers = active(env);
  if (!providers.length) { const e = new Error("No AI provider is active. Add GROQ_API_KEY in your environment variables."); e.status = 503; throw e; }
  const failures = [];
  for (const p of providers) {
    const t0 = Date.now();
    try {
      const r = await post(p, body(p, system, user, json), fetchImpl, BUDGET_MS);
      if (!r.ok) { failures.push({ provider: p.name, reason: explainStatus(r.status) }); continue; }
      const data = await r.json();
      const text = String(data?.choices?.[0]?.message?.content ?? "").trim();
      if (!text) { failures.push({ provider: p.name, reason: "empty reply" }); continue; }
      return { text, provider: p.name, model: p.model, ms: Date.now() - t0 };
    } catch (e) { failures.push({ provider: p.name, reason: explainError(e) }); }
  }
  const err = new Error("Every AI provider failed: " + failures.map((f) => `${f.provider} (${f.reason})`).join("; "));
  err.status = 502; err.failures = failures;
  throw err;
}

async function probe(env, fetchImpl = globalThis.fetch) {
  const out = [];
  for (const p of active(env)) {
    const t0 = Date.now();
    let ok = false, detail = "";
    try {
      const r = await post(p, { ...body(p, "You answer in one word.", "Reply with the single word OK.", false), max_tokens: 60 }, fetchImpl, BUDGET_MS);
      if (!r.ok) detail = `${explainStatus(r.status)} (HTTP ${r.status})`;
      else { const d = await r.json(); ok = !!String(d?.choices?.[0]?.message?.content ?? "").trim(); detail = ok ? "answered" : "answered with an empty reply"; }
    } catch (e) { detail = explainError(e); }
    out.push({ provider: p.name, model: p.model, ok, latency_ms: Date.now() - t0, detail });
  }
  return out;
}

/** Cheap guards so the proxy is not an open relay for your quota: same-site browser calls only, small bodies, one method. */
function guard(req) {
  const h = req.headers || {};
  if (h["x-atlas"] !== "1") return { status: 403, message: "This endpoint is for the DataForge app only." };
  const origin = h.origin;
  if (origin) { try { if (new URL(origin).host !== h.host) return { status: 403, message: "Cross-site calls are not allowed." }; } catch { return { status: 403, message: "Bad origin." }; } }
  return null;
}

module.exports = { settings, describe, complete, probe, guard, keyHint, MAX_INPUT_CHARS };
