import { api } from "./api";
import type { Attachment } from "./types";

export const MAX_UPLOAD_BYTES = 4 * 1024 * 1024;
export const ACCEPT_IMAGES = "image/png,image/jpeg,image/webp";
export const ACCEPT_FILES =
  "image/png,image/jpeg,image/webp,application/pdf,text/plain,text/markdown,text/csv,.md,.csv,.txt,.docx,.xlsx,.pptx";

/**
 * Shrink a photo to at most ``maxSide`` pixels and re-encode it. Re-encoding
 * drops the photo's metadata (location, camera), and phone photos become
 * small enough to upload on a slow connection. Falls back to the original
 * file when the browser cannot decode it.
 */
export async function prepareImage(file: File, maxSide = 1600): Promise<File> {
  if (!file.type.startsWith("image/") || typeof createImageBitmap !== "function") return file;
  try {
    const bitmap = await createImageBitmap(file);
    const scale = Math.min(1, maxSide / Math.max(bitmap.width, bitmap.height));
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(bitmap.width * scale);
    canvas.height = Math.round(bitmap.height * scale);
    const context = canvas.getContext("2d");
    if (!context) return file;
    context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    bitmap.close?.();
    const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.86));
    if (!blob) return file;
    const name = file.name.replace(/\.[^.]+$/, "") + ".jpg";
    return new File([blob], name, { type: "image/jpeg" });
  } catch {
    return file;
  }
}

export function formatBytes(bytes: number) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

/** Upload one file; images are prepared first. Throws ApiError with a clear message. */
export async function uploadFile(file: File, options: { image?: boolean } = {}): Promise<Attachment> {
  const ready = options.image || file.type.startsWith("image/") ? await prepareImage(file) : file;
  if (ready.size > MAX_UPLOAD_BYTES) {
    throw new Error(`This file is ${formatBytes(ready.size)}. Files can be up to 4 MB.`);
  }
  const form = new FormData();
  form.append("file", ready, ready.name);
  return api<Attachment>("/attachments", { method: "POST", body: form });
}
