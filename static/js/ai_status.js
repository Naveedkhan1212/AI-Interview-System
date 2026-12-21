// Shows a "please wait" message while the AI test runs (it can take a while on a CPU).
(function () {
  var form = document.getElementById("aiTestForm");
  if (!form) return;
  form.addEventListener("submit", function () {
    var button = document.getElementById("aiTestButton");
    button.disabled = true;
    document.getElementById("aiTestWait").classList.remove("d-none");
  });
})();
