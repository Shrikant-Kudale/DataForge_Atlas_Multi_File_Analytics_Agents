# Runbook

**Start locally:** `cd frontend && npm install && npm run dev` (the whole app). For the AI helper locally also run `python dev.py`.
**Is the AI helper connected?** Open the site, More, System check, then Test it now. Or open `/api/diagnostics` on your site (no secrets are shown).
**LLM is slow or failing:** nothing breaks; the trace page shows which provider failed and that a template was used. Set `LLM_ENABLED=false` to skip model calls entirely.
**A join looks wrong:** open Sources, select the edge, read the feature bars and the orphan and fan-out numbers; reject the link and re-run.
**Regenerate evidence:** `make eval`, then `make demo-data`, then `make readme`.
**After changing an environment variable on Vercel you must redeploy.**
**Vercel deploy:** import the repo; `vercel.json` sets install, build, output and the `/api/*` rewrite. Add `OPENROUTER_API_KEY` or `GROQ_API_KEY` as project environment variables only if you want those providers.
