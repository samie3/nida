"use client";
import { CornerDownLeft, Languages, LogOut, Megaphone, Moon, Search, UserPlus, UserRound } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useTheme } from "next-themes";
import * as React from "react";
import { createPortal } from "react-dom";
import type { ContactPage } from "@/components/leads/types";
import { usePathname, useRouter } from "@/i18n/navigation";
import { api, ROLE_RANK, type Me } from "@/lib/api";
import { isTypingTarget, rank } from "@/lib/command-search";
import { cn } from "@/lib/utils";
import { navFor } from "./nav";

/** Ask the palette to open (the search buttons in the rail and top bar). */
export const OPEN_PALETTE = "nida:command-palette";
export function openPalette() {
  window.dispatchEvent(new Event(OPEN_PALETTE));
}

type Item = {
  id: string;
  group: "actions" | "pages" | "leads";
  label: string;
  hint?: string;
  icon: React.ComponentType<{ className?: string }>;
  keywords?: string[];
  run: () => void;
};

// "G then a letter" jumps to a page, like Linear / GitHub.
const GO_KEYS: Record<string, string> = { h: "/", l: "/leads", d: "/deals", c: "/calls", m: "/campaigns", i: "/inbox", a: "/agent-studio", s: "/settings" };

const noop = () => () => {};

/**
 * ⌘K / Ctrl+K (or "/") opens one search box for the whole app: every page, quick actions
 * (add a lead, new campaign, theme, language, sign out) and the company's leads by name or phone.
 */
