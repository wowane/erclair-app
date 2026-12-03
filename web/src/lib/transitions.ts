/** Direction of a route change, set on a `<Link>` (`transitionTypes`) or inside a `startTransition`.
 *  `go-next` slides the page towards the left (next tab, deeper), `go-prev` towards the right
 *  (previous tab, back). A navigation without a type (refresh, browser back, live updates) does not animate. */
export const GO_NEXT = "go-next";
export const GO_PREV = "go-prev";
