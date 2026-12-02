import { Icon } from "@/components/ui/Icon";
import { perLocale, t } from "@/i18n";
import type { PublicPhoto } from "@/lib/api/types";
import { aperture, bytes, FORMAT_LABEL, focal, num, shutter } from "@/lib/format";

const takenFmt = perLocale((l) => new Intl.DateTimeFormat(l, { dateStyle: "long", timeStyle: "short" }));

/** Shot details: what the camera recorded (body, lens, exposure, capture time) and the file format.
 *  A plain list, rows the camera did not record are left out. Shared with guests too. */
export function PhotoInfo({ photo }: { photo: PublicPhoto }) {
  const settings: [string, string | null][] = [
    [t.viewer.camera, photo.camera],
    [t.viewer.lens, photo.lens],
    [t.viewer.focal, photo.focal_length ? focal(photo.focal_length) : null],
    [t.viewer.aperture, photo.aperture ? aperture(photo.aperture) : null],
    [t.viewer.shutter, photo.exposure_time ? shutter(photo.exposure_time) : null],
    [t.viewer.iso, photo.iso ? num(photo.iso) : null],
  ];
  const recorded = settings.filter((r): r is [string, string] => r[1] !== null);
  return (
    <aside className="viewer-info shot" aria-labelledby="shot-title">
      <header className="shot-head">
        <span className="shot-badge" aria-hidden="true">
          <Icon name="aperture" />
        </span>
        <h2 id="shot-title">{t.viewer.shot}</h2>
      </header>
      <dl className="shot-list" suppressHydrationWarning>
        {recorded.map(([k, v]) => (
          <div key={k}>
            <dt>{k}</dt>
            <dd>{v}</dd>
          </div>
        ))}
        <div>
          <dt>{t.viewer.takenAt}</dt>
          <dd>{photo.taken_at ? takenFmt().format(new Date(photo.taken_at)) : t.viewer.unknown}</dd>
        </div>
        <div>
          <dt>{t.viewer.format}</dt>
          <dd>
            {FORMAT_LABEL[photo.format]} <span className="shot-sub">· {bytes(photo.size_bytes)}</span>
          </dd>
        </div>
      </dl>
      {recorded.length === 0 && <p className="shot-note">{t.viewer.noExif}</p>}
    </aside>
  );
}
