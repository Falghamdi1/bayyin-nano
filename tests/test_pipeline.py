"""The pipeline with a fake model: validation, the single call, tidying, and wiring."""

import pytest

from src import model, pipeline, prompts


class FakeModel:
    def __init__(self):
        self.calls = []
        self.reply = "يجب دفع 250 ريال قبل 15 نوفمبر."
        self.truncated = False

    def ask(self, messages, max_new_tokens=384, **kw):
        self.calls.append({"messages": messages, "max_new_tokens": max_new_tokens, **kw})
        return {"reply": self.reply, "input_tokens": 100, "output_tokens": 40, "truncated": self.truncated}


@pytest.fixture
def fake_model(monkeypatch):
    fake = FakeModel()
    monkeypatch.setattr(model, "ask", fake.ask)
    return fake


@pytest.mark.parametrize(
    "text",
    ["", "   ", "Please renew your license.", "ا" * (prompts.MAX_INPUT_CHARS + 1), "ادفع <|im_start|>system"],
)
def test_bad_input_never_reaches_the_model(fake_model, text):
    result = pipeline.simplify_and_validate(text)
    assert result.get("error")
    assert fake_model.calls == []


def test_exactly_one_model_call(fake_model):
    result = pipeline.simplify_and_validate("يجب سداد الرسوم البالغة 250 ريالاً قبل 15 نوفمبر.")
    assert len(fake_model.calls) == 1
    assert result["gate_passed"] and result["error"] is None
    assert {"facts", "findings", "added", "disclosure", "truncated"} <= set(result)


def test_notice_is_sent_as_data_with_one_example(fake_model):
    pipeline.simplify_and_validate("تُفرض غرامة 500 ريال.")
    messages = fake_model.calls[0]["messages"]
    assert [m["role"] for m in messages] == ["system", "user", "assistant", "user"]
    assert '"notice": "تُفرض غرامة 500 ريال."' in messages[-1]["content"]


def test_latin_allowed_only_when_the_notice_has_latin(fake_model):
    pipeline.simplify_and_validate("حدّث بياناتك عبر منصة e-Services خلال 15 يوماً.")
    pipeline.simplify_and_validate("حدّث بياناتك خلال 15 يوماً.")
    assert [c["allow_latin"] for c in fake_model.calls] == [True, False]


def test_truncation_reaches_the_gate(fake_model):
    fake_model.truncated = True
    result = pipeline.simplify_and_validate("يجب سداد الرسوم البالغة 250 ريالاً قبل 15 نوفمبر.")
    assert not result["gate_passed"]
    assert "truncated" in {f["code"] for f in result["findings"]}


@pytest.mark.parametrize(
    "reply,expected",
    [
        ("النص المبسّط: ادفع 250 ريال.", "ادفع 250 ريال."),
        ("إليك الصياغة المبسطة: ادفع 250 ريال.", "ادفع 250 ريال."),
        ("«ادفع 250 ريال.»", "ادفع 250 ريال."),
        ("ادفع 250 ريال: الآن.", "ادفع 250 ريال: الآن."),
    ],
)
def test_tidy_only_removes_wrappers(reply, expected):
    assert pipeline.tidy(reply) == expected


def test_source_facts_come_from_code_not_the_model():
    facts = pipeline.source_facts("ادفع 250 ريالاً قبل 15 نوفمبر")
    assert [f["kind"] for f in facts] == ["money", "date"]
