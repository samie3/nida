/**
 * Customer-care settings the company edits on Settings > Advanced > Customer care.
 * Same API as the quote language (`POST /api/v1/customer-care/settings`); only changed keys are sent, so
 * settings this screen does not show (calendar keys, sync, voices, price list) are never touched.
 */
export const CARE_SETTINGS_PATH = "/api/v1/customer-care/settings";

export const SEND_MODES = ["approve_first", "auto_send"] as const;
export type SendMode = (typeof SEND_MODES)[number];
export const QUOTE_CHANNELS = ["whatsapp", "email"] as const;
export type QuoteChannel = (typeof QUOTE_CHANNELS)[number];
export const FOLLOWUP_DAYS = [3, 5] as const;

export type CareSettings = {
  appointment_reminder_15m: boolean;
  appointment_reminder_minutes: number;
  calendar_real_availability_check: boolean;
  auto_google_meet_link: boolean;
  gentle_followup_reminders: boolean;
  followup_interval_days: 3 | 5;
  followup_send_mode: SendMode;
  auto_send_profile_and_quote: boolean;
  quote_channels: QuoteChannel[];
  quote_send_mode: SendMode;
  company_name: string;
  company_website: string;
  saudi_pronunciation_norm: boolean;
};

export const CARE_DEFAULTS: CareSettings = {
  appointment_reminder_15m: true,
  appointment_reminder_minutes: 15,
  calendar_real_availability_check: true,
  auto_google_meet_link: true,
  gentle_followup_reminders: true,
  followup_interval_days: 3,
  followup_send_mode: "approve_first",
  auto_send_profile_and_quote: false,
  quote_channels: ["whatsapp", "email"],
  quote_send_mode: "approve_first",
  company_name: "",
  company_website: "",
  saudi_pronunciation_norm: true,
};

const bool = (v: unknown, d: boolean) => (typeof v === "boolean" ? v : d);
const mode = (v: unknown): SendMode => (v === "auto_send" ? "auto_send" : "approve_first");

/** Reminder minutes the API accepts (5 to 120); anything else falls back the way the API does. */
export function clampMinutes(v: unknown): number {
  const n = Number(v);
  if (!Number.isFinite(n)) return 15;
  return Math.max(5, Math.min(120, Math.round(n)));
}

/** Read what the API sent, the same way the API itself cleans values. */
export function normalizeCare(raw: Record<string, unknown> | null | undefined): CareSettings {
  const r = raw ?? {};
  const d = CARE_DEFAULTS;
  const chans = Array.isArray(r.quote_channels) ? r.quote_channels : d.quote_channels;
  return {
    appointment_reminder_15m: bool(r.appointment_reminder_15m, d.appointment_reminder_15m),
    appointment_reminder_minutes: r.appointment_reminder_minutes === undefined ? 15 : clampMinutes(r.appointment_reminder_minutes),
    calendar_real_availability_check: bool(r.calendar_real_availability_check, d.calendar_real_availability_check),
    auto_google_meet_link: bool(r.auto_google_meet_link, d.auto_google_meet_link),
    gentle_followup_reminders: bool(r.gentle_followup_reminders, d.gentle_followup_reminders),
    followup_interval_days: Number(r.followup_interval_days) >= 5 ? 5 : 3,
    followup_send_mode: mode(r.followup_send_mode),
    auto_send_profile_and_quote: bool(r.auto_send_profile_and_quote, d.auto_send_profile_and_quote),
    quote_channels: QUOTE_CHANNELS.filter((c) => chans.includes(c)),
    quote_send_mode: mode(r.quote_send_mode),
    company_name: typeof r.company_name === "string" ? r.company_name : "",
    company_website: typeof r.company_website === "string" ? r.company_website : "",
    saudi_pronunciation_norm: bool(r.saudi_pronunciation_norm, d.saudi_pronunciation_norm),
  };
}

/** Only the keys that changed (text trimmed), so a save never overwrites anything else. */
export function carePatch(before: CareSettings, after: CareSettings): Partial<CareSettings> {
  const out: Record<string, unknown> = {};
  for (const k of Object.keys(after) as (keyof CareSettings)[]) {
    let v: unknown = after[k];
    if (typeof v === "string") v = v.trim();
    if (k === "appointment_reminder_minutes") v = clampMinutes(v);
    if (JSON.stringify(v) !== JSON.stringify(before[k])) out[k] = v;
  }
  return out as Partial<CareSettings>;
}
