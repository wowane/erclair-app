import { Icon } from "@/components/ui/Icon";
import { t } from "@/i18n";

/** The viewer's zoom pill: zoom out, the current level (a press fits the photo again), zoom in.
 *  `useZoom` writes the level, the disabled buttons and `data-loading` straight to the DOM. */
export function ZoomControls({
  ref,
  onIn,
  onOut,
  onReset,
}: {
  ref: React.Ref<HTMLDivElement>;
  onIn: () => void;
  onOut: () => void;
  onReset: () => void;
}) {
  return (
    <div ref={ref} className="viewer-zoom" role="group" aria-label={t.viewer.zoom}>
      <button type="button" className="viewer-btn" data-zoom-out disabled onClick={onOut} title={t.viewer.zoomOut}>
        <Icon name="minus" label={t.viewer.zoomOut} />
      </button>
      <button type="button" className="viewer-btn viewer-zoom-level" onClick={onReset} title={t.viewer.zoomReset}>
        <span data-zoom-level aria-live="polite">
          1×
        </span>
        <span className="sr-only">{t.viewer.zoomReset}</span>
      </button>
      <button type="button" className="viewer-btn" data-zoom-in onClick={onIn} title={t.viewer.zoomIn}>
        <Icon name="plus" label={t.viewer.zoomIn} />
      </button>
      <span className="spinner" role="img" aria-label={t.viewer.zoomLoading} />
    </div>
  );
}
