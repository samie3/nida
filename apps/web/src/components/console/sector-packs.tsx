"use client";
import { Copy, Pencil, Plus, Save, Trash2, X } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ConfirmButton } from "@/components/ui/confirm";
import { Field, Input, Select, Textarea } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { useToast } from "@/components/ui/toast";
import { api } from "@/lib/api";
import { useErrorText } from "@/lib/errors";
import { useApi } from "@/lib/use-api";
import { LoadError, RowsSkeleton } from "./shared";

type Localized = { ar: string; en: string };
type FAQ = { q: Localized; a: Localized };
type Service = { name: Localized; description: Localized; price: number | null; faqs: FAQ[] };
type Instruction = { kind: "goal" | "must_say" | "must_not_say"; title: Localized; body: Localized };
type PackContent = { name: Localized; tone: Localized; services: Service[]; instructions: Instruction[] };
type SectorPack = { key: string; pack: PackContent; is_active: boolean; built_in: boolean };

const emptyLocalized = (): Localized => ({ ar: "", en: "" });
const emptyPack = (): PackContent => ({
  name: emptyLocalized(),
  tone: emptyLocalized(),
  services: [],
  instructions: [],
});
const emptyService = (): Service => ({
  name: emptyLocalized(),
  description: emptyLocalized(),
  price: null,
  faqs: [],
});
const emptyInstruction = (): Instruction => ({
  kind: "goal",
  title: emptyLocalized(),
  body: emptyLocalized(),
});

function LocalizedFields({
  label,
  value,
  onChange,
  idPrefix,
  multiline = false,
}: {
  label: string;
  value: Localized;
  onChange: (value: Localized) => void;
  idPrefix: string;
  multiline?: boolean;
}) {
  const t = useTranslations("owner.sectorPacks");
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      {(["ar", "en"] as const).map((language) => {
        const id = `${idPrefix}-${language}`;
        return (
          <Field key={language} label={`${label} (${t(language === "ar" ? "arabic" : "english")})`} htmlFor={id}>
            {multiline ? (
              <Textarea
                id={id}
                required
                maxLength={3000}
                dir={language === "ar" ? "rtl" : "ltr"}
                rows={3}
                value={value[language]}
                onChange={(event) => onChange({ ...value, [language]: event.target.value })}
              />
            ) : (
              <Input
                id={id}
                required
                maxLength={3000}
                dir={language === "ar" ? "rtl" : "ltr"}
                value={value[language]}
                onChange={(event) => onChange({ ...value, [language]: event.target.value })}
              />
            )}
          </Field>
        );
      })}
    </div>
  );
}

