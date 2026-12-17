import { Check, X } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { api, isManager, type UsageRequest } from "../api";
import { useSession } from "../session";
import { Empty, ErrorText, fmtDate, fmtQty, PageHeader, Thumb, useAsync } from "../ui";

const STATUS_CLS = {
  pending: "bg-amber-50 text-amber-700", approved: "bg-emerald-50 text-emerald-700",
  rejected: "bg-red-50 text-red-700", cancelled: "bg-gray-100 text-gray-500",
};

export default function Requests() {
  const { t, me } = useSession();
  const manager = isManager(me);
  const [status, setStatus] = useState("pending");
  const { data, reload } = useAsync(() => api.get<UsageRequest[]>(`/api/requests${status ? `?status=${status}` : ""}`), [status]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<number | null>(null);

  const act = async (r: UsageRequest, verb: "approve" | "reject" | "cancel") => {
    let note: string | null = null;
    let rollId: number | undefined;
    if (verb === "approve" && r.track_rolls && !r.roll_id) {
      const options = r.rolls.filter((x) => x.length_remaining >= r.qty);
      if (!options.length) { setError(t("No single roll has enough fabric for this request.")); return; }
      const list = options.map((x) => `${x.roll_no}${x.dye_lot ? ` (${x.dye_lot})` : ""}: ${fmtQty(x.length_remaining, r.unit)}`).join("\n");
      const pick = window.prompt(`${t("Which roll? Type the roll number.")}\n${list}`, options[0].roll_no);
      if (pick === null) return;
      const roll = options.find((x) => x.roll_no.toLowerCase() === pick.trim().toLowerCase());
      if (!roll) { setError(t("Invalid roll")); return; }
      rollId = roll.id;
    }
    if (verb === "reject") {
      note = window.prompt(t("Reason for rejecting (optional)")) ;
      if (note === null) return;
    }
    setBusy(r.id);
    setError(null);
    try {
      await api.post(`/api/requests/${r.id}/${verb}`, verb === "cancel" ? undefined : { note, roll_id: rollId });
      reload();
    } catch (e) {
      setError(t((e as Error).message));
    } finally {
      setBusy(null);
    }
  };

  return (
    <div>
      <PageHeader title={t(manager ? "Usage approvals" : "My requests")}>
        <div className="flex rounded-lg border border-gray-300 bg-white text-sm">
          {[["pending", "Pending"], ["approved", "Approved"], ["rejected", "Rejected"], ["", "All"]].map(([v, l]) => (
            <button key={v} onClick={() => setStatus(v)} className={`px-3 py-1.5 ${status === v ? "bg-brand-600 text-white" : "text-gray-600"} first:rounded-s-lg last:rounded-e-lg`}>{t(l)}</button>
          ))}
        </div>
      </PageHeader>
      {!manager && <p className="mb-3 text-sm text-gray-500">{t("To request stock, open an item (or scan its label) and tap Request stock.")}</p>}
      <ErrorText error={error} />
      <div className="card mt-3">
        {!data ? <div className="p-4 text-gray-400">…</div> : data.length === 0 ? <Empty>{t("No requests.")}</Empty> : (
          <ul>{data.map((r) => (
            <li key={r.id} className="flex flex-wrap items-center gap-3 border-t border-gray-100 px-4 py-3 first:border-0">
              <Thumb url={r.thumb_url} size={48} />
              <div className="min-w-0 flex-1">
                <Link to={`/items/${r.item_id}`} className="text-sm font-medium hover:underline"><span dir="ltr">{r.item_code}</span> · {r.item_name}</Link>
                <div className="text-sm"><b dir="ltr">{fmtQty(r.qty, r.unit)}</b>
                  {r.roll_no && <span className="text-gray-500"> · {t("Roll")} {r.roll_no}</span>}
                  {r.order_ref && <span className="text-gray-500"> · {t("Order")} {r.order_ref}</span>}
                  {r.status === "pending" && <span className={`text-xs ${r.qty > r.available ? "text-red-600" : "text-gray-400"}`}> · {t("Available")} <span dir="ltr">{fmtQty(r.available, r.unit)}</span></span>}
                </div>
                <div className="text-xs text-gray-500">{r.requested_by} · {fmtDate(r.created_at)}{r.note && ` · ${r.note}`}</div>
                {r.decided_by && <div className="text-xs text-gray-400">{t(r.status === "approved" ? "Approved by" : "Rejected by")} {r.decided_by} · {fmtDate(r.decided_at)}{r.decision_note && ` · ${r.decision_note}`}</div>}
              </div>
              <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${STATUS_CLS[r.status]}`}>{t(r.status[0].toUpperCase() + r.status.slice(1))}</span>
              {r.status === "pending" && manager && (
                <div className="flex gap-2">
                  <button className="btn-success" disabled={busy === r.id || r.qty > r.available} onClick={() => act(r, "approve")}><Check size={16} />{t("Approve")}</button>
                  <button className="btn-secondary" disabled={busy === r.id} onClick={() => act(r, "reject")}><X size={16} />{t("Reject")}</button>
                </div>
              )}
              {r.status === "pending" && !manager && r.requested_by_id === me?.id && (
                <button className="btn-secondary" disabled={busy === r.id} onClick={() => act(r, "cancel")}>{t("Cancel")}</button>
              )}
            </li>))}
          </ul>
        )}
      </div>
    </div>
  );
}
