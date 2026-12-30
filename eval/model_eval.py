"""
End-to-end evaluation: real generations on the evaluation notices, scored by
the deterministic checker.

    python -m eval.model_eval                       # all configurations
    python -m eval.model_eval --configs improved    # one configuration
    python -m eval.model_eval --limit 5             # quick smoke run

Needs the model weights and, realistically, a CUDA GPU. Each configuration
changes one thing relative to the previous one, so the table shows which
change helped:

  bootcamp         bootcamp prompt and settings as shipped (sampling, temp 0.3,
                   repetition penalty 1.1, 250 new tokens), seeded
  v1_greedy        same prompt, greedy decoding
  v1_greedy_norep  same prompt, greedy, no repetition penalty
  v2_no_suppress   current prompt (rules + one example), greedy, no penalty
  improved         current prompt + foreign-script tokens blocked = the app

Two more were run to test that choice:

  v1_norep_suppress  bootcamp prompt with the app's decoding (greedy, no
                     penalty, foreign scripts blocked): is the prompt needed?
  v3                 a stricter prompt candidate (eval/prompt_candidates.py);
                     not adopted, see eval/results/manual_review.md

Outputs go to eval/results/model_runs/<config>.jsonl; the summary to
eval/results/model_eval.json and .md. The scorer is the same gate the app
uses, so these numbers say what the gate sees, not whether a human would
judge the meaning preserved; see eval/results/manual_review.md for that.
"""

from __future__ import annotations

import argparse
import difflib
import json
import sys
import re
import statistics
import time
from collections import Counter
from pathlib import Path

from eval import prompt_candidates
from eval.baselines import prompt_v1
from src import facts as F
from src import gate, model, pipeline, prompts

ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / "results"
RUNS = RESULTS / "model_runs"


def _v1_messages(notice):
    return prompt_v1.build_messages(notice)


def _v2_messages(notice):
    return prompts.build_messages(notice)


CONFIGS = {
    "bootcamp": dict(
        messages=_v1_messages, greedy=False, temperature=0.3, top_p=0.9, repetition_penalty=1.1,
        suppress_scripts=False, max_new_tokens=lambda n: 250, tidy=False,
    ),
    "v1_greedy": dict(
        messages=_v1_messages, greedy=True, repetition_penalty=1.1, suppress_scripts=False,
        max_new_tokens=lambda n: 250, tidy=False,
    ),
    "v1_greedy_norep": dict(
        messages=_v1_messages, greedy=True, repetition_penalty=1.0, suppress_scripts=False,
        max_new_tokens=lambda n: 250, tidy=False,
    ),
    "v2_no_suppress": dict(
        messages=_v2_messages, greedy=True, repetition_penalty=1.0, suppress_scripts=False,
        max_new_tokens=prompts.max_new_tokens_for, tidy=True,
    ),
    "improved": dict(
        messages=_v2_messages, greedy=True, repetition_penalty=1.0, suppress_scripts=True,
        max_new_tokens=prompts.max_new_tokens_for, tidy=True,
    ),
    # Ablations added after reading the outputs above.
    "v1_norep_suppress": dict(
        messages=_v1_messages, greedy=True, repetition_penalty=1.0, suppress_scripts=True,
        max_new_tokens=prompts.max_new_tokens_for, tidy=True,
    ),
    "v3": dict(
        messages=lambda n: prompt_candidates.v3_messages(n), greedy=True, repetition_penalty=1.0,
        suppress_scripts=True, max_new_tokens=prompts.max_new_tokens_for, tidy=True,
    ),
}

_SENT = re.compile(r"[.؟!?\n]+")


def readability(text: str) -> dict:
    """Crude, transparent proxies only: words per sentence and letters per word."""
    sentences = [s for s in _SENT.split(text) if F.script_stats(s)["arabic_words"]]
    words = [t.text for t in F.tokenize(F.prepare(text)) if re.search(r"[ء-ي]", t.text)]
    letters = [len(re.findall(r"[ء-ي]", w)) for w in words]
    return {
        "words": len(words),
        "words_per_sentence": round(len(words) / max(1, len(sentences)), 2),
        "letters_per_word": round(sum(letters) / max(1, len(words)), 2),
    }


