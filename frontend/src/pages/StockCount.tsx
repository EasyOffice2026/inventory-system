import { useState } from "react";
import { api, type Item, type Roll } from "../api";
import { useLookups } from "../lookups";
import { reasonLabel } from "../StockActions";
import { useSession } from "../session";
import { Empty, ErrorText, fmtQty, PageHeader, Thumb, useAsync } from "../ui";

export default function StockCount() {
  const { t, lang } = useSession();
  const { categories, locations } = useLookups();
  const [type, setType] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const [locationId, setLocationId] = useState("");
  const query = new URLSearchParams(Object.entries({ type, category_id: categoryId, location_id: locationId }).filter(([, v]) => v)).toString();
  const { data: items, reload } = useAsync(() => api.get<Item[]>(`/api/items${query ? `?${query}` : ""}`), [query]);
  const [counts, setCounts] = useState<Record<string, string>>({});
  const [reasons, setReasons] = useState<Record<string, string>>({});
  const [note, setNote] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  type Row = { key: string; item: Item; roll?: Roll; system: number };
  const rows: Row[] = (items ?? []).flatMap((i) => i.track_rolls
    ? i.rolls.map((r) => ({ key: `${i.id}:${r.id}`, item: i, roll: r, system: r.length_remaining }))
    : [{ key: String(i.id), item: i, system: i.current_qty }]);
  const lines = rows.filter((r) => counts[r.key] !== undefined && counts[r.key] !== "");
  const changed = lines.filter((r) => Number(counts[r.key]) !== r.system);

  const submit = async () => {
    if (!window.confirm(t("Save the count? {n} items will be adjusted.", { n: changed.length }))) return;
    setBusy(true);
    setError(null);
    try {
      const res = await api.post<{ adjusted: number }>("/api/stock/count", {
        note, counts: lines.map((r) => ({ item_id: r.item.id, roll_id: r.roll?.id, counted_qty: Number(counts[r.key]), reason: reasons[r.key] || "count_correction" })),
      });
      setMsg(t("Count saved. {n} items adjusted.", { n: res.adjusted }));
      const done = new Set(lines.map((r) => r.key));
      setCounts((c) => Object.fromEntries(Object.entries(c).filter(([k]) => !done.has(k))));
      setReasons((r) => Object.fromEntries(Object.entries(r).filter(([k]) => !done.has(k))));
      reload();
    } catch (e) {
      setError(t((e as Error).message));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div>
      <PageHeader title={t("Physical stock count")}>
        <button className="btn-primary" disabled={busy || !lines.length} onClick={submit}>{t("Save count")} ({lines.length})</button>
      </PageHeader>
      <p className="mb-3 text-sm text-gray-500">{t("Enter the counted or weighed quantity. Differences are saved as adjustment entries.")}</p>
      <div className="card mb-3 grid grid-cols-1 gap-2 p-3 sm:grid-cols-4">
        <select className="input" value={type} onChange={(e) => { setType(e.target.value); setCategoryId(""); }}>
          <option value="">{t("All types")}</option><option value="stone">{t("Stones")}</option><option value="fabric">{t("Fabrics")}</option>
        </select>
        <select className="input" value={categoryId} onChange={(e) => setCategoryId(e.target.value)}>
          <option value="">{t("All categories")}</option>
          {categories.filter((c) => !type || c.type === type).map((c) => <option key={c.id} value={c.id}>{lang === "ar" && c.name_ar ? c.name_ar : c.name}</option>)}
        </select>
        <select className="input" value={locationId} onChange={(e) => setLocationId(e.target.value)}>
          <option value="">{t("All locations")}</option>{locations.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
        </select>
        <input className="input" placeholder={t("Note (e.g. December count)")} value={note} onChange={(e) => setNote(e.target.value)} />
      </div>
      {msg && <p className="mb-3 rounded-lg bg-emerald-50 px-3 py-2 text-sm text-emerald-700">{msg}</p>}
      <ErrorText error={error} />
      <div className="card overflow-x-auto">
        {!items ? <div className="p-4 text-gray-400">…</div> : items.length === 0 ? <Empty>{t("No items found.")}</Empty> : (
          <table className="w-full">
            <thead><tr>
              <th className="th">{t("Item")}</th><th className="th">{t("Location")}</th><th className="th text-end">{t("System quantity")}</th>
              <th className="th">{t("Counted")}</th><th className="th text-end">{t("Difference")}</th><th className="th">{t("Reason")}</th>
            </tr></thead>
            <tbody>{rows.map(({ key: k, item: i, roll, system }) => {
              const v = counts[k];
              const diff = v !== undefined && v !== "" ? Number(v) - system : null;
              return (
                <tr key={k}>
                  <td className="td"><div className="flex items-center gap-2"><Thumb url={i.thumb_url} size={36} /><div><div className="text-xs font-semibold text-brand-600" dir="ltr">{i.code}</div><div className="text-xs">{i.name}</div>
                    {roll && <div className="text-xs text-gray-500">{t("Roll")} <span dir="ltr">{roll.roll_no}</span>{roll.dye_lot && ` · ${roll.dye_lot}`}</div>}</div></div></td>
                  <td className="td text-xs">{i.location}</td>
                  <td className="td text-end" dir="ltr">{fmtQty(system, i.unit)}</td>
                  <td className="td"><input className="input w-28" type="number" inputMode="decimal" min="0" step="0.01" value={v ?? ""} onChange={(e) => setCounts((c) => ({ ...c, [k]: e.target.value }))} /></td>
                  <td className={`td text-end font-medium ${diff ? (diff < 0 ? "text-red-600" : "text-emerald-600") : "text-gray-400"}`} dir="ltr">{diff === null ? "" : `${diff > 0 ? "+" : ""}${fmtQty(diff)}`}</td>
                  <td className="td">{diff ? (
                    <select className="input w-40" value={reasons[k] ?? "count_correction"} onChange={(e) => setReasons((r) => ({ ...r, [k]: e.target.value }))}>
                      {["count_correction", "damaged", "lost", "entry_error", "other"].map((r) => <option key={r} value={r}>{t(reasonLabel(r))}</option>)}
                    </select>) : null}</td>
                </tr>);
            })}</tbody>
          </table>
        )}
      </div>
    </div>
  );
}
