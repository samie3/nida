"use client";
import { CalendarDays, CalendarPlus, ExternalLink, RefreshCw, Settings2, Video, X } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";
import { useCan } from "@/components/shell/me-context";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ConfirmButton } from "@/components/ui/confirm";
import { EmptyState } from "@/components/ui/empty-state";
import { Field, Input, Select } from "@/components/ui/input";
import { Sheet } from "@/components/ui/sheet";
import { Skeleton, SkeletonRows } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import { useToast } from "@/components/ui/toast";
import { api } from "@/lib/api";
import { useErrorText } from "@/lib/errors";
import { useFormat } from "@/lib/format";
import { useApi } from "@/lib/use-api";
import { cn } from "@/lib/utils";
import type { GoogleStatus, Meeting } from "./types";

const DAY_KEYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"] as const;
// Saudi week order: Sunday first.
const WEEK = [6, 0, 1, 2, 3, 4, 5];

function useTimeFormat() {
  const locale = useLocale();
  return React.useMemo(() => {
    const tag = locale === "ar" ? "ar-SA" : "en-GB";
    const time = new Intl.DateTimeFormat(tag, { hour: "numeric", minute: "2-digit", timeZone: "Asia/Riyadh", calendar: "gregory" });
    const day = new Intl.DateTimeFormat(tag, { weekday: "short", day: "numeric", month: "short", timeZone: "Asia/Riyadh", calendar: "gregory" });
    return { time: (iso: string) => time.format(new Date(iso)), day: (iso: string) => day.format(new Date(iso)) };
  }, [locale]);
}

/** Today's date in Riyadh as YYYY-MM-DD (for the day picker). */
function riyadhToday(offsetDays = 0): string {
  const d = new Date(Date.now() + offsetDays * 86400000);
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Riyadh" }).format(d);
}

export function MeetingRow({ m, onCancel }: { m: Meeting; onCancel?: () => void }) {
  const t = useTranslations("google.calendar");
  const tf = useTimeFormat();
  return (
    <li className="flex items-center gap-3 rounded-2xl bg-surface-muted px-3 py-2.5">
      <div className="flex w-14 shrink-0 flex-col items-center rounded-xl bg-surface-solid py-1.5 text-center shadow-sm">
        <span className="text-[11px] text-subtle">{tf.day(m.start_at).split(" ")[0]}</span>
        <span className="text-sm font-semibold tabular">{tf.time(m.start_at)}</span>
      </div>
      <div className="min-w-0 flex-1">
        <p className="truncate text-sm font-medium" dir="auto">
          {m.title || m.contact_name || "—"}
        </p>
        <p className="flex flex-wrap items-center gap-x-2 text-xs text-subtle">
          <span>{tf.day(m.start_at)}</span>
          <span>·</span>
          <span>{t(`source.${m.source}`)}</span>
        </p>
      </div>
      {m.meet_url && (
        <a href={m.meet_url} target="_blank" rel="noreferrer noopener" className="inline-flex">
          <Badge tone="accent" className="hover:opacity-80">
            <Video className="size-3" /> {t("join")}
          </Badge>
        </a>
      )}
      {m.html_link && (
        <a href={m.html_link} target="_blank" rel="noreferrer noopener" aria-label={t("open")} className="rounded-full p-1.5 text-muted hover:bg-surface-solid hover:text-fg">
          <ExternalLink className="size-4" />
        </a>
      )}
      {onCancel && m.source !== "google" && (
        <ConfirmButton size="icon" aria-label={t("cancel")} onConfirm={onCancel}>
          <X />
        </ConfirmButton>
      )}
    </li>
  );
}

type ContactHit = { id: string; full_name: string; phone: string | null; email: string | null };

