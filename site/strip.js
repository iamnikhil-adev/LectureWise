// Draws the 248-minute lecture strip into every [data-strip] element, from window.MINUTES (site/minutes.js).
(function () {
  const D = window.MINUTES;
  if (!D) return;
  const NS = "http://www.w3.org/2000/svg";
  const W = 3, GAP = 1, LGAP = 10, H = 132, MAXWPM = 230;
  const SCREEN = { s: "slide", c: "code", p: "speaker", o: "other" };

  document.querySelectorAll("[data-strip]").forEach((host) => {
    let x = 0, prev = null;
    const svg = document.createElementNS(NS, "svg");
    const marks = [];
    const only = Number(host.dataset.lecture) || null;  // data-lecture="12" draws one lecture
    D.rows.filter((r) => !only || r[0] === only).forEach((r) => {
      if (prev !== null && r[0] !== prev) x += LGAP;
      prev = r[0];
      const h = 14 + Math.min(r[3], MAXWPM) / MAXWPM * (H - 14);
      const rect = document.createElementNS(NS, "rect");
      rect.setAttribute("x", x);
      rect.setAttribute("y", H - h);
      rect.setAttribute("width", W);
      rect.setAttribute("height", h);
      rect.setAttribute("class", "m m-" + r[2]);
      svg.appendChild(rect);
      marks.push({ x, r });
      x += W + GAP;
    });
    svg.setAttribute("viewBox", `0 0 ${x} ${H}`);
    svg.setAttribute("preserveAspectRatio", "none");
    svg.setAttribute("role", "img");
    svg.setAttribute("aria-label", "Chart of 248 lecture minutes: bar height is speaking rate, colour is what the camera showed");
    host.prepend(svg);

    const tip = host.querySelector("[data-strip-tip]");
    if (!tip) return;
    const show = (clientX) => {
      const box = svg.getBoundingClientRect();
      const ux = (clientX - box.left) / box.width * x;
      let best = marks[0];
      for (const m of marks) if (Math.abs(m.x - ux) < Math.abs(best.x - ux)) best = m;
      const [lec, min, scr, wpm, topic] = best.r;
      tip.textContent = `Lecture ${lec}, minute ${min + 1}: ${D.topics[topic]}, ${wpm} wpm, ${SCREEN[scr]} on screen`;
      host.style.setProperty("--tip-x", (best.x / x * 100).toFixed(2) + "%");
      host.classList.add("is-reading");
    };
    svg.addEventListener("pointermove", (e) => show(e.clientX));
    svg.addEventListener("pointerleave", () => host.classList.remove("is-reading"));
  });
})();
