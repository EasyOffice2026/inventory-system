import { Plus } from "lucide-react";
import { useState } from "react";
import { api, isManager, type Category, type Location, type Role, type Supplier, type UserRow } from "../api";
import { roleLabel } from "../Layout";
import AlertSettings from "./AlertSettings";
import { useSession } from "../session";
import { Empty, ErrorText, Field, Modal, PageHeader, useAsync } from "../ui";

type Tab = "account" | "users" | "categories" | "suppliers" | "locations" | "whatsapp" | "scan";

export default function Settings() {
  const { t, me } = useSession();
  const manager = isManager(me);
  const tabs: [Tab, string][] = [
    ["account", "My account"],
    ...(me?.role === "owner" ? [["users", "Users & roles"] as [Tab, string]] : []),
    ...(manager ? [["categories", "Categories"], ["suppliers", "Suppliers"], ["locations", "Locations"]] as [Tab, string][] : []),
    ...(me?.role === "owner" ? [["whatsapp", "WhatsApp alerts"], ["scan", "Photo scan"]] as [Tab, string][] : []),
  ];
  const [tab, setTab] = useState<Tab>("account");
  return (
    <div>
      <PageHeader title={t("Settings")} />
      <div className="mb-4 flex flex-wrap gap-1 border-b border-gray-200">
        {tabs.map(([k, l]) => (
          <button key={k} onClick={() => setTab(k)} className={`min-h-11 whitespace-nowrap border-b-2 px-3 py-2 text-sm font-medium ${tab === k ? "border-brand-600 text-brand-700" : "border-transparent text-gray-500"}`}>{t(l)}</button>
        ))}
      </div>
      {tab === "account" && <Account />}
      {tab === "users" && <Users />}
      {tab === "categories" && <Categories />}
      {tab === "suppliers" && <SimpleList kind="suppliers" />}
      {tab === "locations" && <SimpleList kind="locations" />}
      {tab === "whatsapp" && <AlertSettings />}
      {tab === "scan" && <ScanSettings />}
    </div>
  );
}

function ScanSettings() {
  const { t } = useSession();
  const { data, reload } = useAsync(() => api.get<{ match_threshold: number; enabled: boolean }>("/api/scan/settings"), []);
  const [value, setValue] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  if (!data) return <div className="text-gray-400">…</div>;
  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null); setMsg(null);
    try {
      await api.put("/api/scan/settings", { match_threshold: Number(value ?? data.match_threshold) });
      setMsg(t("Saved.")); setValue(null); reload();
    } catch (err) { setError(t((err as Error).message)); }
  };
  return (
    <form onSubmit={save} className="card max-w-md space-y-3 p-5">
      <Field label={t("Confident match threshold (%)")}>
        <input className="input w-32" type="number" inputMode="numeric" min={50} max={99} required
          value={value ?? data.match_threshold} onChange={(e) => setValue(e.target.value)} />
      </Field>
      <p className="text-xs text-gray-500">{t("A photo search shows the best match only when its score is at least this value. Below it, the app shows \"No confident match\" and the five closest items. Start at 80% and adjust after testing with real items.")}</p>
      {!data.enabled && <p className="text-xs text-amber-700">{t("Photo recognition is not available")}</p>}
      {msg && <p className="text-sm text-emerald-700">{msg}</p>}
      <ErrorText error={error} />
      <button className="btn-primary">{t("Save")}</button>
    </form>
  );
}

function Account() {
  const { t, me } = useSession();
  const [cur, setCur] = useState("");
  const [next, setNext] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await api.put("/api/auth/me", { current_password: cur, new_password: next });
      setMsg(t("Password changed."));
      setCur(""); setNext("");
    } catch (err) { setError(t((err as Error).message)); }
  };
  return (
    <div className="card max-w-md p-5">
      <div className="mb-4 text-sm"><div className="font-medium">{me?.name}</div><div className="text-gray-500">{me?.username} · {t(roleLabel(me?.role))}</div></div>
      <form onSubmit={save} className="space-y-3">
        <Field label={t("Current password")}><input className="input" type="password" value={cur} onChange={(e) => setCur(e.target.value)} required /></Field>
        <Field label={t("New password (min. 8 characters)")}><input className="input" type="password" minLength={8} value={next} onChange={(e) => setNext(e.target.value)} required /></Field>
        {msg && <p className="text-sm text-emerald-700">{msg}</p>}
        <ErrorText error={error} />
        <button className="btn-primary">{t("Change password")}</button>
      </form>
    </div>
  );
}

