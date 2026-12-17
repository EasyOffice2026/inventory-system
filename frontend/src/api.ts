export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

function headers(extra?: HeadersInit): Headers {
  const h = new Headers(extra);
  const token = localStorage.getItem("token");
  if (token) h.set("Authorization", `Bearer ${token}`);
  return h;
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await fetch(path, { ...init, headers: headers(init.headers) });
  if (res.status === 401 && !path.startsWith("/api/auth/login") && !path.startsWith("/api/auth/sso")) {
    localStorage.removeItem("token");
    window.location.href = "/login";
  }
  if (!res.ok) {
    let msg = res.statusText;
    try {
      const body = await res.json();
      msg = typeof body.detail === "string" ? body.detail : Array.isArray(body.detail) ? body.detail.map((d: { msg: string }) => d.msg).join(", ") : msg;
    } catch { /* not JSON */ }
    throw new ApiError(msg, res.status);
  }
  return res.json() as Promise<T>;
}

export const api = {
  get: <T,>(path: string) => request<T>(path),
  post: <T,>(path: string, body?: unknown) =>
    request<T>(path, { method: "POST", body: JSON.stringify(body ?? {}), headers: { "Content-Type": "application/json" } }),
  put: <T,>(path: string, body: unknown) =>
    request<T>(path, { method: "PUT", body: JSON.stringify(body), headers: { "Content-Type": "application/json" } }),
  del: <T,>(path: string) => request<T>(path, { method: "DELETE" }),
  form: <T,>(path: string, data: FormData) => request<T>(path, { method: "POST", body: data }),
};

export async function openFile(path: string, filename?: string) {
  const win = filename ? null : window.open("", "_blank");
  const res = await fetch(path, { headers: headers() });
  if (!res.ok) {
    win?.close();
    throw new ApiError("Download failed", res.status);
  }
  const url = URL.createObjectURL(await res.blob());
  if (filename) {
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
  } else if (win) {
    win.location.href = url;
  } else {
    window.location.href = url;
  }
  setTimeout(() => URL.revokeObjectURL(url), 60000);
}

export function qs(params: Record<string, string | number | boolean | null | undefined>) {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== null && v !== "") p.set(k, String(v));
  const s = p.toString();
  return s ? `?${s}` : "";
}

export type Role = "owner" | "purchasing" | "workshop" | "viewer";
export interface Me {
  id: number; username: string; name: string; phone?: string; role: Role; language: "en" | "ar"; is_active: boolean;
  managed_by_hrm?: boolean;
  company: { id: number; name: string; name_ar?: string; currency: string };
}
export interface Photo { id: number; image_url: string; thumb_url: string; is_primary: boolean }
export interface Item {
  id: number; code: string; name: string; type: "stone" | "fabric"; category_id: number; category: string; category_ar?: string;
  colour?: string; size_shape?: string; unit: string; supplier_id?: number; supplier?: string; location_id?: number; location?: string;
  min_stock: number; current_qty: number; reserved_qty: number; available_qty: number; track_rolls: boolean; rolls: Roll[];
  all_rolls?: Roll[]; pieces_per_gram?: number; notes?: string; status: string;
  stock_status: "ok" | "low" | "out"; thumb_url?: string; photos: Photo[]; unit_cost?: number; stock_value?: number;
  movements?: Movement[]; used?: number;
}
export interface Movement {
  id: number; item_id: number; item_code: string; item_name: string; unit: string; type: "in" | "out" | "adjustment";
  qty_before: number; qty_change: number; qty_after: number; order_ref?: string; taken_by?: string; reason?: string; note?: string;
  invoice_no?: string; supplier?: string; attachment_url?: string; user: string; approved_by?: string; unit_cost?: number;
  usage_request_id?: number; roll_no?: string; dye_lot?: string; created_at: string;
}
export interface Roll { id: number; roll_no: string; dye_lot?: string; length_initial: number; length_remaining: number; status: string; created_at: string }
export interface Reservation {
  id: number; item_id: number; item_code: string; item_name: string; unit: string; qty: number; remaining: number;
  order_ref: string; note?: string; status: "active" | "released" | "consumed"; created_by: string; created_at: string; closed_at?: string;
}
export interface ReportColumn { key: string; label: string; kind: "text" | "code" | "unit" | "qty" | "int" | "money" | "date" | "order" | "type" }
export interface Report { columns: ReportColumn[]; rows: Record<string, string | number | null>[]; totals: Record<string, number> }
export interface UsageRequest {
  id: number; item_id: number; item_code: string; item_name: string; unit: string; thumb_url?: string; available: number;
  qty: number; order_ref?: string; note?: string; status: "pending" | "approved" | "rejected" | "cancelled";
  track_rolls: boolean; roll_id?: number; roll_no?: string; rolls: Roll[];
  requested_by: string; requested_by_id: number; decided_by?: string; decided_at?: string; decision_note?: string; created_at: string;
}
export interface Category { id: number; type: "stone" | "fabric"; name: string; name_ar?: string; code_prefix: string; is_active: boolean; item_count: number }
export interface Supplier { id: number; name: string; phone?: string; country?: string; notes?: string; is_active: boolean }
export interface Location { id: number; name: string; is_active: boolean }
export interface UserRow { id: number; username: string; name: string; phone?: string; role: Role; language: string; is_active: boolean; whatsapp_alerts: boolean; managed_by_hrm?: boolean }

export const isManager = (me: Me | null) => !!me && (me.role === "owner" || me.role === "purchasing");
export const canRequest = (me: Me | null) => !!me && me.role !== "viewer";
