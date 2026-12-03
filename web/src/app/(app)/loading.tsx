import { PageTransition } from "@/components/ui/PageTransition";

/** Shown at once while a screen's data is fetched: the navigation never waits on the API to answer a tap. */
export default function Loading() {
  return (
    <PageTransition>
      <main className="page" aria-busy="true">
        <div className="skel" aria-hidden="true">
          <div className="skel-bar lg" />
          <div className="skel-bar sm" />
          <div className="skel-grid">
            {Array.from({ length: 6 }, (_, i) => (
              <div key={i} className="skel-tile" />
            ))}
          </div>
        </div>
      </main>
    </PageTransition>
  );
}