const ROLES: Role[] = ["owner", "purchasing", "workshop", "viewer"];
const ROLE_HELP: Record<Role, string> = {
  owner: "Everything, including users, costs and reports",
  purchasing: "Add, deduct and adjust stock; approve requests; see costs",
  workshop: "View items and request stock for an order",
  viewer: "View items and stock only",
};

function Users() {
  const { t, me } = useSession();
  const { data, reload } = useAsync(() => api.get<UserRow[]>("/api/users"), []);
  const [edit, setEdit] = useState<Partial<UserRow> & { password?: string } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!edit) return;
    setError(null);
    try {
      const body = { ...edit, password: edit.password || undefined };
      if (edit.id) await api.put(`/api/users/${edit.id}`, body); else await api.post("/api/users", body);
      setEdit(null);
      reload();
    } catch (err) { setError(t((err as Error).message)); }
  };
  return (
    <div>
      <div className="mb-3 flex justify-end"><button className="btn-primary" onClick={() => { setError(null); setEdit({ role: "workshop", language: "en", is_active: true, whatsapp_alerts: false }); }}><Plus size={16} />{t("Add user")}</button></div>
      <div className="card overflow-x-auto">
        <table className="w-full">
          <thead><tr><th className="th">{t("Name")}</th><th className="th">{t("Username")}</th><th className="th">{t("Role")}</th><th className="th">{t("Phone")}</th><th className="th">{t("Status")}</th></tr></thead>
          <tbody>{(data ?? []).map((u) => (
            <tr key={u.id} className="cursor-pointer hover:bg-gray-50" onClick={() => { setError(null); setEdit(u); }}>
              <td className="td font-medium">{u.name}</td><td className="td">{u.managed_by_hrm ? <span className="text-xs text-brand-700">{t("Signs in from HRM")}</span> : u.username}</td><td className="td">{t(roleLabel(u.role))}</td>
              <td className="td" dir="ltr">{u.phone}</td><td className="td">{u.is_active ? t("Active") : <span className="text-gray-400">{t("Disabled")}</span>}</td>
            </tr>))}</tbody>
        </table>
      </div>
      {edit && (
        <Modal title={edit.id ? t("Edit user") : t("Add user")} onClose={() => setEdit(null)}>
          <form onSubmit={save} className="space-y-3">
            <Field label={t("Name")}><input className="input" required value={edit.name ?? ""} onChange={(e) => setEdit({ ...edit, name: e.target.value })} /></Field>
            <Field label={t("Username")}><input className="input" required disabled={!!edit.id} value={edit.username ?? ""} onChange={(e) => setEdit({ ...edit, username: e.target.value })} /></Field>
            <Field label={t("Phone (WhatsApp)")}><input className="input" dir="ltr" value={edit.phone ?? ""} onChange={(e) => setEdit({ ...edit, phone: e.target.value })} /></Field>
            <Field label={t("Role")}>
              <select className="input" value={edit.role} disabled={edit.id === me?.id} onChange={(e) => setEdit({ ...edit, role: e.target.value as Role })}>
                {ROLES.map((r) => <option key={r} value={r}>{t(roleLabel(r))}</option>)}
              </select>
              {edit.role && <span className="mt-1 block text-xs text-gray-500">{t(ROLE_HELP[edit.role])}</span>}
            </Field>
            <Field label={edit.id ? t("New password (leave empty to keep)") : t("Password (min. 8 characters)")}>
              <input className="input" type="text" minLength={8} required={!edit.id} value={edit.password ?? ""} onChange={(e) => setEdit({ ...edit, password: e.target.value })} />
            </Field>
            {(edit.role === "owner" || edit.role === "purchasing") && (
              <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={!!edit.whatsapp_alerts} onChange={(e) => setEdit({ ...edit, whatsapp_alerts: e.target.checked })} />{t("WhatsApp alerts (low stock and new requests)")}</label>
            )}
            {edit.id && edit.id !== me?.id && (
              <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={edit.is_active} onChange={(e) => setEdit({ ...edit, is_active: e.target.checked })} />{t("Active")}</label>
            )}
            <ErrorText error={error} />
            <div className="flex justify-end gap-2"><button type="button" className="btn-secondary" onClick={() => setEdit(null)}>{t("Cancel")}</button><button className="btn-primary">{t("Save")}</button></div>
          </form>
        </Modal>
      )}
    </div>
  );
}

