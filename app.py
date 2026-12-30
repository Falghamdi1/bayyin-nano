"""
Bayyin · بيّن — application entry point

    python app.py             # real model (a CUDA GPU is strongly recommended)
    python app.py --preview   # interface preview: canned replies, real checks, no model
    python app.py --share     # also print a temporary public gradio.live link (e.g. in Colab)

The interface lives in ui.py (the Colab notebook embeds a copy of it). This
file wires ui.py to the pipeline and launches it.
"""

import os
import sys

from src import gate, pipeline
from src.prompts import DISCLOSURE, MAX_INPUT_CHARS
from ui import EXAMPLES, build_demo, launch_demo


def status_text(result: dict) -> str:
    findings = result.get("findings") or []
    if any(f["severity"] == "error" for f in findings):
        return "بعض التفاصيل في الصياغة لا تطابق الأصل. راجعها أدناه قبل الاعتماد على الصياغة."
    if findings:
        return "كل الأرقام والتواريخ التي تعرّف عليها الفحص موجودة، وهناك نقاط في المعنى تحتاج مراجعتك."
    if not result.get("facts_detected"):
        return "لا توجد أرقام أو تواريخ يتعرف عليها الفحص. راجع المعنى والشروط يدوياً."
    return "كل الأرقام والتواريخ التي تعرّف عليها الفحص موجودة في الصياغة. تبقى مراجعة المعنى مسؤوليتك."


# Preview replies, written by hand to show each state of the interface: one
# faithful, one that drops the deadline's reference point, one that changes
# a number, one with no numbers. The checks that run on them are the real ones.
PREVIEW_REPLIES = {
    EXAMPLES[0][1]: "مُدّد التسجيل في الفعالية حتى ١٥ نوفمبر. يجب سداد الرسوم، وهي ٢٥٠ ريالاً، قبل هذا الموعد.",
    EXAMPLES[1][1]: "يجب أن تدفع رسوم الخدمة، وهي ١٢٠ ريالاً، خلال ٧ أيام، واحتفظ بإيصال السداد.",
    EXAMPLES[2][1]: "التسجيل في برنامج الدعم من 1 مارس حتى 31 مارس 2026. يُشترط ألا يقل عمرك عن 25 عاماً. "
                    "لن يُقبل طلبك إلا بعد دفع رسوم قدرها 150 ريالاً خلال 7 أيام من تاريخ التسجيل.",
    EXAMPLES[3][1]: "الزم الهدوء داخل المبنى، ولا تصوّر إلا بعد موافقة الموظف المختص.",
}


def preview_simplify(text: str) -> dict:
    error = pipeline.validate_input(text)
    if error:
        return {"error": error}
    reply = PREVIEW_REPLIES.get(text.strip())
    if reply is None:
        return {"error": "وضع المعاينة: اختر أحد الأمثلة. التبسيط الحقيقي يحتاج تشغيل الموديل."}
    check = gate.check(text.strip(), reply)
    return {
        "original": text.strip(), "simplified": reply, "gate_passed": check["passed"],
        "facts_detected": check["facts_detected"], "facts": check["facts"], "added": check["added"],
        "findings": check["findings"], "missing_numbers": check["missing_numbers"], "truncated": False,
        "disclosure": DISCLOSURE, "error": None,
    }


PREVIEW = "--preview" in sys.argv
demo = build_demo(
    preview_simplify if PREVIEW else pipeline.simplify_and_validate, status_text, MAX_INPUT_CHARS, preview=PREVIEW
)

if __name__ == "__main__":
    # Only this machine can open the app unless GRADIO_SERVER_NAME says
    # otherwise. Hugging Face Spaces sets it to 0.0.0.0; set it yourself to let
    # other devices on your network in. --share works either way.
    launch_demo(
        demo,
        server_name=os.environ.get("GRADIO_SERVER_NAME", "127.0.0.1"),
        server_port=int(os.environ.get("PORT", 7860)),
        share="--share" in sys.argv,
    )
