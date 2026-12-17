import { useState } from "react";
import { api, type Item } from "./api";
import PhotoEditor from "./components/PhotoEditor";
import { initialDraft, savePhotos } from "./photoDraft";
import { useLookups } from "./lookups";
import { useSession } from "./session";
import { ErrorText, Field, Modal } from "./ui";

type Form = {
  name: string; type: "stone" | "fabric"; category_id: string; colour: string; size_shape: string; unit: string;
  supplier_id: string; unit_cost: string; location_id: string; min_stock: string; pieces_per_gram: string; notes: string; initial_qty: string;
  track_rolls: boolean; dye_lot: string;
};

export default function ItemForm({ item, onClose, onSaved }: { item?: Item; onClose: () => void; onSaved: (i: Item) => void }) {
  const { t, lang } = useSession();
  const { categories, suppliers, locations } = useLookups();
  const [f, setF] = useState<Form>({
    name: item?.name ?? "", type: item?.type ?? "stone", category_id: item ? String(item.category_id) : "",
    colour: item?.colour ?? "", size_shape: item?.size_shape ?? "", unit: item?.unit ?? "g",
    supplier_id: item?.supplier_id ? String(item.supplier_id) : "", unit_cost: item?.unit_cost != null ? String(item.unit_cost) : "",
    location_id: item?.location_id ? String(item.location_id) : "", min_stock: item ? String(item.min_stock) : "",
    pieces_per_gram: item?.pieces_per_gram ? String(item.pieces_per_gram) : "", notes: item?.notes ?? "", initial_qty: "",
    track_rolls: false, dye_lot: "",
  });
  const [photos, setPhotos] = useState(() => initialDraft(item));
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [photoBusy, setPhotoBusy] = useState(false);
  const set = (k: Exclude<keyof Form, "track_rolls">, v: string) => setF((p) => ({ ...p, [k]: v }));
  const cats = categories.filter((c) => c.type === f.type && (c.is_active || String(c.id) === f.category_id));
  const unitOptions = f.type === "stone" ? ["g"] : ["m", "yd"];
  const prefix = cats.find((c) => String(c.id) === f.category_id)?.code_prefix;

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const num = (v: string) => (v.trim() === "" ? null : Number(v));
    const body: Record<string, unknown> = {
      name: f.name, category_id: Number(f.category_id), colour: f.colour, size_shape: f.size_shape, unit: f.unit,
      supplier_id: num(f.supplier_id), location_id: num(f.location_id), unit_cost: num(f.unit_cost) ?? 0,
      min_stock: num(f.min_stock) ?? 0, pieces_per_gram: f.type === "stone" ? num(f.pieces_per_gram) : null, notes: f.notes,
    };
    try {
      const saved = item
        ? await api.put<Item>(`/api/items/${item.id}`, body)
        : await api.post<Item>("/api/items", {
          ...body, type: f.type, initial_qty: num(f.initial_qty),
          track_rolls: f.type === "fabric" && f.track_rolls, dye_lot: f.track_rolls ? f.dye_lot : null,
        });
      try {
        await savePhotos(saved.id, photos, item);
      } catch (err) {
        window.alert(`${t("The item was saved, but a photo could not be saved")}: ${t((err as Error).message)}`);
      }
      onSaved(saved);
    } catch (err) {
      setError(t((err as Error).message));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal title={item ? `${t("Edit item")} · ${item.code}` : t("New item")} onClose={onClose} wide>
      <form onSubmit={save} className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        {!item && (
          <Field label={t("Type")}>
            <div className="flex gap-2">
              {(["stone", "fabric"] as const).map((ty) => (
                <button type="button" key={ty} onClick={() => setF((p) => ({ ...p, type: ty, category_id: "", unit: ty === "stone" ? "g" : "m" }))}
                  className={`btn flex-1 border ${f.type === ty ? "border-brand-600 bg-brand-50 text-brand-700" : "border-gray-300 bg-white text-gray-600"}`}>
                  {t(ty === "stone" ? "Stone" : "Fabric")}
                </button>
              ))}
            </div>
          </Field>
        )}
        <Field label={t("Category")}>
          <select className="input" required value={f.category_id} onChange={(e) => set("category_id", e.target.value)}>
            <option value="">—</option>
            {cats.map((c) => <option key={c.id} value={c.id}>{lang === "ar" && c.name_ar ? c.name_ar : c.name} ({c.code_prefix})</option>)}
          </select>
          {!item && prefix && <span className="mt-1 block text-xs text-gray-500">{t("Code will be")} <b dir="ltr">{f.type === "stone" ? "STN" : "FAB"}-{prefix}-####</b></span>}
        </Field>
        <Field label={t("Name")} className="sm:col-span-2">
          <input className="input" required value={f.name} onChange={(e) => set("name", e.target.value)} placeholder={f.type === "stone" ? "AB Crystal Round 4mm" : "Ivory silk chiffon"} />
        </Field>
        <Field label={t("Colour")}><input className="input" value={f.colour} onChange={(e) => set("colour", e.target.value)} /></Field>
        <Field label={t(f.type === "stone" ? "Size / shape" : "Width / pattern")}><input className="input" value={f.size_shape} onChange={(e) => set("size_shape", e.target.value)} /></Field>
        <Field label={t("Unit")}>
          <select className="input" value={f.unit} onChange={(e) => set("unit", e.target.value)}>
            {unitOptions.map((u) => <option key={u} value={u}>{t(u === "g" ? "grams (g)" : u === "m" ? "metres (m)" : "yards (yd)")}</option>)}
          </select>
        </Field>
        <Field label={`${t("Unit cost")} (KWD / ${f.unit})`}>
          <input className="input" type="number" inputMode="decimal" step="0.0001" min="0" value={f.unit_cost} onChange={(e) => set("unit_cost", e.target.value)} />
        </Field>
        <Field label={t("Supplier")}>
          <select className="input" value={f.supplier_id} onChange={(e) => set("supplier_id", e.target.value)}>
            <option value="">—</option>
            {suppliers.filter((s) => s.is_active || String(s.id) === f.supplier_id).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
          </select>
        </Field>
        <Field label={t("Storage location")}>
          <select className="input" value={f.location_id} onChange={(e) => set("location_id", e.target.value)}>
            <option value="">—</option>
            {locations.filter((l) => l.is_active || String(l.id) === f.location_id).map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
          </select>
        </Field>
        <Field label={`${t("Minimum stock level")} (${f.unit})`}>
          <input className="input" type="number" inputMode="decimal" step="0.01" min="0" value={f.min_stock} onChange={(e) => set("min_stock", e.target.value)} />
        </Field>
        {f.type === "stone" && (
          <Field label={t("Approx. pieces per gram (optional)")}>
            <input className="input" type="number" inputMode="decimal" step="0.01" min="0" value={f.pieces_per_gram} onChange={(e) => set("pieces_per_gram", e.target.value)} />
          </Field>
        )}
        {!item && (
          <Field label={`${t("Opening stock")} (${f.unit})`}>
            <input className="input" type="number" inputMode="decimal" step="0.01" min="0" value={f.initial_qty} onChange={(e) => set("initial_qty", e.target.value)} />
          </Field>
        )}
        {!item && f.type === "fabric" && (
          <div className="sm:col-span-2 grid grid-cols-1 gap-3 sm:grid-cols-2">
            <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={f.track_rolls} onChange={(e) => setF((p) => ({ ...p, track_rolls: e.target.checked }))} />{t("Track by roll and dye lot")}</label>
            {f.track_rolls && <Field label={t("Dye lot of the opening roll")}><input className="input" dir="ltr" value={f.dye_lot} onChange={(e) => set("dye_lot", e.target.value)} /></Field>}
          </div>
        )}
        <div className="sm:col-span-2"><PhotoEditor draft={photos} onChange={setPhotos} onBusy={setPhotoBusy} /></div>
        <Field label={t("Notes")} className="sm:col-span-2">
          <textarea className="input" rows={2} value={f.notes} onChange={(e) => set("notes", e.target.value)} />
        </Field>
        <div className="sm:col-span-2">
          <ErrorText error={error} />
          <div className="mt-2 flex justify-end gap-2">
            <button type="button" className="btn-secondary" onClick={onClose}>{t("Cancel")}</button>
            <button className="btn-primary" disabled={busy || photoBusy}>{t("Save")}</button>
          </div>
        </div>
      </form>
    </Modal>
  );
}
