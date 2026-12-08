import { Download } from "lucide-react";
import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, isManager, openFile, qs, type Movement } from "../api";
import { reasonLabel } from "../StockActions";
import { useSession } from "../session";
import { Empty, fmtDate, fmtQty, MovementType, PageHeader, useAsync } from "../ui";

const PAGE = 100;

export default function Movements() {
  const { t, me } = useSession();
  const [params, setParams] = useSearchParams();
  const [page, setPage] = useState(0);
  const filters = {
    item_id: params.get("item_id") ?? "", type: params.get("type") ?? "", order_ref: params.get("order_ref") ?? "",
    date_from: params.get("date_from") ?? "", date_to: params.get("date_to") ?? "",
  };
  const query = { ...filters, tz: -new Date().getTimezoneOffset() };
  const key = JSON.stringify(filters);
  const { data } = useAsync(() => api.get<{ total: number; rows: Movement[] }>(`/api/movements${qs({ ...query, limit: PAGE, offset: page * PAGE })}`), [key, page]);
  const setFilter = (k: string, v: string) => {
    const next = new URLSearchParams(params);
    if (v) next.set(k, v); else next.delete(k);
    setParams(next, { replace: true });
    setPage(0);
  };

  return (
    <div>
      <PageHeader title={t("Movement history")}>
        {isManager(me) && <button className="btn-secondary" onClick={() => openFile(`/api/movements/export${qs(query)}`, "stock-movements.xlsx")}><Download size={16} />{t("Export to Excel")}</button>}
      </PageHeader>
      <div className="card mb-4 grid grid-cols-2 gap-2 p-3 sm:grid-cols-4">
        <select className="input" value={filters.type} onChange={(e) => setFilter("type", e.target.value)}>
          <option value="">{t("All movements")}</option><option value="in">{t("Stock in")}</option><option value="out">{t("Stock out")}</option><option value="adjustment">{t("Adjustment")}</option>
        </select>
        <input className="input" placeholder={t("Order / design reference")} defaultValue={filters.order_ref} onBlur={(e) => setFilter("order_ref", e.target.value.trim())} />
        <input className="input" type="date" value={filters.date_from} onChange={(e) => setFilter("date_from", e.target.value)} aria-label={t("From")} />
        <input className="input" type="date" value={filters.date_to} onChange={(e) => setFilter("date_to", e.target.value)} aria-label={t("To")} />
        {filters.item_id && <button className="text-start text-xs text-brand-600" onClick={() => setFilter("item_id", "")}>× {t("Showing one item")}</button>}
      </div>
      <div className="card overflow-x-auto">
        {!data ? <div className="p-4 text-gray-400">…</div> : data.rows.length === 0 ? <Empty>{t("No stock movements yet.")}</Empty> : (
          <table className="w-full">
            <thead><tr>
              <th className="th">{t("Date")}</th><th className="th">{t("Item")}</th><th className="th">{t("Movement")}</th>
              <th className="th text-end">{t("Before")}</th><th className="th text-end">{t("After")}</th><th className="th">{t("Details")}</th><th className="th">{t("By")}</th>
            </tr></thead>
            <tbody>{data.rows.map((m) => (
              <tr key={m.id}>
                <td className="td whitespace-nowrap text-xs text-gray-500">{fmtDate(m.created_at)}</td>
                <td className="td"><Link to={`/items/${m.item_id}`} className="text-xs font-semibold text-brand-600" dir="ltr">{m.item_code}</Link><div className="text-xs">{m.item_name}</div></td>
                <td className="td whitespace-nowrap"><MovementType type={m.type} change={m.qty_change} /> <span className="text-xs text-gray-400">{m.unit}</span></td>
                <td className="td text-end" dir="ltr">{fmtQty(m.qty_before)}</td>
                <td className="td text-end font-medium" dir="ltr">{fmtQty(m.qty_after)}</td>
                <td className="td text-xs text-gray-600">{[m.order_ref && `${t("Order")} ${m.order_ref}`, m.taken_by && `${t("Taken by")} ${m.taken_by}`,
                  m.reason && t(reasonLabel(m.reason)), m.supplier, m.invoice_no && `${t("Invoice")} ${m.invoice_no}`, m.note].filter(Boolean).join(" · ")}</td>
                <td className="td text-xs">{m.user}{m.approved_by && <div className="text-gray-400">{t("Approved by")} {m.approved_by}</div>}</td>
              </tr>))}
            </tbody>
          </table>
        )}
      </div>
      {data && data.total > PAGE && (
        <div className="mt-3 flex items-center justify-end gap-2 text-sm">
          <span className="text-gray-500">{page * PAGE + 1}–{Math.min((page + 1) * PAGE, data.total)} / {data.total}</span>
          <button className="btn-secondary" disabled={page === 0} onClick={() => setPage(page - 1)}>‹</button>
          <button className="btn-secondary" disabled={(page + 1) * PAGE >= data.total} onClick={() => setPage(page + 1)}>›</button>
        </div>
      )}
    </div>
  );
}
