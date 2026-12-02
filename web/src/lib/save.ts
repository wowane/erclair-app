/** Saving photos to the phone's gallery: the Web Share API hands real files to the share sheet
 *  ("Save N Images" on iOS, the gallery on Android). Files come from `/original`, the stored
 *  file itself (never a thumbnail), streamed by the API so the browser may read it. */

/** Files per share sheet: a phone's memory holds a few dozen full-size JPEGs, not hundreds. */
export const SAVE_BATCH = 20;

/** `url` is where the stored file streams from (the photographer's own by default; a shared album passes its own). */
export type SavablePhoto = { id: string; name: string; format: string; url?: string };

/** The gallery only takes images it can display: RAW stays on erclair (download it instead). */
export const savable = (p: { format: string }) => p.format === "jpeg";

/** A phone or tablet (touch first) whose share sheet takes files. Computers also expose
 *  `navigator.share` (macOS), but "Save to Photos" makes no sense there: they get plain downloads. */
export function canSaveToGallery(): boolean {
  if (
    typeof navigator === "undefined" ||
    typeof navigator.canShare !== "function" ||
    typeof navigator.share !== "function"
  )
    return false;
  return (
    window.matchMedia("(pointer: coarse)").matches &&
    navigator.canShare({ files: [new File([""], "x.jpg", { type: "image/jpeg" })] })
  );
}

export async function fetchOriginal(photo: SavablePhoto): Promise<File> {
  const res = await fetch(photo.url ?? `/api/photos/${photo.id}/original`, { credentials: "same-origin" });
  if (!res.ok) throw new Error(`original ${photo.id}: ${res.status}`);
  return new File([await res.blob()], photo.name, { type: "image/jpeg" });
}

/** Plain downloads, one after the other (computers, any format: RAW included). */
export async function downloadAll(photos: { id: string; name: string }[]): Promise<void> {
  for (const p of photos) {
    const a = document.createElement("a");
    a.href = `/api/photos/${p.id}/file?download=1`;
    a.download = p.name;
    document.body.appendChild(a);
    a.click();
    a.remove();
    await new Promise((r) => setTimeout(r, 400)); // browsers drop downloads fired in the same tick
  }
}
