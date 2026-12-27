import pytest

from voice_worker.engine import arabic_speech as a
from voice_worker.engine.arabic_speech import normalize as n


@pytest.mark.parametrize(
    ("num", "words"),
    [
        (0, "صفر"),
        (7, "سبعة"),
        (11, "أحد عشر"),
        (21, "واحد وعشرين"),
        (100, "مية"),
        (250, "ميتين وخمسين"),
        (1000, "ألف"),
        (2000, "ألفين"),
        (3000, "ثلاثة آلاف"),
        (15000, "خمسة عشر ألف"),
        (2026, "ألفين وستة وعشرين"),
        (1_500_000, "مليون وخمسمية ألف"),
    ],
)
def test_number_words(num, words):
    assert a.number_words(num) == words


@pytest.mark.parametrize(
    ("text", "said"),
    [
        ("السعر 150 ر.س فقط", "السعر مية وخمسين ريال فقط"),
        ("المبلغ SAR 1,250.50", "المبلغ ألف وميتين وخمسين ريال وخمسين هللة"),
        ("ادفع ﷼2", "ادفع ريالين"),
        ("1 ريال بس", "ريال واحد بس"),
        ("السعر ٣٠٠ ريال", "السعر ثلاثمية ريال"),
        ("الاشتراك 99 ريالاً", "الاشتراك تسعة وتسعين ريال"),
        ("موعدك 10:30 ص", "موعدك عشر ونص الصبح"),
        ("نشوفك 4:45 م", "نشوفك خمس إلا ربع العصر"),
        ("الساعة 12:00 م", "الساعة اثنا عشر الظهر"),
        ("بعد 9:15", "بعد تسع وربع"),
        ("الساعة 8:20 م", "الساعة ثمان وعشرين دقيقة المسا"),
        ("خصم 15%", "خصم خمسة عشر بالمية"),
        ("تقييمنا 4.5", "تقييمنا أربعة فاصلة خمسة"),
        ("الموسم 2026 - 2027", "الموسم ألفين وستة وعشرين - ألفين وسبعة وعشرين"),
    ],
)
def test_normalize_sentences(text, said):
    assert n(text) == said


def test_phone_numbers_digit_by_digit():
    assert n("رقمنا 0551234567") == "رقمنا صفر خمسة خمسة واحد اثنين ثلاثة أربعة خمسة ستة سبعة"
    assert n("اتصل +966 55 123 4567").startswith("اتصل زائد تسعة ستة ستة خمسة خمسة واحد")
    assert n("الرقم الموحد 920012345") == "الرقم الموحد " + a.digits_words("920012345")
    # separate numbers with spaces are not a phone
    assert n("عندي 150 200 300 عميل") == "عندي مية وخمسين ميتين ثلاثمية عميل"


def test_english_and_plain_text_untouched():
    assert n("Your total is 50 SAR") == "Your total is 50 SAR"
    assert n("أهلا وسهلا، كيف أقدر أساعدك؟") == "أهلا وسهلا، كيف أقدر أساعدك؟"
    assert n("") == ""
    assert n("Total 50 SAR", force=True) == "Total خمسين ريال"
