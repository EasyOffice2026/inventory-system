import { Camera, ImageUp } from "lucide-react";
import { useRef, useState } from "react";
import { PHOTO_ACCEPT, photoProblem } from "../photos";
import { useSession } from "../session";
import CameraCapture from "./CameraCapture";

/** "Take photo" + "Upload image". Calls onAdd with raw images that passed the type / 10 MB checks. */
export default function PhotoButtons({ room, onAdd, onError, multiple = true, guide, compact }: {
  room: number; onAdd: (photos: Blob[]) => void; onError: (msg: string | null) => void;
  multiple?: boolean; guide?: boolean; compact?: boolean;
}) {
  const { t } = useSession();
  const fileRef = useRef<HTMLInputElement>(null);
  const [camera, setCamera] = useState(false);
  const pick = (files: FileList | null) => {
    if (!files?.length) return;
    const all = Array.from(files);
    const bad = all.map(photoProblem).find(Boolean);
    const ok = all.filter((f) => !photoProblem(f));
    const extra = Math.max(0, ok.length - room);
    onError(bad ? t(bad) : extra ? t("Only 4 photos per item. Photos not added: {n}.", { n: extra }) : null);
    if (ok.length && room > 0) onAdd(ok.slice(0, room));
  };
  const cls = `btn-secondary ${compact ? "" : "flex-1"}`;
  return (
    <>
      <div className="flex flex-wrap gap-2">
        <button type="button" className={cls} disabled={room <= 0} onClick={() => setCamera(true)}><Camera size={18} />{t("Take photo")}</button>
        <button type="button" className={cls} disabled={room <= 0} onClick={() => fileRef.current?.click()}><ImageUp size={18} />{t("Upload image")}</button>
      </div>
      <input ref={fileRef} type="file" accept={PHOTO_ACCEPT} multiple={multiple} hidden
        onChange={(e) => { pick(e.target.files); e.target.value = ""; }} />
      {camera && <CameraCapture title={t("Take photo")} guide={guide} onClose={() => setCamera(false)}
        onUse={(b) => { setCamera(false); onError(null); onAdd([b]); }} />}
    </>
  );
}
