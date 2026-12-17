import { ImageIcon, Star, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { compressImage, MAX_PHOTOS } from "../photos";
import type { PhotoDraft, PhotoEntry } from "../photoDraft";
import { useSession } from "../session";
import { ErrorText } from "../ui";
import PhotoButtons from "./PhotoButtons";

export default function PhotoEditor({ draft, onChange, onBusy }: {
  draft: PhotoDraft; onChange: (d: PhotoDraft) => void; onBusy?: (busy: boolean) => void;
}) {
  const { t } = useSession();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => () => draft.entries.forEach((e) => e.file && URL.revokeObjectURL(e.url)),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    []);

  const add = async (blobs: Blob[]) => {
    setBusy(true);
    onBusy?.(true);
    try {
      const files = await Promise.all(blobs.map((b) => compressImage(b)));
      const entries = [...draft.entries, ...files.map((f, i) => ({ key: `n${Date.now()}-${i}`, url: URL.createObjectURL(f), file: f }))]
        .slice(0, MAX_PHOTOS);
      onChange({ ...draft, entries, mainKey: draft.mainKey ?? entries[0]?.key });
    } catch (e) {
      setError(t((e as Error).message));
    } finally {
      setBusy(false);
      onBusy?.(false);
    }
  };
  const remove = (e: PhotoEntry) => {
    const entries = draft.entries.filter((x) => x.key !== e.key);
    if (e.file) URL.revokeObjectURL(e.url);
    onChange({
      entries, removed: e.photo ? [...draft.removed, e.photo.id] : draft.removed,
      mainKey: draft.mainKey === e.key ? entries[0]?.key : draft.mainKey,
    });
  };

  return (
    <div>
      <span className="label">{t("Photos")} ({draft.entries.length}/{MAX_PHOTOS})</span>
      {draft.entries.length > 0 && (
        <div className="mb-2 grid grid-cols-2 gap-2 sm:grid-cols-4">
          {draft.entries.map((e) => (
            <div key={e.key} className={`overflow-hidden rounded-lg border ${draft.mainKey === e.key ? "border-brand-500 ring-2 ring-brand-200" : "border-gray-200"}`}>
              <div className="relative aspect-square bg-gray-100">
                <div className="absolute inset-0 flex flex-col items-center justify-center gap-1 p-2 text-center text-xs text-gray-500">
                  <ImageIcon size={24} />
                  <span className="line-clamp-2 break-all">{e.file?.name ?? ""}</span>
                  <span className="text-[10px] text-gray-400">{t("Preview after saving")}</span>
                </div>
                <img src={e.url} alt="" className="relative h-full w-full object-cover"
                  onError={(ev) => { ev.currentTarget.style.visibility = "hidden"; }} />
                {draft.mainKey === e.key && <span className="absolute top-1 start-1 rounded bg-brand-600 px-1.5 py-0.5 text-[10px] font-medium text-white">{t("Main photo")}</span>}
              </div>
              <div className="flex border-t border-gray-100">
                <button type="button" className="flex h-11 flex-1 items-center justify-center text-amber-500 disabled:text-gray-300"
                  disabled={draft.mainKey === e.key} onClick={() => onChange({ ...draft, mainKey: e.key })}
                  aria-label={t("Make main photo")} title={t("Make main photo")}><Star size={18} className={draft.mainKey === e.key ? "fill-amber-400" : ""} /></button>
                <button type="button" className="flex h-11 flex-1 items-center justify-center border-s border-gray-100 text-red-600"
                  onClick={() => remove(e)} aria-label={t("Delete photo")} title={t("Delete photo")}><Trash2 size={18} /></button>
              </div>
            </div>
          ))}
        </div>
      )}
      {draft.entries.length < MAX_PHOTOS && <PhotoButtons room={MAX_PHOTOS - draft.entries.length} onAdd={add} onError={setError} />}
      {busy && <p className="mt-2 text-xs text-gray-500">{t("Preparing photo…")}</p>}
      <p className="mt-1 text-xs text-gray-400">{t("JPG, PNG, HEIC or WebP, up to 10 MB. Up to 4 photos.")}</p>
      <ErrorText error={error} />
    </div>
  );
}
