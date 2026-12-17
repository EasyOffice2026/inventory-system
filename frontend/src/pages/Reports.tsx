import { Download } from "lucide-react";
import { useState } from "react";
import { api, openFile, qs, type Report, type ReportColumn, type Reservation } from "../api";
import { useSession } from "../session";
import { Empty, ErrorText, fmtDate, fmtMoney, fmtQty, Modal, PageHeader, useAsync } from "../ui";

type Kind = "usage-by-order" | "usage-by-item" | "usage-by-month" | "valuation" | "supplier-purchases" | "reorder";
const TABS: [Kind, string][] = [
  ["usage-by-order", "Cost per order"], ["usage-by-item", "Usage by item"], ["usage-by-month", "Usage by month"],
  ["valuation", "Stock valuation"], ["supplier-purchases", "Supplier purchases"], ["reorder", "Reorder suggestions"],
];
const DATED: Kind[] = ["usage-by-order", "usage-by-item", "supplier-purchases"];

interface OrderDetail {
  order_ref: string; total_cost: number; reserved_cost: number; reserved: Reservation[];
  used: { item_id: number; code: string; name: string; unit: string; qty: number; cost: number; rolls: string }[];
}

export default function Reports() {
  const { t, me } = useSession();
  const cur = me?.company.currency;
  const [kind, setKind] = useState<Kind>("usage-by-order");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [months, setMonths] = useState("3");
  const [cover, setCover] = useState("2");
  const [factor, setFactor] = useState("1");
  const [order, setOrder] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const params = {
    tz: -new Date().getTimezoneOffset(),
    ...(DATED.includes(kind) ? { date_from: from, date_to: to } : {}),
    ...(kind === "reorder" ? { months, cover, factor } : {}),
    ...(kind === "usage-by-month" ? { months: 12 } : {}),
  };
  const path = `/api/reports/${kind}`;
  const key = JSON.stringify([kind, params]);
  const { data, error: loadError } = useAsync(() => api.get<Report>(`${path}${qs(params)}`), [key]);

  const cell = (c: ReportColumn, v: string | number | null | undefined, unit?: string) => {
    if (v === null || v === undefined || v === "") return "—";
    if (c.kind === "money") return <span dir="ltr">{fmtMoney(Number(v), cur)}</span>;
    if (c.kind === "qty") return <span dir="ltr">{fmtQty(Number(v), unit)}</span>;
    if (c.kind === "date") return fmtDate(String(v));
    if (c.kind === "type") return t(v === "stone" ? "Stone" : "Fabric");
    if (c.kind === "code") return <span dir="ltr">{v}</span>;
    if (c.kind === "order") return v === "(no order)" ? t("(no order)") : <button className="font-medium text-brand-600 hover:underline" onClick={() => setOrder(String(v))}>{v}</button>;
    return String(v);
  };
  const exportXlsx = () => openFile(`${path}${qs({ ...params, format: "xlsx" })}`, `${kind}.xlsx`).catch((e: Error) => setError(t(e.message)));

  return (
    <div>
      <PageHeader title={t("Reports")}>
        <button className="btn-secondary" onClick={exportXlsx}><Download size={16} />{t("Export Excel")}</button>
      </PageHeader>
      <div className="mb-4 flex flex-wrap gap-1 border-b border-gray-200">
        {TABS.map(([k, l]) => (
          <button key={k} onClick={() => setKind(k)} className={`whitespace-nowrap border-b-2 px-3 py-2 text-sm font-medium ${kind === k ? "border-brand-600 text-brand-700" : "border-transparent text-gray-500"}`}>{t(l)}</button>
        ))}
      </div>
      {DATED.includes(kind) && (
        <div className="card mb-3 flex flex-wrap items-end gap-3 p-3 text-sm">
          <label>{t("From")}<input className="input" type="date" value={from} onChange={(e) => setFrom(e.target.value)} /></label>
          <label>{t("To")}<input className="input" type="date" value={to} onChange={(e) => setTo(e.target.value)} /></label>
        </div>
      )}
      {kind === "reorder" && (
        <div className="card mb-3 p-3 text-sm">
          <div className="flex flex-wrap items-end gap-3">
            <label>{t("Average usage over (months)")}<input className="input w-28" type="number" inputMode="decimal" min={1} max={24} value={months} onChange={(e) => setMonths(e.target.value)} /></label>
            <label>{t("Months to cover")}<input className="input w-28" type="number" inputMode="decimal" min={0.5} max={12} step={0.5} value={cover} onChange={(e) => setCover(e.target.value)} /></label>
            <label>{t("Season factor")}<input className="input w-28" type="number" inputMode="decimal" min={0.1} max={5} step={0.1} value={factor} onChange={(e) => setFactor(e.target.value)} /></label>
          </div>
          <p className="mt-2 text-xs text-gray-500">{t("Suggested order = average monthly use × months to cover × season factor + minimum level − available stock. Use a factor above 1 before busy seasons (e.g. 1.5 before Eid or wedding season).")}</p>
        </div>
      )}
      <ErrorText error={error || (loadError ? t(loadError) : null)} />
      <div className="card overflow-x-auto">
        {!data ? <div className="p-4 text-gray-400">…</div> : data.rows.length === 0 ? <Empty>{t(kind === "reorder" ? "Nothing to reorder right now." : "No data for this period.")}</Empty> : (
          <table className="w-full">
            <thead><tr>{data.columns.map((c) => <th key={c.key} className={`th ${["qty", "money", "int"].includes(c.kind) ? "text-end" : ""}`}>{t(c.label)}</th>)}</tr></thead>
            <tbody>{data.rows.map((r, i) => (
              <tr key={i}>{data.columns.map((c) => (
                <td key={c.key} className={`td text-sm ${["qty", "money", "int"].includes(c.kind) ? "text-end" : ""} ${c.key === "suggested" ? "font-semibold" : ""}`}>
                  {cell(c, r[c.key], c.kind === "qty" ? (r.unit as string | undefined) : undefined)}
                </td>))}
              </tr>))}
            </tbody>
            {Object.keys(data.totals).length > 0 && (
              <tfoot><tr className="bg-gray-50 font-semibold">{data.columns.map((c, i) => (
                <td key={c.key} className={`td text-sm ${["qty", "money", "int"].includes(c.kind) ? "text-end" : ""}`}>
                  {c.key in data.totals ? cell(c, data.totals[c.key]) : i === 0 ? t("Total") : ""}
                </td>))}</tr></tfoot>
            )}
          </table>
        )}
      </div>
      {order && <OrderModal orderRef={order} onClose={() => setOrder(null)} />}
    </div>
  );
}

