"use strict";

(function () {
  const script = document.currentScript;
  const searchUrl = new URL("search.json", script.src);

  function normalize(text) {
    return text.normalize("NFKD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
  }

  function start() {
    const form = document.querySelector("form.search");
    const input = document.getElementById("q");
    const results = document.getElementById("results");
    const status = document.getElementById("status");
    if (!form || !input || !results || !status) {
      return;
    }

    const params = new URLSearchParams(location.search);
    const fixed = form.querySelector('input[name="filter"]');
    const chips = document.querySelectorAll("a.chip[data-filter]");
    const labels = new Map(Array.from(chips, (chip) => [chip.dataset.filter, chip.textContent]));
    const requested = params.get("filter") || params.get("scheme");
    const filter = fixed ? fixed.value : labels.has(requested) ? requested : "";
    const cards = Array.from(results.querySelectorAll("li[data-id]"));
    const cardLabels = new Map(cards.map((card) => [card.dataset.id, (card.dataset.filters || "").split(" ").map((key) => labels.get(key))]));
    let haystacks = null;

    if (!fixed && filter) {
      document.querySelectorAll('a.chip[aria-current="page"]').forEach((chip) => chip.removeAttribute("aria-current"));
      chips.forEach((chip) => {
        if (chip.dataset.filter === filter) {
          chip.setAttribute("aria-current", "page");
        }
      });
    }

    function remember(query) {
      const next = new URLSearchParams();
      if (query) {
        next.set("q", query);
      }
      if (!fixed && filter) {
        next.set("filter", filter);
      }
      const search = next.toString();
      history.replaceState(null, "", search ? "?" + search : location.pathname);
    }

    function apply() {
      const query = input.value.trim();
      const terms = normalize(query).split(/\s+/).filter(Boolean);
      let shown = 0;
      for (const card of cards) {
        const haystack = haystacks.get(card.dataset.id) || "";
        const visible = (!filter || (card.dataset.filters || "").split(" ").includes(filter)) && terms.every((term) => haystack.includes(term));
        card.hidden = !visible;
        shown += visible ? 1 : 0;
      }
      const scope = filter && !fixed ? " in " + labels.get(filter) : "";
      if (!query && !scope) {
        status.textContent = "";
      } else if (shown === 0) {
        status.textContent = "Nothing matches" + (query ? " \u201c" + query + "\u201d" : "") + scope + ".";
      } else {
        status.textContent = shown + (shown === 1 ? " result" : " results") + scope + ".";
      }
      remember(query);
    }

    fetch(searchUrl, { credentials: "omit" })
      .then((response) => (response.ok ? response.json() : Promise.reject(new Error(response.statusText))))
      .then((entries) => {
        haystacks = new Map(
          entries.map((entry) => [
            entry.id,
            normalize([entry.name, entry.description, entry.author, entry.type, entry.scheme, entry.kind, entry.effect, ...(entry.layers || []), ...(cardLabels.get(entry.id) || [])].filter(Boolean).join(" ")),
          ])
        );
        if (!input.value) {
          input.value = params.get("q") || "";
        }
        input.addEventListener("input", apply);
        form.addEventListener("submit", (event) => {
          event.preventDefault();
          apply();
        });
        document.addEventListener("keydown", (event) => {
          const target = event.target;
          const typing = target instanceof HTMLInputElement || target instanceof HTMLTextAreaElement || target.isContentEditable;
          if (event.key === "/" && !typing && !event.metaKey && !event.ctrlKey && !event.altKey) {
            event.preventDefault();
            input.focus();
          }
        });
        apply();
      })
      .catch(() => {
        status.textContent = "Search is unavailable right now. Everything is listed below.";
        form.addEventListener("submit", (event) => event.preventDefault());
      });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start);
  } else {
    start();
  }
})();
