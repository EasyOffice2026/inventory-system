import jsQR from "jsqr";
import { Camera, Search } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, type Item } from "../api";
import { useSession } from "../session";
import { ErrorText, PageHeader } from "../ui";

function codeFrom(text: string) {
  const m = text.match(/\/i\/([A-Za-z0-9-]+)/);
  return (m ? m[1] : text).trim().toUpperCase();
}

export default function Scan() {
  const { t } = useSession();
  const navigate = useNavigate();
  const videoRef = useRef<HTMLVideoElement>(null);
  const [scanning, setScanning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [manual, setManual] = useState("");

  const go = async (raw: string) => {
    const code = codeFrom(raw);
    if (!code) return;
    try {
      const item = await api.get<Item>(`/api/items/by-code/${encodeURIComponent(code)}`);
      navigate(`/items/${item.id}`);
    } catch {
      setError(`${t("Item not found")}: ${code}`);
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
    navigator.mediaDevices?.getUserMedia({ video: { facingMode: "environment" } })
      .then((s) => {
        stream = s;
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

  return (
    <div className="mx-auto max-w-md">
      <PageHeader title={t("Scan item")} />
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
      <p className="mt-3 text-center text-xs text-gray-500">{t("You can also scan labels with the phone camera app; it opens the item page directly.")}</p>
    </div>
  );
}
