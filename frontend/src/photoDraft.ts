import { api, type Item, type Photo } from "./api";

export interface PhotoEntry { key: string; url: string; photo?: Photo; file?: File }
export interface PhotoDraft { entries: PhotoEntry[]; mainKey?: string; removed: number[] }

export function initialDraft(item?: Item): PhotoDraft {
  const entries = (item?.photos ?? []).map((p) => ({ key: `p${p.id}`, url: p.thumb_url, photo: p }));
  return { entries, mainKey: entries.find((e) => e.photo?.is_primary)?.key ?? entries[0]?.key, removed: [] };
}

/** Applies photo changes after the item itself has been saved. */
export async function savePhotos(itemId: number, draft: PhotoDraft, original?: Item) {
  for (const id of draft.removed) await api.del(`/api/items/${itemId}/photos/${id}`);
  const ids: Record<string, number> = {};
  let known = new Set((original?.photos ?? []).map((p) => p.id));
  for (const e of draft.entries) {
    if (e.photo) { ids[e.key] = e.photo.id; continue; }
    const fd = new FormData();
    fd.set("file", e.file!, e.file!.name);
    const res = await api.form<Item>(`/api/items/${itemId}/photos`, fd);
    const added = res.photos.find((p) => !known.has(p.id));
    if (added) ids[e.key] = added.id;
    known = new Set(res.photos.map((p) => p.id));
  }
  const mainId = draft.mainKey ? ids[draft.mainKey] : undefined;
  const wasMain = original?.photos.find((p) => p.is_primary)?.id;
  if (mainId && (mainId !== wasMain || draft.removed.includes(wasMain))) {
    await api.post(`/api/items/${itemId}/photos/${mainId}/primary`);
  }
}
