"use strict";
const core = require("./_lib/llm-core");

/** POST /api/llm  { system, user, json }  ->  { text, provider, model, ms }. Runs on Vercel as a Node function; keys never leave the server. */
module.exports = async function handler(req, res) {
  res.setHeader("Cache-Control", "no-store");
  if (req.method !== "POST") return res.status(405).json({ error: { code: "method_not_allowed", message: "Use POST." } });
  const blocked = core.guard(req);
  if (blocked) return res.status(blocked.status).json({ error: { code: "forbidden", message: blocked.message } });
  let b = req.body;
  if (typeof b === "string") { try { b = JSON.parse(b); } catch { b = null; } }
  if (!b || typeof b.system !== "string" || typeof b.user !== "string") return res.status(400).json({ error: { code: "invalid_request", message: "Send { system, user } as JSON." } });
  if (b.system.length + b.user.length > core.MAX_INPUT_CHARS) return res.status(413).json({ error: { code: "payload_too_large", message: "The request is too long." } });
  try { return res.status(200).json(await core.complete(process.env, { system: b.system, user: b.user, json: !!b.json })); }
  catch (e) { return res.status(e.status || 500).json({ error: { code: "ai_unavailable", message: e.message, failures: e.failures || [] } }); }
};
