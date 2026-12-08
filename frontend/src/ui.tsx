/* eslint-disable react-refresh/only-export-components */
import { X } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import type { Item } from "./api";
import { useSession } from "./session";

export function Modal({ title, onClose, children, wide }: { title: string; onClose: () => void; children: ReactNode; wide?: boolean }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  return (
    <div className="fixed inset-0 z-50 flex items-end sm:items-center justify-center bg-black/40 p-0 sm:p-4" onMouseDown={onClose}>
      <div className={`card w-full ${wide ? "sm:max-w-3xl" : "sm:max-w-lg"} max-h-[92vh] overflow-y-auto rounded-b-none sm:rounded-xl`}
        onMouseDown={(e) => e.stopPropagation()}>
        <div className="sticky top-0 z-10 flex items-center justify-between border-b border-gray-100 bg-white px-5 py-3">
          <h2 className="text-base font-semibold text-gray-900">{title}</h2>
          <button className="rounded p-1 text-gray-400 hover:bg-gray-100" onClick={onClose} aria-label="Close"><X size={18} /></button>
        </div>
        <div className="p-5">{children}</div>
      </div>
    </div>
  );
}

export function StatusBadge({ status }: { status: Item["stock_status"] }) {
  const { t } = useSession();
  const map = {
    ok: ["bg-emerald-50 text-emerald-700 ring-emerald-200", "In stock"],
    low: ["bg-amber-50 text-amber-700 ring-amber-200", "Low stock"],
    out: ["bg-red-50 text-red-700 ring-red-200", "Out of stock"],
  } as const;
  const [cls, label] = map[status];
  return <span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium ring-1 ${cls}`}>
    <span className={`h-1.5 w-1.5 rounded-full ${status === "ok" ? "bg-emerald-500" : status === "low" ? "bg-amber-500" : "bg-red-500"}`} />
    {t(label)}
  </span>;
}

export function Thumb({ url, size = 48, className = "" }: { url?: string; size?: number; className?: string }) {
  return url
    ? <img src={url} alt="" loading="lazy" className={`rounded-lg object-cover bg-gray-100 ${className}`} style={{ width: size, height: size }} />
    : <div className={`rounded-lg bg-gray-100 flex items-center justify-center text-gray-300 text-[10px] ${className}`} style={{ width: size, height: size }}>—</div>;
}

export function Field({ label, children, className = "" }: { label: string; children: ReactNode; className?: string }) {
  return <label className={`block ${className}`}><span className="label">{label}</span>{children}</label>;
}

export function ErrorText({ error }: { error?: string | null }) {
  return error ? <p className="mt-3 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p> : null;
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="py-12 text-center text-sm text-gray-400">{children}</div>;
}

export function PageHeader({ title, children }: { title: string; children?: ReactNode }) {
  return <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
    <h1 className="text-xl font-semibold text-gray-900">{title}</h1>
    <div className="flex flex-wrap gap-2">{children}</div>
  </div>;
}

export function fmtQty(q: number | undefined, unit?: string) {
  const n = Number(q ?? 0);
  return `${n.toLocaleString(undefined, { maximumFractionDigits: 2 })}${unit ? ` ${unit}` : ""}`;
}

export function fmtMoney(v: number | undefined, currency = "KWD") {
  return `${currency} ${Number(v ?? 0).toLocaleString(undefined, { minimumFractionDigits: 3, maximumFractionDigits: 3 })}`;
}

export function fmtDate(iso?: string) {
  if (!iso) return "";
  return new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

export function useAsync<T>(fn: () => Promise<T>, deps: unknown[]) {
  const [state, setState] = useState<{ data?: T; error?: string; loading: boolean; key: number }>({ loading: true, key: 0 });
  const [key, setKey] = useState(0);
  useEffect(() => {
    let alive = true;
    fn().then((data) => alive && setState({ data, loading: false, key }))
      .catch((e: Error) => alive && setState({ error: e.message, loading: false, key }));
    return () => { alive = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, key]);
  return { ...state, loading: state.loading || state.key !== key, reload: () => setKey((k) => k + 1) };
}

export function MovementType({ type, change }: { type: string; change: number }) {
  const { t } = useSession();
  const cls = type === "in" ? "bg-emerald-50 text-emerald-700" : type === "out" ? "bg-blue-50 text-blue-700" : "bg-purple-50 text-purple-700";
  return <span className={`rounded px-1.5 py-0.5 text-xs font-medium ${cls}`}>
    {t(type === "in" ? "Stock in" : type === "out" ? "Stock out" : "Adjustment")}{" "}
    <span dir="ltr">{change > 0 ? "+" : ""}{fmtQty(change)}</span>
  </span>;
}
