import { ArrowDownToLine, ArrowUpFromLine, ExternalLink } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { api, canRequest, isManager, type Item } from "../api";
import StockActionModal, { type StockAction } from "../StockActions";
import { useSession } from "../session";
import { Empty, fmtDate, fmtQty, MovementType, StatusBadge, useAsync } from "../ui";

export default function ScanResult({ itemId, score }: { itemId: number; score?: number }) {
  const { t, me, lang } = useSession();
  const manager = isManager(me);
  const { data: item, reload, error } = useAsync(() => api.get<Item>(`/api/items/${itemId}`), [itemId]);
  const [photoIdx, setPhotoIdx] = useState(0);
  const [action, setAction] = useState<StockAction | null>(null);
  if (error) return <div className="card"><Empty>{t(error)}</Empty></div>;
  if (!item) return <div className="card p-6 text-center text-gray-400">…</div>;
  const photo = item.photos[Math.min(photoIdx, item.photos.length - 1)];
  const active = item.status === "active";
  const facts: [string, string | undefined][] = [
    ["Type", t(item.type === "stone" ? "Stone" : "Fabric")],
    ["Category", lang === "ar" && item.category_ar ? item.category_ar : item.category],
    ["Colour", item.colour], [item.type === "stone" ? "Size / shape" : "Width / pattern", item.size_shape],
    ["Storage location", item.location], ["Supplier", item.supplier],
  ];
  return (
    <div className="card overflow-hidden">
      <div className="relative aspect-[4/3] bg-gray-100">
        {photo ? <img src={photo.image_url} alt={item.name} className="h-full w-full object-contain" />
          : <div className="flex h-full items-center justify-center text-sm text-gray-300">{t("No photo")}</div>}
        {score !== undefined && <span className="absolute top-2 end-2 rounded-full bg-brand-900/85 px-2.5 py-1 text-xs font-semibold text-white">{t("Match")} {score}%</span>}
      </div>
      {item.photos.length > 1 && (
        <div className="flex gap-2 overflow-x-auto p-2">
          {item.photos.map((p, i) => (
            <button key={p.id} onClick={() => setPhotoIdx(i)} className={`shrink-0 overflow-hidden rounded-lg ring-2 ${i === photoIdx ? "ring-brand-500" : "ring-transparent"}`}>
              <img src={p.thumb_url} alt="" className="h-14 w-14 object-cover" />
            </button>
          ))}
        </div>
      )}
      <div className="space-y-4 p-4">
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            <div className="text-sm font-semibold text-brand-600" dir="ltr">{item.code}</div>
            <h2 className="text-lg font-semibold text-gray-900">{item.name}</h2>
          </div>
          <StatusBadge status={item.stock_status} />
        </div>
        <div>
          <div className="text-xs text-gray-500">{t("Current stock")}</div>
          <div className="text-2xl font-bold text-gray-900" dir="ltr">{fmtQty(item.current_qty, item.unit)}</div>
          {item.reserved_qty > 0 && <div className="text-xs text-gray-600">{t("Reserved")}: <span dir="ltr">{fmtQty(item.reserved_qty, item.unit)}</span> · {t("Available")}: <span dir="ltr">{fmtQty(item.available_qty, item.unit)}</span></div>}
        </div>
        <dl className="grid grid-cols-2 gap-x-4 gap-y-2">
          {facts.map(([k, v]) => <div key={k}><dt className="text-xs text-gray-500">{t(k)}</dt><dd className="text-sm font-medium">{v || "—"}</dd></div>)}
        </dl>
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
          {active && manager && <button className="btn-success" onClick={() => setAction("in")}><ArrowDownToLine size={18} />{t("Add stock")}</button>}
          {active && canRequest(me) && <button className="btn-primary" onClick={() => setAction(manager ? "out" : "request")}><ArrowUpFromLine size={18} />{t("Use stock")}</button>}
          <Link to={`/items/${item.id}`} className="btn-secondary"><ExternalLink size={18} />{t("Open full item")}</Link>
        </div>
        <div>
          <h3 className="mb-2 text-sm font-semibold">{t("Last 10 movements")}</h3>
          {!item.movements?.length ? <p className="text-sm text-gray-400">{t("No stock movements yet.")}</p> : (
            <ul className="divide-y divide-gray-100 rounded-lg border border-gray-100">
              {item.movements.slice(0, 10).map((m) => (
                <li key={m.id} className="flex items-center justify-between gap-2 px-3 py-2">
                  <div className="min-w-0">
                    <MovementType type={m.type} change={m.qty_change} />
                    <div className="mt-0.5 truncate text-xs text-gray-500">{fmtDate(m.created_at)} · {m.user}{m.order_ref ? ` · ${t("Order")} ${m.order_ref}` : ""}</div>
                  </div>
                  <span className="shrink-0 text-sm font-medium" dir="ltr">{fmtQty(m.qty_after, item.unit)}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
      {action && <StockActionModal item={item} action={action} onClose={() => setAction(null)} onDone={() => { setAction(null); reload(); }} />}
    </div>
  );
}
