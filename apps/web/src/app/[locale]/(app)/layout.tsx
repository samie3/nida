"use client";
import { useTranslations } from "next-intl";
import * as React from "react";
import { AppShell } from "@/components/shell/app-shell";
import { InstallPrompt } from "@/components/pwa/pwa";
import { MeContext } from "@/components/shell/me-context";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useRouter } from "@/i18n/navigation";
import { api, ApiError, type Me } from "@/lib/api";

/** Loads the signed-in user once and renders the dashboard shell around every page. */
export default function AppLayout({ children }: { children: React.ReactNode }) {
  const t = useTranslations("common");
  const [me, setMe] = React.useState<Me | null>(null);
  const [failed, setFailed] = React.useState(false);
  const router = useRouter();

  const load = React.useCallback(() => {
    setFailed(false);
    api<Me>("/auth/me")
      .then(setMe)
      .catch((e) => {
        if (e instanceof ApiError && e.status === 401) {
          router.replace("/login");
        } else setFailed(true);
      });
  }, [router]);
  // eslint-disable-next-line react-hooks/set-state-in-effect -- initial data load
  React.useEffect(load, [load]);

  if (failed)
    return (
      <div className="flex min-h-dvh flex-col items-center justify-center gap-4 p-6 text-center">
        <p className="text-lg font-semibold">{t("offlineTitle")}</p>
        <p className="max-w-sm text-sm text-muted">{t("offlineBody")}</p>
        <Button onClick={load}>{t("retry")}</Button>
      </div>
    );

  // Same frame as the real shell (sidebar width, padding), so nothing jumps when the page arrives.
  if (!me)
    return (
      <div className="flex min-h-dvh" role="status" aria-busy="true" aria-label={t("loading")}>
        <div className="hidden w-[236px] shrink-0 flex-col gap-2 border-e border-border bg-sidebar px-3 py-3 lg:flex">
          <div className="flex items-center gap-2.5 px-1">
            <Skeleton className="size-8 rounded-[9px]" />
            <Skeleton className="h-3.5 w-24" />
          </div>
          <Skeleton className="mt-3 h-9 w-full rounded-lg" />
          <div className="mt-3 flex flex-col gap-1.5">
            {Array.from({ length: 6 }).map((_, i) => (
              <Skeleton key={i} className="h-8 w-full rounded-lg" />
            ))}
          </div>
        </div>
        <div className="mx-auto flex w-full max-w-[1200px] flex-1 flex-col gap-4 px-4 pt-4 sm:px-6 lg:px-10 lg:pt-7">
          <Skeleton className="h-4 w-28" />
          <Skeleton className="h-7 w-56" />
          <div className="mt-2 grid grid-cols-2 gap-3 lg:grid-cols-4">
            {Array.from({ length: 4 }).map((_, i) => (
              <Skeleton key={i} className="h-[108px] rounded-[var(--radius-card)]" />
            ))}
          </div>
          <Skeleton className="h-64 rounded-[var(--radius-card)]" />
        </div>
      </div>
    );

  return (
    <MeContext.Provider value={me}>
      <AppShell me={me}>{children}</AppShell>
      <InstallPrompt />
    </MeContext.Provider>
  );
}
