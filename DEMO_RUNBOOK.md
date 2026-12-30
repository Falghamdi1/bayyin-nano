# Demo runbook — بيّن · Bayyin

## Before (15 minutes ahead)

- [ ] Start the app with a public link: `python app.py --share` on a GPU
      machine, or the Colab cells in `DEPLOYMENT.md`. Run one example so the
      model is loaded.
- [ ] Make the QR code from today's link (it changes on every run) and open it
      on a phone on a different network. Without `--share`, the app only opens
      on the machine running it.
- [ ] Keep `python app.py --preview` ready in a second terminal as a fallback.
- [ ] Keep `docs/screenshots/` open in case nothing runs. Say they are
      screenshots.

## The three-minute demo

1. **The problem (one sentence).** A formal notice hides the two things a
   reader cannot get wrong: the amount and the deadline.
2. **A faithful rewrite.** Click «موعد وتسجيل», then «بسّط الإشعار». The card
   turns green and the panel lists the facts the code found in the original,
   each marked ✓.
3. **A real catch.** Paste this bootcamp test notice:

   > وفقاً للائحة المرورية الجديدة، تُفرض غرامة قدرها 500 ريال على عدم ربط حزام الأمان، وتُضاعف الغرامة في حال التكرار خلال 90 يوماً.

   With the default settings the model has answered "…تُضاعف الغرامة إلى 1000
   ريال" in our runs: it did the arithmetic itself. The card turns red: the
   amount «1000 ريال» is not in the notice. Greedy decoding makes this
   repeatable on the same setup; another GPU or library version may phrase it
   differently. (In preview mode, «إشعار مركّب» shows a guaranteed mismatch;
   say that its reply is canned.)
   *Optional, the amber state:* «إرشادات زيارة» came back as «احصل على موافقة
   الموظف المختص قبل التصوير». The meaning survived, but «عدم … إلا» is gone, so
   the card turns amber and asks the reader to compare. Review points are
   prompts to check, not errors.
4. **How it works (one line).** One call to a 3-billion-parameter open model,
   then a check written in code, not a second model: it extracts every
   amount, date, time, duration and reference from the original and looks for
   each one in the rewrite.
5. **What we measured.** On 42 synthetic notices: 36 faithful rewrites with
   the current settings versus 25 with the bootcamp settings; Chinese or
   English leaking in dropped from 16 replies to 0; the check stopped 21 of the
   23 critical errors we found in real outputs and blocked none of the faithful
   ones.
6. **What it cannot do.** It checks facts, not meaning. A rewrite that turned
   "the water will be cut" into "the water will be given" kept every number
   and passed. That is why the interface tells the reader to check the
   original.

## If something fails

1. Retry once (the first request after a cold start is slow).
2. Switch to `python app.py --preview` and say it is the preview.
3. Show the screenshots and say they are screenshots.

Never present the preview or a screenshot as live inference.

## Things not to claim

- Not "100% accurate", not "verified meaning", not "production-ready".
- The evaluation labels are AI-assisted, not a native-speaker panel.
- The notices are synthetic, not real government notices.
