import { Download, Upload } from "lucide-react";
import { useState } from "react";
import { api, openFile } from "./api";
import { useSession } from "./session";
import { ErrorText, Field, fmtQty, Modal } from "./ui";

interface ImportResult {
  total: number; valid: number; imported: number; errors: { row: number; message: string }[];
  preview: { row: number; code: string; name: string; type: string; category: string; unit: string; opening_qty: number }[];
  new_suppliers: string[]; new_locations: string[];
}

export default function ImportModal({ onClose, onDone }: { onClose: () => void; onDone: () => void }) {
  const { t } = useSession();
  const [file, setFile] = useState<File | null>(null);
  const [result, setResult] = useState<ImportResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const send = async (commit: boolean) => {
    if (!file) return;
    setBusy(true);
    setError(null);
    try {
      const fd = new FormData();
      fd.set("file", file);
      fd.set("commit", String(commit));
      const r = await api.form<ImportResult>("/api/items/import", fd);
      setResult(r);
      if (r.imported) onDone();
    } catch (e) {
      setError(t((e as Error).message));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal title={t("Import items from Excel")} onClose={onClose} wide>
      <div className="space-y-3">
        <ol className="list-decimal space-y-1 ps-5 text-sm text-gray-600">
          <li>{t("Download the template and fill one row per item. Categories must already exist (see the Categories sheet).")}</li>
          <li>{t("Upload the file and check it. Nothing is saved until you press Import.")}</li>
        </ol>
        <button className="btn-secondary" onClick={() => openFile("/api/items/import/template", "item-import-template.xlsx").catch((e: Error) => setError(t(e.message)))}>
          <Download size={16} />{t("Download template")}
        </button>
        <Field label={t("Excel file (.xlsx)")}>
          <input className="input" type="file" accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            onChange={(e) => { setFile(e.target.files?.[0] ?? null); setResult(null); }} />
        </Field>
        <ErrorText error={error} />
        {result && (result.imported ? (
          <p className="rounded-lg bg-emerald-50 px-3 py-2 text-sm text-emerald-700">{t("{n} items imported.", { n: result.imported })}</p>
        ) : (
          <div className="space-y-2 text-sm">
            <p>{t("{v} of {n} rows are valid.", { v: result.valid, n: result.total })}</p>
            {!!result.new_suppliers.length && <p className="text-gray-600">{t("New suppliers will be created")}: {result.new_suppliers.join(", ")}</p>}
            {!!result.new_locations.length && <p className="text-gray-600">{t("New locations will be created")}: {result.new_locations.join(", ")}</p>}
            {result.errors.length > 0 ? (
              <div className="max-h-56 overflow-y-auto rounded-lg bg-red-50 p-3 text-red-700">
                <p className="mb-1 font-medium">{t("Fix these rows and upload again:")}</p>
                <ul>{result.errors.map((e, i) => <li key={i}>{t("Row")} {e.row}: {t(e.message)}</li>)}</ul>
              </div>
            ) : (
              <div className="max-h-56 overflow-y-auto rounded-lg border border-gray-200">
                <table className="w-full"><tbody>{result.preview.map((p) => (
                  <tr key={p.row}><td className="td text-xs" dir="ltr">{p.code}</td><td className="td text-xs">{p.name}</td><td className="td text-xs">{p.category}</td>
                    <td className="td text-end text-xs" dir="ltr">{fmtQty(p.opening_qty, p.unit)}</td></tr>))}</tbody></table>
              </div>
            )}
          </div>
        ))}
        <div className="flex justify-end gap-2">
          <button className="btn-secondary" onClick={onClose}>{t(result?.imported ? "Close" : "Cancel")}</button>
          {!result?.imported && <button className="btn-secondary" disabled={!file || busy} onClick={() => send(false)}>{t("Check file")}</button>}
          {result && !result.imported && !result.errors.length && (
            <button className="btn-primary" disabled={busy} onClick={() => send(true)}><Upload size={16} />{t("Import {n} items", { n: result.total })}</button>
          )}
        </div>
      </div>
    </Modal>
  );
}
