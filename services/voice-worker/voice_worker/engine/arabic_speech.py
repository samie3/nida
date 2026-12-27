"""Arabic text -> what a Saudi voice should say, applied to every sentence just before TTS.

TTS voices misread digits and symbols in Arabic ("150 ر.س" -> letters, "0551234567" -> one huge number).
This rewrites them the way a person says them on the phone:
  150 ر.س / SAR 150 / ﷼150      -> مية وخمسين ريال
  12.50 ريال                       -> اثنا عشر ريال وخمسين هللة
  0551234567 / +966 55 123 4567   -> digit by digit: صفر خمسة خمسة ...
  10:30 / 4:15 م                   -> عشرة ونص / أربعة وربع المسا
  15% / 3.5 / 1,250               -> خمسة عشر بالمية / ثلاثة فاصلة خمسة / ألف ومتين وخمسين
Arabic-Indic digits (٠-٩) are handled too. Pure functions, no I/O. Text without digits or currency
signs comes back unchanged (only whitespace tidied), and English sentences are left alone.
"""

import re

ONES = ["صفر", "واحد", "اثنين", "ثلاثة", "أربعة", "خمسة", "ستة", "سبعة", "ثمانية", "تسعة"]
TEENS = {
    10: "عشرة",
    11: "أحد عشر",
    12: "اثنا عشر",
    13: "ثلاثة عشر",
    14: "أربعة عشر",
    15: "خمسة عشر",
    16: "ستة عشر",
    17: "سبعة عشر",
    18: "ثمانية عشر",
    19: "تسعة عشر",
}
TENS = ["", "", "عشرين", "ثلاثين", "أربعين", "خمسين", "ستين", "سبعين", "ثمانين", "تسعين"]
HUNDREDS = ["", "مية", "ميتين", "ثلاثمية", "أربعمية", "خمسمية", "ستمية", "سبعمية", "ثمانمية", "تسعمية"]
# (value, one, two, 3-10 plural, 11+ singular)
SCALES = [
    (1_000_000_000, "مليار", "مليارين", "مليارات", "مليار"),
    (1_000_000, "مليون", "مليونين", "ملايين", "مليون"),
    (1_000, "ألف", "ألفين", "آلاف", "ألف"),
]
HOURS = [
    "",
    "وحدة",
    "ثنتين",
    "ثلاث",
    "أربع",
    "خمس",
    "ست",
    "سبع",
    "ثمان",
    "تسع",
    "عشر",
    "إحدى عشر",
    "اثنا عشر",
]

_INDIC = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٫٬", "01234567890123456789.,")
_ARABIC = re.compile(r"[\u0600-\u06FF]")
_LATIN = re.compile(r"[A-Za-z]")


def _below_1000(n: int) -> str:
    h, rest = divmod(n, 100)
    parts = [HUNDREDS[h]] if h else []
    if rest:
        if rest < 10:
            parts.append(ONES[rest])
        elif rest < 20:
            parts.append(TEENS[rest])
        else:
            t, o = divmod(rest, 10)
            parts.append(f"{ONES[o]} و{TENS[t]}" if o else TENS[t])
    return " و".join(parts)


def number_words(n: int) -> str:
    """Whole number -> spoken Saudi Arabic words (0 .. 999,999,999,999)."""
    if n < 0:
        return "سالب " + number_words(-n)
    if n == 0:
        return ONES[0]
    if n >= 10**12:
        return digits_words(str(n))
    parts = []
    for value, one, two, plural, single in SCALES:
        k, n = divmod(n, value)
        if not k:
            continue
        if k == 1:
            parts.append(one)
        elif k == 2:
            parts.append(two)
        elif k <= 10:
            parts.append(f"{number_words(k)} {plural}")
        else:
            parts.append(f"{number_words(k)} {single}")
    if n:
        parts.append(_below_1000(n))
    return " و".join(parts)


def digits_words(digits: str) -> str:
    """'0551' -> 'صفر خمسة خمسة واحد'; a leading + is read as زائد."""
    out = ["زائد"] if digits.strip().startswith("+") else []
    out += [ONES[int(d)] for d in digits if d.isdigit()]
    return " ".join(out)


def _plain(num: str) -> str:
    num = num.replace(",", "")
    if "." in num:
        whole, frac = num.split(".", 1)
        frac = frac.rstrip("0")
        head = number_words(int(whole or "0"))
        return f"{head} فاصلة {number_words(int(frac))}" if frac else head
    return number_words(int(num))


