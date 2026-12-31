"use client";
import { useTranslations } from "next-intl";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";

/** Shared load-failure state: shown before EmptyState so a failed request is never mistaken for empty data. */
export function LoadError({ onRetry }: { onRetry: () => void }) {
  const t = useTranslations("common");
  return (
    <Card className="flex flex-col items-center gap-3 p-10 text-center">
      <p className="font-semibold">{t("loadError")}</p>
      <Button variant="secondary" onClick={onRetry}>
        {t("retry")}
      </Button>
    </Card>
  );
}
