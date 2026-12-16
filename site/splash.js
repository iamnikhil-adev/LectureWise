// Removes the splash once its exit animation ends, and lets a page replay it (site/splash.html).
(function () {
  const splash = document.querySelector("[data-splash]");
  if (!splash) return;
  const keep = splash.hasAttribute("data-splash-keep");
  splash.addEventListener("animationend", (e) => {
    if (e.target === splash && !keep) splash.remove();
  });
  window.replaySplash = () => {
    splash.classList.add("is-replay");
    void splash.offsetWidth;  // restart every animation from frame zero
    splash.classList.remove("is-replay");
  };
})();
