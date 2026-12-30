# Running and deploying Bayyin

Bayyin is one Gradio process (`app.py`): the interface, the single model call
and the checks run together. There is no separate backend to deploy.

## 1. Interface preview (no GPU, no model)

```bash
pip install -r requirements-dev.txt
python app.py --preview
```

Opens on <http://localhost:7860>. The four example buttons return
hand-written rewrites, and the checks that run on them are the real ones, so
every state of the interface (verified, review, mismatch, no facts) can be
seen without a model. Any other text gets a message asking for an example.

## 2. Local, with the model

```bash
pip install -r requirements.txt
python app.py
```

Downloads Qwen/Qwen2.5-3B-Instruct (about 6 GB) on the first request, then
loads it once. Measured on an RTX 3070 Laptop GPU (8 GB): about 2 seconds per
notice in float16. A CPU works but takes minutes per notice. Set
`BAYYIN_MODEL` to try another chat model.

The app listens on this machine only (127.0.0.1). To open it from a phone on
the same network, start it with `GRADIO_SERVER_NAME=0.0.0.0`; anyone on that
network can then use it.

## 3. Google Colab (free GPU, temporary public link)

In a Colab notebook with a GPU runtime (Runtime -> Change runtime type -> T4):

```bash
!git clone https://github.com/Falghamdi1/bayyin-nano.git
%cd bayyin-nano
!pip install -q -r requirements.txt
!python app.py --share
```

`--share` prints a public `https://….gradio.live` link that lasts until the
runtime disconnects (at most about 72 hours). The link changes every time, so
anything that points to it (a slide, a QR code) must be updated. This runs the
same code as the repository; the older `notebooks/arabic_simplifier.ipynb`
embeds its own copy of the interface and pipeline, which is not kept in sync.

## 4. Hugging Face Spaces

The README front matter makes this repository a Gradio Space. It needs GPU
hardware to be usable: on free "CPU basic" a 3B model takes minutes per
notice. ZeroGPU (on-demand GPU, configured in `src/model.py`) requires a
Hugging Face PRO account to assign to your own Space; a paid GPU (for example
a T4) works without PRO and is billed per hour. Push with
`git push space main` and pick the hardware under Settings -> Space hardware.

## Privacy

- Notices are processed in memory. Each result is also written to a
  temporary file for the download button: the app deletes its copy after two
  minutes, and Gradio's hourly sweep deletes the copy it serves once it is an
  hour old, so that one lives at most about two hours.
- Server errors are logged as a traceback; the app does not write the notice
  text to the log itself.
- Gradio's usage analytics are turned off (`analytics_enabled=False`).
- Locally the app listens on 127.0.0.1 only (see section 2).
- The model runs locally (or on the machine you deploy to); notices are not
  sent to a third-party API.
- A `gradio.live` share link routes traffic through Gradio's relay servers.
  Do not put real personal notices through a share link.
- This is a prototype. It has not been security-reviewed and makes no
  compliance claim.

## Before a demonstration

1. Start the app and wait for the model to load (first request is slower).
2. Run one example; confirm the result and the evidence panel appear.
3. If you use a share link, open it on a phone on a different network.
4. Keep `python app.py --preview` ready as a fallback: it shows the interface
   and the real checks, and it says on screen that the replies are canned.

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| First request is slow | Model download and load | Expected once; later requests take seconds |
| "CUDA out of memory" | Another process holds the GPU | Close it; the model needs about 6.5 GB |
| Every result is blocked as "not Arabic" | A different model without Arabic ability | Use the default model or check `BAYYIN_MODEL` |
| Space shows "Paused" or quota errors | No GPU hardware assigned, or account quota | See section 4 |
| `gradio.live` link stopped working | Colab runtime disconnected | Run the last cell again for a new link |
