"""Arabic text -> what a Saudi voice should say, applied to every sentence just before TTS.

TTS voices misread digits and symbols in Arabic ("150 ر.س" -> letters, "0551234567" -> one huge number).
This rewrites them the way a person says them on the phone:
  150 ر.س / SAR 150 / ﷼150      -> مية وخمسين ريال
  12.50 ريال                       -> اثنا عشر ريال وخمسين هللة
  0551234567 / +966 55 123 4567   -> digit by digit: صفر خمسة خمسة ...
  10:30 / 4:15 م                   -> عشرة ونص / أربعة وربع المسا
  15% / 3.5 / 1,250               -> خمسة عشر بالمية / ثلاثة فاصلة خمسة / ألف ومتين وخمسين
  2026-12-27 / 27/12/2026         -> سبعة وعشرين ديسمبر ألفين وستة وعشرين
  15/9/1448هـ / 1448هـ / 2026م     -> خمسة عشر رمضان ألف وأربعمية وثمانية وأربعين هجري / ... ميلادي
  د. خالد / م/ سارة / أ. نورة      -> دكتور خالد / مهندسة سارة / أستاذة نورة
  أهلا Mohammed                     -> أهلا محمد (common names written in English letters)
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


# --- dates -------------------------------------------------------------------------------------
GREG_MONTHS = [
    "",
    "يناير",
    "فبراير",
    "مارس",
    "أبريل",
    "مايو",
    "يونيو",
    "يوليو",
    "أغسطس",
    "سبتمبر",
    "أكتوبر",
    "نوفمبر",
    "ديسمبر",
]
HIJRI_MONTHS = [
    "",
    "محرم",
    "صفر",
    "ربيع الأول",
    "ربيع الثاني",
    "جمادى الأولى",
    "جمادى الآخرة",
    "رجب",
    "شعبان",
    "رمضان",
    "شوال",
    "ذو القعدة",
    "ذو الحجة",
]
_ERA = r"(?:\s*(هـ|ه|م)(?![\u0621-\u064a]))?"
# 2026-12-27 / 2026/12/27
_RE_DATE_YMD = re.compile(rf"(?<![\d/.\-])(\d{{4}})[/\-.](\d{{1,2}})[/\-.](\d{{1,2}})(?![\d/\-]){_ERA}")
# 27/12/2026 / 27-12-2026 (Saudi order: day first)
_RE_DATE_DMY = re.compile(rf"(?<![\d/.\-])(\d{{1,2}})[/\-.](\d{{1,2}})[/\-.](\d{{4}})(?![\d/\-]){_ERA}")
# 27/12 without a year is only a date after a date word ("يوم 27/12"); "3/4 السعر" stays a number.
_DATE_WORDS = r"(?:يوم|اليوم|تاريخ|بتاريخ|التاريخ|الموافق|موعد|موعدك|موعدنا|لين|حتى|قبل|بعد|من|إلى|الى|في)"
_RE_DATE_DM = re.compile(rf"(?<![\u0621-\u064a])({_DATE_WORDS}\s+)(\d{{1,2}})/(\d{{1,2}})(?![\d/])")
# a bare year with its era: 1448هـ / 2026م
_RE_YEAR_ERA = re.compile(r"(?<![\d/.\-])(\d{4})\s*(هـ|ه|م)(?![\u0621-\u064a])")


def _hijri_year(y: int) -> bool:
    return 1300 <= y <= 1600


def date_words(d: int, m: int, y: int | None = None, era: str = "") -> str:
    """Day, month (1-12) and optional year -> 'سبعة وعشرين ديسمبر ألفين وستة وعشرين'.
    Hijri month names when the era is هـ or the year is in the Hijri range (1300-1600)."""
    hijri = era in ("هـ", "ه") or (y is not None and _hijri_year(y) and era != "م")
    text = f"{number_words(d)} {(HIJRI_MONTHS if hijri else GREG_MONTHS)[m]}"
    if y is not None:
        text += f" {number_words(y)}"
        if era:
            text += " هجري" if hijri else " ميلادي"
    return text


def _ok(d: int, m: int) -> bool:
    return 1 <= d <= 31 and 1 <= m <= 12


def _date_ymd(m: re.Match) -> str:
    y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
    return date_words(d, mo, y, m.group(4) or "") if _ok(d, mo) else m.group(0)


def _date_dmy(m: re.Match) -> str:
    d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
    return date_words(d, mo, y, m.group(4) or "") if _ok(d, mo) else m.group(0)


def _date_dm(m: re.Match) -> str:
    d, mo = int(m.group(2)), int(m.group(3))
    return m.group(1) + date_words(d, mo) if _ok(d, mo) else m.group(0)


def _year_era(m: re.Match) -> str:
    y = int(m.group(1))
    return f"{number_words(y)} {'هجري' if m.group(2) in ('هـ', 'ه') else 'ميلادي'}"


# --- names and titles ----------------------------------------------------------------------------
# Short titles before a name. "م" alone is also "PM" / "AD", so it only counts with a dot or slash,
# not right after a number, and followed by an Arabic name.
_TITLES = {"د": "دكتور", "أ": "أستاذ", "ا": "أستاذ", "م": "مهندس"}
_TITLES_F = {"د": "دكتورة", "أ": "أستاذة", "ا": "أستاذة", "م": "مهندسة"}
_RE_TITLE = re.compile(
    r"(?:(?<=^)|(?<=[\s،,(]))(?<!\d\s)(د|أ|ا|م)\s?[./]\s*(?=[\u0621-\u064a])([\u0621-\u064a]+)"
)
# Common women's names: the title takes its feminine form (أستاذة نورة, دكتورة سارة).
FEMALE_NAMES = {
    "نورة",
    "نوره",
    "سارة",
    "ساره",
    "فاطمة",
    "فاطمه",
    "مريم",
    "ريم",
    "هند",
    "منى",
    "أمل",
    "امل",
    "هيا",
    "لمى",
    "لطيفة",
    "لطيفه",
    "عائشة",
    "عائشه",
    "خلود",
    "حصة",
    "حصه",
    "الجوهرة",
    "الجوهره",
    "شهد",
    "رغد",
    "جواهر",
    "أسماء",
    "اسماء",
    "دانة",
    "دانه",
    "غادة",
    "غاده",
    "عبير",
    "منيرة",
    "منيره",
    "وعد",
    "رهف",
    "ليلى",
    "نوف",
    "مها",
    "العنود",
    "بشاير",
}


def _title(m: re.Match) -> str:
    t, name = m.group(1), m.group(2)
    return f"{(_TITLES_F if name in FEMALE_NAMES else _TITLES)[t]} {name}"


# Names a lead list often stores in English letters; an Arabic voice spells or mangles them.
LATIN_NAMES = {
    "mohammed": "محمد",
    "mohammad": "محمد",
    "mohamed": "محمد",
    "muhammad": "محمد",
    "muhammed": "محمد",
    "ahmed": "أحمد",
    "ahmad": "أحمد",
    "abdullah": "عبدالله",
    "abdulla": "عبدالله",
    "abdallah": "عبدالله",
    "abdulrahman": "عبدالرحمن",
    "abdulaziz": "عبدالعزيز",
    "abdelaziz": "عبدالعزيز",
    "abdulmajeed": "عبدالمجيد",
    "abdulmalik": "عبدالملك",
    "abdulelah": "عبدالإله",
    "khalid": "خالد",
    "khaled": "خالد",
    "fahad": "فهد",
    "fahd": "فهد",
    "faisal": "فيصل",
    "saud": "سعود",
    "sultan": "سلطان",
    "turki": "تركي",
    "nasser": "ناصر",
    "naser": "ناصر",
    "omar": "عمر",
    "umar": "عمر",
    "ali": "علي",
    "saad": "سعد",
    "saleh": "صالح",
    "salih": "صالح",
    "salman": "سلمان",
    "majed": "ماجد",
    "majid": "ماجد",
    "nawaf": "نواف",
    "bandar": "بندر",
    "badr": "بدر",
    "bader": "بدر",
    "yousef": "يوسف",
    "yousif": "يوسف",
    "yusuf": "يوسف",
    "ibrahim": "إبراهيم",
    "ebrahim": "إبراهيم",
    "hamad": "حمد",
    "hamed": "حامد",
    "mansour": "منصور",
    "mansur": "منصور",
    "meshal": "مشعل",
    "mishal": "مشعل",
    "rakan": "راكان",
    "yazeed": "يزيد",
    "yazid": "يزيد",
    "ziyad": "زياد",
    "ziad": "زياد",
    "osama": "أسامة",
    "usama": "أسامة",
    "hassan": "حسن",
    "hasan": "حسن",
    "hussain": "حسين",
    "hussein": "حسين",
    "nora": "نورة",
    "noura": "نورة",
    "norah": "نورة",
    "sara": "سارة",
    "sarah": "سارة",
    "fatimah": "فاطمة",
    "fatima": "فاطمة",
    "maryam": "مريم",
    "mariam": "مريم",
    "reem": "ريم",
    "hind": "هند",
    "mona": "منى",
    "muna": "منى",
    "amal": "أمل",
    "haya": "هيا",
    "lama": "لمى",
    "latifa": "لطيفة",
    "latifah": "لطيفة",
    "aisha": "عائشة",
    "aishah": "عائشة",
    "khulood": "خلود",
    "hessa": "حصة",
    "hissa": "حصة",
    "aljohara": "الجوهرة",
    "shahad": "شهد",
    "raghad": "رغد",
    "dana": "دانة",
    "ghada": "غادة",
    "abeer": "عبير",
    "munira": "منيرة",
    "muneera": "منيرة",
    "rahaf": "رهف",
    "layla": "ليلى",
    "leila": "ليلى",
    "nouf": "نوف",
    "maha": "مها",
    "alanoud": "العنود",
    "al-anoud": "العنود",
}
_RE_LATIN_WORD = re.compile(r"(?<![A-Za-z\-])[A-Za-z][A-Za-z\-]*(?![A-Za-z\-])")


def _latin_name(m: re.Match) -> str:
    return LATIN_NAMES.get(m.group(0).lower(), m.group(0))


def arabize_names(text: str) -> str:
    """Known first names in English letters -> Arabic letters ('Hello Mohammed' -> 'Hello محمد').
    Unknown words (family names, brands) are left as they are."""
    return _RE_LATIN_WORD.sub(_latin_name, text)


def is_arabic(text: str) -> bool:
    ar, en = len(_ARABIC.findall(text or "")), len(_LATIN.findall(text or ""))
    return ar > 0 and ar >= en


def normalize(text: str, force: bool = False) -> str:
    """Rewrite one sentence for an Arabic voice. English text (more Latin than Arabic letters) is
    returned unchanged unless force=True."""
    t = str(text or "")
    if not t:
        return t
    if _LATIN.search(t):
        named = arabize_names(t)  # "مرحبا Noura Al-Qahtani": Arabic once the name is
        if not (force or is_arabic(named)):
            return t
        t = named
    elif not (force or is_arabic(t)):
        return t
    t = t.translate(_INDIC)
    t = _RE_TITLE.sub(_title, t)
    if not re.search(r"\d|﷼|ر\.\s?س|SAR", t, re.IGNORECASE):
        return re.sub(r"[ \t]{2,}", " ", t).strip()
    t = _RE_DATE_YMD.sub(_date_ymd, t)
    t = _RE_DATE_DMY.sub(_date_dmy, t)
    t = _RE_DATE_DM.sub(_date_dm, t)
    t = _RE_YEAR_ERA.sub(_year_era, t)
    t = _RE_PHONE.sub(_phone, t)
    t = _RE_TIME.sub(_time, t)
    t = _RE_CUR_AFTER.sub(lambda m: riyal_words(m.group(1)), t)
    t = _RE_CUR_BEFORE.sub(lambda m: riyal_words(m.group(1)), t)
    t = re.sub(rf"(?<![A-Za-z\u0621-\u064a]){_CUR}(?![A-Za-z\u0621-\u064a])", "ريال", t)
    t = _RE_PCT.sub(lambda m: f"{_plain(m.group(1))} بالمية", t)
    t = _RE_NUM.sub(lambda m: _plain(m.group(0)), t)
    t = re.sub(r"(ريال)(\s+ريال)+", r"\1", t)
    return re.sub(r"[ \t]{2,}", " ", t).strip()
