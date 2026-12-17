import { Archive, ArchiveRestore, ArrowDownToLine, ArrowUpFromLine, Bookmark, ClipboardList, ImagePlus, Layers, Pencil, Printer, SlidersHorizontal, Star, Trash2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, Navigate, useNavigate, useParams } from "react-router-dom";
import { api, canRequest, isManager, openFile, type Item, type Reservation } from "../api";
import ItemForm from "../ItemForm";
import StockActionModal, { reasonLabel, type StockAction } from "../StockActions";
import { useSession } from "../session";
import { Empty, ErrorText, fmtDate, fmtMoney, fmtQty, MovementType, StatusBadge, useAsync } from "../ui";

export function ItemByCode() {
  const { code } = useParams();
  const { t } = useSession();
  const [state, setState] = useState<{ id?: number; error?: string }>({});
  useEffect(() => {
    api.get<Item>(`/api/items/by-code/${encodeURIComponent(code ?? "")}`)
      .then((i) => setState({ id: i.id })).catch(() => setState({ error: "Item not found" }));
  }, [code]);
  if (state.id) return <Navigate to={`/items/${state.id}`} replace />;
  return <div className="card"><Empty>{state.error ? `${t(state.error)}: ${code}` : "…"}</Empty></div>;
}

export default function ItemDetail() {
  const { id } = useParams();
  const { t, me, lang } = useSession();
  const navigate = useNavigate();
  const manager = isManager(me);
  const { data: item, reload: reloadItem, error } = useAsync(() => api.get<Item>(`/api/items/${id}`), [id]);
  const { data: reservations, reload: reloadRes } = useAsync(() => api.get<Reservation[]>(`/api/reservations?item_id=${id}`), [id]);
  const reload = () => { reloadItem(); reloadRes(); };
  const [action, setAction] = useState<StockAction | null>(null);
  const [editing, setEditing] = useState(false);
  const [photoIdx, setPhotoIdx] = useState(0);
  const [photoError, setPhotoError] = useState<string | null>(null);
  const [copies, setCopies] = useState(1);
  const fileRef = useRef<HTMLInputElement>(null);

  if (error) return <div className="card"><Empty>{t(error)}</Empty></div>;
  if (!item) return <div className="text-gray-400">…</div>;
  const photo = item.photos[Math.min(photoIdx, item.photos.length - 1)];
  const active = item.status === "active";

  const upload = async (files: FileList | null) => {
    if (!files) return;
    setPhotoError(null);
    const all = Array.from(files);
    const room = 4 - item.photos.length;
    try {
      for (const f of all.slice(0, room)) {
        const fd = new FormData();
        fd.set("file", f);
        await api.form(`/api/items/${item.id}/photos`, fd);
      }
      if (all.length > room) setPhotoError(t("Only 4 photos per item. Photos not added: {n}.", { n: all.length - room }));
    } catch (e) {
      setPhotoError(t((e as Error).message));
    }
    reload();
  };
  const photoAction = async (fn: () => Promise<unknown>) => { await fn(); setPhotoIdx(0); reload(); };
  const enableRolls = async () => {
    const lot = window.prompt(t("Switch to roll tracking? Current stock becomes roll R01. Dye lot of that roll (optional):"), "");
    if (lot === null) return;
    try { await api.post(`/api/items/${item.id}/rolls/enable`, { dye_lot: lot }); reload(); }
    catch (e) { window.alert(t((e as Error).message)); }
  };
  const editLot = async (rollId: number, current?: string) => {
    const lot = window.prompt(t("Dye lot"), current ?? "");
    if (lot === null) return;
    await api.put(`/api/items/${item.id}/rolls/${rollId}`, { dye_lot: lot });
    reload();
  };
  const releaseRes = async (r: Reservation) => {
    if (!window.confirm(t("Release the reservation for order {o}?", { o: r.order_ref }))) return;
    try { await api.post(`/api/reservations/${r.id}/release`); reload(); }
    catch (e) { window.alert(t((e as Error).message)); }
  };
  const archive = async () => {
    if (!active || window.confirm(t("Archive this item? Its code will never be reused."))) {
      await api.post(`/api/items/${item.id}/${active ? "archive" : "restore"}`);
      reload();
    }
  };

  const facts: [string, React.ReactNode][] = [
    ["Category", lang === "ar" && item.category_ar ? item.category_ar : item.category],
    ["Colour", item.colour], [item.type === "stone" ? "Size / shape" : "Width / pattern", item.size_shape],
    ["Supplier", item.supplier], ["Storage location", item.location],
    ["Minimum stock level", <span dir="ltr">{fmtQty(item.min_stock, item.unit)}</span>],
    ...(item.pieces_per_gram ? [["Approx. pieces per gram", item.pieces_per_gram] as [string, React.ReactNode]] : []),
    ...(manager ? [["Unit cost", <span dir="ltr">{fmtMoney(item.unit_cost, me?.company.currency)} / {item.unit}</span>],
      ["Stock value", <span dir="ltr">{fmtMoney(item.stock_value, me?.company.currency)}</span>]] as [string, React.ReactNode][] : []),
  ];

  return (
    <div>
      <button className="mb-3 text-sm text-gray-500 hover:text-gray-800" onClick={() => navigate(-1)}>← {t("Back")}</button>
      <div className="grid gap-5 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
        <div className="card p-3">
          <div className="aspect-square overflow-hidden rounded-lg bg-gray-100">
            {photo ? <a href={photo.image_url} target="_blank" rel="noreferrer"><img src={photo.image_url} alt={item.name} className="h-full w-full object-contain" /></a>
              : <div className="flex h-full items-center justify-center text-sm text-gray-300">{t("No photo")}</div>}
          </div>
          <div className="mt-3 flex flex-wrap gap-2">
            {item.photos.map((p, idx) => (
              <div key={p.id} className="relative">
                <button onClick={() => setPhotoIdx(idx)} className={`block overflow-hidden rounded-lg ring-2 ${idx === photoIdx ? "ring-brand-500" : "ring-transparent"}`}>
                  <img src={p.thumb_url} alt="" className="h-16 w-16 object-cover" />
                </button>
                {p.is_primary && <Star size={12} className="absolute top-1 start-1 fill-amber-400 text-amber-400" />}
              </div>
            ))}
            {manager && item.photos.length < 4 && (
              <button onClick={() => fileRef.current?.click()} className="flex h-16 w-16 flex-col items-center justify-center rounded-lg border-2 border-dashed border-gray-300 text-[10px] text-gray-500 hover:border-brand-500">
                <ImagePlus size={18} />{t("Add photo")}
              </button>
            )}
            <input ref={fileRef} type="file" accept="image/*" multiple hidden onChange={(e) => { void upload(e.target.files); e.target.value = ""; }} />
          </div>
          {manager && photo && (
            <div className="mt-2 flex gap-3 text-xs">
              {!photo.is_primary && <button className="text-brand-600" onClick={() => photoAction(() => api.post(`/api/items/${item.id}/photos/${photo.id}/primary`))}>{t("Make main photo")}</button>}
              <button className="flex items-center gap-1 text-red-600" onClick={() => window.confirm(t("Delete this photo?")) && photoAction(() => api.del(`/api/items/${item.id}/photos/${photo.id}`))}><Trash2 size={12} />{t("Delete photo")}</button>
            </div>
          )}
          <ErrorText error={photoError} />
        </div>

        <div className="space-y-4">
          <div className="card p-5">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <div className="text-sm font-semibold text-brand-600" dir="ltr">{item.code}</div>
                <h1 className="text-xl font-semibold text-gray-900">{item.name}</h1>
                <div className="text-xs text-gray-500">{t(item.type === "stone" ? "Stone" : "Fabric")}{!active && ` · ${t("Archived")}`}</div>
              </div>
              <StatusBadge status={item.stock_status} />
            </div>
            <div className="mt-4 text-3xl font-bold text-gray-900" dir="ltr">{fmtQty(item.current_qty, item.unit)}</div>
            {item.reserved_qty > 0 && (
              <div className="text-sm text-gray-600">{t("Reserved")}: <b className="text-amber-700" dir="ltr">{fmtQty(item.reserved_qty, item.unit)}</b> · {t("Available")}: <b dir="ltr">{fmtQty(item.available_qty, item.unit)}</b></div>
            )}
            {item.type === "stone" && item.pieces_per_gram ? <div className="text-xs text-gray-500">≈ {Math.round(item.current_qty * item.pieces_per_gram).toLocaleString()} {t("pieces")}</div> : null}
            {active && (
              <div className="mt-4 flex flex-wrap gap-2">
                {manager && <button className="btn-success" onClick={() => setAction("in")}><ArrowDownToLine size={16} />{t("Receive stock")}</button>}
                {manager && <button className="btn-primary" onClick={() => setAction("out")}><ArrowUpFromLine size={16} />{t("Use stock")}</button>}
                {!manager && canRequest(me) && <button className="btn-primary" onClick={() => setAction("request")}><ClipboardList size={16} />{t("Request stock")}</button>}
                {manager && <button className="btn-secondary" onClick={() => setAction("adjust")}><SlidersHorizontal size={16} />{t("Adjust")}</button>}
                {manager && <button className="btn-secondary" onClick={() => setAction("reserve")}><Bookmark size={16} />{t("Reserve for order")}</button>}
                {manager && item.type === "fabric" && !item.track_rolls && <button className="btn-secondary" onClick={enableRolls}><Layers size={16} />{t("Track by roll")}</button>}
              </div>
            )}
          </div>
          <div className="card p-5">
            <dl className="grid grid-cols-1 gap-x-6 gap-y-3 sm:grid-cols-2">
              {facts.map(([k, v]) => (
                <div key={k}><dt className="text-xs text-gray-500">{t(k)}</dt><dd className="text-sm font-medium text-gray-900">{v || "—"}</dd></div>
              ))}
            </dl>
            {item.notes && <p className="mt-3 whitespace-pre-wrap rounded-lg bg-gray-50 p-3 text-sm text-gray-700">{item.notes}</p>}
            <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-gray-100 pt-4">
              <div className="flex items-center gap-1">
                <button className="btn-secondary" onClick={() => openFile(`/api/items/labels/pdf?ids=${item.id}&copies=${copies}`)}><Printer size={16} />{t("Print label")}</button>
                <input className="input w-16" type="number" min={1} max={50} value={copies} onChange={(e) => setCopies(Math.max(1, Number(e.target.value) || 1))} aria-label={t("Copies")} />
              </div>
              {manager && <button className="btn-secondary" onClick={() => setEditing(true)}><Pencil size={16} />{t("Edit")}</button>}
              {manager && <button className="btn-secondary" onClick={archive}>{active ? <Archive size={16} /> : <ArchiveRestore size={16} />}{t(active ? "Archive" : "Restore")}</button>}
            </div>
          </div>
        </div>
      </div>

      {item.track_rolls && (
        <section className="card mt-5">
          <h2 className="border-b border-gray-100 px-4 py-3 text-sm font-semibold">{t("Rolls")}</h2>
          {!item.all_rolls?.length ? <Empty>{t("No rolls yet. Receive stock to add a roll.")}</Empty> : (
            <div className="overflow-x-auto"><table className="w-full">
              <thead><tr><th className="th">{t("Roll")}</th><th className="th">{t("Dye lot")}</th><th className="th text-end">{t("Received")}</th><th className="th text-end">{t("Remaining")}</th><th className="th">{t("Status")}</th></tr></thead>
              <tbody>{item.all_rolls.map((r) => (
                <tr key={r.id} className={r.status === "active" ? "" : "text-gray-400"}>
                  <td className="td font-medium" dir="ltr">{r.roll_no}</td>
                  <td className="td">{r.dye_lot || "—"}{manager && <button className="ms-2 text-xs text-brand-600" onClick={() => editLot(r.id, r.dye_lot)}>{t("Edit")}</button>}</td>
                  <td className="td text-end" dir="ltr">{fmtQty(r.length_initial, item.unit)}</td>
                  <td className="td text-end font-medium" dir="ltr">{fmtQty(r.length_remaining, item.unit)}</td>
                  <td className="td text-xs">{t(r.status === "active" ? "In use" : "Finished")}</td>
                </tr>))}</tbody>
            </table></div>
          )}
        </section>
      )}

      {!!reservations?.length && (
        <section className="card mt-5">
          <h2 className="border-b border-gray-100 px-4 py-3 text-sm font-semibold">{t("Reserved for orders")}</h2>
          <ul>{reservations.map((r) => (
            <li key={r.id} className="flex flex-wrap items-center gap-3 border-t border-gray-100 px-4 py-3 text-sm first:border-0">
              <div className="flex-1"><b>{t("Order")} {r.order_ref}</b> · <span dir="ltr">{fmtQty(r.remaining, r.unit)}</span>
                {r.remaining !== r.qty && <span className="text-xs text-gray-500"> ({t("of")} <span dir="ltr">{fmtQty(r.qty, r.unit)}</span>)</span>}
                <div className="text-xs text-gray-500">{r.created_by} · {fmtDate(r.created_at)}{r.note && ` · ${r.note}`}</div>
              </div>
              {manager && <button className="btn-secondary" onClick={() => releaseRes(r)}>{t("Release")}</button>}
            </li>))}</ul>
        </section>
      )}

      <section className="card mt-5">
        <div className="flex items-center justify-between border-b border-gray-100 px-4 py-3">
          <h2 className="text-sm font-semibold">{t("Movement history")}</h2>
          <Link to={`/movements?item_id=${item.id}`} className="text-xs text-brand-600">{t("View all")}</Link>
        </div>
        {!item.movements?.length ? <Empty>{t("No stock movements yet.")}</Empty> : (
          <div className="overflow-x-auto">
            <table className="w-full">
              <thead><tr>
                <th className="th">{t("Date")}</th><th className="th">{t("Movement")}</th><th className="th text-end">{t("Before")}</th>
                <th className="th text-end">{t("After")}</th><th className="th">{t("Details")}</th><th className="th">{t("By")}</th>
              </tr></thead>
              <tbody>{item.movements.map((m) => (
                <tr key={m.id}>
                  <td className="td whitespace-nowrap text-xs text-gray-500">{fmtDate(m.created_at)}</td>
                  <td className="td"><MovementType type={m.type} change={m.qty_change} /></td>
                  <td className="td text-end" dir="ltr">{fmtQty(m.qty_before)}</td>
                  <td className="td text-end font-medium" dir="ltr">{fmtQty(m.qty_after)}</td>
                  <td className="td text-xs text-gray-600">
                    {[m.roll_no && `${t("Roll")} ${m.roll_no}${m.dye_lot ? ` (${m.dye_lot})` : ""}`, m.order_ref && `${t("Order")} ${m.order_ref}`, m.taken_by && `${t("Taken by")} ${m.taken_by}`, m.reason && t(reasonLabel(m.reason)),
                      m.supplier, m.invoice_no && `${t("Invoice")} ${m.invoice_no}`, m.note].filter(Boolean).join(" · ")}
                    {m.attachment_url && <> · <a className="text-brand-600" href={m.attachment_url} target="_blank" rel="noreferrer">{t("Invoice photo")}</a></>}
                  </td>
                  <td className="td text-xs">{m.user}{m.approved_by && <div className="text-gray-400">{t("Approved by")} {m.approved_by}</div>}</td>
                </tr>))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {action && <StockActionModal item={item} action={action} onClose={() => setAction(null)} onDone={() => { setAction(null); reload(); }} />}
      {editing && <ItemForm item={item} onClose={() => setEditing(false)} onSaved={() => { setEditing(false); reload(); }} />}
    </div>
  );
}