function PackFields({ value, onChange, idPrefix }: { value: PackContent; onChange: (value: PackContent) => void; idPrefix: string }) {
  const t = useTranslations("owner.sectorPacks");
  const locale = useLocale();
  const number = (value: number) => new Intl.NumberFormat(locale === "ar" ? "ar-SA" : "en-SA").format(value);
  const updateService = (index: number, service: Service) =>
    onChange({ ...value, services: value.services.map((item, i) => (i === index ? service : item)) });
  const updateInstruction = (index: number, instruction: Instruction) =>
    onChange({ ...value, instructions: value.instructions.map((item, i) => (i === index ? instruction : item)) });

  return (
    <div className="flex flex-col gap-5">
      <section className="flex flex-col gap-3" aria-labelledby={`${idPrefix}-details`}>
        <h3 id={`${idPrefix}-details`} className="text-sm font-semibold">{t("packDetails")}</h3>
        <LocalizedFields label={t("name")} value={value.name} onChange={(name) => onChange({ ...value, name })} idPrefix={`${idPrefix}-name`} />
        <LocalizedFields label={t("tone")} value={value.tone} onChange={(tone) => onChange({ ...value, tone })} idPrefix={`${idPrefix}-tone`} />
      </section>

      <section className="flex flex-col gap-3" aria-labelledby={`${idPrefix}-services`}>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 id={`${idPrefix}-services`} className="text-sm font-semibold">{t("services")}</h3>
          <Button type="button" size="sm" variant="secondary" disabled={value.services.length >= 50} onClick={() => onChange({ ...value, services: [...value.services, emptyService()] })}>
            <Plus /> {t("addService")}
          </Button>
        </div>
        {value.services.length === 0 && <p className="text-sm text-muted">{t("noServices")}</p>}
        {value.services.map((service, index) => (
          <fieldset key={index} className="flex flex-col gap-3 rounded-xl border border-border p-3">
            <legend className="px-1 text-sm font-medium">{t("serviceNumber", { number: number(index + 1) })}</legend>
            <LocalizedFields label={t("serviceName")} value={service.name} onChange={(name) => updateService(index, { ...service, name })} idPrefix={`${idPrefix}-service-${index}-name`} />
            <LocalizedFields label={t("descriptionField")} value={service.description} onChange={(description) => updateService(index, { ...service, description })} idPrefix={`${idPrefix}-service-${index}-description`} multiline />
            <Field label={t("price")} htmlFor={`${idPrefix}-service-${index}-price`} hint={t("priceHint")}>
              <Input
                id={`${idPrefix}-service-${index}-price`}
                type="number"
                min={0}
                max={1_000_000_000_000}
                step="any"
                inputMode="decimal"
                dir="ltr"
                value={service.price ?? ""}
                onChange={(event) => {
                  const raw = event.target.value;
                  updateService(index, { ...service, price: raw === "" ? null : Number(raw) });
                }}
              />
            </Field>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h4 className="text-sm font-medium">{t("faqs")}</h4>
              <Button type="button" size="sm" variant="ghost" disabled={service.faqs.length >= 40} onClick={() => updateService(index, { ...service, faqs: [...service.faqs, { q: emptyLocalized(), a: emptyLocalized() }] })}>
                <Plus /> {t("addFaq")}
              </Button>
            </div>
            {service.faqs.map((faq, faqIndex) => (
              <div key={faqIndex} className="flex flex-col gap-3 rounded-lg bg-surface-muted p-3">
                <div className="flex items-center justify-between gap-2">
                  <h5 className="text-xs font-semibold">{t("faqNumber", { number: number(faqIndex + 1) })}</h5>
                  <Button type="button" size="sm" variant="ghost" aria-label={t("removeFaq")} onClick={() => updateService(index, { ...service, faqs: service.faqs.filter((_, i) => i !== faqIndex) })}>
                    <Trash2 /> {t("remove")}
                  </Button>
                </div>
                <LocalizedFields label={t("question")} value={faq.q} onChange={(q) => updateService(index, { ...service, faqs: service.faqs.map((item, i) => (i === faqIndex ? { ...item, q } : item)) })} idPrefix={`${idPrefix}-service-${index}-faq-${faqIndex}-q`} />
                <LocalizedFields label={t("answer")} value={faq.a} onChange={(a) => updateService(index, { ...service, faqs: service.faqs.map((item, i) => (i === faqIndex ? { ...item, a } : item)) })} idPrefix={`${idPrefix}-service-${index}-faq-${faqIndex}-a`} multiline />
              </div>
            ))}
            <Button type="button" variant="ghost" className="self-end text-danger" onClick={() => onChange({ ...value, services: value.services.filter((_, i) => i !== index) })}>
              <Trash2 /> {t("removeService")}
            </Button>
          </fieldset>
        ))}
      </section>

      <section className="flex flex-col gap-3" aria-labelledby={`${idPrefix}-instructions`}>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 id={`${idPrefix}-instructions`} className="text-sm font-semibold">{t("instructions")}</h3>
          <Button type="button" size="sm" variant="secondary" disabled={value.instructions.length >= 50} onClick={() => onChange({ ...value, instructions: [...value.instructions, emptyInstruction()] })}>
            <Plus /> {t("addInstruction")}
          </Button>
        </div>
        {value.instructions.length === 0 && <p className="text-sm text-muted">{t("noInstructions")}</p>}
        {value.instructions.map((instruction, index) => (
          <fieldset key={index} className="flex flex-col gap-3 rounded-xl border border-border p-3">
            <legend className="px-1 text-sm font-medium">{t("instructionNumber", { number: number(index + 1) })}</legend>
            <Field label={t("kind")} htmlFor={`${idPrefix}-instruction-${index}-kind`}>
              <Select
                id={`${idPrefix}-instruction-${index}-kind`}
                value={instruction.kind}
                onChange={(event) => updateInstruction(index, { ...instruction, kind: event.target.value as Instruction["kind"] })}
              >
                <option value="goal">{t("goal")}</option>
                <option value="must_say">{t("mustSay")}</option>
                <option value="must_not_say">{t("mustNotSay")}</option>
              </Select>
            </Field>
            <LocalizedFields label={t("instructionTitle")} value={instruction.title} onChange={(title) => updateInstruction(index, { ...instruction, title })} idPrefix={`${idPrefix}-instruction-${index}-title`} />
            <LocalizedFields label={t("instructionBody")} value={instruction.body} onChange={(body) => updateInstruction(index, { ...instruction, body })} idPrefix={`${idPrefix}-instruction-${index}-body`} multiline />
            <Button type="button" variant="ghost" className="self-end text-danger" onClick={() => onChange({ ...value, instructions: value.instructions.filter((_, i) => i !== index) })}>
              <Trash2 /> {t("removeInstruction")}
            </Button>
          </fieldset>
        ))}
      </section>
    </div>
  );
}

