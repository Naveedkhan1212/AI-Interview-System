// Small interface helpers (Phase 14). Everything here is progressive enhancement:
// the pages work the same without this file.
(function () {
  // 1. Loading state. When a normal form is sent, its submit button shows a spinner and the form
  //    cannot be sent twice. The button is NOT disabled, so its name/value still reach the server
  //    (the dispute decision buttons rely on that). Forms handled by their own JavaScript (the chat) call
  //    preventDefault() first and are skipped.
  document.addEventListener("submit", function (event) {
    var form = event.target;
    if (event.defaultPrevented || !(form instanceof HTMLFormElement) || form.hasAttribute("data-no-loading")) { return; }
    if (form.dataset.submitting === "1") { event.preventDefault(); return; }
    form.dataset.submitting = "1";
    var button = event.submitter || form.querySelector("button[type=submit], button:not([type])");
    if (button) { button.classList.add("is-loading"); button.setAttribute("aria-busy", "true"); }
  });
  // Coming back with the browser's Back button must not leave a spinning button behind.
  window.addEventListener("pageshow", function (event) {
    if (!event.persisted) { return; }
    document.querySelectorAll("form[data-submitting]").forEach(function (f) { delete f.dataset.submitting; });
    document.querySelectorAll(".btn.is-loading").forEach(function (b) { b.classList.remove("is-loading"); b.removeAttribute("aria-busy"); });
  });

  // 2. Show / hide password on every password field.
  document.querySelectorAll("input[type=password]").forEach(function (input) {
    var wrap = document.createElement("div");
    wrap.className = "pw-wrap";
    input.parentNode.insertBefore(wrap, input);
    wrap.appendChild(input);
    var show = document.documentElement.dataset.labelShowPw || "Show password";
    var hide = document.documentElement.dataset.labelHidePw || "Hide password";
    var btn = document.createElement("button");
    btn.type = "button";
    btn.className = "pw-toggle";
    btn.setAttribute("aria-label", show);
    btn.innerHTML = '<i class="bi bi-eye" aria-hidden="true"></i>';
    btn.addEventListener("click", function () {
      var visible = input.type === "text";
      input.type = visible ? "password" : "text";
      btn.setAttribute("aria-label", visible ? show : hide);
      btn.firstChild.className = visible ? "bi bi-eye" : "bi bi-eye-slash";
    });
    wrap.appendChild(btn);
  });

  // 3. Live character counter for <textarea data-counter>.
  document.querySelectorAll("textarea[data-counter]").forEach(function (area) {
    var max = parseInt(area.getAttribute("maxlength"), 10);
    var min = parseInt(area.getAttribute("minlength"), 10) || 0;
    var out = document.createElement("div");
    out.className = "char-count";
    out.setAttribute("aria-live", "polite");
    area.insertAdjacentElement("afterend", out);
    function update() {
      var n = area.value.length;
      out.textContent = n + (max ? " / " + max : "") + (min && n < min ? " (min " + min + ")" : "");
      out.classList.toggle("is-near", !!max && n > max * 0.9);
    }
    area.addEventListener("input", update);
    update();
  });
})();
