import { useState } from "react";
import { api } from "../api";
import { useSession } from "../session";
import { ErrorText, Field, fmtDate, useAsync } from "../ui";

interface Settings {
  enabled: boolean; has_api_key: boolean; summary_template_id?: string; summary_template_lang?: string;
  request_template_id?: string; request_template_lang?: string; daily_time: string; notify_requests: boolean;
  last_summary_date?: string; recipients: { name: string; phone: string }[];
}
interface Template { id: string; name: string; language: string; status?: string; body?: string }
interface LogRow { id: number; kind: string; recipient: string; phone: string; status: string; error?: string; text?: string; created_at: string }

export default function AlertSettings() {
  const { t } = useSession();
  const { data, reload } = useAsync(() => api.get<Settings>("/api/alerts/settings"), []);
  const { data: log, reload: reloadLog } = useAsync(() => api.get<LogRow[]>("/api/alerts/log"), []);
  const [edit, setEdit] = useState<Partial<Settings> & { api_key?: string }>({});
  const [templates, setTemplates] = useState<Template[] | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  if (!data) return <div className="text-gray-400">…</div>;
  const v = { ...data, ...edit };

  const run = async (fn: () => Promise<void>) => {
    setError(null); setMsg(null);
    try { await fn(); } catch (e) { setError(t((e as Error).message)); }
  };
  const save = () => run(async () => {
    await api.put("/api/alerts/settings", edit);
    setEdit({}); reload(); setMsg(t("Saved."));
  });
  const load = () => run(async () => setTemplates(await api.get<Template[]>("/api/alerts/templates")));
  const test = (kind: string) => run(async () => {
    if (!window.confirm(t("Send a real WhatsApp test message to {n} recipient(s)?", { n: data.recipients.length }))) return;
    const r = await api.post<{ sent: number; failed: string[] }>("/api/alerts/test", { kind });
    setMsg(t("Sent: {n}.", { n: r.sent }) + (r.failed.length ? ` ${t("Failed")}: ${r.failed.join("; ")}` : ""));
    reloadLog();
  });
  const tplSelect = (field: "summary_template_id" | "request_template_id", lang: "summary_template_lang" | "request_template_lang") => (
    templates ? (
      <select className="input" value={v[field] ?? ""} onChange={(e) => {
        const tp = templates.find((x) => x.id === e.target.value);
        setEdit({ ...edit, [field]: e.target.value, [lang]: tp?.language ?? "en" });
      }}>
        <option value="">{t("No template (only works within 24 h of the recipient's last message)")}</option>
        {templates.map((tp) => <option key={`${tp.id}-${tp.language}`} value={tp.id}>{tp.name} · {tp.language}{tp.status ? ` · ${tp.status}` : ""}</option>)}
      </select>
    ) : <input className="input" dir="ltr" value={v[field] ?? ""} placeholder={t("Template ID")} onChange={(e) => setEdit({ ...edit, [field]: e.target.value })} />
  );

  return (
    <div className="space-y-4">
      <div className="card max-w-2xl space-y-3 p-5">
        <label className="flex items-center gap-2 text-sm font-medium">
          <input type="checkbox" checked={v.enabled} onChange={(e) => setEdit({ ...edit, enabled: e.target.checked })} />{t("Send WhatsApp alerts")}
        </label>
        <p className="text-xs text-gray-500">{t("Alerts go through Zoko to managers marked 'WhatsApp alerts' under Users & roles. Each template needs one variable {{1}} for the alert text.")}</p>
        <Field label={t("Zoko API key")}>
          <input className="input" type="password" dir="ltr" autoComplete="off" placeholder={data.has_api_key ? t("Saved. Leave empty to keep.") : ""}
            value={edit.api_key ?? ""} onChange={(e) => setEdit({ ...edit, api_key: e.target.value })} />
        </Field>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <Field label={t("Daily summary time (Kuwait)")}><input className="input" type="time" value={v.daily_time} onChange={(e) => setEdit({ ...edit, daily_time: e.target.value })} /></Field>
          <label className="flex items-center gap-2 pt-6 text-sm"><input type="checkbox" checked={v.notify_requests} onChange={(e) => setEdit({ ...edit, notify_requests: e.target.checked })} />{t("Alert on new usage requests")}</label>
        </div>
        <Field label={t("Daily low-stock summary template")}>{tplSelect("summary_template_id", "summary_template_lang")}</Field>
        <Field label={t("New request template")}>{tplSelect("request_template_id", "request_template_lang")}</Field>
        {data.has_api_key && !templates && <button className="text-sm text-brand-600" onClick={load}>{t("Load templates from Zoko")}</button>}
        <div className="text-sm"><span className="text-gray-500">{t("Recipients")}:</span> {data.recipients.length ? data.recipients.map((r) => `${r.name} (${r.phone})`).join(", ") : <span className="text-amber-700">{t("None yet")}</span>}</div>
        {msg && <p className="text-sm text-emerald-700">{msg}</p>}
        <ErrorText error={error} />
        <div className="flex flex-wrap gap-2">
          <button className="btn-primary" disabled={!Object.keys(edit).length} onClick={save}>{t("Save")}</button>
          <button className="btn-secondary" disabled={!data.has_api_key || !data.recipients.length} onClick={() => test("summary")}>{t("Send test summary")}</button>
          <button className="btn-secondary" disabled={!data.has_api_key || !data.recipients.length} onClick={() => test("request")}>{t("Send test request alert")}</button>
        </div>
      </div>
      <div className="card max-w-2xl">
        <h3 className="border-b border-gray-100 px-4 py-3 text-sm font-semibold">{t("Recent alerts")}</h3>
        {!log?.length ? <p className="p-4 text-sm text-gray-400">{t("No alerts sent yet.")}</p> : (
          <ul>{log.map((l) => (
            <li key={l.id} className="border-t border-gray-100 px-4 py-2 text-xs first:border-0">
              <span className={l.status === "sent" ? "text-emerald-700" : "text-red-600"}>{t(l.status === "sent" ? "Sent" : "Failed")}</span> · {l.kind} · {l.recipient} · {fmtDate(l.created_at)}
              {l.error && <div className="text-red-600">{l.error}</div>}
            </li>))}</ul>
        )}
      </div>
    </div>
  );
}
