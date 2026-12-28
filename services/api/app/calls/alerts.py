"""Owner alerts for the phone system (campaign paused for review, SIM blocked, watchdog incidents).

Every alert is an in-app notification (the bell, everyone in the company). When the company has set
alert recipients on the Phones screen (or, if not, the daily-report recipients), it also goes out by
WhatsApp / email through the Phase 3 messaging channels; an email that the company's own email channel
cannot send falls back to the platform mailer. A messaging problem never breaks the caller.
"""

import logging
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ChannelSettings, Notification, Org, PhoneSettings
from app.singleton import save_first

log = logging.getLogger("nida.alerts")


def get_phone_settings(db: Session, *, create: bool = True) -> PhoneSettings:
    """The org's phone settings (created with defaults on first use). `db` must be tenant-scoped.
    `create=False` returns unsaved defaults instead of writing (read-only screens)."""
    row = db.execute(select(PhoneSettings)).scalar_one_or_none()
    if row is None:
        row = PhoneSettings(
            missed_call_callback=True,
            missed_call_window_minutes=60,
            reputation_enabled=True,
            reputation_min_answer_rate=25,
            reputation_min_sample=15,
            reputation_window_calls=30,
            reputation_rest_hours=12,
            watchdog_alerts=True,
            alert_whatsapp=[],
            alert_emails=[],
        )
        if create:
            row = save_first(db, row)
    return row


def recipients(db: Session) -> tuple[list[str], list[str]]:
    """(WhatsApp numbers, emails) for phone alerts: the Phones screen list, else the daily report's."""
    s = get_phone_settings(db)
    ch = db.execute(select(ChannelSettings)).scalar_one_or_none()
    wa = list(s.alert_whatsapp or []) or list((ch.daily_report_whatsapp if ch else None) or [])
    emails = list(s.alert_emails or []) or list((ch.daily_report_emails if ch else None) or [])
    return wa[:10], emails[:10]


def alert_owner(
    db: Session,
    org: Org,
    now: datetime,
    title: str,
    body: str,
    *,
    link: str = "/phones",
    outside: bool = True,
) -> dict:
    """Notify the company. `outside=False` = in-app only (e.g. "back to normal")."""
    db.add(Notification(user_id=None, title=title[:300], body=body[:2000], link=link[:300]))
    db.flush()
    out = {"notified": True, "whatsapp": 0, "email": 0}
    if not outside:
        return out
    wa, emails = recipients(db)
    if not wa and not emails:
        return out
    from app.mailer import Mail, get_mailer
    from app.messaging.service import SendRequest, send

    text = f"{title}\n{body}".strip()
    for phone in wa:
        try:
            with db.begin_nested():
                msg = send(
                    db, org, SendRequest(channel="whatsapp", to=phone, body=text, purpose="internal"), now
                )
            out["whatsapp"] += msg.status == "sent"
        except Exception:  # noqa: BLE001 - an alert must never break the watchdog or the dialer
            log.exception("whatsapp alert failed")
    for email in emails:
        try:
            with db.begin_nested():
                msg = send(
                    db,
                    org,
                    SendRequest(channel="email", to=email, body=text, subject=title, purpose="internal"),
                    now,
                )
                if msg.status != "sent":  # the company's email channel isn't set up: platform mailer
                    get_mailer().send(Mail(to=email, subject=title, text=text, meta={"kind": "phone_alert"}))
                    msg.status, msg.provider, msg.error = "sent", "platform_mailer", None
            out["email"] += 1
        except Exception:  # noqa: BLE001
            log.exception("email alert failed")
    return out