function OrderModal({ orderRef, onClose }: { orderRef: string; onClose: () => void }) {
  const { t, me } = useSession();
  const { data } = useAsync(() => api.get<OrderDetail>(`/api/reports/order?ref=${encodeURIComponent(orderRef)}`), [orderRef]);
  return (
    <Modal title={`${t("Order")} ${orderRef}`} onClose={onClose} wide>
      {!data ? "…" : (
        <div className="space-y-4 text-sm">
          <table className="w-full">
            <thead><tr><th className="th">{t("Item")}</th><th className="th">{t("Roll")}</th><th className="th text-end">{t("Used")}</th><th className="th text-end">{t("Cost")}</th></tr></thead>
            <tbody>{data.used.map((u) => (
              <tr key={u.item_id}><td className="td"><span dir="ltr" className="text-xs text-brand-600">{u.code}</span> {u.name}</td><td className="td text-xs">{u.rolls}</td>
                <td className="td text-end" dir="ltr">{fmtQty(u.qty, u.unit)}</td><td className="td text-end" dir="ltr">{fmtMoney(u.cost, me?.company.currency)}</td></tr>))}
            </tbody>
            <tfoot><tr className="font-semibold"><td className="td" colSpan={3}>{t("Material cost")}</td><td className="td text-end" dir="ltr">{fmtMoney(data.total_cost, me?.company.currency)}</td></tr></tfoot>
          </table>
          {data.reserved.length > 0 && (
            <div>
              <h3 className="mb-1 font-semibold">{t("Still reserved")}</h3>
              <ul>{data.reserved.map((r) => <li key={r.id}><span dir="ltr">{r.item_code}</span> {r.item_name}: <span dir="ltr">{fmtQty(r.remaining, r.unit)}</span></li>)}</ul>
              <p className="mt-1 text-gray-600">{t("Estimated cost of reserved stock")}: <b dir="ltr">{fmtMoney(data.reserved_cost, me?.company.currency)}</b></p>
            </div>
          )}
        </div>
      )}
    </Modal>
  );
}
