/** A card's title and its one-line explanation. */
export function AuthHeading({ title, lede }: { title: string; lede: string }) {
  return (
    <div>
      <h1>{title}</h1>
      <p className="muted" style={{ marginTop: 6, fontSize: 15 }}>
        {lede}
      </p>
    </div>
  );
}
