---
title: Bayyin
emoji: 📝
colorFrom: purple
colorTo: gray
sdk: gradio
sdk_version: 6.9.0
app_file: app.py
pinned: false
short_description: Arabic notice simplifier with a fact-preservation check
---

# بيّن · Bayyin

**Bayyin rewrites a formal Arabic notice in plain Arabic, then checks in code
that the rewrite kept every amount, date, time, duration and reference, and
shows the reader the evidence.**

*بيّن*: "he made it clear." One call to an open-weight 3-billion-parameter
model (Qwen2.5-3B-Instruct) writes the rewrite. A deterministic check, not a
second model, compares it with the original.

Built in one day by a team of four at the Tuwaiq Academy Generative AI
Application Engineering Bootcamp, then extended with an evaluation, a
stronger check and an evidence panel ([what changed](CHANGELOG.md)). It is a
research prototype, not a production service.

![A formal notice, the model's rewrite, and the code check rejecting an amount of 100 riyals that the notice never mentions](assets/bayyin-showcase.png)

*A recorded model output on a synthetic notice. The verdict comes from the real check; the panels are redrawn from the app.*

| Facts kept | A changed fact caught |
|---|---|
| ![All facts kept: the card is green and each fact is marked as found](docs/screenshots/verified.png) | ![A duration changed from 5 to 7 days: the card is red and the fact is marked as changed](docs/screenshots/flagged.png) |

*Screenshots from `python app.py --preview`: the replies are hand-written,
and the checks that run on them are the real ones.*

## Who it is for

A tourist or new resident who has to act on an official notice: pay a fee,
register before a deadline, bring a document. The rewrite helps them read the
notice; the check tells them whether the amounts and deadlines survived the
rewrite. They still have to read the original.

## How it works

```mermaid
flowchart LR
    N[Notice] --> V{Input checks}
    V -- rejected --> M[Plain message]
    V --> G["One model call<br>Qwen2.5-3B-Instruct"]
    N --> F[Facts extracted<br>from the original]
    G --> C[Check in code]
    F --> C
    C --> OK["Green: facts kept"]
    C --> RV["Amber: facts kept,<br>meaning points to review"]
    C --> X["Red: a fact missing,<br>changed or added"]
```

1. **Input checks.** At most 800 characters, Arabic required, chat-control
   markers rejected. The notice goes into the prompt as JSON data, with an
   instruction to treat it as data.
2. **One model call.** A prompt with numbered rules and one worked example.
   Greedy decoding, so the same notice gives the same answer on the same
   setup. No repetition penalty: it penalises tokens already in the prompt,
   which are the numbers the rewrite must copy. Tokens in other scripts
   (Chinese, Cyrillic and others, and Latin unless the notice contains Latin)
   are blocked during generation.
3. **The check** ([`src/facts.py`](src/facts.py), [`src/gate.py`](src/gate.py))
   extracts typed facts from the original and looks for each one in the
   rewrite.
4. **The interface** shows the rewrite, a green, amber or red verdict, every
   fact with its status, the review points in plain Arabic, and both texts
   side by side with the facts highlighted.

### What the check catches

**Blocking errors** (red):

- Missing, changed or added facts:
  - amounts and currencies;
  - percentages, including ones written as words;
  - durations, with units normalised ("أسبوعين" = "14 يوماً", but "90 يوماً" ≠ "3 أشهر");
  - counts and Arabic number words;
  - Gregorian, Levantine and Hijri dates, numeric dates, and weekdays;
  - clock times, including "التاسعة صباحاً";
  - reference numbers, IBANs, phone numbers, URLs and e-mail addresses;
  - legal references ("المادة 12").
- A flipped deadline direction ("قبل" becoming "بعد", also around events such
  as "قبل انتهاء الصلاحية").
- Output problems: other-language or foreign-script output, most of the
  content lost, or a truncated reply.

**Review points** (amber): a negation, condition, exception, restriction
("فقط"), scope, obligation, permission, possibility or bound ("لا يقل عن")
that disappears or changes; a penalty the notice does not mention; a lost
deadline reference point ("من تاريخ الإصدار").

### What it cannot catch

It compares facts and a list of marker words, not meaning:

- A verb that reverses the sense passes if every number survives. In our runs
  «سينقطع الماء» (the water *will be cut*) became «ستعطى المياه» (water *will be
  given*), and the check passed it.
- A changed name or body with no number attached passes.
- Its vocabulary is finite. Phrasings it has no rule for are invisible to it.

That is why every result tells the reader to check the original.

## Results

Everything below is reproducible from [`eval/`](eval/README.md): the data,
the frozen baselines, the scripts and their raw outputs. The notices are
synthetic: 10 are the bootcamp's own test notices and 32 were written for
this evaluation.

### The model's rewrites: bootcamp settings vs current settings

42 notices, Qwen2.5-3B-Instruct in float16 on one RTX 3070 Laptop GPU.

| | Bootcamp settings | Current settings |
|---|---|---|
| Faithful rewrites (manual review) | 25/42 | **36/42** |
| Replies with Chinese or English leaking in | 16/42 | **0/42** |
| Facts from the notice kept | 82/90 (91.1%) | 88/90 (97.8%) |
| Facts added that the notice does not contain | 2 | 3 |
| Near-copies of the notice (not simplified) | 4/42 | 9/42 |
| Words per sentence (notice: 16.7) | 12.2 | 11.4 |
| Seconds per notice, mean / 95th percentile | 2.05 / 3.41 | 2.17 / 3.41 |

The manual review read each output next to its notice against a
[written rubric](eval/README.md#the-labelling-rubric). The labels were made
with AI assistance (Claude), not by a panel of native speakers, and each one
has a recorded reason ([`manual_review.md`](eval/results/manual_review.md)).

### Does the check agree with the manual review?

| | Bootcamp settings | Current settings |
|---|---|---|
| Critical rewrites the check blocked | 16/17 | 5/6 |
| Faithful rewrites the check blocked | 0/25 | 0/36 |
| Faithful rewrites sent for review | 3/25 | 0/36 |

Across both, the check blocked 21 of the 23 critical rewrites. Of the other
two, one (an English word in place of «يجب») was sent for review. The other
is the water example above, which passed.

### The check alone, on injected errors

368 copies of the faithful reference rewrites, each with one error injected by
code (21 kinds: drop an amount, swap the month, turn "before" into "after",
drop a negation, add a penalty, leak Chinese, truncate, ...), plus 77
faithful rewrites that should pass
([`validator_benchmark.md`](eval/results/validator_benchmark.md)).

| Check | Injected errors flagged | …blocked | Faithful rewrites blocked |
|---|---|---|---|
| Bootcamp app check | 27.7% | 27.7% | 2.6% |
| Bootcamp evaluation-notebook check | 31.2% | 31.2% | 7.8% |
| Bootcamp Colab-notebook check | 48.9% | 48.9% | 10.4% |
| **Current check** | **97.3%** | **74.7%** | **2.6%** |

The current check also sends 5.2% of the faithful rewrites for review.
Flagged means blocked or sent for review; only the current check has review
points.

### How to read these numbers

- **Small and synthetic.** 42 notices. The numbers describe these notices,
  not Arabic administrative text in general. Differences of a few notices
  between settings are not statistically meaningful.
- **Development data.** The check's rules were written while reading the
  bootcamp's recorded outputs, and three rules were corrected after reading
  the model outputs above. The reference rewrites and the rules have the same
  author. Expect lower numbers on new text.
- **The injected-error test measures the error types we designed.** It is an
  upper bound on what the check catches in practice.
- **One model, one GPU.** Timings are for that machine.

### Why these settings

One configuration kept the bootcamp prompt and changed only the decoding
(greedy, no repetition penalty, foreign scripts blocked). It was more
faithful: 40/42 faithful rewrites and every fact kept. But it returned 16 of
the 42 notices almost unchanged.

The current settings simplify more. Five of their six critical rewrites add,
drop or change a fact, and the check blocked all five. The sixth is the water
example.

With either configuration, one critical rewrite in 42 got past the check. All
seven configurations are in [`model_eval.md`](eval/results/model_eval.md).

## Correction to the bootcamp results

The bootcamp version of this README reported "meaning preserved 10/10,
judged simpler 10/10 (human-judged)". The evaluation notebook
(`notebooks/arabic_simplifier_s2.ipynb`) set both judgments to true inside the
loop that generated the outputs, before anyone read them. No human judgment
was recorded, and the `s1` notebook's fields were never filled in.

Re-read against the rubric above, 8 of the 10 recorded `s2` outputs contain a
critical error. The claim is withdrawn, and the numbers in this README replace
it. The notebooks are kept as they were.

The same README already noted that `s1` and `s2` compare two prompts on the
same model, not two models. An earlier attempt to load ALLaM used a wrong
repository ID and fell back to Qwen. The corrected ALLaM integration in
`notebooks/arabic_simplifier.ipynb` has not been run end to end.

## Bootcamp work and later work

**The bootcamp team** chose the problem and the architecture (one model call
plus a code check). They also built:

- the Qwen pipeline with lazy loading and the notice passed as JSON;
- the first digit-comparison gate, with its self-tests;
- the Gradio interface and its colour palette;
- three notebooks and the 10 test notices.

**After the bootcamp**, the following were added:

- the evaluation;
- the typed fact check and the meaning markers;
- the generation changes;
- `ui.py`, which moves the notebook's interface into the app, plus the
  evidence panel and the preview mode;
- tests and continuous integration;
- the deployment set-up and this documentation.

[`CHANGELOG.md`](CHANGELOG.md) lists both in detail. The bootcamp check and
prompt are frozen in [`eval/baselines/`](eval/baselines), and the check's
original self-tests still pass.

## Privacy and security

- **No third-party API.** The model runs on the machine that runs the app.
- **No storage of notices.** They are processed in memory. Each result is
  written to a temporary file for the download button. The app deletes its
  copy after two minutes, and Gradio deletes the copy it serves after one to
  two hours.
- **Logs.** Errors are logged as a traceback. The app does not write notice
  text to the log. Gradio's usage analytics are turned off.
- **Network.** Locally, the app listens on 127.0.0.1 only. A `--share` link
  sends traffic through Gradio's relay servers, and anyone with the link can
  use the app: there is no sign-in and no rate limit.
- **Untrusted text.** Notices and model output are HTML-escaped before
  display.
- **Prompt injection.** Passing the notice as JSON makes injection harder,
  not impossible. Even if an injected instruction changes the rewrite, the
  check still compares it with the original.
- **Not reviewed.** The app has not had a security review and makes no
  compliance claim.

Do not put real personal or official documents through a shared link.

## Run it

**Interface preview** (no GPU, no model, real checks on hand-written replies):

```bash
pip install -r requirements-dev.txt
python app.py --preview
```

**With the model** (a CUDA GPU with about 7 GB free; the first request
downloads about 6 GB):

```bash
pip install -r requirements.txt
python app.py
```

**On a free Colab GPU** with a temporary public link: see
[DEPLOYMENT.md](DEPLOYMENT.md). For a live demonstration, see
[DEMO_RUNBOOK.md](DEMO_RUNBOOK.md).

**Tests and evaluation:**

```bash
python -m pytest tests -q              # 109 tests, no model needed
python -m eval.validator_benchmark     # the check on injected errors, no model needed
python -m eval.model_eval              # generate and score (GPU)
python -m eval.manual_review           # rebuild the manual-review tables
```

### Deployment status

There is no permanent public deployment. The Hugging Face Space
(`falghamdi/Bayyin`) holds an earlier version of the code and has no GPU
assigned: free ZeroGPU needs a PRO account, and a 3B model on the free CPU
takes minutes per notice.
Live demonstrations use Colab with `--share`, whose link lasts until the
runtime stops. [`deploy/index.html`](deploy/index.html) is a static page with
recorded results and no inference.

## Repository

```
app.py                  entry point: python app.py [--preview] [--share]
ui.py                   the Gradio interface
src/
  facts.py              typed fact extraction and meaning markers
  gate.py               the check: errors and review points
  model.py              Qwen2.5-3B-Instruct, lazy-loaded, script-constrained decoding
  prompts.py            the prompt, its worked example and input limits
  pipeline.py           input checks -> one model call -> the check
eval/                   evaluation data, frozen baselines, scripts and results
tests/                  unit tests and the benchmark regression guard
notebooks/              the bootcamp notebooks, unchanged
data/test_notices.json  the bootcamp's 10 test notices
deploy/index.html       static results page
docs/screenshots/       interface screenshots (preview mode)
assets/                 the showcase image (SVG and PNG)
```

`notebooks/arabic_simplifier.ipynb` embeds its own older copy of the
interface and pipeline. It is not kept in sync with `ui.py` and `src/`.

## Accessibility

The interface is right-to-left and works on a phone. Every text colour is
checked against WCAG AA (4.5:1 for body text):

| Pair | Contrast |
|---|---|
| Body text on the page background | 15.9:1 |
| Secondary text on the page background | 7.1:1 |
| Purple accent on white | 9.0:1 |
| Green (facts kept) on white / on its tint | 7.8:1 / 6.7:1 |
| Red (mismatch) on white / on its tint | 8.8:1 / 7.5:1 |
| Amber (review) on its tint | 6.3:1 |

## Team

Built at the Tuwaiq Academy bootcamp by:

| Member | Role |
|---|---|
| فيصل الغامدي (Faisal Alghamdi) | Leader / architect |
| أحمد سعد الفايدي (Ahmad Alfaidi) | Tester |
| ناصر خالد الخليوي (Nasser Khalwi) | UI/UX designer |
| فهد الشهري (Fahad Alshehri) | Developer |

After the bootcamp, Faisal Alghamdi continued the work with Claude Code as an
AI coding assistant.

## License

The code's license is not chosen yet: [`LICENSE`](LICENSE) is a placeholder.

The default model has its own terms. Qwen2.5-3B-Instruct is under the
[Qwen Research License](https://huggingface.co/Qwen/Qwen2.5-3B-Instruct/blob/main/LICENSE):
research and evaluation use; commercial use needs a separate licence from its
publisher.
