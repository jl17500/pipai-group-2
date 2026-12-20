import { useEffect } from "react";

// Invitation secrets never appear in request URLs, outbound links or analytics.
export function invite() {
  const match = location.hash.match(/^#pilot=([A-Za-z0-9_-]{32,80})$/);
  return match?.[1];
}

let active = null;
// Regular accounts keep visibility in memory for this tab. Only a rated item's flags leave it.
let exposure = null;
const key = () =>
  Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, "0")).join("");

export function track(kind, id, category) {
  active?.send({ kind, id, category });
}

export function ratingContext(id, source, comparing) {
  if (active) return { source, seen: active.seen.has(id) };
  if (!comparing) return {};
  if (!exposure) return { source };
  return { source, seen: exposure.seen.has(id), reviewsSeen: exposure.reviews.has(id) };
}

export function useEmptySearch(query, category, noResults) {
  useEffect(() => {
    if (!noResults || query.trim().length < 2) return;
    const timer = setTimeout(() => track("empty_search", undefined, category), 1000);
    return () => clearTimeout(timer);
  }, [query, category, noResults]);
}

export function usePilot(tag, account) {
  useEffect(() => {
    if (!tag && !account) return;
    const seen = new Set(),
      reviews = new Set(),
      pending = [];
    let timer;
    function flush() {
      clearTimeout(timer);
      if (!pending.length) return;
      const body = JSON.stringify({ tag, events: pending.splice(0, 25) });
      const post = () =>
        fetch("/api/pilot/events", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body,
          keepalive: true,
        });
      // Retry an ambiguous failure once using the same server deduplication keys.
      post()
        .then(
          (r) => {
            if (r.status >= 500) return post();
          },
          () => post(),
        )
        .catch(() => {});
      if (pending.length) flush();
    }
    function send(row) {
      pending.push({ ...row, key: key() });
      if (pending.length === 25) flush();
      else if (pending.length === 1) timer = setTimeout(flush, 150);
    }
    if (tag) active = { seen, send };
    else exposure = { seen, reviews };
    const visible = new Set(),
      recorded = new WeakMap();
    function measure() {
      if (document.hidden) return;
      const modal = document.querySelector("dialog[open]");
      for (const el of visible) {
        if (!el.isConnected || (modal && !modal.contains(el))) continue;
        const { watch: kind, product: id, variant } = el.dataset;
        if (!kind || (tag && kind === "reviews_seen")) continue;
        if (!tag && !["impression", "score_seen", "reviews_seen"].includes(kind)) continue;
        const stamp = JSON.stringify([kind, id, variant]);
        if (recorded.get(el) === stamp) continue;
        const rect = el.getBoundingClientRect();
        const top = document.elementFromPoint(rect.left + rect.width / 2, rect.top + rect.height / 2);
        if (!top || !(el.contains(top) || top.contains(el))) continue;
        recorded.set(el, stamp);
        if (kind === "impression" || kind === "score_seen") seen.add(id);
        if (kind === "reviews_seen") reviews.add(id);
        if (tag) send({ kind, id });
      }
    }
    const observer = new IntersectionObserver(
      (entries) => {
        for (const e of entries) {
          if (e.intersectionRatio >= 0.5) visible.add(e.target);
          else visible.delete(e.target);
        }
        measure();
      },
      { threshold: [0.5, 1] },
    );
    const watched = new Set();
    function refresh() {
      for (const el of watched)
        if (!el.isConnected || !el.dataset.watch) {
          observer.unobserve(el);
          watched.delete(el);
          visible.delete(el);
        }
      for (const el of document.querySelectorAll("[data-watch]")) {
        if (!watched.has(el)) {
          observer.observe(el);
          watched.add(el);
        }
      }
      measure();
    }
    const changes = new MutationObserver(refresh);
    changes.observe(document.body, {
      childList: true,
      subtree: true,
      attributes: true,
      attributeFilter: ["open", "hidden", "data-watch", "data-product", "data-variant"],
    });
    function visibility() {
      if (document.hidden) flush();
      else measure();
    }
    refresh();
    // Recheck after sheet transitions and when sticky navigation moves.
    window.addEventListener("pagehide", flush);
    document.addEventListener("visibilitychange", visibility);
    document.addEventListener("transitionend", measure);
    document.addEventListener("animationend", measure);
    return () => {
      observer.disconnect();
      changes.disconnect();
      window.removeEventListener("pagehide", flush);
      document.removeEventListener("visibilitychange", visibility);
      document.removeEventListener("transitionend", measure);
      document.removeEventListener("animationend", measure);
      flush();
      active = exposure = null;
    };
  }, [tag, account]);
}