export function BookSheet({
  open,
  onClose,
  onBooked,
  contact,
}: {
  open: boolean;
  onClose: () => void;
  onBooked: () => void;
  contact?: ContactHit | null;
}) {
  const t = useTranslations("google.calendar");
  const tc = useTranslations("common");
  const tf = useTimeFormat();
  const toast = useToast();
  const errorText = useErrorText();
  const [day, setDay] = React.useState(riyadhToday());
  const slots = useApi<{ provider: string | null; slots: { start: string; end: string }[] }>(open ? `/google/calendar/slots?day=${day}&days=1` : null);
  const [pick, setPick] = React.useState<string | null>(null);
  const [title, setTitle] = React.useState("");
  const [q, setQ] = React.useState("");
  const [who, setWho] = React.useState<ContactHit | null>(contact ?? null);
  const hits = useApi<{ items: ContactHit[] }>(open && !contact && q.trim().length >= 2 ? `/contacts?q=${encodeURIComponent(q.trim())}&page_size=5` : null);
  const [busy, setBusy] = React.useState(false);
  const days = Array.from({ length: 14 }, (_, i) => riyadhToday(i));

  async function book() {
    if (!pick) return;
    setBusy(true);
    try {
      await api("/google/calendar/meetings", { method: "POST", body: { start: pick, title, contact_id: who?.id ?? null } });
      toast(t("booked"));
      onBooked();
      onClose();
    } catch (e) {
      toast(errorText(e), "error");
      slots.reload();
    } finally {
      setBusy(false);
    }
  }

  return (
    <Sheet
      open={open}
      onClose={onClose}
      title={t("bookTitle")}
      description={t("bookBody")}
      closeLabel={tc("close")}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            {tc("cancel")}
          </Button>
          <Button onClick={book} loading={busy} disabled={!pick}>
            <CalendarPlus /> {t("confirm")}
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-5">
        <Field label={t("day")}>
          <div className="-mx-1 flex gap-2 overflow-x-auto px-1 pb-1">
            {days.map((d) => (
              <button
                key={d}
                type="button"
                onClick={() => {
                  setDay(d);
                  setPick(null);
                }}
                aria-pressed={d === day}
                className={cn(
                  "flex min-w-16 flex-col items-center rounded-2xl border px-3 py-2 text-xs transition-colors",
                  d === day ? "border-accent bg-accent text-accent-fg" : "border-border hover:bg-surface-muted",
                )}
              >
                {tf.day(`${d}T09:00:00Z`)}
              </button>
            ))}
          </div>
        </Field>
        <div role="radiogroup" aria-label={t("day")}>
          {slots.loading || !slots.data ? (
            <div className="grid grid-cols-3 gap-2" aria-label={t("loadingSlots")}>
              {Array.from({ length: 9 }).map((_, i) => (
                <Skeleton key={i} className="h-10 rounded-xl" />
              ))}
            </div>
          ) : slots.data.slots.length === 0 ? (
            <p className="rounded-2xl bg-surface-muted p-4 text-center text-sm text-muted">{t("noSlots")}</p>
          ) : (
            <div className="grid grid-cols-3 gap-2 sm:grid-cols-4">
              {slots.data.slots.map((s) => (
                <button
                  key={s.start}
                  type="button"
                  role="radio"
                  aria-checked={pick === s.start}
                  onClick={() => setPick(s.start)}
                  className={cn(
                    "h-10 rounded-xl border text-sm tabular transition-colors",
                    pick === s.start ? "border-accent bg-accent text-accent-fg" : "border-border hover:bg-surface-muted",
                  )}
                >
                  {tf.time(s.start)}
                </button>
              ))}
            </div>
          )}
        </div>
        {!contact && (
          <Field label={t("contact")}>
            {who ? (
              <div className="flex items-center justify-between gap-2 rounded-xl bg-surface-muted px-3 py-2 text-sm">
                <span className="truncate" dir="auto">
                  {who.full_name || who.phone || who.email}
                </span>
                <button type="button" onClick={() => setWho(null)} aria-label={tc("delete")} className="text-muted hover:text-fg">
                  <X className="size-4" />
                </button>
              </div>
            ) : (
              <>
                <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("contactSearch")} />
                {(hits.data?.items ?? []).length > 0 && (
                  <ul className="mt-1 overflow-hidden rounded-xl border border-border">
                    {hits.data!.items.map((h) => (
                      <li key={h.id}>
                        <button type="button" onClick={() => setWho(h)} className="flex w-full items-center justify-between gap-2 px-3 py-2 text-start text-sm hover:bg-surface-muted">
                          <span className="truncate" dir="auto">
                            {h.full_name || "—"}
                          </span>
                          <span className="text-xs text-subtle" dir="ltr">
                            {h.phone || h.email}
                          </span>
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </>
            )}
          </Field>
        )}
        <Field label={t("meetingTitle")}>
          <Input value={title} onChange={(e) => setTitle(e.target.value)} maxLength={300} dir="auto" />
        </Field>
      </div>
    </Sheet>
  );
}

function CalendarSettings({ status, onSaved }: { status: GoogleStatus; onSaved: () => void }) {
  const t = useTranslations("google.calendar");
  const td = useTranslations("days");
  const f = useFormat();
  const toast = useToast();
  const errorText = useErrorText();
  const [form, setForm] = React.useState(status.calendar);
  const [busy, setBusy] = React.useState(false);
  const set = <K extends keyof GoogleStatus["calendar"]>(k: K, v: GoogleStatus["calendar"][K]) => setForm((p) => ({ ...p, [k]: v }));

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      const { calendar_id, meeting_minutes, add_meet, work_days, work_start, work_end, min_notice_minutes } = form;
      await api("/google/settings", {
        method: "PATCH",
        body: { calendar: { calendar_id: calendar_id.trim() || "primary", meeting_minutes, add_meet, work_days, work_start, work_end, min_notice_minutes } },
      });
      toast(t("saved"));
      onSaved();
    } catch (e2) {
      toast(errorText(e2), "error");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={save} className="flex flex-col gap-4 rounded-2xl bg-surface-muted p-4 animate-fade-in">
      <Field label={t("calendarId")} hint={t("calendarIdHint")} htmlFor="cal-id">
        <Input id="cal-id" dir="ltr" value={form.calendar_id} onChange={(e) => set("calendar_id", e.target.value)} />
      </Field>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label={t("length")} htmlFor="cal-len">
          <Select id="cal-len" value={form.meeting_minutes} onChange={(e) => set("meeting_minutes", Number(e.target.value))}>
            {[15, 20, 30, 45, 60, 90, 120].map((n) => (
              <option key={n} value={n}>
                {t("minutes", { n: f.number(n) })}
              </option>
            ))}
          </Select>
        </Field>
        <Field label={t("notice")} htmlFor="cal-notice">
          <Select id="cal-notice" value={form.min_notice_minutes} onChange={(e) => set("min_notice_minutes", Number(e.target.value))}>
            {[0, 60, 120, 240, 1440].map((n) => (
              <option key={n} value={n}>
                {t("noticeHours", { n: f.number(n / 60) })}
              </option>
            ))}
          </Select>
        </Field>
      </div>
      <div className="flex items-center justify-between gap-3">
        <span className="text-sm font-medium">{t("meet")}</span>
        <Switch checked={form.add_meet} onChange={(v) => set("add_meet", v)} label={t("meet")} />
      </div>
      <fieldset className="flex flex-col gap-2">
        <legend className="text-sm font-medium">{t("hours")}</legend>
        <p className="text-xs text-subtle">{t("hoursHint")}</p>
        <div className="flex flex-wrap gap-1.5">
          {WEEK.map((i) => {
            const key = DAY_KEYS[i];
            const on = form.work_days.includes(key);
            return (
              <button
                key={key}
                type="button"
                aria-pressed={on}
                onClick={() => set("work_days", on ? form.work_days.filter((d) => d !== key) : [...form.work_days, key])}
                className={cn(
                  "h-8 min-w-12 rounded-full border px-3 text-xs transition-colors",
                  on ? "border-accent bg-accent text-accent-fg" : "border-border bg-surface-solid hover:bg-surface-muted",
                )}
              >
                {td(String(i))}
              </button>
            );
          })}
        </div>
        <div className="grid grid-cols-2 gap-3">
          <Field label={t("from")} htmlFor="cal-from">
            <Input id="cal-from" type="time" dir="ltr" value={form.work_start} onChange={(e) => set("work_start", e.target.value)} />
          </Field>
          <Field label={t("to")} htmlFor="cal-to">
            <Input id="cal-to" type="time" dir="ltr" value={form.work_end} onChange={(e) => set("work_end", e.target.value)} />
          </Field>
        </div>
      </fieldset>
      <Button type="submit" loading={busy} className="self-start">
        {t("save")}
      </Button>
    </form>
  );
}

export function CalendarCard({ status, onSaved }: { status: GoogleStatus; onSaved: () => void }) {
  const t = useTranslations("google.calendar");
  const f = useFormat();
  const toast = useToast();
  const errorText = useErrorText();
  const canAdmin = useCan("admin");
  const canEdit = useCan("agent");
  const meetings = useApi<Meeting[]>("/google/calendar/meetings");
  const [settings, setSettings] = React.useState(false);
  const [booking, setBooking] = React.useState(false);
  const [syncing, setSyncing] = React.useState(false);

  async function sync() {
    setSyncing(true);
    try {
      const r = await api<{ created: number; updated: number; cancelled: number }>("/google/calendar/sync", { method: "POST" });
      toast(t("synced", { created: f.number(r.created), updated: f.number(r.updated), cancelled: f.number(r.cancelled) }));
      meetings.reload();
      onSaved();
    } catch (e) {
      toast(errorText(e), "error");
    } finally {
      setSyncing(false);
    }
  }

  const list = meetings.data ?? [];
  return (
    <Card className="lg:row-span-2">
      <CardHeader>
        <div className="flex items-start justify-between gap-3">
          <div className="flex flex-col gap-1">
            <CardTitle className="flex items-center gap-2">
              <CalendarDays className="size-4 text-accent" /> {t("title")}
            </CardTitle>
            <CardDescription>{t("body")}</CardDescription>
          </div>
          {canAdmin && (
            <Button variant="ghost" size="icon" aria-label={t("save")} aria-expanded={settings} onClick={() => setSettings((s) => !s)}>
              <Settings2 />
            </Button>
          )}
        </div>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {settings && <CalendarSettings status={status} onSaved={onSaved} />}
        <div className="flex flex-wrap items-center gap-2">
          {canEdit && (
            <Button size="sm" onClick={() => setBooking(true)}>
              <CalendarPlus /> {t("book")}
            </Button>
          )}
          {canAdmin && (
            <Button size="sm" variant="secondary" onClick={sync} loading={syncing}>
              <RefreshCw /> {t("sync")}
            </Button>
          )}
          <span className={cn("text-xs", status.calendar.last_sync_error ? "text-danger" : "text-subtle")}>
            {status.calendar.last_sync_at ? t("lastSync", { when: f.ago(status.calendar.last_sync_at) }) : t("never")}
          </span>
        </div>
        <div>
          <p className="mb-2 text-sm font-medium">{t("upcoming")}</p>
          {meetings.loading && !meetings.data ? (
            <SkeletonRows rows={3} />
          ) : list.length === 0 ? (
            <EmptyState icon={CalendarDays} title={t("noMeetings")} description={t("noMeetingsBody")} className="py-8" />
          ) : (
            <ul className="flex flex-col gap-2">
              {list.slice(0, 8).map((m) => (
                <MeetingRow
                  key={m.id}
                  m={m}
                  onCancel={
                    canEdit
                      ? async () => {
                          try {
                            await api(`/google/calendar/meetings/${m.id}`, { method: "DELETE" });
                            toast(t("cancelled"));
                            meetings.reload();
                          } catch (e) {
                            toast(errorText(e), "error");
                          }
                        }
                      : undefined
                  }
                />
              ))}
            </ul>
          )}
        </div>
      </CardContent>
      {booking && <BookSheet open={booking} onClose={() => setBooking(false)} onBooked={meetings.reload} />}
    </Card>
  );
}
