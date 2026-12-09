"""Starter configuration copied into every new org. Admins can edit all of it.

These are *defaults for new tenants*, not business logic: nothing here is
assumed later in code, and each org edits its own copy in the dashboard.
"""

DEFAULT_PIPELINE = [
    # key, Arabic name, English name, is_won, is_lost
    ("new", "جديد", "New", False, False),
    ("contacted", "تم التواصل", "Contacted", False, False),
    ("qualified", "مؤهل", "Qualified", False, False),
    ("meeting", "موعد محجوز", "Meeting booked", False, False),
    ("won", "تم الإغلاق", "Won", True, False),
    ("lost", "خسارة", "Lost", False, True),
]

# Fallback order per capability; each org can reorder or disable these.
DEFAULT_PROVIDER_ORDER = {
    "realtime": ["gemini", "openai"],
    "llm": ["gemini", "groq", "openrouter", "openai"],
    "stt": ["groq", "azure", "openai"],
    "tts": ["silma", "cartesia", "elevenlabs", "fish", "minimax", "azure"],
}