def run_config(name: str, notices: list[dict]) -> list[dict]:
    cfg = CONFIGS[name]
    rows = []
    for idx, n in enumerate(notices):
        src = n["source"]
        t0 = time.perf_counter()
        res = model.ask(
            cfg["messages"](src),
            max_new_tokens=cfg["max_new_tokens"](src),
            greedy=cfg["greedy"],
            repetition_penalty=cfg["repetition_penalty"],
            suppress_scripts=cfg["suppress_scripts"],
            allow_latin=bool(re.search(r"[A-Za-z]", src)),
            temperature=cfg.get("temperature", 0.3),
            top_p=cfg.get("top_p", 0.9),
            seed=1000 + idx,
        )
        seconds = time.perf_counter() - t0
        out = pipeline.tidy(res["reply"]) if cfg["tidy"] else res["reply"]
        chk = gate.check(src, out, truncated=res["truncated"])
        rows.append(
            {
                "id": n["id"],
                "config": name,
                "source": src,
                "output": out,
                "seconds": round(seconds, 2),
                "input_tokens": res["input_tokens"],
                "output_tokens": res["output_tokens"],
                "truncated": res["truncated"],
                "passed": chk["passed"],
                "findings": [{"code": f["code"], "severity": f["severity"]} for f in chk["findings"]],
                "facts": [{"kind": f["kind"], "text": f["text"], "status": f["status"]} for f in chk["facts"]],
                "added": [a["text"] for a in chk["added"]],
                "readability_out": readability(out),
                "readability_src": readability(src),
            }
        )
        print(f"  {name} {n['id']}: {'PASS' if chk['passed'] else 'BLOCK'} {seconds:5.1f}s  {out[:70]}")
    return rows


def summarize(rows: list[dict]) -> dict:
    n = len(rows)
    facts = [f for r in rows for f in r["facts"]]
    kept = sum(f["status"] in ("preserved", "unit_dropped", "unit_added") for f in facts)
    errors = Counter(f["code"] for r in rows for f in r["findings"] if f["severity"] == "error")
    warnings = Counter(f["code"] for r in rows for f in r["findings"] if f["severity"] == "warning")
    ratio = [r["readability_out"]["words"] / max(1, r["readability_src"]["words"]) for r in rows]
    near_copies = sum(
        difflib.SequenceMatcher(None, F.loose(r["source"]).split(), F.loose(r["output"]).split()).ratio() >= 0.9
        for r in rows
    )
    return {
        "near_copies": near_copies,
        "n": n,
        "passed": sum(r["passed"] for r in rows),
        "clean": sum(not r["findings"] for r in rows),
        "outputs_with_fact_errors": sum(
            any(f["code"] in ("missing", "changed", "unit_changed", "added", "relation_changed") for f in r["findings"])
            for r in rows
        ),
        "source_facts": len(facts),
        "facts_kept": kept,
        "facts_kept_pct": round(100 * kept / max(1, len(facts)), 1),
        "added_facts": sum(len(r["added"]) for r in rows),
        "foreign_script": errors.get("foreign_script", 0),
        "not_arabic": errors.get("not_arabic", 0),
        "truncated": sum(r["truncated"] for r in rows),
        "errors_by_code": dict(errors.most_common()),
        "warnings_by_code": dict(warnings.most_common()),
        "median_length_ratio": round(statistics.median(ratio), 2),
        "words_per_sentence_src": round(statistics.mean(r["readability_src"]["words_per_sentence"] for r in rows), 1),
        "words_per_sentence_out": round(statistics.mean(r["readability_out"]["words_per_sentence"] for r in rows), 1),
        "letters_per_word_src": round(statistics.mean(r["readability_src"]["letters_per_word"] for r in rows), 2),
        "letters_per_word_out": round(statistics.mean(r["readability_out"]["letters_per_word"] for r in rows), 2),
        "mean_seconds": round(statistics.mean(r["seconds"] for r in rows), 2),
        "p95_seconds": round(sorted(r["seconds"] for r in rows)[max(0, int(0.95 * n) - 1)], 2),
        "mean_output_tokens": round(statistics.mean(r["output_tokens"] for r in rows), 1),
    }


