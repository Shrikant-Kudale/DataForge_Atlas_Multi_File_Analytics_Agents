"""How often does the numeric grounding guard catch a wrong number? Run: python -m eval.benchmarks.grounding

Method: take the deterministic narrative of each test dataset, corrupt ONE number at a time, and check the guard flags it.
The false-positive rate is the share of untouched narratives it flags. No LLM is involved, so this measures the guard, not an LLM."""
from __future__ import annotations

import re

from eval.common import TEST_SEEDS, save, th_default
from dataforge.core.grounding import _DATE, _NUM, check_grounding
from dataforge.services.pipeline import Pipeline
from eval.synth import generate


def corrupt(text: str, m: re.Match) -> str | None:
    sign, digits, pct, suffix = m.groups()
    raw = digits.replace(",", "")
    x = float(raw)
    decimals = len(raw.split(".")[1]) if "." in raw else 0
    y = x * 1.07 if x > 0 else x + 1
    new = f"{y:,.{decimals}f}"
    if new.replace(",", "") == raw:
        new = f"{x + 1:,.{decimals}f}"
    start = m.start(2)
    return text[:start] + new + text[m.end(2):]


def main() -> dict:
    th = th_default()
    pipe = Pipeline(th)
    tested = caught = clean = false_pos = 0
    for s in TEST_SEEDS[:10]:
        ds = generate(s)
        r = pipe.run(list(ds.files.items()))
        allowed = [f.value for f in r.narrative.facts]
        text = r.narrative.text
        clean += 1
        false_pos += check_grounding(text, allowed, th.ignore_small_int_max).fraction < 1.0
        cleaned = _DATE.sub(" ", text)
        for m in list(_NUM.finditer(cleaned)):
            if m.group(2).replace(",", "").replace(".", "").isdigit() and float(m.group(2).replace(",", "")) <= th.ignore_small_int_max and "." not in m.group(2) and not m.group(3) and not m.group(4):
                continue
            bad = corrupt(cleaned, m)
            tested += 1
            caught += check_grounding(bad, allowed, th.ignore_small_int_max).fraction < 1.0
    out = {"narratives": clean, "false_positive_narratives": false_pos, "single_number_corruptions": tested, "caught": caught,
           "detection_rate": caught / tested if tested else None, "note": "Template narratives only; the LLM path was not measured (no provider access in the build environment)."}
    save("grounding.json", out)
    return out


if __name__ == "__main__":
    print(main())
