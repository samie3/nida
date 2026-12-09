"""Phone-number normalisation to E.164 (e.g. 0501234567 -> +966501234567)."""

import re

import phonenumbers

# Arabic-Indic (٠-٩) and Eastern Arabic/Persian (۰-۹) digits -> ASCII.
_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


def normalize_phone(raw: object, default_region: str = "SA") -> str | None:
    """Return the number in E.164 format, or None when it is not a valid phone number."""
    if raw is None:
        return None
    text = str(raw).translate(_DIGITS).strip()
    if text.endswith(".0"):  # numbers read from Excel cells as floats
        text = text[:-2]
    if not text:
        return None
    plus = text.startswith("+")
    digits = re.sub(r"\D", "", text)
    if not digits or len(digits) < 7 or len(digits) > 15:
        return None
    if digits.startswith("00"):
        digits, plus = digits[2:], True
    candidates = []
    if plus:
        candidates.append("+" + digits)
    else:
        candidates.append(digits)  # national format in the default region (e.g. 05xxxxxxxx)
        candidates.append("+" + digits)  # international without "+" (e.g. 9665xxxxxxxx)
    for cand in candidates:
        try:
            num = phonenumbers.parse(cand, None if cand.startswith("+") else default_region)
        except phonenumbers.NumberParseException:
            continue
        if phonenumbers.is_valid_number(num):
            return phonenumbers.format_number(num, phonenumbers.PhoneNumberFormat.E164)
    return None
