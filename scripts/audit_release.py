"""Release audit: mechanical checks of the docs-versus-code claims. Run: python scripts/audit_release.py"""
from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

FORBIDDEN_IN_CORE = {"os", "pathlib", "sqlite3", "socket", "urllib", "requests", "subprocess", "httpx", "duckdb", "fastapi", "yaml", "langgraph", "langchain_core", "shutil"}
SDKS = {"duckdb", "httpx", "langgraph", "langchain_core"}
ENGINE_PURE = ["text.ts", "ingest.ts", "profile.ts", "relationships.ts", "joins.ts", "kpi.ts"]


def names_in(text: str, pattern: str) -> set[str]:
    return set(re.findall(pattern, text))


def env_names_in_example() -> set[str]:
    out = set()
    for line in (ROOT / ".env.example").read_text().splitlines():
        out |= set(re.findall(r"\b([A-Z][A-Z0-9]+(?:_[A-Z0-9]+)+)\b", line)) if line.lstrip().startswith("#") else set(re.findall(r"^([A-Z][A-Z0-9_]+)=", line.strip()))
    return out


def py_files(sub: str):
    return [p for p in (ROOT / sub).rglob("*.py") if "__pycache__" not in p.parts]


def imports_of(path: Path) -> set[str]:
    out = set()
    for n in ast.walk(ast.parse(path.read_text())):
        if isinstance(n, ast.Import):
            out |= {a.name.split(".")[0] for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.level == 0 and n.module:
            out.add(n.module.split(".")[0])
    return out


def run() -> list[tuple[str, bool, str]]:
    res: list[tuple[str, bool, str]] = []
    add = lambda name, ok, detail="": res.append((name, bool(ok), detail))

    example = env_names_in_example()
    settings_src = (ROOT / "configs" / "settings.py").read_text()
    py_env = names_in(settings_src, r'e\.get\("([A-Z_]+)"') | names_in(settings_src, r'e\["([A-Z_]+)"\]')
    add("env vars: every setting read by the Python engine is in .env.example", py_env - {"VERCEL"} <= example, f"missing: {sorted(py_env - {'VERCEL'} - example)}")
    node_src = (ROOT / "api" / "_lib" / "llm-core.js").read_text()
    node_env = {n for call in re.findall(r"first\(env,([^)]*)\)", node_src) for n in re.findall(r'"([A-Z][A-Z0-9_]+)"', call)} | names_in(node_src, r"env\.([A-Z][A-Z0-9_]+)")
    add("env vars: every setting read by the Vercel function is in .env.example", node_env <= example, f"missing: {sorted(node_env - example)}")
    add("env vars: the frontend reads NEXT_PUBLIC_API_URL", "NEXT_PUBLIC_API_URL" in (ROOT / "frontend/lib/api.ts").read_text() and "NEXT_PUBLIC_API_URL" in example)

    bad = [ln for ln in (ROOT / "requirements.txt").read_text().splitlines() if ln.strip() and not ln.startswith("#") and "==" not in ln]
    add("requirements.txt is fully pinned", not bad, str(bad))
    pkg = json.loads((ROOT / "frontend/package.json").read_text())
    loose = [k for d in (pkg["dependencies"], pkg["devDependencies"]) for k, v in d.items() if not re.fullmatch(r"\d+\.\d+\.\d+", v)]
    add("frontend/package.json is fully pinned", not loose, str(loose))

    core_bad = {p.name: imports_of(p) & FORBIDDEN_IN_CORE for p in py_files("src/dataforge/core") if imports_of(p) & FORBIDDEN_IN_CORE}
    add("R1/R2: Python core/ imports no network, disk, UI or SDK modules", not core_bad, str(core_bad))
    sdk_bad = [str(p.relative_to(ROOT)) for sub in ("src/dataforge/core", "src/dataforge/services", "src/dataforge/schemas", "api") for p in py_files(sub) if imports_of(p) & SDKS]
    add("R2: Python SDKs are imported only in adapters/", not sdk_bad, str(sdk_bad))
    eng_bad = [n for n in ENGINE_PURE if re.search(r"\bfetch\(|\bdocument\.|\bwindow\.|localStorage|indexedDB|\bprocess\.env", (ROOT / "frontend/engine" / n).read_text())]
    add("R1: the browser engine's rule modules do no network, storage or page access", not eng_bad, str(eng_bad))

    hard = []
    for sub in ("src", "api", "configs", "frontend/app", "frontend/components", "frontend/lib", "frontend/engine"):
        for p in (ROOT / sub).rglob("*"):
            if p.is_file() and p.suffix in {".py", ".ts", ".tsx", ".js"} and "node_modules" not in p.parts and "__tests__" not in p.parts and re.search(r"https?://(localhost|127\.0\.0\.1)", p.read_text()):
                hard.append(str(p.relative_to(ROOT)))
    add("R16: no hard-coded localhost URLs in source", not hard, str(hard))

    pat = re.compile(r"(sk-[A-Za-z0-9_-]{20,}|gsk_[A-Za-z0-9]{20,}|xai-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{30,})")
    skip = {"node_modules", ".next", "out"}
    leaks = [str(p.relative_to(ROOT)) for p in ROOT.rglob("*") if p.is_file() and not (set(p.parts) & skip) and p.suffix in {".py", ".ts", ".tsx", ".js", ".mjs", ".md", ".json", ".yaml", ".yml", ".example", ".txt"} and pat.search(p.read_text(errors="ignore"))]
    add("no API keys or tokens in the repository", not leaks, str(leaks))
    public_secret = [str(p.relative_to(ROOT)) for sub in ("frontend/app", "frontend/components", "frontend/lib", "frontend/engine") for p in (ROOT / sub).rglob("*.ts*") if re.search(r"NEXT_PUBLIC_[A-Z_]*(KEY|TOKEN|SECRET)", p.read_text())]
    add("no key can be exposed to the browser (no NEXT_PUBLIC_*KEY variables)", not public_secret, str(public_secret))

    vj = json.loads((ROOT / "vercel.json").read_text())
    ignore = (ROOT / ".vercelignore").read_text()
    fn_ok = all((ROOT / f).is_file() for f in vj["functions"]) and set(vj["functions"]) == {"api/llm.js", "api/diagnostics.js"}
    add("vercel.json: static output plus exactly the two Node functions, which exist", vj["outputDirectory"] == "frontend/out" and fn_ok)
    add("Vercel never sees the Python engine (.vercelignore)", all(x in ignore for x in ("api/*.py", "requirements.txt", "pyproject.toml", "src")))

    from api.main import app
    routes = {f"{m.upper()} {path}" for path, ops in app.openapi()["paths"].items() for m in ops if path.startswith("/api")}
    doc_set = {f"{m} {p}" for m, p in re.findall(r"`(GET|POST|DELETE) (/api/[a-z/]+)`", (ROOT / "docs/api.md").read_text())}
    add("docs/api.md lists exactly the implemented Python routes", routes == doc_set, f"undocumented: {sorted(routes - doc_set)}; not implemented: {sorted(doc_set - routes)}")

    readme = (ROOT / "README.md").read_text() if (ROOT / "README.md").exists() else ""
    add("README has no unresolved placeholders", bool(readme) and "{{" not in readme)
    add("README embeds every generated figure", all(f"docs/assets/{n}" in readme for n in ("baseline_ladder.png", "ablation_delta.png", "threshold_sensitivity.png", "latency_breakdown.png", "architecture_overview.png")))
    add("README has exactly the required 11 numbered sections", len(re.findall(r"^## .*(?:🎯|💡|📊|🏗️|🔄|🧮|📈|🚀|📁|🔍|📄)", readme, re.M)) == 11)
    add("LICENSE is MIT", "MIT License" in (ROOT / "LICENSE").read_text())

    cfg = (ROOT / "configs/thresholds.yaml").read_text()
    add("thresholds.yaml has no placeholder markers", "PLACEHOLDER" not in cfg)
    sel = json.loads((ROOT / "eval/results/threshold_selection.json").read_text())
    from configs.settings import load_thresholds
    th = load_thresholds(ROOT / "configs/thresholds.yaml")
    add("thresholds.yaml matches the experiment that chose it", abs(th.accept - sel["accept"]) < 1e-9 and abs(th.review - sel["review"]) < 1e-9)
    from scripts.sync_thresholds import render
    add("the browser engine uses exactly the same thresholds (frontend/engine/thresholds.json)", (ROOT / "frontend/engine/thresholds.json").read_text() == render())
    stale = [n for n in ("baselines", "ablations", "latency", "grounding", "browser_latency") if not (ROOT / f"eval/results/{n}.json").exists()]
    add("committed evaluation results exist", not stale, str(stale))
    manifest = json.loads((ROOT / "frontend/public/samples/manifest.json").read_text())
    add("the example files shipped with the app exist", all((ROOT / "frontend/public/samples" / n).is_file() for n in manifest["files"]) and (ROOT / "frontend/public/demo/eval.json").is_file())
    add("the browser-engine tests, function tests and parity check exist", all((ROOT / f).is_file() for f in ("frontend/engine/__tests__/engine.test.ts", "tests/node/functions.test.mjs", "scripts/parity_check.py")))
    return res


if __name__ == "__main__":
    results = run()
    for name, ok, detail in results:
        print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"   <- {detail}" if not ok and detail else ""))
    failed = [r for r in results if not r[1]]
    print(f"\n{len(results) - len(failed)}/{len(results)} checks passed")
    raise SystemExit(1 if failed else 0)
