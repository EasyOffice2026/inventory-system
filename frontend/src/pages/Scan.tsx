import jsQR from "jsqr";
import { Camera, ImageUp, QrCode, ScanSearch, Search } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api, type Item } from "../api";
import CameraCapture from "../components/CameraCapture";
import ScanResult from "../components/ScanResult";
import { compressImage, PHOTO_ACCEPT, photoProblem } from "../photos";
import { useSession } from "../session";
import { ErrorText, fmtQty, PageHeader, StatusBadge, Thumb } from "../ui";

function codeFrom(text: string) {
  const m = text.match(/\/i\/([A-Za-z0-9-]+)/);
  return (m ? m[1] : text).trim().toUpperCase();
}

interface Match { item: Item; score: number }
interface MatchResult { threshold: number; confident: boolean; results: Match[] }

export default function Scan() {
  const { t } = useSession();
  const navigate = useNavigate();
  const { id } = useParams();
  const videoRef = useRef<HTMLVideoElement>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const [mode, setMode] = useState<"qr" | "photo">("qr");
  const [scanning, setScanning] = useState(false);
  const [camera, setCamera] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [manual, setManual] = useState("");
  const [match, setMatch] = useState<MatchResult | null>(null);
  const [picked, setPicked] = useState<Match | null>(null);

  const go = async (raw: string) => {
    const code = codeFrom(raw);
    if (!code) return;
    setScanning(false);
    try {
      const item = await api.get<Item>(`/api/items/by-code/${encodeURIComponent(code)}`);
      navigate(`/scan/${item.id}`);
    } catch {
      setError(`${t("Item not found")}: ${code}`);
    }
  };

  const recognise = async (blob: Blob) => {
    setCamera(false);
    setBusy(true);
    setError(null);
    setMatch(null);
    setPicked(null);
    try {
      const small = await compressImage(blob, 640, 0.8);
      const fd = new FormData();
      fd.set("file", small, small.name);
      const res = await api.form<MatchResult>("/api/scan/photo", fd);
      setMatch(res);
      if (res.confident) setPicked(res.results[0]);
    } catch (e) {
      setError(t((e as Error).message));
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    if (!scanning) return;
    let stream: MediaStream | null = null;
    let raf = 0;
    let stopped = false;
    const canvas = document.createElement("canvas");
    const ctx = canvas.getContext("2d", { willReadFrequently: true });
    const tick = () => {
      const v = videoRef.current;
      if (stopped || !v || !ctx) return;
      if (v.readyState === v.HAVE_ENOUGH_DATA) {
        canvas.width = v.videoWidth;
        canvas.height = v.videoHeight;
        ctx.drawImage(v, 0, 0);
        const result = jsQR(ctx.getImageData(0, 0, canvas.width, canvas.height).data, canvas.width, canvas.height);
        if (result?.data) {
          stopped = true;
          setScanning(false);
          void go(result.data);
          return;
        }
      }
      raf = requestAnimationFrame(tick);
    };
    navigator.mediaDevices?.getUserMedia({ video: { facingMode: { ideal: "environment" } } })
      .then((s) => {
        stream = s;
        if (stopped) { s.getTracks().forEach((tr) => tr.stop()); return; }
        if (videoRef.current) {
          videoRef.current.srcObject = s;
          void videoRef.current.play();
        }
        raf = requestAnimationFrame(tick);
      })
      .catch(() => { setError(t("Camera is not available. Type the code instead.")); setScanning(false); });
    return () => {
      stopped = true;
      cancelAnimationFrame(raf);
      stream?.getTracks().forEach((tr) => tr.stop());
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [scanning]);

  if (id) {
    return (
      <div className="mx-auto max-w-xl">
        <button className="btn-secondary mb-3" onClick={() => navigate("/scan")}><QrCode size={18} />{t("Scan another")}</button>
        <ScanResult itemId={Number(id)} />
      </div>
    );
  }

  const others = match ? match.results.filter((r) => r !== picked) : [];
  return (
    <div className="mx-auto max-w-xl">
      <PageHeader title={t("Scan item")} />
      <div className="mb-3 grid grid-cols-2 gap-1 rounded-xl bg-gray-100 p-1">
        {([["qr", "QR code", QrCode], ["photo", "Photo search", ScanSearch]] as const).map(([k, label, Icon]) => (
          <button key={k} onClick={() => { setMode(k); setScanning(false); setError(null); }}
            className={`flex min-h-11 items-center justify-center gap-2 rounded-lg text-sm font-medium ${mode === k ? "bg-white text-brand-700 shadow-sm" : "text-gray-500"}`}>
            <Icon size={18} />{t(label)}
          </button>
        ))}
      </div>

      {mode === "qr" ? (
        <div className="card overflow-hidden">
          <div className="relative aspect-square bg-gray-900">
            {scanning ? <video ref={videoRef} playsInline muted className="h-full w-full object-cover" /> : (
              <button className="flex h-full w-full flex-col items-center justify-center gap-3 text-white/80" onClick={() => { setError(null); setScanning(true); }}>
                <Camera size={48} /><span className="text-sm">{t("Tap to scan the QR label")}</span>
              </button>
            )}
            {scanning && <div className="pointer-events-none absolute inset-10 rounded-2xl border-4 border-white/70" />}
          </div>
          <form className="flex gap-2 p-3" onSubmit={(e) => { e.preventDefault(); void go(manual); }}>
            <input className="input" dir="ltr" placeholder="STN-CRY-0001" value={manual} onChange={(e) => setManual(e.target.value)} />
            <button className="btn-primary"><Search size={16} />{t("Open")}</button>
          </form>
          <div className="px-3 pb-3"><ErrorText error={error} /></div>
        </div>
      ) : (
        <div className="space-y-4">
          <div className="card p-4">
            <p className="mb-3 text-sm text-gray-600">{t("Photograph a stone or fabric to find the matching item.")}</p>
            <ul className="mb-4 space-y-1 text-xs text-gray-500">
              <li>• {t("Use a plain background")}</li><li>• {t("Use good light")}</li><li>• {t("Keep the item centred in the frame")}</li>
            </ul>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              <button className="btn-primary" disabled={busy} onClick={() => setCamera(true)}><Camera size={18} />{t("Take photo")}</button>
              <button className="btn-secondary" disabled={busy} onClick={() => fileRef.current?.click()}><ImageUp size={18} />{t("Upload image")}</button>
            </div>
            <input ref={fileRef} type="file" accept={PHOTO_ACCEPT} hidden onChange={(e) => {
              const f = e.target.files?.[0]; e.target.value = "";
              if (!f) return;
              const bad = photoProblem(f);
              if (bad) setError(t(bad)); else void recognise(f);
            }} />
            {busy && <p className="mt-3 text-center text-sm text-gray-500">{t("Finding matching items…")}</p>}
            <ErrorText error={error} />
          </div>

          {match && !match.results.length && <div className="card p-4 text-center text-sm text-gray-500">{t("No items with photos to compare yet.")}</div>}
          {match && !!match.results.length && !match.confident && !picked && (
            <div className="rounded-xl bg-amber-50 p-3 text-sm text-amber-800 ring-1 ring-amber-200">
              <b>{t("No confident match")}</b> — {t("best score {s}% is below {th}%. Closest items:", { s: match.results[0].score, th: match.threshold })}
            </div>
          )}
          {picked && <ScanResult key={picked.item.id} itemId={picked.item.id} score={picked.score} />}
          {others.length > 0 && (
            <div>
              <h3 className="mb-2 text-sm font-semibold">{picked ? t("Not this? Try these") : t("Closest items")}</h3>
              <div className="space-y-2">
                {others.map((r) => (
                  <button key={r.item.id} onClick={() => { setPicked(r); window.scrollTo({ top: 0, behavior: "smooth" }); }}
                    className="card flex w-full items-center gap-3 p-2 text-start hover:shadow-md">
                    <Thumb url={r.item.thumb_url} size={56} />
                    <div className="min-w-0 flex-1">
                      <div className="text-xs font-semibold text-brand-600" dir="ltr">{r.item.code}</div>
                      <div className="truncate text-sm font-medium">{r.item.name}</div>
                      <div className="flex items-center gap-2 text-xs text-gray-500"><span dir="ltr">{fmtQty(r.item.current_qty, r.item.unit)}</span><StatusBadge status={r.item.stock_status} /></div>
                    </div>
                    <span className="shrink-0 rounded-full bg-gray-100 px-2 py-1 text-xs font-semibold">{r.score}%</span>
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
      {camera && <CameraCapture title={t("Photo search")} guide onClose={() => setCamera(false)} onUse={(b) => void recognise(b)} />}
      {mode === "qr" && <p className="mt-3 text-center text-xs text-gray-500">{t("You can also scan labels with the phone camera app; it opens the item page directly.")}</p>}
    </div>
  );
}
