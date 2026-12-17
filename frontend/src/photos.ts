export const MAX_PHOTOS = 4;
export const MAX_PHOTO_BYTES = 10 * 1024 * 1024;
export const PHOTO_ACCEPT = "image/jpeg,image/png,image/webp,image/heic,image/heif,.jpg,.jpeg,.png,.webp,.heic,.heif";
const ALLOWED = /\.(jpe?g|png|webp|heic|heif)$/i;

export function photoProblem(f: File): string | null {
  if (!(ALLOWED.test(f.name) || /^image\/(jpeg|png|webp|heic|heif)$/.test(f.type))) return "Only JPG, PNG, HEIC or WebP images can be added";
  if (f.size > MAX_PHOTO_BYTES) return "Image is larger than 10 MB";
  return null;
}

async function decode(blob: Blob): Promise<CanvasImageSource & { width: number; height: number }> {
  if ("createImageBitmap" in window) {
    try { return await createImageBitmap(blob, { imageOrientation: "from-image" }); } catch { /* fall back to <img> */ }
  }
  const url = URL.createObjectURL(blob);
  try {
    const img = new Image();
    img.src = url;
    await img.decode();
    return img;
  } finally {
    URL.revokeObjectURL(url);
  }
}

function toBlob(canvas: HTMLCanvasElement, type: string, quality: number) {
  return new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, type, quality));
}

/** Shrinks the longest side to `maxSide` and re-encodes as WebP (JPEG where WebP encoding is unsupported). */
export async function compressImage(blob: Blob, maxSide = 1600, quality = 0.85): Promise<File> {
  let src;
  try { src = await decode(blob); } catch {
    // e.g. HEIC on Android Chrome: the server converts it instead.
    return blob instanceof File ? blob : new File([blob], "photo.jpg", { type: blob.type || "image/jpeg" });
  }
  const scale = Math.min(1, maxSide / Math.max(src.width, src.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(src.width * scale);
  canvas.height = Math.round(src.height * scale);
  canvas.getContext("2d")!.drawImage(src, 0, 0, canvas.width, canvas.height);
  if ("close" in src && typeof src.close === "function") src.close();
  let out = await toBlob(canvas, "image/webp", quality);
  if (!out || out.type !== "image/webp") out = await toBlob(canvas, "image/jpeg", quality);
  if (!out) throw new Error("File is not a supported image");
  return new File([out], out.type === "image/webp" ? "photo.webp" : "photo.jpg", { type: out.type });
}