# Alert texts (the company's language). {name} = campaign/line/box name, {rate} answer rate.
TEXTS = {
    "campaign_low_answer_rate": {
        "ar": (
            "أوقفنا الحملة {name} للمراجعة",
            "نسبة الرد على آخر {n} مكالمة {rate}٪ (أقل من {min}٪). غالباً القائمة أو موافقات العملاء تحتاج مراجعة. "
            "راجعها ثم شغّل الحملة من جديد.",
        ),
        "en": (
            "Campaign {name} paused for review",
            "Only {rate}% of the last {n} calls were answered (below {min}%). The list or the customers' "
            "consent usually needs a look. Check it, then start the campaign again.",
        ),
    },
    "campaign_too_many_errors": {
        "ar": (
            "أوقفنا الحملة {name} للمراجعة",
            "آخر {n} مكالمات فشلت بسبب الخط أو الشبكة. تأكد من الخطوط في صفحة الهواتف ثم شغّل الحملة من جديد.",
        ),
        "en": (
            "Campaign {name} paused for review",
            "The last {n} calls failed because of the line or the network. Check the lines on the Phones "
            "page, then start the campaign again.",
        ),
    },
    "sim_restricted": {
        "ar": (
            "الشريحة {name} موقوفة من شركة الاتصالات",
            "الشبكة ترفض المكالمات من هذه الشريحة. أوقفنا استخدام الخط ولن نتصل منه. تواصل مع شركة الاتصالات، "
            "ثم اضغط «افحص مرة أخرى» في صفحة الهواتف.",
        ),
        "en": (
            "SIM {name} is blocked by the carrier",
            "The network refuses calls from this SIM. We stopped using this line and won't call from it. "
            'Contact the carrier, then press "Check again" on the Phones page.',
        ),
    },
    "voice_worker_down": {
        "ar": ("خدمة المكالمات لا تستجيب", "خدمة الذكاء الصوتي لا ترد. المكالمات متوقفة حتى تعود. {detail}"),
        "en": (
            "The calling service is not responding",
            "The AI voice service is down; calls wait until it is back. {detail}",
        ),
    },
    "simbox_unreachable": {
        "ar": (
            "لا يمكن الوصول إلى صندوق الشرائح",
            "خدمة المكالمات لا تصل إلى صندوق الشرائح (Asterisk). {detail}",
        ),
        "en": ("Can't reach the SIM Box", "The calling service can't reach the SIM Box (Asterisk). {detail}"),
    },
    "simbox_silent": {
        "ar": (
            "صندوق الشرائح {name} لا يرسل حالته",
            "لم يصلنا تقرير من صندوق الشرائح منذ {minutes} دقيقة. تأكد من الكهرباء والإنترنت.",
        ),
        "en": (
            "SIM Box {name} stopped reporting",
            "No report from the SIM Box for {minutes} minutes. Check its power and internet.",
        ),
    },
    "line_down": {
        "ar": (
            "الخط {name} غير مسجّل على الشبكة",
            "الحالة: {detail}. طلبنا من صندوق الشرائح إعادة تشغيل المودم تلقائياً.",
        ),
        "en": (
            "Line {name} is not registered on the network",
            "State: {detail}. We asked the SIM Box to restart the modem automatically.",
        ),
    },
    "stuck_calls": {
        "ar": (
            "مكالمات عالقة تم إنهاؤها",
            "وجدنا {n} مكالمة عالقة، أنهيناها وحرّرنا الخطوط.",
        ),
        "en": ("Stuck calls were ended", "We found {n} stuck call(s), ended them and freed the lines."),
    },
    "resolved": {
        "ar": ("عاد للعمل: {title}", "تم حل المشكلة تلقائياً."),
        "en": ("Back to normal: {title}", "The problem cleared by itself."),
    },
}


def text_for(org: Org, kind: str, **values) -> tuple[str, str]:
    lang = "ar" if (org.locale or "ar") == "ar" else "en"
    title, body = TEXTS[kind][lang]
    safe = _Blank({k: ("" if v is None else v) for k, v in values.items()})
    return title.format_map(safe).strip(), body.format_map(safe).strip()


class _Blank(dict):
    def __missing__(self, key: str) -> str:
        return ""
