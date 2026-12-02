"use client";

import { useCallback, useEffect, useState } from "react";

import { t } from "@/i18n";
import type { Photo } from "@/lib/api/types";
import { blurhashUrl } from "@/lib/blurhash";
import { FORMAT_LABEL } from "@/lib/format";

/** The photo's blurhash as a CSS background, decoded after hydration (needs a canvas). */
export function useBlur(photo: { blurhash: string | null }): string | undefined {
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => setUrl(blurhashUrl(photo.blurhash)), [photo.blurhash]);
  return url ? `url(${url})` : undefined;
}

/** Fade-in state for an `<img>`: true once decoded. Covers images already in the cache before
 *  hydration, whose `load` event React never sees. Spread `bind` on the `<img>`, add `loaded` as a class. */
export function useImgLoaded() {
  const [loaded, setLoaded] = useState(false);
  const ref = useCallback((img: HTMLImageElement | null) => {
    if (img?.complete && img.naturalWidth > 0) setLoaded(true);
  }, []);
  return { loaded, bind: { ref, onLoad: () => setLoaded(true) } };
}

/** Gallery thumbnail built by the worker (JPEG and RAW), blurhash first, or a format placeholder. */
export function PhotoImage({ photo }: { photo: Photo }) {
  const [broken, setBroken] = useState(false);
  const { loaded, bind } = useImgLoaded();
  const blur = useBlur(photo);
  if (!photo.has_thumb || broken)
    return (
      <div className="placeholder" aria-hidden="true">
        {FORMAT_LABEL[photo.format]}
        <small>
          {photo.status === "processing" && <span className="spinner" />}
          {photo.status === "processing" ? t.photos.previewProcessing : t.photos.previewNone}
        </small>
      </div>
    );
  return (
    <span className="ph-blur" style={{ backgroundImage: blur }}>
      <img
        src={`/api/photos/${photo.id}/thumb`}
        alt={photo.name}
        loading="lazy"
        decoding="async"
        className={loaded ? "loaded" : undefined}
        {...bind}
        onError={() => setBroken(true)}
      />
    </span>
  );
}
