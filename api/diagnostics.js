"use strict";
const core = require("./_lib/llm-core");

/** GET /api/diagnostics (what is configured, no secrets); add ?probe=1 for one tiny live call per active provider. */
module.exports = async function handler(req, res) {
  res.setHeader("Cache-Control", "no-store");
  if (req.method !== "GET") return res.status(405).json({ error: { code: "method_not_allowed", message: "Use GET." } });
  const wantsProbe = String((req.query || {}).probe || "") === "1";
  if (wantsProbe) {  // the live test spends a little quota, so only the app itself may trigger it; the plain status is safe to open in a browser
    const blocked = core.guard(req);
    if (blocked) return res.status(blocked.status).json({ error: { code: "forbidden", message: blocked.message } });
  }
  const s = core.settings(process.env);
  const out = { status: "ok", runtime: "vercel", hosted: true, engine: "browser", llm: { enabled: s.enabled, provider_budget_s: 8, providers: core.describe(process.env) } };
  if (wantsProbe) out.probe = { tested: true, results: await core.probe(process.env) };
  return res.status(200).json(out);
};
