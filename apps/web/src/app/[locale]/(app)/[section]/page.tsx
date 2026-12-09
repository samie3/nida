"use client";
import { Sparkles } from "lucide-react";
import { useTranslations } from "next-intl";
import { notFound, useParams } from "next/navigation";
import { SOON } from "@/components/shell/nav";
import { Card } from "@/components/ui/card";
import { PageHeader } from "@/components/ui/page-header";

/** Screens planned for later phases: present in navigation, honest about timing. */
export default function ComingSoonPage() {
  const { section } = useParams<{ section: string }>();
  const t = useTranslations();
  const item = SOON[section];
  if (!item) notFound();
  const Icon = item.icon;
  return (
    <>
      <PageHeader title={t(`nav.${item.key}`)} description={t(`soon.${item.key}`)} />
      <Card className="flex flex-col items-center gap-4 px-6 py-16 text-center animate-slide-up">
        <div className="relative">
          <div className="flex size-16 items-center justify-center rounded-3xl bg-accent-soft text-accent">
            <Icon className="size-7" />
          </div>
          <Sparkles className="absolute -end-2 -top-2 size-5 text-warning" />
        </div>
        <div className="flex flex-col gap-1">
          <p className="text-lg font-semibold">{t("soon.title")}</p>
          <p className="text-sm text-muted">{t("soon.phase", { phase: item.phase ?? "" })}</p>
        </div>
      </Card>
    </>
  );
}
