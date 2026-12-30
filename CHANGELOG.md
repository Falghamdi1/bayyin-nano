# Changelog

## What the bootcamp team built (one-day challenge, Tuwaiq Academy GenAI Bootcamp)

- The idea and the architecture: one model call to rewrite a formal Arabic
  notice in plain Arabic, then a check written in code, not a second model.
- The Qwen2.5-3B-Instruct pipeline (`src/model.py`, `src/prompts.py`,
  `src/pipeline.py`), with lazy model loading and the notice wrapped as JSON
  data to resist prompt injection.
- The first gate (`src/gate.py`): compare the digits in the original and the
  rewrite, with Arabic-Indic digits normalised and self-tests for that bug.
- The Gradio interface and the WCAG-checked colour palette.
- Three notebooks (`notebooks/`), the 10 test notices (`data/test_notices.json`),
  and a Colab version with a richer gate and an ALLaM integration.

Those files are kept as they were in the notebooks folder; the frozen gate and
prompt live in `eval/baselines/` for comparison.

## After the bootcamp

### Evaluation (new)

- **Corrected a published result.** The README reported "10/10 meaning
  preserved, 10/10 simpler (human-judged)". The evaluation notebook
  (`arabic_simplifier_s2.ipynb`) set both fields to `True` inside the loop
  that generated the outputs, before anyone read them; no human judgment was
  recorded, and `s1`'s fields were never filled in. Re-reading the 10 recorded `s2` outputs against a written rubric, 8
  contain a critical error (one is just "7 10% 2%"). The claim is withdrawn
  and replaced by the measured results in `eval/results/`.
- Added a reproducible evaluation (`eval/`): 42 synthetic notices with
  faithful references, 21 labelled corruption types, frozen baselines, a
  GPU run of seven configurations, and a manual review of 168 real outputs
  (four configurations) with a recorded reason per label.

### The check (rewritten)

- `src/facts.py` (new): typed facts with exact offsets: amounts and currencies,
  percentages (also written as words), durations with unit normalisation
  ("أسبوعين" = "14 يوماً", "90 يوماً" ≠ "3 أشهر"), counts, Arabic number words,
  Gregorian/Levantine/Hijri dates, numeric dates, weekdays, clock times
  (including "التاسعة صباحاً"), reference numbers, IBANs, phone numbers, URLs,
  e-mails and legal references ("المادة 12"). Dates, times and durations keep
  the word that anchors them (قبل، بعد، حتى، خلال، لمدة).
- `src/gate.py` (rewritten): errors for missing, changed or added facts, a
  flipped deadline direction (also around events such as "قبل انتهاء"),
  foreign-script or non-Arabic output, lost content and truncation; review
  warnings for negation, conditions, restrictions, scope, obligation,
  permission, possibility, bounds, invented penalties and lost deadline
  anchors. The bootcamp gate's own self-tests still pass unchanged.
- Measured: the bootcamp gate flagged 27.7% of 368 injected errors; the new
  gate flags 97.3% (74.7% blocked) with 2.6% of faithful rewrites blocked
  (`eval/results/validator_benchmark.md`).

### Generation

- Greedy decoding instead of sampling: the same notice gives the same answer.
- No repetition penalty. It also penalises tokens already in the prompt, i.e.
  the numbers the rewrite must copy; removing it raised kept facts from 92% to
  99% in the ablation.
- Foreign-script tokens are blocked during generation (Latin too, unless the
  notice contains Latin text) instead of deleting characters afterwards, which
  is what produced broken words in the notebooks. Outputs with Chinese or
  English leaking in went from 16 of 42 to 0.
- A rewritten prompt with one worked example; end-of-sequence-aware
  truncation; output length sized to the notice; input validation (Arabic
  required, chat-control markers rejected).

### Interface

- The Colab notebook's interface became `ui.py`, shared with `app.py` (whose
  simpler layout it replaced), restyled in the project's purple palette and
  made to run on Gradio 5 and 6 (commit 758905e).
- An evidence panel: every fact the code found in the original, marked kept,
  missing, changed (with what it became) or added, the review points in plain
  Arabic, and a side-by-side comparison with the facts highlighted. All text
  is escaped.
- A fourth review state ("facts intact, some points need your review").
- `python app.py --preview` runs the interface with hand-written replies and
  the real checks, without a model; `--share` prints a temporary public link.
- Every result was written to a temporary download file that stayed on disk
  until the app stopped. The app now deletes its copy after two minutes, and
  Gradio deletes the copy it serves after one to two hours (was a day).
  Server errors are logged without the notice text.
- The app listens on 127.0.0.1 unless `GRADIO_SERVER_NAME` says otherwise
  (was 0.0.0.0, which opened it to the whole local network).

### Engineering

- 109 tests (`tests/`), including a regression guard on the measured
  detection and false-alarm rates. GitHub Actions runs them and the
  validator benchmark on every push.
- Dependencies pinned to what was evaluated (transformers ≥ 4.56, Gradio 5 or 6).
- Deployment set-up: Hugging Face Spaces front matter and the ZeroGPU
  decorator (a no-op elsewhere), `DEPLOYMENT.md` and `DEMO_RUNBOOK.md`. The
  Space has no GPU assigned, so there is no permanent public deployment.