function Categories() {
  const { t } = useSession();
  const { data, reload } = useAsync(() => api.get<Category[]>("/api/categories"), []);
  const [edit, setEdit] = useState<Partial<Category> | null>(null);
  const [error, setError] = useState<string | null>(null);
  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!edit) return;
    setError(null);
    try {
      if (edit.id) await api.put(`/api/categories/${edit.id}`, edit); else await api.post("/api/categories", edit);
      setEdit(null);
      reload();
    } catch (err) { setError(t((err as Error).message)); }
  };
  return (
    <div>
      <div className="mb-3 flex items-center justify-between gap-3">
        <p className="text-sm text-gray-500">{t("The 3-letter prefix becomes part of each item code and cannot change once items exist.")}</p>
        <button className="btn-primary shrink-0" onClick={() => { setError(null); setEdit({ type: "stone", is_active: true }); }}><Plus size={16} />{t("Add category")}</button>
      </div>
      <div className="card overflow-x-auto">
        <table className="w-full">
          <thead><tr><th className="th">{t("Type")}</th><th className="th">{t("Name")}</th><th className="th">{t("Arabic name")}</th><th className="th">{t("Prefix")}</th><th className="th text-end">{t("Items")}</th><th className="th">{t("Status")}</th></tr></thead>
          <tbody>{(data ?? []).map((c) => (
            <tr key={c.id} className="cursor-pointer hover:bg-gray-50" onClick={() => { setError(null); setEdit(c); }}>
              <td className="td">{t(c.type === "stone" ? "Stone" : "Fabric")}</td><td className="td font-medium">{c.name}</td><td className="td">{c.name_ar}</td>
              <td className="td font-mono" dir="ltr">{c.type === "stone" ? "STN" : "FAB"}-{c.code_prefix}</td><td className="td text-end">{c.item_count}</td>
              <td className="td">{c.is_active ? t("Active") : <span className="text-gray-400">{t("Hidden")}</span>}</td>
            </tr>))}</tbody>
        </table>
      </div>
      {edit && (
        <Modal title={edit.id ? t("Edit category") : t("Add category")} onClose={() => setEdit(null)}>
          <form onSubmit={save} className="space-y-3">
            <Field label={t("Type")}>
              <select className="input" value={edit.type} disabled={!!edit.item_count} onChange={(e) => setEdit({ ...edit, type: e.target.value as Category["type"] })}>
                <option value="stone">{t("Stone")}</option><option value="fabric">{t("Fabric")}</option>
              </select>
            </Field>
            <Field label={t("Name")}><input className="input" required value={edit.name ?? ""} onChange={(e) => setEdit({ ...edit, name: e.target.value })} /></Field>
            <Field label={t("Arabic name")}><input className="input" dir="rtl" value={edit.name_ar ?? ""} onChange={(e) => setEdit({ ...edit, name_ar: e.target.value })} /></Field>
            <Field label={t("Code prefix (3 letters)")}>
              <input className="input font-mono uppercase" dir="ltr" required maxLength={3} disabled={!!edit.item_count} value={edit.code_prefix ?? ""} onChange={(e) => setEdit({ ...edit, code_prefix: e.target.value.toUpperCase() })} />
            </Field>
            {edit.id && <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={edit.is_active} onChange={(e) => setEdit({ ...edit, is_active: e.target.checked })} />{t("Active")}</label>}
            <ErrorText error={error} />
            <div className="flex justify-end gap-2"><button type="button" className="btn-secondary" onClick={() => setEdit(null)}>{t("Cancel")}</button><button className="btn-primary">{t("Save")}</button></div>
          </form>
        </Modal>
      )}
    </div>
  );
}

