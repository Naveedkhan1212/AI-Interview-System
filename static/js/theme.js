// Light / dark theme toggle. Every <button data-theme-toggle> switches the theme and remembers the choice.
// Charts listen for the "themechange" event so they can redraw with matching colours.
(function () {
  var root = document.documentElement;
  var buttons = document.querySelectorAll("[data-theme-toggle]");

  function current() { return root.getAttribute("data-bs-theme") === "dark" ? "dark" : "light"; }

  function apply(theme, save) {
    root.setAttribute("data-bs-theme", theme);
    if (save) { try { localStorage.setItem("ui-theme", theme); } catch (e) { /* ignore */ } }
    buttons.forEach(function (b) {
      var dark = theme === "dark";
      b.setAttribute("aria-pressed", dark ? "true" : "false");
      b.setAttribute("aria-label", dark ? b.dataset.labelLight : b.dataset.labelDark);
      b.setAttribute("title", dark ? b.dataset.labelLight : b.dataset.labelDark);
    });
    document.dispatchEvent(new CustomEvent("themechange", { detail: { theme: theme } }));
  }

  buttons.forEach(function (b) {
    b.addEventListener("click", function () { apply(current() === "dark" ? "light" : "dark", true); });
  });
  apply(current(), false);

  // Follow the system setting while the visitor has not chosen a theme themselves.
  if (window.matchMedia) {
    var media = window.matchMedia("(prefers-color-scheme: dark)");
    var onChange = function (e) {
      var saved = null;
      try { saved = localStorage.getItem("ui-theme"); } catch (err) { /* ignore */ }
      if (saved !== "light" && saved !== "dark") { apply(e.matches ? "dark" : "light", false); }
    };
    if (media.addEventListener) { media.addEventListener("change", onChange); }
  }

  // Printed reports are always light so they stay readable on paper.
  var before = null;
  window.addEventListener("beforeprint", function () { before = current(); if (before === "dark") { root.setAttribute("data-bs-theme", "light"); } });
  window.addEventListener("afterprint", function () { if (before === "dark") { root.setAttribute("data-bs-theme", "dark"); } before = null; });
})();
