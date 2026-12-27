"""Message placeholders work with Arabic names too, so Arabic screens never show English tokens."""

from app.messaging.service import render

VARS = {
    "name": "عبدالله القحطاني",
    "first_name": "عبدالله",
    "company": "مؤسسة نداء",
    "city": "الرياض",
    "phone": "+966551234567",
    "email": "a@example.com",
}


def test_english_placeholders_unchanged():
    assert render("هلا {{first_name}} من {{ company }}", VARS) == "هلا عبدالله من مؤسسة نداء"
    assert render("{{unknown}}x", VARS) == "x"


def test_arabic_placeholders():
    assert (
        render("هلا {{الاسم}}، معك {{الشركة}} في {{المدينة}}", VARS)
        == "هلا عبدالله، معك مؤسسة نداء في الرياض"
    )
    assert render("{{الاسم الكامل}} / {{ الجوال }} / {{الإيميل}}", VARS) == (
        "عبدالله القحطاني / +966551234567 / a@example.com"
    )
    assert render("{{الاسم  الأول}}", VARS) == "عبدالله"  # extra spaces inside are fine
    assert render("{{شي غريب}}", VARS) == ""


def test_text_without_placeholders_untouched():
    assert render("عرض {خاص} لك", VARS) == "عرض {خاص} لك"
    assert render("", VARS) == ""
