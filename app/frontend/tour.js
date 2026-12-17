// First-time walkthrough: the page goes dark except the one control a step is about, with a short bubble next to it
// ("what this button is for"), Next / Back / Skip; a one-step tour shows only "Got it". A tester found the first use
// hard and a guide card annoying.
// steps: [{sel, key, before?}]; ui(): {text(key), next, back, skip, done} in the current language; onEnd() when it closes.
// before(): runs first (e.g. opens another page of the app), so one walkthrough can go through Today, the whole-day
// clock and the Family page. A step whose control isn't on screen is skipped.
(function () {
  "use strict";

  let tour = null;
  const reduced = () => window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
  const visible = (node) => node && !node.closest("[hidden]") && node.getClientRects().length > 0;

  function button(label, className, onclick) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = className;
    b.textContent = label;
    b.addEventListener("click", onclick);
    return b;
  }

  function place() {
    if (!tour || !tour.target) return;
    const rect = tour.target.getBoundingClientRect();
    const tip = tour.tip;
    const gap = 14;
    const width = tip.offsetWidth;
    const height = tip.offsetHeight;
    const below = rect.bottom + gap + height <= window.innerHeight || rect.top - gap - height < 0;
    let top = below ? rect.bottom + gap : rect.top - gap - height;
    top = Math.max(8, Math.min(top, window.innerHeight - height - 8));   // always on screen
    let left = rect.left + Math.min(24, rect.width / 4);
    left = Math.max(10, Math.min(left, document.documentElement.clientWidth - width - 10));
    tip.style.top = `${top}px`;
    tip.style.left = `${left}px`;
  }

  function show(i, dir = 1) {
    const ui = tour.ui();
    if (tour.target) tour.target.classList.remove("tour-target");
    tour.target = null;
    const step = tour.steps[i];
    if (step.before) step.before();
    const target = document.querySelector(step.sel);
    if (!visible(target)) {          // not there (e.g. no medicine at a fixed time): go on in the same direction
      const j = i + dir;
      if (j >= 0 && j < tour.steps.length) show(j, dir); else end(true);
      return;
    }
    tour.i = i;
    tour.target = target;
    tour.target.classList.add("tour-target");
    tour.target.scrollIntoView({ block: "center", behavior: reduced() ? "auto" : "smooth" });

    const last = i === tour.steps.length - 1;
    const text = document.createElement("p");
    text.id = "tourText";
    text.textContent = ui.text(step.key);
    const row = document.createElement("div");
    row.className = "tour-row";
    const right = document.createElement("div");
    // One step (what opens by itself): one sentence and one "Got it". Alvin's aunt, 15 Dec: Next / Back / Skip under
    // "check each medicine" left her unsure whether to skip and check, or check and then go next.
    const single = tour.steps.length === 1;
    if (!single) row.append(button(ui.skip, "tour-skip", () => end(true)));
    else row.append(document.createElement("span"));
    if (i > 0) right.append(button(ui.back, "tour-back", () => show(i - 1, -1)));
    const next = button(last ? ui.done : ui.next, "tour-next", () => (last ? end(true) : show(i + 1, 1)));
    right.append(next);
    row.append(right);
    if (single) {
      tour.tip.replaceChildren(text, row);
    } else {
      const count = document.createElement("div");
      count.className = "tour-count";
      count.textContent = `${i + 1} / ${tour.steps.length}`;
      tour.tip.replaceChildren(count, text, row);
    }
    tour.tip.setAttribute("aria-labelledby", "tourText");
    place();
    // Place again once the smooth scroll has finished.
    clearTimeout(tour.timer);
    tour.timer = setTimeout(place, reduced() ? 0 : 420);
    next.focus({ preventScroll: true });
  }

  function run(steps, ui, onEnd) {
    end(false);
    // A walkthrough that opens other pages (a step with before()) is checked step by step in show(); a one-page
    // walkthrough drops the controls that aren't on screen now.
    const shown = steps.some((s) => s.before) ? steps : steps.filter((s) => visible(document.querySelector(s.sel)));
    if (!shown.length) {
      if (onEnd) onEnd();
      return;
    }
    const backdrop = document.createElement("div");
    backdrop.className = "tour-backdrop";
    const tip = document.createElement("div");
    tip.className = "tour-tip";
    tip.setAttribute("role", "dialog");
    document.body.append(backdrop, tip);
    tour = { steps: shown, ui, onEnd, i: 0, target: null, backdrop, tip, timer: null };
    tour.onKey = (event) => { if (event.key === "Escape") end(true); };
    tour.onMove = () => place();
    document.addEventListener("keydown", tour.onKey);
    window.addEventListener("resize", tour.onMove);
    window.addEventListener("scroll", tour.onMove, { passive: true });
    show(0);
  }

  // finished = true: Skip, Got it, Escape, or the person used the control (the tour is not shown again).
  function end(finished) {
    if (!tour) return;
    const { onEnd, target, backdrop, tip, timer } = tour;
    clearTimeout(timer);
    if (target) target.classList.remove("tour-target");
    backdrop.remove();
    tip.remove();
    document.removeEventListener("keydown", tour.onKey);
    window.removeEventListener("resize", tour.onMove);
    window.removeEventListener("scroll", tour.onMove);
    tour = null;
    if (finished && onEnd) onEnd();
  }

  // The language changed while the tour was open: show the same step in the new language.
  function refresh() { if (tour) show(tour.i); }

  window.JamTour = { run, end, refresh, active: () => !!tour };
})();
