# Evaluation

Three independent measurements, each reproducible with one command. All
numbers in the project README come from files in `results/`.

| What | Command | Needs | Output |
|---|---|---|---|
| Can the checker tell faithful rewrites from broken ones? | `python -m eval.validator_benchmark` | nothing (no model) | `results/validator_benchmark.md` |
| What does the real model produce under each configuration? | `python -m eval.model_eval` | GPU + model weights | `results/model_eval.md`, `results/model_runs/*.jsonl` |
| Do the outputs actually keep the meaning, and does the checker agree? | `python -m eval.manual_review` | the labels in `data/manual_labels.jsonl` | `results/manual_review.md` |

`python -m eval.model_eval --rescore` re-checks the saved outputs with the
current gate without generating again.

## Data

- `data/notices.jsonl`: 42 notices. 10 are the bootcamp test notices
  (`data/test_notices.json`); 32 were written for this evaluation to cover what
  the bootcamp set did not: several dates, Arabic-Indic digits, thousands
  separators, decimals, percentages written as words, reference numbers,
  IBANs, phone numbers, URLs, e-mails, Hijri dates, clock times written as
  words, exceptions, eligibility conditions, "at least", contradictory
  deadlines, mixed Arabic and English, no numbers at all, and one long
  multi-part notice. **All are synthetic.** None is a real official notice;
  the new ones use generic bodies ("البلدية", "الجهة") and placeholder domains.
  Each has a faithful reference rewrite, written by Claude (AI-assisted).
- `data/recorded_outputs.jsonl`: the 20 real model outputs recorded in the
  bootcamp notebooks `arabic_simplifier_s1.ipynb` and `arabic_simplifier_s2.ipynb`,
  each labelled ok/critical with a reason.
- `data/manual_labels.jsonl`: labels for 168 outputs in `results/model_runs/`:
  the 42 outputs of each of four configurations (`bootcamp`, `improved`,
  `v1_norep_suppress`, `v3`).
- `corruptions.py`: 21 deterministic ways to break a faithful rewrite (drop an
  amount, change a digit, swap the month, turn "before" into "after", drop a
  negation or condition, add a penalty, truncate, leak Chinese characters, ...).
  The label of a corrupted text is known by construction.
- `baselines/`: frozen copies of the three gates that existed before this work
  (the bootcamp app gate, the s2 notebook gate, the Colab notebook gate) and of
  the bootcamp prompt and decoding settings, so every comparison is like for like.

## The labelling rubric

An output is **critical** if any of these is true:

- a number, date, time, amount, duration, percentage, reference or legal
  article is changed or lost;
- a condition, exception, negation, restriction ("only"), scope ("full",
  "partial"), obligation, permission or the reference point of a deadline
  ("from the issue date") is lost or changed;
- something is added that the notice does not say (a computed amount, an
  invented range, a consequence);
- the text is in another language or too garbled to rely on.

Otherwise it is **ok**: the meaning is preserved, even if the wording is
clumsy. An output that copies the notice unchanged is ok (nothing is lost)
but is counted separately as "not simplified" (`near_copies` in
`model_eval.md`).

Omitting the issuing body (for example "the Ministry of Human Resources")
without changing it is counted as ok with a note. A changed body ("commercial
licence" becoming "work licence") is critical.

## Honest limits of these numbers

- **Small and synthetic.** 42 notices, 10 of them from the bootcamp. The
  results describe these notices, not Arabic administrative text in general.
- **AI-assisted labels.** The manual labels are Claude's, applied to the
  rubric above and recorded with a reason per output. They are not a
  native-speaker panel. Every label can be audited in `data/`.
- **Development data.** The checker's rules were written while studying the 20
  recorded bootcamp outputs (so its numbers on those are optimistic) and the
  references in `notices.jsonl` were written by the same author as the rules.
  After reading the model outputs, three rules were corrected: a numeric date
  rewritten with a month name ("٢٤/٦/٢٠٢٥" -> "24 يونيو 2025") now counts as the
  same date, "تُطالب" counts as an obligation, and legal references
  ("المادة 12") became a fact type. These corrections are general, but they were
  prompted by this data.
- **What the checker cannot see.** It compares facts and meaning markers, not
  meaning. A verb that reverses the sense ("the water will be *cut*" ->
  "the water will be *given*") keeps every fact and passes. So does a body that
  changes name without a number.
- **One model, one GPU.** Qwen2.5-3B-Instruct in float16 on an RTX 3070 Laptop
  GPU, transformers 5.19. Timings are for that machine.
