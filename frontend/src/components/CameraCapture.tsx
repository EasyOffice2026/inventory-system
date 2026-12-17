import { Camera, Check, RotateCcw, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { PHOTO_ACCEPT, photoProblem } from "../photos";
import { useSession } from "../session";

/** Full-screen live camera (rear camera on phones, webcam on desktop) with Retake / Use photo. */
export default function CameraCapture({ title, onUse, onClose, guide }: {
  title: string; onUse: (photo: Blob) => void; onClose: () => void; guide?: boolean;
}) {
  const { t } = useSession();
  const videoRef = useRef<HTMLVideoElement>(null);
  const fallbackRef = useRef<HTMLInputElement>(null);
  const [shot, setShot] = useState<{ blob: Blob; url: string } | null>(null);
  const [cameraError, setError] = useState<string | null>(null);
  const [ready, setReady] = useState(false);
  const [fileError, setFileError] = useState<string | null>(null);
  const unsupportedMsg = typeof navigator.mediaDevices?.getUserMedia === "function" ? null
    : window.isSecureContext ? "Camera is not available on this device." : "The camera needs a secure (https) connection.";
  const error = cameraError ?? unsupportedMsg;

  useEffect(() => {
    if (shot || unsupportedMsg) return;
    let stream: MediaStream | null = null;
    let cancelled = false;
    navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: "environment" }, width: { ideal: 1920 }, height: { ideal: 1920 } }, audio: false })
      .then((s) => {
        if (cancelled) { s.getTracks().forEach((tr) => tr.stop()); return; }
        stream = s;
        if (videoRef.current) {
          videoRef.current.srcObject = s;
          void videoRef.current.play();
        }
      })
      .catch(() => setError("Camera permission was refused or no camera was found."));
    return () => {
      cancelled = true;
      setReady(false);
      stream?.getTracks().forEach((tr) => tr.stop());
    };
  }, [shot, unsupportedMsg]);

  useEffect(() => () => { if (shot) URL.revokeObjectURL(shot.url); }, [shot]);

  const capture = () => {
    const v = videoRef.current;
    if (!v || !v.videoWidth) return;
    const canvas = document.createElement("canvas");
    canvas.width = v.videoWidth;
    canvas.height = v.videoHeight;
    canvas.getContext("2d")!.drawImage(v, 0, 0);
    canvas.toBlob((b) => b && setShot({ blob: b, url: URL.createObjectURL(b) }), "image/jpeg", 0.92);
  };

  return (
    <div className="fixed inset-0 z-[60] flex flex-col bg-black text-white" role="dialog" aria-label={title}>
      <div className="flex items-center justify-between px-4 py-3 pt-[max(0.75rem,env(safe-area-inset-top))]">
        <span className="text-sm font-semibold">{title}</span>
        <button type="button" className="flex h-11 w-11 items-center justify-center rounded-full hover:bg-white/10" onClick={onClose} aria-label={t("Close")}><X size={22} /></button>
      </div>
      <div className="relative flex-1 overflow-hidden">
        {shot ? <img src={shot.url} alt="" className="h-full w-full object-contain" />
          : <video ref={videoRef} playsInline muted autoPlay onLoadedData={() => setReady(true)} className="h-full w-full object-cover" />}
        {guide && !shot && !error && (
          <>
            <div className="pointer-events-none absolute left-1/2 top-1/2 aspect-square w-[70%] max-w-sm -translate-x-1/2 -translate-y-1/2 rounded-3xl border-4 border-dashed border-white/80" />
            <div className="pointer-events-none absolute inset-x-4 top-3 rounded-lg bg-black/60 px-3 py-2 text-center text-xs">
              {t("Plain background · good light · item centred in the frame")}
            </div>
          </>
        )}
        {error && !shot && (
          <div className="absolute inset-0 flex flex-col items-center justify-center gap-4 p-6 text-center">
            <p className="text-sm text-white/80">{t(error)}</p>
            <button type="button" className="btn-primary" onClick={() => fallbackRef.current?.click()}><Camera size={18} />{t("Open phone camera")}</button>
            <input ref={fallbackRef} type="file" accept={PHOTO_ACCEPT} capture="environment" hidden
              onChange={(e) => {
                const f = e.target.files?.[0]; e.target.value = "";
                if (!f) return;
                const problem = photoProblem(f);
                setFileError(problem);
                if (!problem) onUse(f);
              }} />
            {fileError && <p className="text-sm text-red-300">{t(fileError)}</p>}
          </div>
        )}
      </div>
      <div className="flex items-center justify-center gap-4 px-4 py-5 pb-[max(1.25rem,env(safe-area-inset-bottom))]">
        {shot ? (
          <>
            <button type="button" className="btn-secondary min-w-32" onClick={() => setShot(null)}><RotateCcw size={18} />{t("Retake")}</button>
            <button type="button" className="btn-primary min-w-32" onClick={() => onUse(shot.blob)}><Check size={18} />{t("Use photo")}</button>
          </>
        ) : !error && (
          <button type="button" className="h-18 w-18 rounded-full border-4 border-white bg-white/20 disabled:opacity-40" style={{ width: 72, height: 72 }}
            disabled={!ready} onClick={capture} aria-label={t("Take photo")} />
        )}
      </div>
    </div>
  );
}
