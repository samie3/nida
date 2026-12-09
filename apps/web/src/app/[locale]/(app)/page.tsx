"use client";
import { useTranslations } from "next-intl";
import { PageHeader } from "@/components/ui/page-header";
import { useMe } from "@/components/shell/me-context";

export default function HomePage() {
  const t = useTranslations("nav");
  const me = useMe();
  return <PageHeader title={t("home")} description={me.org.name} />;
}
