import { useState } from "react";
import { api, type Item } from "./api";
import { useLookups } from "./lookups";
import { useSession } from "./session";
import { ErrorText, Field, fmtQty, Modal } from "./ui";

export type StockAction = "in" | "out" | "adjust" | "request";

const REASONS = ["count_correction", "damaged", "lost", "returned", "entry_error", "other"];

// eslint-disable-next-line react-refresh/only-export-components
export const reasonLabel = (r?: string) =>
  ({ count_correction: "Count correction", damaged: "Damaged", lost: "Lost", returned: "Returned", entry_error: "Entry error", other: "Other" })[r ?? ""] ?? r ?? "";

export default function StockActionModal({ item, action, onClose, onDone }: { item: Item; action: StockAction; onClose: () => void; onDone: () => void }) {
  const { t } = useSession();
  const { suppliers } = useLookups();
  const [qty, setQty] = useState("");
  const [direction, setDirection] = useState<1 | -1>(-1);
  const [orderRef, setOrderRef] = useState("");
  const [takenBy, setTakenBy] = useState("");
  const [supplierId, setSupplierId] = useState(item.supplier_id ? String(item.supplier_id) : "");
  const [unitCost, setUnitCost] = useState(item.unit_cost != null ? String(item.unit_cost) : "");
  const [invoiceNo, setInvoiceNo] = useState("");
  const [invoice, setInvoice] = useState<File | null>(null);
  const [reason, setReason] = useState("count_correction");
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const n = Number(qty);
  const after = action === "in" ? item.current_qty + n : action === "adjust" ? item.current_qty + direction * n : item.current_qty - n;
  const exceeds = (action === "out" || action === "request" || (action === "adjust" && direction < 0)) && n > item.current_qty;
  const titles = { in: "Receive stock", out: "Use stock", adjust: "Adjust stock", request: "Request stock" };

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      if (action === "in") {
        const fd = new FormData();
        fd.set("item_id", String(item.id));
        fd.set("qty", qty);
        if (supplierId) fd.set("supplier_id", supplierId);
        if (unitCost !== "") fd.set("unit_cost", unitCost);
        if (invoiceNo) fd.set("invoice_no", invoiceNo);
        if (note) fd.set("note", note);
        if (invoice) fd.set("invoice", invoice);
        await api.form("/api/stock/in", fd);
      } else if (action === "out") {
        await api.post("/api/stock/out", { item_id: item.id, qty: n, order_ref: orderRef, taken_by: takenBy, note });
      } else if (action === "adjust") {
        await api.post("/api/stock/adjust", { item_id: item.id, change: direction * n, reason, note });
      } else {
        await api.post("/api/requests", { item_id: item.id, qty: n, order_ref: orderRef, note });
      }
      onDone();
    } catch (err) {
      setError(t((err as Error).message));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal title={`${t(titles[action])} · ${item.code}`} onClose={onClose}>
      <form onSubmit={submit} className="space-y-3">
        <div className="flex items-center justify-between rounded-lg bg-gray-50 px-3 py-2 text-sm">
          <span className="text-gray-600">{item.name}</span>
          <span>{t("Available")}: <b dir="ltr">{fmtQty(item.current_qty, item.unit)}</b></span>
        </div>
        {action === "adjust" && (
          <div className="flex gap-2">
            {([1, -1] as const).map((d) => (
              <button type="button" key={d} onClick={() => setDirection(d)}
                className={`btn flex-1 border ${direction === d ? "border-brand-600 bg-brand-50 text-brand-700" : "border-gray-300 bg-white text-gray-600"}`}>
                {t(d > 0 ? "Increase" : "Decrease")}
              </button>
            ))}
          </div>
        )}
        <Field label={`${t("Quantity")} (${item.unit})`}>
          <input className="input text-lg" type="number" inputMode="decimal" step="0.01" min="0.01" required autoFocus value={qty} onChange={(e) => setQty(e.target.value)} />
          {item.type === "stone" && item.pieces_per_gram && n > 0 && (
            <span className="mt-1 block text-xs text-gray-500">≈ {Math.round(n * item.pieces_per_gram).toLocaleString()} {t("pieces")}</span>
          )}
          {item.type === "stone" && <span className="mt-1 block text-xs text-gray-400">{t("Weigh on the scale after taring the empty container.")}</span>}
        </Field>
        {action === "in" && (
          <>
            <div className="grid grid-cols-2 gap-3">
              <Field label={t("Supplier")}>
                <select className="input" value={supplierId} onChange={(e) => setSupplierId(e.target.value)}>
                  <option value="">—</option>
                  {suppliers.filter((s) => s.is_active).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                </select>
              </Field>
              <Field label={`${t("Unit cost")} (KWD / ${item.unit})`}>
                <input className="input" type="number" step="0.0001" min="0" value={unitCost} onChange={(e) => setUnitCost(e.target.value)} />
              </Field>
            </div>
            <Field label={t("Invoice number")}><input className="input" value={invoiceNo} onChange={(e) => setInvoiceNo(e.target.value)} /></Field>
            <Field label={t("Invoice photo (optional)")}>
              <input className="input" type="file" accept="image/*" capture="environment" onChange={(e) => setInvoice(e.target.files?.[0] ?? null)} />
            </Field>
          </>
        )}
        {(action === "out" || action === "request") && (
          <Field label={t("Order / design / client reference")}><input className="input" value={orderRef} onChange={(e) => setOrderRef(e.target.value)} /></Field>
        )}
        {action === "out" && <Field label={t("Taken by")}><input className="input" value={takenBy} onChange={(e) => setTakenBy(e.target.value)} /></Field>}
        {action === "adjust" && (
          <Field label={t("Reason")}>
            <select className="input" value={reason} onChange={(e) => setReason(e.target.value)}>
              {REASONS.map((r) => <option key={r} value={r}>{t(reasonLabel(r))}</option>)}
            </select>
          </Field>
        )}
        <Field label={t("Note")}><input className="input" value={note} onChange={(e) => setNote(e.target.value)} /></Field>
        {n > 0 && !exceeds && action !== "request" && (
          <p className="text-sm text-gray-600">{t("New quantity")}: <b dir="ltr">{fmtQty(after, item.unit)}</b></p>
        )}
        {exceeds && <p className="text-sm text-red-600">{t("Quantity is more than the available stock.")}</p>}
        {action === "request" && <p className="text-xs text-gray-500">{t("Stock is deducted after the purchasing manager approves.")}</p>}
        <ErrorText error={error} />
        <div className="flex justify-end gap-2 pt-1">
          <button type="button" className="btn-secondary" onClick={onClose}>{t("Cancel")}</button>
          <button className="btn-primary" disabled={busy || exceeds || !(n > 0)}>{t(action === "request" ? "Send request" : "Save")}</button>
        </div>
      </form>
    </Modal>
  );
}
