"""Customer-care settings the web screen saves: bad values are cleaned, never stored as given."""

from app.customer_care import BOOL_SETTINGS, CareStore


def test_send_modes_channels_and_text_are_cleaned(tmp_path):
    store = CareStore(tmp_path)
    out = store.update_settings(
        {
            "followup_send_mode": "auto_send",
            "quote_send_mode": "whenever",
            "quote_channels": ["email", "fax", "whatsapp", "email"],
            "company_name": "  مؤسسة نداء  ",
            "company_website": "x" * 500,
        }
    )
    assert out["followup_send_mode"] == "auto_send"
    assert out["quote_send_mode"] == "approve_first"
    assert out["quote_channels"] == ["whatsapp", "email"]
    assert out["company_name"] == "مؤسسة نداء"
    assert len(out["company_website"]) == 200
    assert store.update_settings({"quote_channels": "email"})["quote_channels"] == []


def test_switches_stay_true_or_false(tmp_path):
    store = CareStore(tmp_path)
    assert {
        "saudi_pronunciation_norm",
        "appointment_reminder_15m",
        "auto_send_profile_and_quote",
    } <= BOOL_SETTINGS
    out = store.update_settings({"saudi_pronunciation_norm": "false", "appointment_reminder_15m": "on"})
    assert out["saudi_pronunciation_norm"] is False
    assert out["appointment_reminder_15m"] is True
    out = store.update_settings({"auto_send_profile_and_quote": True, "appointment_reminder_minutes": 500})
    assert out["auto_send_profile_and_quote"] is True
    assert out["appointment_reminder_minutes"] == 120
    assert store.update_settings({"followup_interval_days": 4})["followup_interval_days"] == 3


def test_unknown_keys_are_ignored(tmp_path):
    store = CareStore(tmp_path)
    assert "drop_tables" not in store.update_settings({"drop_tables": True})
