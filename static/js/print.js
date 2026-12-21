// Any button with data-print opens the browser's print dialog (the person can then "Save as PDF").
document.querySelectorAll("[data-print]").forEach(function (button) {
  button.addEventListener("click", function () { window.print(); });
});
