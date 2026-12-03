import { useMemo } from "react";
import { qrPath } from "@/lib/qr";

/** A QR code drawn as one SVG path, in the current text colour on white. */
export function QrCode({ value, label }: { value: string; label: string }) {
  const { size, d } = useMemo(() => qrPath(value), [value]);
  return (
    <svg className="qr" viewBox={`0 0 ${size} ${size}`} shapeRendering="crispEdges" role="img" aria-label={label}>
      <rect width={size} height={size} fill="#fff" />
      <path d={d} fill="currentColor" />
    </svg>
  );
}