def riyal_words(amount: str) -> str:
    amount = amount.replace(",", "")
    whole, _, frac = amount.partition(".")
    r = int(whole or "0")
    halala = int((frac + "00")[:2]) if frac else 0
    if r == 1:
        text = "ريال واحد"
    elif r == 2:
        text = "ريالين"
    else:
        text = f"{number_words(r)} ريال"
    if halala:
        text += f" و{number_words(halala)} هللة"
    return text


def time_words(h: int, m: int, suffix: str = "") -> str:
    hour = HOURS[h % 12 or 12]
    nxt = HOURS[(h % 12) + 1]
    if m == 0:
        text = hour
    elif m == 15:
        text = f"{hour} وربع"
    elif m == 30:
        text = f"{hour} ونص"
    elif m == 45:
        text = f"{nxt} إلا ربع"
    else:
        text = f"{hour} و{number_words(m)} دقيقة"
    s = suffix.strip().lower().replace(".", "")
    if s in ("ص", "am"):
        return text + " الصبح"
    if s in ("م", "pm"):
        h12 = h % 12
        return text + (" الظهر" if h12 == 0 else " العصر" if h12 <= 5 else " المسا")
    return text


_NUM = r"\d[\d,]*(?:\.\d+)?"
_CUR = r"(?:ر\.\s?س\.?|ريال(?:ات|اً|ا|ً)?|SAR|SR|﷼)"
_RE_CUR_AFTER = re.compile(rf"({_NUM})\s*{_CUR}(?![A-Za-z\u0621-\u064a])", re.IGNORECASE)
_RE_CUR_BEFORE = re.compile(rf"(?<![A-Za-z\u0621-\u064a]){_CUR}\s*({_NUM})", re.IGNORECASE)
_RE_PHONE = re.compile(r"(?<![\d.])(\+?\d[\d \-]{7,}\d)(?![\d.])")
_RE_TIME = re.compile(
    r"(?<![\d:])([01]?\d|2[0-3]):([0-5]\d)(?![\d:])(\s*(?:ص|م|[AaPp]\.?[Mm]\.?)(?![\u0621-\u064a]))?"
)
_RE_PCT = re.compile(rf"({_NUM})\s*[%٪]")
_RE_NUM = re.compile(_NUM)


_PHONE_START = ("00", "05", "01", "966", "800", "920", "9200")


def _phone(m: re.Match) -> str:
    raw = m.group(1)
    digits = re.sub(r"\D", "", raw)
    # A phone number: starts with + / a Saudi prefix, or 10+ digits written together.
    looks = raw.startswith("+") or digits.startswith(_PHONE_START) or re.fullmatch(r"\d{10,}", raw)
    if len(digits) < 9 or not looks:  # e.g. "2026 - 2027" or "150 200 300": numbers, not a phone
        return raw
    return digits_words(("+" if raw.startswith("+") else "") + digits)


def _time(m: re.Match) -> str:
    h, mi = int(m.group(1)), int(m.group(2))
    return time_words(h, mi, m.group(3) or "")


def is_arabic(text: str) -> bool:
    ar, en = len(_ARABIC.findall(text or "")), len(_LATIN.findall(text or ""))
    return ar > 0 and ar >= en


def normalize(text: str, force: bool = False) -> str:
    """Rewrite one sentence for an Arabic voice. English text (more Latin than Arabic letters) is
    returned unchanged unless force=True."""
    t = str(text or "")
    if not t or not (force or is_arabic(t)):
        return t
    t = t.translate(_INDIC)
    if not re.search(r"\d|﷼|ر\.\s?س|SAR", t, re.IGNORECASE):
        return t
    t = _RE_PHONE.sub(_phone, t)
    t = _RE_TIME.sub(_time, t)
    t = _RE_CUR_AFTER.sub(lambda m: riyal_words(m.group(1)), t)
    t = _RE_CUR_BEFORE.sub(lambda m: riyal_words(m.group(1)), t)
    t = re.sub(rf"(?<![A-Za-z\u0621-\u064a]){_CUR}(?![A-Za-z\u0621-\u064a])", "ريال", t)
    t = _RE_PCT.sub(lambda m: f"{_plain(m.group(1))} بالمية", t)
    t = _RE_NUM.sub(lambda m: _plain(m.group(0)), t)
    t = re.sub(r"(ريال)(\s+ريال)+", r"\1", t)
    return re.sub(r"[ \t]{2,}", " ", t).strip()