function validPack(value: PackContent): boolean {
  const hasText = (pair: Localized) => [pair.ar, pair.en].every((text) => text.trim().length > 0 && text.length <= 3000);
  return (
    hasText(value.name) &&
    hasText(value.tone) &&
    value.services.length <= 50 &&
    value.instructions.length <= 50 &&
    value.services.every(
      (service) =>
        hasText(service.name) &&
        hasText(service.description) &&
        (service.price === null || (Number.isFinite(service.price) && service.price >= 0 && service.price <= 1_000_000_000_000)) &&
        service.faqs.length <= 40 &&
        service.faqs.every((faq) => hasText(faq.q) && hasText(faq.a)),
    ) &&
    value.instructions.every((instruction) => hasText(instruction.title) && hasText(instruction.body))
  );
}

/** Platform-owner CRUD for the DB-backed signup/onboarding sector catalog. */
export function SectorPacksTab() {
  const t = useTranslations("owner.sectorPacks");
  const { data, error, reload, setData } = useApi<SectorPack[]>("/platform/sector-packs");
  const [creating, setCreating] = React.useState(false);
  const [key, setKey] = React.useState("");
  const [pack, setPack] = React.useState<PackContent>(emptyPack);
  const [active, setActive] = React.useState(true);
  const [editKey, setEditKey] = React.useState<string | null>(null);
  const [editPack, setEditPack] = React.useState<PackContent>(emptyPack);
  const [editActive, setEditActive] = React.useState(true);
  const [busy, setBusy] = React.useState(false);
  const [formError, setFormError] = React.useState("");
  const locale = useLocale();
  const toast = useToast();
  const errorText = useErrorText();
  const formatNumber = (value: number) => new Intl.NumberFormat(locale === "ar" ? "ar-SA" : "en-SA").format(value);

  if (error && !data) return <LoadError onRetry={reload} />;
  if (!data) return <RowsSkeleton rows={4} />;

  const saveNew = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!validPack(pack)) {
      setFormError(t("invalidContent"));
      return;
    }
    setBusy(true);
    setFormError("");
    try {
      const row = await api<SectorPack>("/platform/sector-packs", { method: "POST", body: { key: key.trim(), pack, is_active: active } });
      setData([...data, row].sort((a, b) => a.key.localeCompare(b.key)));
      setKey("");
      setPack(emptyPack());
      setActive(true);
      setCreating(false);
      toast(t("created"));
    } catch (err) {
      setFormError(errorText(err));
    } finally {
      setBusy(false);
    }
  };

  const startEdit = (row: SectorPack) => {
    setEditKey(row.key);
    setEditPack(structuredClone(row.pack));
    setEditActive(row.is_active);
    setFormError("");
  };

  const saveEdit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!editKey) return;
    if (!validPack(editPack)) {
      setFormError(t("invalidContent"));
      return;
    }
    setBusy(true);
    setFormError("");
    try {
      const row = await api<SectorPack>(`/platform/sector-packs/${encodeURIComponent(editKey)}`, { method: "PUT", body: { pack: editPack, is_active: editActive } });
      setData(data.map((item) => (item.key === row.key ? row : item)));
      setEditKey(null);
      toast(t("saved"));
    } catch (err) {
      setFormError(errorText(err));
    } finally {
      setBusy(false);
    }
  };

  const remove = async (row: SectorPack) => {
    try {
      await api(`/platform/sector-packs/${encodeURIComponent(row.key)}`, { method: "DELETE" });
      if (row.built_in) setData(data.map((item) => (item.key === row.key ? { ...item, is_active: false } : item)));
      else setData(data.filter((item) => item.key !== row.key));
      if (editKey === row.key) setEditKey(null);
      toast(t("deleted"));
    } catch (err) {
      toast(errorText(err), "error");
    }
  };

  const clone = (row: SectorPack) => {
    const base = `${row.key.slice(0, 58)}-copy`;
    let candidate = base;
    let suffix = 2;
    while (data.some((item) => item.key === candidate)) {
      const ending = `-${suffix++}`;
      candidate = `${base.slice(0, 63 - ending.length)}${ending}`;
    }
    setKey(candidate);
    setPack(structuredClone(row.pack));
    setActive(true);
    setCreating(true);
    setFormError("");
  };

  return (
    <div className="flex flex-col gap-4">
      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <CardTitle>{t("title")}</CardTitle>
              <CardDescription>{t("description")}</CardDescription>
            </div>
            <Button type="button" variant="secondary" onClick={() => { setCreating((value) => !value); setFormError(""); }}>
              {creating ? <X /> : <Plus />} {creating ? t("cancel") : t("new")}
            </Button>
          </div>
        </CardHeader>
        {creating && (
          <CardContent>
            <form onSubmit={saveNew} className="flex flex-col gap-4">
              <Field label={t("key")} htmlFor="sector-pack-key" hint={t("keyHint")}>
                <Input id="sector-pack-key" dir="ltr" pattern="[a-z0-9][a-z0-9_-]{1,63}" maxLength={64} required value={key} onChange={(event) => setKey(event.target.value)} />
              </Field>
              <PackFields value={pack} onChange={setPack} idPrefix="new-pack" />
              <div className="flex items-center gap-2 text-sm">
                <Switch checked={active} onChange={setActive} label={t("active")} /> {t("active")}
              </div>
              {formError && <p role="alert" className="text-sm text-danger">{formError}</p>}
              <Button type="submit" loading={busy} className="self-end"><Plus /> {t("create")}</Button>
            </form>
          </CardContent>
        )}
      </Card>

      {data.length === 0 && <Card><CardContent className="py-8 text-center text-sm text-muted">{t("empty")}</CardContent></Card>}
      <div className="grid gap-4 lg:grid-cols-2">
        {data.map((row) => {
          const name = row.pack.name?.[locale === "ar" ? "ar" : "en"] ?? row.key;
          const tone = row.pack.tone?.[locale === "ar" ? "ar" : "en"] ?? "";
          const editing = editKey === row.key;
          return (
            <Card key={row.key}>
              <CardHeader>
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <CardTitle className="flex flex-wrap items-center gap-2 text-base">
                      {name}
                      <code dir="ltr" className="rounded bg-surface-muted px-1.5 text-xs text-muted">{row.key}</code>
                    </CardTitle>
                    <CardDescription>{tone}</CardDescription>
                    <p className="mt-1 text-xs text-subtle">{t("counts", { services: formatNumber(row.pack.services.length), instructions: formatNumber(row.pack.instructions.length) })}</p>
                  </div>
                  <div className="flex shrink-0 flex-wrap items-center gap-1">
                    <Badge tone={row.is_active ? "success" : "warning"}>{row.is_active ? t("active") : t("inactive")}</Badge>
                    {row.built_in && <Badge>{t("builtIn")}</Badge>}
                  </div>
                </div>
              </CardHeader>
              <CardContent>
                {editing ? (
                  <form onSubmit={saveEdit} className="flex flex-col gap-4">
                    <PackFields value={editPack} onChange={setEditPack} idPrefix={`edit-pack-${row.key}`} />
                    <div className="flex items-center gap-2 text-sm">
                      <Switch checked={editActive} onChange={setEditActive} label={t("active")} /> {t("active")}
                    </div>
                    {formError && <p role="alert" className="text-sm text-danger">{formError}</p>}
                    <div className="flex justify-end gap-2">
                      <Button type="button" variant="ghost" onClick={() => setEditKey(null)}><X /> {t("cancel")}</Button>
                      <Button type="submit" loading={busy}><Save /> {t("save")}</Button>
                    </div>
                  </form>
                ) : (
                  <div className="flex justify-end gap-2">
                    <Button type="button" variant="secondary" size="sm" onClick={() => clone(row)}><Copy /> {t("clone")}</Button>
                    <Button type="button" variant="ghost" size="sm" onClick={() => startEdit(row)}><Pencil /> {t("edit")}</Button>
                    {(!row.built_in || row.is_active) && <ConfirmButton size="sm" variant="danger-soft" onConfirm={() => remove(row)}><Trash2 /> {t("delete")}</ConfirmButton>}
                  </div>
                )}
              </CardContent>
            </Card>
          );
        })}
      </div>
    </div>
  );
}
