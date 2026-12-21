// Mobile sidebar open/close
(function () {
  var sidebar = document.getElementById("dashSidebar");
  var backdrop = document.getElementById("sidebarBackdrop");
  var toggle = document.getElementById("sidebarToggle");
  if (!sidebar || !toggle) return;
  function setOpen(open) {
    sidebar.classList.toggle("open", open);
    backdrop.classList.toggle("show", open);
    toggle.setAttribute("aria-expanded", open ? "true" : "false");
    if (!open && document.activeElement && sidebar.contains(document.activeElement)) { toggle.focus(); }
  }
  toggle.setAttribute("aria-controls", "dashSidebar");
  toggle.setAttribute("aria-expanded", "false");
  toggle.addEventListener("click", function () { setOpen(!sidebar.classList.contains("open")); });
  backdrop.addEventListener("click", function () { setOpen(false); });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape") setOpen(false); });
})();