function SimpleList({ kind }: { kind: "suppliers" | "locations" }) {
  const { t } = useSession();
  const { data, reload } = useAsync(() => api.get<(Supplier & Location)[]>(`/api/${kind}`), [kind]);
  const [edit, setEdit] = useState<Partial<Supplier> | null>(null);
  const [error, setError] = useState<string | null>(null);
  const supplier = kind === "suppliers";
  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!edit) return;
    setError(null);
    try {
      if (edit.id) await api.put(`/api/${kind}/${edit.id}`, edit); else await api.post(`/api/${kind}`, edit);
      setEdit(null);
      reload();
    } catch (err) { setError(t((err as Error).message)); }
  };
  return (
    <div>
      <div className="mb-3 flex justify-end"><button className="btn-primary" onClick={() => { setError(null); setEdit({ is_active: true }); }}><Plus size={16} />{t(supplier ? "Add supplier" : "Add location")}</button></div>
      <div className="card overflow-x-auto">
        {data && data.length === 0 ? <Empty>{t(supplier ? "No suppliers yet." : "No locations yet. Add shelves, boxes or racks, e.g. Shelf A3 – Box 12.")}</Empty> : (
          <table className="w-full">
            <thead><tr><th className="th">{t("Name")}</th>{supplier && <><th className="th">{t("Phone")}</th><th className="th">{t("Country")}</th></>}<th className="th">{t("Status")}</th></tr></thead>
            <tbody>{(data ?? []).map((s) => (
              <tr key={s.id} className="cursor-pointer hover:bg-gray-50" onClick={() => { setError(null); setEdit(s); }}>
                <td className="td font-medium">{s.name}</td>{supplier && <><td className="td" dir="ltr">{s.phone}</td><td className="td">{s.country}</td></>}
                <td className="td">{s.is_active ? t("Active") : <span className="text-gray-400">{t("Hidden")}</span>}</td>
              </tr>))}</tbody>
          </table>
        )}
      </div>
      {edit && (
        <Modal title={t(edit.id ? (supplier ? "Edit supplier" : "Edit location") : (supplier ? "Add supplier" : "Add location"))} onClose={() => setEdit(null)}>
          <form onSubmit={save} className="space-y-3">
            <Field label={t("Name")}><input className="input" required value={edit.name ?? ""} onChange={(e) => setEdit({ ...edit, name: e.target.value })} /></Field>
            {supplier && <>
              <Field label={t("Phone")}><input className="input" dir="ltr" value={edit.phone ?? ""} onChange={(e) => setEdit({ ...edit, phone: e.target.value })} /></Field>
              <Field label={t("Country")}><input className="input" value={edit.country ?? ""} onChange={(e) => setEdit({ ...edit, country: e.target.value })} /></Field>
              <Field label={t("Notes")}><textarea className="input" rows={2} value={edit.notes ?? ""} onChange={(e) => setEdit({ ...edit, notes: e.target.value })} /></Field>
            </>}
            {edit.id && <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={edit.is_active} onChange={(e) => setEdit({ ...edit, is_active: e.target.checked })} />{t("Active")}</label>}
            <ErrorText error={error} />
            <div className="flex justify-end gap-2"><button type="button" className="btn-secondary" onClick={() => setEdit(null)}>{t("Cancel")}</button><button className="btn-primary">{t("Save")}</button></div>
          </form>
        </Modal>
      )}
    </div>
  );
}
