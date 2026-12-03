"use client";

import { usePathname } from "next/navigation";
import { useEffect, useRef } from "react";

import { isMarkup, isTracked } from "@/lib/analytics";

/** Script elements for the admin's snippet. Ones parsed from HTML never run: each is rebuilt. */
function scriptsOf(snippet: string): HTMLScriptElement[] {
  const bare = () => {
    const script = document.createElement("script");
    script.textContent = snippet;
    return [script];
  };
  if (!isMarkup(snippet)) return bare();
  const template = document.createElement("template");
  template.innerHTML = snippet;
  return Array.from(template.content.querySelectorAll("script"), (source) => {
    const script = document.createElement("script");
    for (const { name, value } of source.attributes) script.setAttribute(name, value);
    script.async = source.hasAttribute("async"); // otherwise external scripts keep their order
    script.textContent = source.textContent;
    return script;
  });
}

/** Runs the instance's tracking code once per page load, on the first tracked page. Navigation inside the app
 *  is left to the tracker (they follow the history API). */
export function Analytics({ snippet }: { snippet: string }) {
  const pathname = usePathname();
  const loaded = useRef(false);

  useEffect(() => {
    if (loaded.current || !snippet || !isTracked(pathname)) return;
    loaded.current = true;
    document.body.append(...scriptsOf(snippet));
  }, [snippet, pathname]);

  return null;
}