export function CommandPalette({ me }: { me: Me }) {
  const t = useTranslations();
  const locale = useLocale();
  const router = useRouter();
  const pathname = usePathname();
  const { resolvedTheme, setTheme } = useTheme();
  const [open, setOpen] = React.useState(false);
  const [q, setQ] = React.useState("");
  const [active, setActive] = React.useState(0);
  // Lead matches for one search term; rows for an older term are never shown.
  const [found, setFound] = React.useState<{ term: string; items: Item[] } | null>(null);
  const inputRef = React.useRef<HTMLInputElement>(null);
  const listRef = React.useRef<HTMLDivElement>(null);
  const returnFocus = React.useRef<HTMLElement | null>(null);
  const mounted = React.useSyncExternalStore(noop, () => true, () => false);

  const show = React.useCallback(() => {
    returnFocus.current = document.activeElement as HTMLElement | null;
    setQ("");
    setActive(0);
    setOpen(true);
  }, []);
  const close = React.useCallback(() => {
    setOpen(false);
    returnFocus.current?.focus?.();
  }, []);

  // Global shortcuts.
  React.useEffect(() => {
    let goAt = 0;
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && !e.altKey && e.key.toLowerCase() === "k") {
        e.preventDefault();
        if (open) close();
        else show();
        return;
      }
      if (open || e.metaKey || e.ctrlKey || e.altKey || isTypingTarget(e.target)) return;
      if (e.key === "/") {
        e.preventDefault();
        show();
      } else if (e.key.toLowerCase() === "g") {
        goAt = Date.now();
      } else if (goAt && Date.now() - goAt < 1200 && GO_KEYS[e.key.toLowerCase()]) {
        goAt = 0;
        router.push(GO_KEYS[e.key.toLowerCase()]);
      } else {
        goAt = 0;
      }
    };
    window.addEventListener("keydown", onKey);
    window.addEventListener(OPEN_PALETTE, show);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener(OPEN_PALETTE, show);
    };
  }, [open, show, close, router]);

  // Close after navigating; lock page scroll while open.
  // eslint-disable-next-line react-hooks/set-state-in-effect -- close after navigation
  React.useEffect(() => setOpen(false), [pathname]);
  React.useEffect(() => {
    if (!open) return;
    document.body.style.overflow = "hidden";
    inputRef.current?.focus();
    return () => {
      document.body.style.overflow = "";
    };
  }, [open]);

  const go = React.useCallback((href: string) => () => router.push(href), [router]);
  const canAgent = ROLE_RANK[me.user.role] >= ROLE_RANK.agent;

  // Leads by name, email, city or phone (the API reads Arabic digits too). Debounced, old requests cancelled.
  const term = q.trim();
  const wantLeads = open && term.length >= 2;
  React.useEffect(() => {
    if (!wantLeads) return;
    const ctrl = new AbortController();
    const id = setTimeout(() => {
      api<ContactPage>(`/contacts?${new URLSearchParams({ q: term, page_size: "6" })}`, { signal: ctrl.signal })
        .then((page) => {
          setFound({
            term,
            items: page.items.map((c) => ({
              id: `lead:${c.id}`,
              group: "leads" as const,
              label: c.full_name || c.phone || c.email || "—",
              hint: [c.phone, c.company_name || c.city].filter(Boolean).join(" · "),
              icon: UserRound,
              run: go(`/leads/${c.id}`),
            })),
          });
        })
        .catch(() => !ctrl.signal.aborted && setFound({ term, items: [] }));
    }, 200);
    return () => {
      clearTimeout(id);
      ctrl.abort();
    };
  }, [term, wantLeads, go]);
  const leads = React.useMemo(() => (wantLeads && found?.term === term ? found.items : []), [wantLeads, found, term]);
  const searching = wantLeads && found?.term !== term;

  const base = React.useMemo<Item[]>(() => {
    const actions: Item[] = [];
    if (canAgent) {
      actions.push(
        { id: "addLead", group: "actions", label: t("palette.addLead"), icon: UserPlus, keywords: ["add lead", "new contact"], run: go("/leads?open=add") },
        { id: "newCampaign", group: "actions", label: t("palette.newCampaign"), icon: Megaphone, keywords: ["new campaign"], run: go("/campaigns/new") },
      );
    }
    actions.push(
      {
        id: "theme",
        group: "actions",
        label: resolvedTheme === "dark" ? t("palette.lightMode") : t("palette.darkMode"),
        icon: Moon,
        keywords: ["theme", "dark", "light", "appearance"],
        run: () => setTheme(resolvedTheme === "dark" ? "light" : "dark"),
      },
      {
        id: "language",
        group: "actions",
        label: t("shell.switchLanguage"),
        icon: Languages,
        keywords: ["language", "english", "arabic", "عربي", "انجليزي"],
        run: () => router.replace(pathname, { locale: locale === "ar" ? "en" : "ar" }),
      },
      {
        id: "logout",
        group: "actions",
        label: t("shell.logout"),
        icon: LogOut,
        keywords: ["sign out", "logout"],
        run: () => {
          api("/auth/logout", { method: "POST" })
            .catch(() => null)
            .finally(() => window.location.replace(`/${locale}/login`));
        },
      },
    );
    const pages: Item[] = navFor(me).flatMap((s) =>
      s.pages.map((p) => ({
        id: `page:${p.key}`,
        group: "pages" as const,
        label: t(`nav.${p.key}`),
        hint: s.pages.length > 1 ? t(`nav.short.${s.key}`) : undefined,
        icon: p.icon,
        keywords: [p.key.replace(/([A-Z])/g, " $1"), p.href.replace(/[/-]/g, " "), t(`nav.full.${s.key}`)],
        run: go(p.href),
      })),
    );
    return [...actions, ...pages];
  }, [t, me, canAgent, go, resolvedTheme, setTheme, router, pathname, locale]);

  const shown = React.useMemo(() => {
    const ranked = term ? rank(base, term, 12) : [...base.filter((i) => i.group === "pages"), ...base.filter((i) => i.group === "actions")];
    return [...ranked, ...leads];
  }, [base, term, leads]);

  // Keep the highlighted row valid and in view.
  const safeActive = Math.min(active, Math.max(0, shown.length - 1));
  React.useEffect(() => {
    listRef.current?.querySelector(`[data-index="${safeActive}"]`)?.scrollIntoView({ block: "nearest" });
  }, [safeActive]);

  function choose(item: Item | undefined) {
    if (!item) return;
    setOpen(false);
    item.run();
  }

  function onInputKey(e: React.KeyboardEvent<HTMLInputElement>) {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setActive((a) => (shown.length ? (Math.min(a, shown.length - 1) + 1) % shown.length : 0));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActive((a) => (shown.length ? (Math.min(a, shown.length - 1) - 1 + shown.length) % shown.length : 0));
    } else if (e.key === "Enter") {
      e.preventDefault();
      choose(shown[safeActive]);
    } else if (e.key === "Escape") {
      e.preventDefault();
      close();
    }
  }

  if (!open || !mounted) return null;
  const groups: Item["group"][] = ["pages", "actions", "leads"];
  const order = term ? (["actions", "pages", "leads"] as const).filter((g) => shown.some((i) => i.group === g)) : groups;
  let index = -1;
  const listId = "cmdk-list";

  return createPortal(
    <div className="fixed inset-0 z-[60] flex items-start justify-center p-3 pt-[12vh]" role="dialog" aria-modal="true" aria-label={t("palette.title")}>
      <div className="absolute inset-0 bg-[var(--overlay)] animate-fade-in" onClick={close} />
      <div className="relative flex max-h-[70dvh] w-full max-w-xl flex-col overflow-hidden rounded-2xl border border-border bg-surface-solid shadow-pop animate-pop-in">
        <div className="flex items-center gap-3 border-b border-border px-4">
          <Search className="size-4 shrink-0 text-subtle" aria-hidden />
          <input
            ref={inputRef}
            value={q}
            onChange={(e) => {
              setQ(e.target.value);
              setActive(0);
            }}
            onKeyDown={onInputKey}
            placeholder={t("palette.placeholder")}
            className="h-[52px] w-full bg-transparent text-[15px] outline-none placeholder:text-subtle"
            role="combobox"
            aria-expanded="true"
            aria-controls={listId}
            aria-activedescendant={shown[safeActive] ? `cmdk-${safeActive}` : undefined}
            aria-autocomplete="list"
            autoComplete="off"
            spellCheck={false}
          />
          <kbd className="kbd hidden sm:inline-flex">Esc</kbd>
        </div>
        <div ref={listRef} id={listId} role="listbox" className="flex-1 overflow-y-auto p-2">
          {order.map((g) => {
            const rows = shown.filter((i) => i.group === g);
            if (!rows.length && !(g === "leads" && searching)) return null;
            return (
              <div key={g} role="group" aria-label={t(`palette.${g}`)} className="pb-1">
                <p className="px-3 pb-1 pt-2 text-[11px] font-medium text-subtle [:lang(en)_&]:uppercase [:lang(en)_&]:tracking-wide">{t(`palette.${g}`)}</p>
                {rows.map((item) => {
                  index += 1;
                  const i = index;
                  const on = i === safeActive;
                  return (
                    <div
                      key={item.id}
                      id={`cmdk-${i}`}
                      data-index={i}
                      role="option"
                      aria-selected={on}
                      onMouseMove={() => active !== i && setActive(i)}
                      onClick={() => choose(item)}
                      className={cn(
                        "flex cursor-pointer items-center gap-3 rounded-lg px-3 py-2 text-sm",
                        on ? "bg-surface-hover text-fg" : "text-muted",
                      )}
                    >
                      <item.icon className={cn("size-4 shrink-0", on ? "text-accent" : "text-subtle")} />
                      <span className="min-w-0 flex-1 truncate text-fg">{item.label}</span>
                      {item.hint && (
                        <span className="max-w-[45%] truncate text-xs text-subtle" dir="auto">
                          {item.hint}
                        </span>
                      )}
                      {on && <CornerDownLeft className="size-3.5 shrink-0 text-subtle rtl:-scale-x-100" aria-hidden />}
                    </div>
                  );
                })}
                {g === "leads" && searching && !rows.length && <p className="px-3 py-2 text-sm text-subtle">{t("palette.searching")}</p>}
              </div>
            );
          })}
          {!shown.length && !searching && <p className="px-3 py-8 text-center text-sm text-subtle">{t("palette.empty", { q: term })}</p>}
        </div>
        <div className="hidden items-center gap-4 border-t border-border px-4 py-2.5 text-xs text-subtle sm:flex">
          <span className="flex items-center gap-1.5">
            <kbd className="kbd">↑</kbd>
            <kbd className="kbd">↓</kbd> {t("palette.move")}
          </span>
          <span className="flex items-center gap-1.5">
            <kbd className="kbd">↵</kbd> {t("palette.open")}
          </span>
          <span className="ms-auto flex items-center gap-1.5">
            <kbd className="kbd">G</kbd>
            <kbd className="kbd">L</kbd> {t("palette.goHint")}
          </span>
        </div>
      </div>
    </div>,
    document.body,
  );
}

