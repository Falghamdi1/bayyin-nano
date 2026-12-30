"""
Bayyin · بيّن — model loading and the one generation call

Qwen/Qwen2.5-3B-Instruct by default: the model both bootcamp evaluation runs
(s1, s2) generated with. Set BAYYIN_MODEL to try another chat model; the
evaluation harness (eval/model_eval.py) measures any of them the same way.

The model loads once, lazily, on first request, so importing this module for
tests or tooling needs no GPU.

Every generation setting is explicit. Qwen's own generation_config turns on
sampling (temperature 0.7, top_k 20) and a repetition penalty; both are
overridden here so the behaviour is decided in this file, not by a download.
"""

from __future__ import annotations

import os
import re

from .facts import FOREIGN_SCRIPT

# torch and transformers are imported inside the functions that need them, so
# the rest of the app (and the test suite) can import this module without them.

try:
    # Only present on Hugging Face Spaces (ZeroGPU hardware). Attaches a real
    # GPU to this process for the duration of the decorated call.
    import spaces

    gpu_decorator = spaces.GPU(duration=60)
except ImportError:

    def gpu_decorator(func):
        return func


MODEL_NAME = os.environ.get("BAYYIN_MODEL", "Qwen/Qwen2.5-3B-Instruct")

# Defaults chosen by measurement (eval/results/model_eval.md):
#  - greedy decoding: the same notice gives the same answer every time;
#  - no repetition penalty: it also penalises tokens that appear in the
#    prompt, i.e. the very numbers and names the reply has to copy;
#  - script suppression: small multilingual models sometimes drift into
#    Chinese or English mid-sentence. Those tokens are blocked during
#    generation instead of being deleted afterwards (deleting characters
#    after the fact is what produced broken words like "ت الأمانة").
GENERATION_DEFAULTS = {"greedy": True, "repetition_penalty": 1.0, "suppress_scripts": True}

_LATIN = re.compile(r"[A-Za-z]")
_tokenizer = None
_model = None
_suppress_cache: dict[bool, list[int]] = {}


def load_model():
    global _tokenizer, _model
    if _model is not None:
        return _tokenizer, _model

    import torch
    import transformers
    from transformers import AutoModelForCausalLM, AutoTokenizer

    has_gpu = torch.cuda.is_available()
    dtype = torch.float16 if has_gpu else torch.float32
    # transformers renamed torch_dtype to dtype in 4.56.
    major, minor = (int(x) for x in transformers.__version__.split(".")[:2])
    dtype_arg = {"dtype": dtype} if (major, minor) >= (4, 56) else {"torch_dtype": dtype}
    _tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)
    _model = AutoModelForCausalLM.from_pretrained(
        MODEL_NAME, device_map="auto" if has_gpu else None, **dtype_arg
    )
    _model.eval()

    n_params = sum(p.numel() for p in _model.parameters())
    print(f"Loaded {MODEL_NAME}: {n_params:,} parameters on {'GPU' if has_gpu else 'CPU'}.")
    if not has_gpu:
        print("No GPU detected: generation will be slow. That is expected, not a bug.")
    return _tokenizer, _model


def suppressed_token_ids(tokenizer, allow_latin: bool) -> list[int]:
    """Vocabulary entries that contain a foreign-script character (and Latin
    letters too, unless the notice itself contains Latin text). Special tokens
    decode to "" here, so end-of-turn markers are never blocked."""
    if allow_latin in _suppress_cache:
        return _suppress_cache[allow_latin]
    special = set(tokenizer.all_special_ids)
    pieces = tokenizer.batch_decode([[i] for i in range(len(tokenizer))], skip_special_tokens=True)
    ids = [
        i
        for i, piece in enumerate(pieces)
        if i not in special and (FOREIGN_SCRIPT.search(piece) or (not allow_latin and _LATIN.search(piece)))
    ]
    _suppress_cache[allow_latin] = ids
    return ids


def _eos_ids(model, tokenizer) -> set[int]:
    eos = getattr(model.generation_config, "eos_token_id", None)
    if eos is None:
        eos = tokenizer.eos_token_id
    return {eos} if isinstance(eos, int) else set(eos)


@gpu_decorator
def ask(
    messages: list,
    max_new_tokens: int = 384,
    *,
    greedy: bool = GENERATION_DEFAULTS["greedy"],
    repetition_penalty: float = GENERATION_DEFAULTS["repetition_penalty"],
    suppress_scripts: bool = GENERATION_DEFAULTS["suppress_scripts"],
    allow_latin: bool = False,
    temperature: float = 0.3,
    top_p: float = 0.9,
    seed: int | None = None,
) -> dict:
    import torch

    tokenizer, model = load_model()
    text = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    inputs = tokenizer(text, return_tensors="pt").to(model.device)

    kwargs = {
        "max_new_tokens": max_new_tokens,
        "repetition_penalty": repetition_penalty,
        "pad_token_id": tokenizer.pad_token_id or tokenizer.eos_token_id,
    }
    if greedy:
        kwargs.update(do_sample=False, temperature=None, top_p=None, top_k=None)
    else:
        kwargs.update(do_sample=True, temperature=temperature, top_p=top_p)
    if suppress_scripts:
        kwargs["suppress_tokens"] = suppressed_token_ids(tokenizer, allow_latin)
    if seed is not None:
        torch.manual_seed(seed)

    with torch.no_grad():
        output = model.generate(**inputs, **kwargs)

    n_in = inputs["input_ids"].shape[1]
    new_ids = output[0][n_in:]
    ended = len(new_ids) > 0 and int(new_ids[-1]) in _eos_ids(model, tokenizer)
    return {
        "reply": tokenizer.decode(new_ids, skip_special_tokens=True).strip(),
        "input_tokens": int(n_in),
        "output_tokens": int(len(new_ids)),
        "truncated": not ended and len(new_ids) >= max_new_tokens,
    }
