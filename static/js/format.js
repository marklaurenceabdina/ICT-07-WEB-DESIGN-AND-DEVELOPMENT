(function () {
  function normalizeValue(value) {
    if (typeof value === "number") {
      return Number.isFinite(value) ? value : 0;
    }
    const cleaned = String(value ?? "").replace(/[^0-9.-]/g, "");
    const parsed = Number(cleaned);
    return Number.isFinite(parsed) ? parsed : 0;
  }

  function formatCurrency(value) {
    return new Intl.NumberFormat("en-US", {
      style: "currency",
      currency: "USD",
      minimumFractionDigits: 2,
    }).format(normalizeValue(value));
  }

  function formatCurrencyElements(root) {
    const scope = root || document;
    scope.querySelectorAll("[data-currency]").forEach((element) => {
      element.textContent = formatCurrency(element.dataset.currency || element.textContent);
      element.dataset.currencyFormatted = "true";
    });
  }

  window.formatCurrency = formatCurrency;
  window.formatCurrencyElements = formatCurrencyElements;
  document.addEventListener("DOMContentLoaded", () => formatCurrencyElements(document));
})();
