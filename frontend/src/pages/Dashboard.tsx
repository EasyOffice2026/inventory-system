import { AlertTriangle, Boxes, ClipboardList, PackageX, Wallet } from "lucide-react";
import { Link } from "react-router-dom";
import { api, isManager, type Item, type Movement } from "../api";
import { useSession } from "../session";
import { Empty, fmtDate, fmtMoney, fmtQty, MovementType, PageHeader, StatusBadge, Thumb, useAsync } from "../ui";

interface Dash {
  total_items: number; stones: number; fabrics: number; low_count: number; out_count: number; stock_value?: number;
  alerts: Item[]; most_used: Item[]; recent: Movement[]; pending_requests: number;
}

export default function Dashboard() {
  const { t, me } = useSession();
  const { data } = useAsync(() => api.get<Dash>("/api/dashboard"), []);
  const manager = isManager(me);
  if (!data) return <div className="text-gray-400">…</div>;
  const cards = [
    { label: "Total items", value: data.total_items, sub: `${data.stones} ${t("stones")} · ${data.fabrics} ${t("fabrics")}`, icon: Boxes, cls: "text-brand-600 bg-brand-50", to: "/items" },
    { label: "Low stock", value: data.low_count, icon: AlertTriangle, cls: "text-amber-600 bg-amber-50", to: "/items?stock=low" },
    { label: "Out of stock", value: data.out_count, icon: PackageX, cls: "text-red-600 bg-red-50", to: "/items?stock=out" },
    manager
      ? { label: "Stock value", value: fmtMoney(data.stock_value, me?.company.currency), icon: Wallet, cls: "text-emerald-600 bg-emerald-50", to: "/items" }
      : { label: manager ? "Pending approvals" : "My pending requests", value: data.pending_requests, icon: ClipboardList, cls: "text-purple-600 bg-purple-50", to: "/requests" },
  ];
  return (
    <div>
      <PageHeader title={t("Dashboard")}>
        {manager && data.pending_requests > 0 && (
          <Link to="/requests" className="btn-secondary"><ClipboardList size={16} />{t("{n} requests waiting for approval", { n: data.pending_requests })}</Link>
        )}
      </PageHeader>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {cards.map((c) => (
          <Link key={c.label} to={c.to} className="card p-4 hover:border-brand-200">
            <div className={`mb-3 inline-flex rounded-lg p-2 ${c.cls}`}><c.icon size={18} /></div>
            <div className="text-xl font-semibold text-gray-900" dir="ltr">{c.value}</div>
            <div className="text-xs text-gray-500">{t(c.label)}</div>
            {c.sub && <div className="mt-0.5 text-[11px] text-gray-400">{c.sub}</div>}
          </Link>
        ))}
      </div>
      <div className="mt-5 grid gap-5 lg:grid-cols-2">
        <section className="card">
          <h2 className="border-b border-gray-100 px-4 py-3 text-sm font-semibold">{t("Needs reordering")}</h2>
          {data.alerts.length === 0 ? <Empty>{t("All items are above their minimum level.")}</Empty> : (
            <ul>{data.alerts.map((i) => (
              <li key={i.id} className="border-t border-gray-50 first:border-0">
                <Link to={`/items/${i.id}`} className="flex items-center gap-3 px-4 py-2 hover:bg-gray-50">
                  <Thumb url={i.thumb_url} size={40} />
                  <div className="min-w-0 flex-1">
                    <div className="truncate text-sm font-medium">{i.name}</div>
                    <div className="text-xs text-gray-500" dir="ltr">{i.code} · {fmtQty(i.current_qty, i.unit)} / {t("min")} {fmtQty(i.min_stock)}</div>
                  </div>
                  <StatusBadge status={i.stock_status} />
                </Link>
              </li>))}
            </ul>
          )}
        </section>
        <section className="card">
          <h2 className="border-b border-gray-100 px-4 py-3 text-sm font-semibold">{t("Most used this month")}</h2>
          {data.most_used.length === 0 ? <Empty>{t("No usage recorded this month.")}</Empty> : (
            <ul>{data.most_used.map((i) => (
              <li key={i.id} className="border-t border-gray-50 first:border-0">
                <Link to={`/items/${i.id}`} className="flex items-center gap-3 px-4 py-2 hover:bg-gray-50">
                  <Thumb url={i.thumb_url} size={40} />
                  <div className="min-w-0 flex-1"><div className="truncate text-sm font-medium">{i.name}</div><div className="text-xs text-gray-500">{i.code}</div></div>
                  <span className="text-sm font-semibold" dir="ltr">{fmtQty(i.used, i.unit)}</span>
                </Link>
              </li>))}
            </ul>
          )}
        </section>
      </div>
      <section className="card mt-5">
        <div className="flex items-center justify-between border-b border-gray-100 px-4 py-3">
          <h2 className="text-sm font-semibold">{t("Recent movements")}</h2>
          <Link to="/movements" className="text-xs text-brand-600">{t("View all")}</Link>
        </div>
        {data.recent.length === 0 ? <Empty>{t("No stock movements yet.")}</Empty> : (
          <ul>{data.recent.map((m) => (
            <li key={m.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-gray-50 px-4 py-2 text-sm first:border-0">
              <MovementType type={m.type} change={m.qty_change} />
              <Link to={`/items/${m.item_id}`} className="font-medium hover:underline">{m.item_code}</Link>
              <span className="text-gray-500">{m.item_name}</span>
              {m.order_ref && <span className="text-xs text-gray-500">#{m.order_ref}</span>}
              <span className="ms-auto text-xs text-gray-400">{m.user} · {fmtDate(m.created_at)}</span>
            </li>))}
          </ul>
        )}
      </section>
    </div>
  );
}