def to_markdown(summary: dict, env: dict) -> str:
    cfgs = list(summary)
    rows = [
        ("Outputs that pass the gate (no errors)", lambda s: f"{s['passed']}/{s['n']}"),
        ("…with no warnings either", lambda s: f"{s['clean']}/{s['n']}"),
        ("Outputs with a fact error (missing / changed / added / direction flipped)", lambda s: f"{s['outputs_with_fact_errors']}/{s['n']}"),
        ("Source facts kept", lambda s: f"{s['facts_kept']}/{s['source_facts']} ({s['facts_kept_pct']}%)"),
        ("Facts added that are not in the source", lambda s: str(s["added_facts"])),
        ("Foreign-script output (e.g. Chinese)", lambda s: str(s["foreign_script"])),
        ("Not Arabic", lambda s: str(s["not_arabic"])),
        ("Truncated", lambda s: str(s["truncated"])),
        ("Near-copies of the source (≥ 90% the same words): not simplified", lambda s: f"{s['near_copies']}/{s['n']}"),
        ("Median length, output ÷ source (words)", lambda s: str(s["median_length_ratio"])),
        ("Words per sentence, source → output", lambda s: f"{s['words_per_sentence_src']} → {s['words_per_sentence_out']}"),
        ("Letters per word, source → output", lambda s: f"{s['letters_per_word_src']} → {s['letters_per_word_out']}"),
        ("Mean / p95 seconds per notice", lambda s: f"{s['mean_seconds']} / {s['p95_seconds']}"),
    ]
    lines = [
        "# Model evaluation",
        "",
        f"Generated by `python -m eval.model_eval`. Model: `{env['model']}` ({env['dtype']}) on {env['device']}; "
        f"transformers {env['transformers']}, torch {env['torch']}. Notices: {env['notices']} "
        "(10 bootcamp test notices + 32 synthetic notices written for this evaluation).",
        "",
        "Every output is scored by the same deterministic gate the app uses (`src/gate.py`). "
        "These are automatic checks, not human judgments of meaning; see `manual_review.md`.",
        "",
        "| Metric | " + " | ".join(f"`{c}`" for c in cfgs) + " |",
        "|---|" + "---|" * len(cfgs),
    ]
    for label, fn in rows:
        lines.append(f"| {label} | " + " | ".join(fn(summary[c]) for c in cfgs) + " |")
    lines += ["", "## Error and warning codes", ""]
    for c in cfgs:
        lines.append(f"- `{c}`: errors {summary[c]['errors_by_code']}; warnings {summary[c]['warnings_by_code']}")
    return "\n".join(lines) + "\n"


def rescore(name: str) -> list[dict]:
    """Re-check saved outputs with the current gate (no generation)."""
    rows = [json.loads(l) for l in (RUNS / f"{name}.jsonl").read_text(encoding="utf-8").splitlines() if l]
    for r in rows:
        chk = gate.check(r["source"], r["output"], truncated=r["truncated"])
        r["passed"] = chk["passed"]
        r["findings"] = [{"code": f["code"], "severity": f["severity"]} for f in chk["findings"]]
        r["facts"] = [{"kind": f["kind"], "text": f["text"], "status": f["status"]} for f in chk["facts"]]
        r["added"] = [a["text"] for a in chk["added"]]
    with (RUNS / f"{name}.jsonl").open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    return rows


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # Arabic output, also in Windows pipes
    ap = argparse.ArgumentParser()
    ap.add_argument("--configs", default=",".join(CONFIGS))
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--rescore", action="store_true", help="re-check saved outputs with the current gate")
    args = ap.parse_args()

    if args.rescore:
        meta = json.loads((RESULTS / "model_eval.json").read_text(encoding="utf-8"))
        summary = {name: summarize(rescore(name)) for name in args.configs.split(",")}
        (RESULTS / "model_eval.json").write_text(
            json.dumps({"env": meta["env"], "summary": summary}, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        (RESULTS / "model_eval.md").write_text(to_markdown(summary, meta["env"]), encoding="utf-8")
        print(to_markdown(summary, meta["env"]))
        return

    notices = [json.loads(l) for l in (ROOT / "data" / "notices.jsonl").read_text(encoding="utf-8").splitlines() if l]
    if args.limit:
        notices = notices[: args.limit]
    RUNS.mkdir(parents=True, exist_ok=True)

    import torch
    import transformers

    tok, mdl = model.load_model()
    env = {
        "model": model.MODEL_NAME,
        "dtype": str(next(mdl.parameters()).dtype).replace("torch.", ""),
        "device": torch.cuda.get_device_name(0) if torch.cuda.is_available() else "CPU",
        "transformers": transformers.__version__,
        "torch": torch.__version__,
        "notices": len(notices),
    }

    summary = {}
    for name in args.configs.split(","):
        print(f"== {name}")
        rows = run_config(name, notices)
        with (RUNS / f"{name}.jsonl").open("w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        summary[name] = summarize(rows)

    if not args.limit:
        (RESULTS / "model_eval.json").write_text(
            json.dumps({"env": env, "summary": summary}, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        (RESULTS / "model_eval.md").write_text(to_markdown(summary, env), encoding="utf-8")
    print(to_markdown(summary, env))


if __name__ == "__main__":
    main()
