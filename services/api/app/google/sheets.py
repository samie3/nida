"""Google Sheets + Google Contacts → Nida.

* Leads sheet  → CRM contacts, through the same import code as Excel/CSV (smart matching, +966, merge).
* Products sheet → Business Workspace products/services: the AI reads them on every call, so changing a
  price in the sheet changes what the AI says after the next sync ("live price sync").
* Google Contacts → CRM contacts (same import code).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import clock
from app.google import oauth
from app.google.client import get_client
from app.models import GoogleSheetSync, ProductService
from app.services import importer
from app.services.importer import Table, norm_header

SHEET_URL = re.compile(r"/spreadsheets/d/([a-zA-Z0-9-_]{20,})")
SHEET_ID = re.compile(r"^[a-zA-Z0-9-_]{20,}$")

PRODUCT_FIELDS = ["name", "description", "price", "offers", "active", "key", "ignore"]
PRODUCT_SYNONYMS = {
    "name": [
        "name",
        "product",
        "service",
        "item",
        "title",
        "الاسم",
        "اسم المنتج",
        "المنتج",
        "الخدمة",
        "اسم الخدمة",
    ],
    "description": ["description", "details", "desc", "الوصف", "التفاصيل", "وصف"],
    "price": ["price", "cost", "amount", "price sar", "sar", "السعر", "سعر", "التكلفة", "المبلغ"],
    "offers": ["offer", "offers", "discount", "promo", "العرض", "العروض", "خصم", "الخصم"],
    "active": ["active", "available", "in stock", "status", "متوفر", "متاح", "الحالة", "فعال"],
    "key": ["id", "sku", "code", "رمز", "الرمز", "كود", "الكود"],
}
_FALSE = {
    "no",
    "false",
    "0",
    "off",
    "inactive",
    "unavailable",
    "out of stock",
    "لا",
    "غير متوفر",
    "غير متاح",
    "موقوف",
}


def parse_sheet_ref(value: str) -> str:
    """Accept a full Google Sheets link or the bare spreadsheet id."""
    value = (value or "").strip()
    m = SHEET_URL.search(value)
    if m:
        return m.group(1)
    if SHEET_ID.match(value):
        return value
    raise ValueError("invalid_sheet_url")


def read_table(db: Session, spreadsheet_id: str, sheet_name: str = "") -> tuple[dict, Table]:
    _, access = oauth.require(db, "sheets")
    client = get_client()
    meta = client.spreadsheet_meta(access, spreadsheet_id)
    rows = client.sheet_values(access, spreadsheet_id, sheet_name)
    return meta, importer._finish(rows)  # same clean-up as an uploaded CSV/Excel


def suggest_product_mapping(table: Table) -> dict[str, str]:
    syn = {f: {norm_header(s) for s in words} for f, words in PRODUCT_SYNONYMS.items()}
    out: dict[str, str] = {}
    used: set[str] = set()
    for h in table.headers:
        n = norm_header(h)
        match = next((f for f, words in syn.items() if n in words and f not in used), None)
        if match is None:
            match = next(
                (
                    f
                    for f, words in syn.items()
                    if f not in used and any(len(w) > 3 and w in n for w in words)
                ),
                None,
            )
        out[h] = match or "ignore"
        if match:
            used.add(match)
    if "name" not in used and table.headers:
        out[table.headers[0]] = "name"
    return out


def _price(v: str) -> Decimal | None:
    digits = v.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩٫", "0123456789.")).replace(",", "")
    m = re.search(r"\d+(\.\d+)?", digits)
    if not m:
        return None
    try:
        return Decimal(m.group(0)).quantize(Decimal("0.01"))
    except InvalidOperation:
        return None


@dataclass
class ProductStats:
    created: int = 0
    updated: int = 0
    deactivated: int = 0
    skipped: int = 0

    def as_dict(self) -> dict:
        return self.__dict__.copy()


def sync_products(db: Session, link: GoogleSheetSync, table: Table) -> dict:
    """Upsert products from the sheet. Rows removed from the sheet are switched off (not deleted)."""
    cols = {h: f for h, f in (link.mapping or {}).items() if f in PRODUCT_FIELDS and f != "ignore"}
    if "name" not in cols.values():
        raise ValueError("name_column_required")
    idx = {f: table.headers.index(h) for h, f in cols.items() if h in table.headers}
    prefix = f"sheet:{link.id}:"
    existing = {
        p.external_key: p
        for p in db.execute(
            select(ProductService).where(ProductService.external_key.like(prefix + "%"))
        ).scalars()
    }
    seen: set[str] = set()
    stats = ProductStats()

    def cell(row: list[str], f: str) -> str:
        i = idx.get(f)
        return row[i].strip() if i is not None and i < len(row) else ""

    for row in table.rows:
        name = cell(row, "name")
        if not name:
            stats.skipped += 1
            continue
        key = prefix + (cell(row, "key") or norm_header(name))[:200]
        if key in seen:
            stats.skipped += 1
            continue
        seen.add(key)
        values = {"name": name[:200], "is_active": cell(row, "active").lower() not in _FALSE}
        if "description" in idx:
            values["description"] = cell(row, "description")[:5000]
        if "price" in idx:
            values["price_sar"] = _price(cell(row, "price"))
        if "offers" in idx:
            values["offers"] = cell(row, "offers")[:2000]
        prod = existing.get(key)
        if prod is None:
            db.add(ProductService(source="google_sheets", external_key=key, **values))
            stats.created += 1
        else:
            changed = False
            for k, v in values.items():
                if getattr(prod, k) != v:
                    setattr(prod, k, v)
                    changed = True
            stats.updated += int(changed)
    for key, prod in existing.items():
        if key not in seen and prod.is_active:
            prod.is_active = False
            stats.deactivated += 1
    db.flush()
    return stats.as_dict()


# ------------------------------------------------------------------------------------------ contacts
CONTACT_HEADERS = ["Name", "Phone", "Email", "Company", "City", "Notes"]
CONTACT_MAPPING = {
    "Name": "full_name",
    "Phone": "phone",
    "Email": "email",
    "Company": "company",
    "City": "city",
    "Notes": "notes",
}


def _first(items: list[dict], key: str, prefer: str | None = None) -> str:
    if prefer:
        for it in items:
            if it.get("type") == prefer and it.get(key):
                return str(it[key])
    for it in items:
        if (it.get("metadata") or {}).get("primary") and it.get(key):
            return str(it[key])
    return str(items[0].get(key, "")) if items else ""


def contacts_table(people: list[dict]) -> Table:
    rows: list[list[str]] = []
    for p in people:
        phones = p.get("phoneNumbers") or []
        phone = _first(phones, "canonicalForm", "mobile") or _first(phones, "value", "mobile")
        email = _first(p.get("emailAddresses") or [], "value")
        if not phone and not email:
            continue
        others = [x.get("value", "") for x in phones[1:] if x.get("value")]
        notes = _first(p.get("biographies") or [], "value")
        if others:
            notes = (notes + "\n" if notes else "") + "Other phones: " + ", ".join(others[:5])
        rows.append(
            [
                _first(p.get("names") or [], "displayName"),
                phone,
                email,
                _first(p.get("organizations") or [], "name"),
                _first(p.get("addresses") or [], "city"),
                notes,
            ]
        )
    return Table(headers=list(CONTACT_HEADERS), rows=rows, has_header=True)


def read_contacts(db: Session) -> Table:
    _, access = oauth.require(db, "contacts")
    return contacts_table(get_client().list_connections(access))


def mark_synced(link: GoogleSheetSync, stats: dict | None = None, error: str | None = None) -> None:
    link.last_synced_at = clock.now()
    link.last_status = "error" if error else "ok"
    link.last_error = error
    if stats is not None:
        link.last_stats = stats
