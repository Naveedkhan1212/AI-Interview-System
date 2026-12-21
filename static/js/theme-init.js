// Runs in <head> before the page paints, so there is no flash of the wrong theme.
// A saved choice wins; otherwise the operating system preference is used.
(function () {
  var theme = "light";
  try {
    var saved = localStorage.getItem("ui-theme");
    if (saved === "light" || saved === "dark") {
      theme = saved;
    } else if (window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches) {
      theme = "dark";
    }
  } catch (e) { /* storage blocked: keep the default */ }
  document.documentElement.setAttribute("data-bs-theme", theme);
})();
