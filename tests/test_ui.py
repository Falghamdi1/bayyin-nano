"""Interface helpers: the evidence panel must escape untrusted text and mark the right spans."""

import pytest

import ui
from src import gate


def result_for(original, simplified):
    check = gate.check(original, simplified)
    return {"original": original, "simplified": simplified, **check}


def test_evidence_escapes_notice_and_output():
    evil = '<img src=x onerror="alert(1)"> ادفع 250 ريال'
    html = ui.evidence_html(result_for(evil, evil))
    assert "<img" not in html and "&lt;img" in html


def test_evidence_marks_kept_and_changed_facts():
    html = ui.evidence_html(result_for("ادفع 250 ريالاً قبل 15 نوفمبر", "ادفع 250 ريال قبل 16 نوفمبر"))
    assert 'chip kept' in html and 'chip lost' in html
    assert '<mark class="f-kept">250 ريالاً</mark>' in html
    assert '<mark class="f-lost">16 نوفمبر</mark>' in html


def test_evidence_lists_added_facts_and_review_points():
    html = ui.evidence_html(result_for("قد يتم تمديد الفترة", "سيتم تمديد الفترة 7 أيام"))
    assert "chip added" in html
    assert "احتمال" in html  # hedge_lost review point


def test_no_evidence_without_fact_details():
    assert ui.evidence_html({"original": "x", "simplified": "y"}) == ""


def test_highlight_skips_overlapping_spans():
    assert ui._highlight("abcdef", [(0, 3, "a"), (2, 4, "b")]) == '<mark class="a">abc</mark>def'


def test_download_file_is_deleted_after_the_delay(monkeypatch):
    import time
    from pathlib import Path

    monkeypatch.setattr(ui, "KEEP_OWN_COPY_SECONDS", 0.2)
    path = Path(ui.write_download(result_for("ادفع 250 ريالاً", "ادفع 250 ريال"), "status"))
    assert path.exists() and "250" in path.read_text(encoding="utf-8-sig")
    deadline = time.time() + 5
    while path.exists() and time.time() < deadline:
        time.sleep(0.05)
    assert not path.exists()


def test_review_states_exist():
    for kind in ("idle", "loading", "good", "neutral", "review", "warn", "error"):
        assert f'review-card {kind}' in ui.review_html(kind)


def test_builds_with_a_fake_pipeline():
    pytest.importorskip("gradio")
    import app

    demo = ui.build_demo(app.preview_simplify, app.status_text, 800, preview=True)
    assert demo is not None


@pytest.mark.parametrize("index,expected", [(0, True), (2, False)])
def test_preview_replies_go_through_the_real_gate(index, expected):
    pytest.importorskip("gradio")
    import app

    result = app.preview_simplify(ui.EXAMPLES[index][1])
    assert result["gate_passed"] is expected
