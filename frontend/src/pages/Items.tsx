import { CheckSquare, FileSpreadsheet, LayoutGrid, List, Plus, Printer, Search, X } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { api, isManager, openFile, qs, type Item } from "../api";
import ImportModal from "../ImportModal";
import ItemForm from "../ItemForm";
import { useLookups } from "../lookups";
import { useSession } from "../session";
import { Empty, fmtMoney, fmtQty, PageHeader, StatusBadge, Thumb, useAsync } from "../ui";

export default function Items() {
  const { t, me, lang } = useSession();
  const manager = isManager(me);
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const { categories, suppliers, locations } = useLookups();
  const [view, setView] = useState<"grid" | "list">(() => (localStorage.getItem("itemsView") as "grid" | "list") || "grid");
  const [creating, setCreating] = useState(false);
  const [importing, setImporting] = useState(false);
  const [selecting, setSelecting] = useState(false);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [q, setQ] = useState(params.get("q") ?? "");
  const filters = {
    q: params.get("q") ?? "", type: params.get("type") ?? "", category_id: params.get("category_id") ?? "",
    supplier_id: params.get("supplier_id") ?? "", location_id: params.get("location_id") ?? "", stock: params.get("stock") ?? "",
    archived: params.get("archived") === "1" ? "true" : "",
  };
  const key = JSON.stringify(filters);
  const { data: items, reload } = useAsync(() => api.get<Item[]>(`/api/items${qs(filters)}`), [key]);

  const setFilter = (k: string, v: string) => {
    const next = new URLSearchParams(params);
    if (v) next.set(k, v); else next.delete(k);
    if (k === "type") next.delete("category_id");
    setParams(next, { replace: true });
  };
  const toggle = (id: number) => setSelected((s) => { const n = new Set(s); if (n.has(id)) n.delete(id); else n.add(id); return n; });
  const chooseView = (v: "grid" | "list") => { setView(v); localStorage.setItem("itemsView", v); };
  const catName = (i: Item) => (lang === "ar" && i.category_ar ? i.category_ar : i.category);
  const printLabels = () => {
    if (selected.size > 200) return window.alert(t("Select at most 200 items per print."));
    openFile(`/api/items/labels/pdf?ids=${[...selected].join(",")}`).catch((e: Error) => window.alert(t(e.message)));
  };

  const open = (i: Item) => (selecting ? toggle(i.id) : navigate(`/items/${i.id}`));

  return (
    <div>
      <PageHeader title={t("Items")}>
        {selecting ? (
          <>
            <button className="btn-primary" disabled={!selected.size} onClick={printLabels}><Printer size={16} />{t("Print {n} labels", { n: selected.size })}</button>
            <button className="btn-secondary" onClick={() => { setSelecting(false); setSelected(new Set()); }}><X size={16} />{t("Cancel")}</button>
          </>
        ) : (
          <>
            <button className="btn-secondary" onClick={() => setSelecting(true)}><CheckSquare size={16} />{t("Select for labels")}</button>
            {manager && <button className="btn-secondary" onClick={() => setImporting(true)}><FileSpreadsheet size={16} />{t("Import from Excel")}</button>}
            {manager && <button className="btn-primary" onClick={() => setCreating(true)}><Plus size={16} />{t("New item")}</button>}
          </>
        )}
      </PageHeader>

      <div className="card mb-4 p-3">
        <form className="relative" onSubmit={(e) => { e.preventDefault(); setFilter("q", q.trim()); }}>
          <Search size={16} className="pointer-events-none absolute start-3 top-1/2 -translate-y-1/2 text-gray-400" />
          <input className="input ps-9" placeholder={t("Search by code, name, colour or category")} value={q}
            onChange={(e) => setQ(e.target.value)} onBlur={() => setFilter("q", q.trim())} />
        </form>
        <div className="mt-2 grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-6">
          <select className="input" value={filters.type} onChange={(e) => setFilter("type", e.target.value)}>
            <option value="">{t("All types")}</option><option value="stone">{t("Stones")}</option><option value="fabric">{t("Fabrics")}</option>
          </select>
          <select className="input" value={filters.category_id} onChange={(e) => setFilter("category_id", e.target.value)}>
            <option value="">{t("All categories")}</option>
            {categories.filter((c) => !filters.type || c.type === filters.type).map((c) => <option key={c.id} value={c.id}>{lang === "ar" && c.name_ar ? c.name_ar : c.name}</option>)}
          </select>
          <select className="input" value={filters.supplier_id} onChange={(e) => setFilter("supplier_id", e.target.value)}>
            <option value="">{t("All suppliers")}</option>{suppliers.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
          </select>
          <select className="input" value={filters.location_id} onChange={(e) => setFilter("location_id", e.target.value)}>
            <option value="">{t("All locations")}</option>{locations.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
          </select>
          <select className="input" value={filters.stock} onChange={(e) => setFilter("stock", e.target.value)}>
            <option value="">{t("Any stock status")}</option><option value="ok">{t("In stock")}</option><option value="low">{t("Low stock")}</option><option value="out">{t("Out of stock")}</option>
          </select>
          <div className="flex gap-2">
            <select className="input" value={params.get("archived") ?? ""} onChange={(e) => setFilter("archived", e.target.value)}>
              <option value="">{t("Active")}</option><option value="1">{t("Archived")}</option>
            </select>
            <div className="flex rounded-lg border border-gray-300">
              <button className={`px-2 ${view === "grid" ? "bg-gray-100" : ""}`} onClick={() => chooseView("grid")} aria-label="Grid"><LayoutGrid size={16} /></button>
              <button className={`px-2 ${view === "list" ? "bg-gray-100" : ""}`} onClick={() => chooseView("list")} aria-label="List"><List size={16} /></button>
            </div>
          </div>
        </div>
        {selecting && items && (
          <div className="mt-2 flex gap-3 text-xs">
            <button className="text-brand-600" onClick={() => setSelected(new Set(items.map((i) => i.id)))}>{t("Select all")}</button>
            <button className="text-gray-500" onClick={() => setSelected(new Set())}>{t("Clear")}</button>
          </div>
        )}
      </div>

      {!items ? <div className="text-gray-400">…</div> : items.length === 0 ? (
        <div className="card"><Empty>{t("No items found.")}</Empty></div>
      ) : view === "grid" ? (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5">
          {items.map((i) => (
            <button key={i.id} onClick={() => open(i)}
              className={`card overflow-hidden text-start transition hover:shadow-md ${selected.has(i.id) ? "ring-2 ring-brand-500" : ""}`}>
              <div className="relative aspect-square bg-gray-100">
                {i.thumb_url ? <img src={i.thumb_url} alt="" loading="lazy" className="h-full w-full object-cover" /> :
                  <div className="flex h-full items-center justify-center text-xs text-gray-300">{t("No photo")}</div>}
                <div className="absolute top-2 start-2"><StatusBadge status={i.stock_status} /></div>
                {selecting && <input type="checkbox" readOnly checked={selected.has(i.id)} className="absolute top-2 end-2 h-5 w-5" />}
              </div>
              <div className="p-3">
                <div className="text-xs font-semibold text-brand-600" dir="ltr">{i.code}</div>
                <div className="truncate text-sm font-medium text-gray-900">{i.name}</div>
                <div className="truncate text-xs text-gray-500">{[catName(i), i.colour].filter(Boolean).join(" · ")}</div>
                <div className="mt-1 text-base font-semibold" dir="ltr">{fmtQty(i.current_qty, i.unit)}</div>
                {i.location && <div className="truncate text-[11px] text-gray-400">{i.location}</div>}
              </div>
            </button>
          ))}
        </div>
      ) : (
        <div className="card overflow-x-auto">
          <table className="w-full">
            <thead><tr>
              {selecting && <th className="th" />}
              <th className="th">{t("Item")}</th><th className="th">{t("Category")}</th><th className="th">{t("Colour")}</th>
              <th className="th">{t("Location")}</th><th className="th text-end">{t("Quantity")}</th>
              {manager && <th className="th text-end">{t("Value")}</th>}<th className="th">{t("Status")}</th>
            </tr></thead>
            <tbody>{items.map((i) => (
              <tr key={i.id} className="cursor-pointer hover:bg-gray-50" onClick={() => open(i)}>
                {selecting && <td className="td"><input type="checkbox" readOnly checked={selected.has(i.id)} /></td>}
                <td className="td"><div className="flex items-center gap-3"><Thumb url={i.thumb_url} size={40} />
                  <div><Link to={`/items/${i.id}`} className="text-xs font-semibold text-brand-600" dir="ltr">{i.code}</Link><div className="font-medium">{i.name}</div></div></div></td>
                <td className="td">{catName(i)}</td><td className="td">{i.colour}</td><td className="td">{i.location}</td>
                <td className="td text-end font-semibold" dir="ltr">{fmtQty(i.current_qty, i.unit)}</td>
                {manager && <td className="td text-end" dir="ltr">{fmtMoney(i.stock_value, me?.company.currency)}</td>}
                <td className="td"><StatusBadge status={i.stock_status} /></td>
              </tr>))}
            </tbody>
          </table>
        </div>
      )}
      {importing && <ImportModal onClose={() => setImporting(false)} onDone={reload} />}
      {creating && <ItemForm onClose={() => setCreating(false)} onSaved={(i) => navigate(`/items/${i.id}`)} />}
    </div>
  );
}
