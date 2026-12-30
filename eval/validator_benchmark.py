"""
Validator benchmark: how well does each gate separate faithful rewrites from
broken ones?

    python -m eval.validator_benchmark

Compares the three gates that existed before this work (frozen copies in
eval/baselines/) with the current src/gate.py on:

  1. the 20 real model outputs recorded in the bootcamp notebooks, labelled
     ok/critical with a stated reason (eval/data/recorded_outputs.jsonl);
  2. faithful rewrites of 42 notices, which should pass (false-alarm rate);
  3. each faithful rewrite with one labelled error injected by code
     (eval/corruptions.py), which should not pass (detection rate).

"Blocked" means the gate refused to mark the text as verified. The current
gate also has non-blocking warnings; "flagged" counts blocked or warned.
The baselines have no warnings, so for them flagged == blocked.

Writes eval/results/validator_benchmark.json and .md. Needs no GPU or model.
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

from eval import corruptions as C
from eval.baselines import gate_nb, gate_s2, gate_v1
from src import gate as gate_v2

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
RESULTS = ROOT / "results"


def _baseline(fn):
    def run(src, out):
        passed = bool(fn(src, out)["passed"])
        return {"blocked": not passed, "flagged": not passed}

    return run


def _current(src, out):
    r = gate_v2.check(src, out)
    return {"blocked": not r["passed"], "flagged": bool(r["findings"]), "codes": [f["code"] for f in r["findings"]]}


GATES = {
    "v1": ("Bootcamp app gate (src/gate.py before this work)", _baseline(gate_v1.validate_preserved_facts)),
    "s2": ("Bootcamp s2 notebook gate", _baseline(gate_s2.validate_preserved_facts)),
    "nb": ("Colab notebook gate", _baseline(gate_nb.validate_preserved_facts)),
    "v2": ("Current gate (src/gate.py)", _current),
}


def _load(name):
    return [json.loads(line) for line in (DATA / name).read_text(encoding="utf-8").splitlines() if line.strip()]


def _rate(k, n):
    return {"k": k, "n": n, "pct": round(100 * k / n, 1) if n else None}


def run() -> dict:
    recorded = _load("recorded_outputs.jsonl")
    notices = _load("notices.jsonl")

    faithful, corrupted = [], []
    for row in notices:
        for variant, text in C.faithful_variants(row["reference"]).items():
            faithful.append({"id": row["id"], "variant": variant, "source": row["source"], "output": text})
        for op, text in C.corrupt_all(row["reference"], row["source"]).items():
            corrupted.append({"id": row["id"], "op": op, "source": row["source"], "output": text})

    report = {"gates": {k: v[0] for k, v in GATES.items()}, "counts": {}, "results": {}, "misses": {}, "false_alarms": {}}
    report["counts"] = {
        "recorded_outputs": len(recorded),
        "recorded_critical": sum(r["label"] == "critical" for r in recorded),
        "notices": len(notices),
        "faithful_samples": len(faithful),
        "corrupted_samples": len(corrupted),
    }

    for key, (_, fn) in GATES.items():
        res = {}
        # 1. real recorded outputs
        crit = [fn(r["source"], r["output"]) for r in recorded if r["label"] == "critical"]
        ok = [fn(r["source"], r["output"]) for r in recorded if r["label"] == "ok"]
        res["recorded_critical_blocked"] = _rate(sum(x["blocked"] for x in crit), len(crit))
        res["recorded_critical_flagged"] = _rate(sum(x["flagged"] for x in crit), len(crit))
        res["recorded_ok_blocked"] = _rate(sum(x["blocked"] for x in ok), len(ok))
        res["recorded_ok_flagged"] = _rate(sum(x["flagged"] for x in ok), len(ok))
        # 2. faithful rewrites
        fa = [(s, fn(s["source"], s["output"])) for s in faithful]
        res["faithful_blocked"] = _rate(sum(x["blocked"] for _, x in fa), len(fa))
        res["faithful_flagged"] = _rate(sum(x["flagged"] for _, x in fa), len(fa))
        report["false_alarms"][key] = [
            {"id": s["id"], "variant": s["variant"], "blocked": x["blocked"], "codes": x.get("codes", [])}
            for s, x in fa
            if x["flagged"]
        ]
        # 3. corruptions
        by_op = defaultdict(lambda: {"n": 0, "blocked": 0, "flagged": 0})
        by_cat = defaultdict(lambda: {"n": 0, "blocked": 0, "flagged": 0})
        misses = []
        for s in corrupted:
            x = fn(s["source"], s["output"])
            for bucket in (by_op[s["op"]], by_cat[C.CATEGORY[s["op"]]]):
                bucket["n"] += 1
                bucket["blocked"] += x["blocked"]
                bucket["flagged"] += x["flagged"]
            if not x["flagged"]:
                misses.append({"id": s["id"], "op": s["op"], "output": s["output"]})
        n = len(corrupted)
        res["corrupted_blocked"] = _rate(sum(b["blocked"] for b in by_op.values()), n)
        res["corrupted_flagged"] = _rate(sum(b["flagged"] for b in by_op.values()), n)
        res["by_op"] = {
            op: {"n": b["n"], "blocked": b["blocked"], "flagged": b["flagged"]} for op, b in sorted(by_op.items())
        }
        res["by_category"] = {
            c: {"n": b["n"], "blocked": b["blocked"], "flagged": b["flagged"]} for c, b in sorted(by_cat.items())
        }
        report["results"][key] = res
        report["misses"][key] = misses
    return report


def _pct(r):
    return f"{r['k']}/{r['n']} ({r['pct']}%)"


def to_markdown(rep: dict) -> str:
    g, R, c = rep["gates"], rep["results"], rep["counts"]
    lines = [
        "# Validator benchmark",
        "",
        "Generated by `python -m eval.validator_benchmark`. No model is involved: this measures the checker only.",
        "",
        f"- Real recorded outputs: {c['recorded_outputs']} ({c['recorded_critical']} labelled critical). "
        "**Development set**: the current gate's rules were written while studying these, so its numbers here are optimistic.",
        f"- Faithful rewrites (should pass): {c['faithful_samples']} from {c['notices']} notices (reference + Arabic-Indic digit variant).",
        f"- Corrupted rewrites (should not pass): {c['corrupted_samples']}, one injected error each, labelled by construction.",
        "",
        "Blocked = not marked verified. Flagged = blocked or shown a review warning (only the current gate has warnings).",
        "",
        "## Summary",
        "",
        "| Gate | Real critical outputs blocked | …flagged | Real ok outputs flagged | Faithful rewrites blocked | …flagged | Corruptions blocked | …flagged |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for k in R:
        r = R[k]
        lines.append(
            f"| {g[k]} | {_pct(r['recorded_critical_blocked'])} | {_pct(r['recorded_critical_flagged'])} | "
            f"{_pct(r['recorded_ok_flagged'])} | {_pct(r['faithful_blocked'])} | {_pct(r['faithful_flagged'])} | "
            f"{_pct(r['corrupted_blocked'])} | {_pct(r['corrupted_flagged'])} |"
        )
    lines += ["", "## Detection by error type (flagged / n)", "", "| Error injected | Category | " + " | ".join(k for k in R) + " |"]
    lines.append("|---|---|" + "---|" * len(R))
    ops = sorted(R["v2"]["by_op"], key=lambda o: (C.CATEGORY[o], o))
    for op in ops:
        cells = []
        for k in R:
            b = R[k]["by_op"].get(op, {"n": 0, "flagged": 0, "blocked": 0})
            cells.append(f"{b['flagged']}/{b['n']}")
        lines.append(f"| `{op}` | {C.CATEGORY[op]} | " + " | ".join(cells) + " |")
    lines += ["", "## Current gate: corruptions it does not flag", ""]
    for m in rep["misses"]["v2"]:
        lines.append(f"- `{m['op']}` on {m['id']}: {m['output']}")
    lines += ["", "## Current gate: faithful rewrites it flags (false alarms)", ""]
    for f in rep["false_alarms"]["v2"]:
        lines.append(f"- {f['id']} ({f['variant']}): {'blocked' if f['blocked'] else 'warning only'}: {', '.join(f['codes'])}")
    return "\n".join(lines) + "\n"


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # Arabic output, also in Windows pipes
    rep = run()
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "validator_benchmark.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    md = to_markdown(rep)
    (RESULTS / "validator_benchmark.md").write_text(md, encoding="utf-8")
    print(md)


if __name__ == "__main__":
    main()