/** The search button for the rail / top bar. Shows the right shortcut for the device. */
export function SearchButton({ placement }: { placement: "rail" | "top" | "sidebar" }) {
  const t = useTranslations("palette");
  const mac = React.useSyncExternalStore(
    noop,
    () => /Mac|iPhone|iPad/.test(navigator.platform),
    () => false,
  );
  const label = `${t("title")} (${mac ? "⌘" : "Ctrl+"}K)`;
  // Wide sidebar: looks like a search field with the shortcut on the end (Linear / Vercel).
  if (placement === "sidebar")
    return (
      <button
        type="button"
        onClick={openPalette}
        aria-label={label}
        aria-keyshortcuts="Meta+K Control+K"
        className="flex h-9 w-full items-center gap-2 rounded-lg border border-border bg-surface-solid px-2.5 text-[13px] text-subtle shadow-card transition hover:border-border-strong hover:text-muted"
      >
        <Search className="size-4 shrink-0" aria-hidden />
        <span className="flex-1 truncate text-start">{t("title")}…</span>
        <span className="kbd" aria-hidden>
          {mac ? "⌘K" : "Ctrl K"}
        </span>
      </button>
    );
  return (
    <button
      type="button"
      onClick={openPalette}
      aria-label={t("title")}
      aria-keyshortcuts="Meta+K Control+K"
      data-tip={placement === "rail" ? label : undefined}
      className={cn(
        "flex items-center justify-center text-muted transition hover:bg-surface-hover hover:text-fg",
        placement === "rail" ? "size-9 rounded-lg" : "rounded-lg p-2",
      )}
    >
      <Search className={placement === "rail" ? "size-[18px]" : "size-5"} aria-hidden />
    </button>
  );
}
