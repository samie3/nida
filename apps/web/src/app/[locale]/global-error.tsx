"use client";
import { useTranslations } from "next-intl";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
export default function GlobalError({ reset }: { error: Error & { digest?: string }; reset: () => void }) {
  const t = useTranslations("common");
  return (
    <html lang="en">
      <body>
        <div className="flex min-h-[70dvh] items-center justify-center p-6">
          <Card className="flex flex-col items-center gap-3 p-10 text-center">
            <p className="font-semibold">{t("loadError")}</p>
            <Button variant="secondary" onClick={reset}>
              {t("retry")}
            </Button>
          </Card>
        </div>
      </body>
    </html>
  );
}
