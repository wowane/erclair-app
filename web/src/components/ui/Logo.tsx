/** The erclair website, linked by the signature at the foot of pages. */
export const SITE_URL = "https://erclair.io";

/** The lightning bolt in the lens, on the 40-unit grid of `LogoMark` (also drawn in the static icons and docs diagrams). */
export const BOLT_PATH = "M21.35 14.55 16.95 20.85h2.8l-1.1 4.6 4.4-6.3h-2.8z";
export const BOLT_OPACITY = ".85";

/** Symbol D: lens ring with a lightning bolt in its centre. Colors follow the surface it sits on (`--logo-*` on coloured bars). */
export function LogoMark({
  size = 32,
  ring = "var(--logo-ring, var(--brand))",
  dot = "var(--logo-dot, var(--wm-acc))",
  bolt = "var(--logo-bolt, var(--surface))",
}: {
  size?: number;
  ring?: string;
  dot?: string;
  bolt?: string;
}) {
  return (
    <svg width={size} height={size} viewBox="0 0 40 40" aria-hidden="true">
      <circle cx="20" cy="20" r="18.6" fill="none" strokeWidth="1" stroke={dot} opacity=".5" />
      <circle cx="20" cy="20" r="14.5" fill="none" strokeWidth="4" stroke={ring} />
      <circle cx="20" cy="20" r="7.2" fill={dot} />
      <path d={BOLT_PATH} fill={bolt} opacity={BOLT_OPACITY} />
    </svg>
  );
}

export function Wordmark({ href, className }: { href?: string; className?: string }) {
  const inner = (
    <span>
      er<span className="acc">clair</span>
    </span>
  );
  return href ? (
    <a href={href} className={`wordmark ${className ?? ""}`} aria-label="erclair home">
      {inner}
    </a>
  ) : (
    <span className={`wordmark ${className ?? ""}`}>{inner}</span>
  );
}
