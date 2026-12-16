/* Rolling-digit counter, ported from React Bits CountUp (reactbits.dev, MIT) to plain JS.
   Each digit rolls up a 0-9 column with a light spring when the number scrolls into view.
   Markup: <span data-count>4,423</span>. Without JS, or with reduced motion, the plain text stays. */
(() => {
  const nodes = document.querySelectorAll("[data-count]");
  if (!nodes.length || matchMedia("(prefers-reduced-motion: reduce)").matches || !("IntersectionObserver" in window)) return;

  // React Bits' spring easing (6% overshoot), sampled into a CSS linear() curve for the compositor.
  const spring = (() => {
    const log = Math.log(0.06), zeta = -log / Math.sqrt(Math.PI * Math.PI + log * log);
    const damped = Math.PI / 0.52, natural = damped / Math.sqrt(1 - zeta * zeta);
    const raw = t => 1 - Math.exp(-zeta * natural * t) * (Math.cos(damped * t) + (zeta * natural / damped) * Math.sin(damped * t));
    const residual = 1 - raw(1);
    return t => (t >= 1 ? 1 : raw(t) + residual * t * t * t);
  })();
  const stops = Array.from({ length: 41 }, (_, i) => spring(i / 40).toFixed(4)).join(", ");
  const easing = CSS.supports("transition-timing-function", `linear(${stops})`) ? `linear(${stops})` : "cubic-bezier(0.33, 1, 0.68, 1)";

  const build = el => {
    const text = el.textContent;
    el.setAttribute("aria-label", text);
    el.textContent = "";
    const cols = [];
    for (const ch of text) {
      if (!/\d/.test(ch)) { const s = document.createElement("span"); s.textContent = ch; s.setAttribute("aria-hidden", "true"); el.append(s); continue; }
      const slot = document.createElement("span");
      slot.className = "count__slot";
      slot.setAttribute("aria-hidden", "true");
      const col = document.createElement("span");
      col.className = "count__col";
      col.textContent = "01234567890123456789"; // two turns, so every digit travels at least ten places
      col.dataset.to = 10 + Number(ch);
      slot.append(col);
      el.append(slot);
      cols.push(col);
    }
    return cols;
  };

  const io = new IntersectionObserver(entries => {
    for (const e of entries) {
      if (!e.isIntersecting) continue;
      io.unobserve(e.target);
      e.target._cols.forEach((col, i) => col.animate(
        [{ transform: "translateY(0)" }, { transform: `translateY(${-col.dataset.to * 1.1}em)` }],
        { duration: 1400, delay: i * 70, easing, fill: "forwards" }
      ));
    }
  }, { threshold: 0.6 });

  nodes.forEach(el => { el._cols = build(el); io.observe(el); });
})();
