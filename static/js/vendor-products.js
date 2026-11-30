import { apiFetch } from "./api.js";

document.querySelectorAll("[data-save-product]").forEach((button) => {
  button.addEventListener("click", async () => {
    const productId = Number(button.dataset.saveProduct);
    const priceInput = document.querySelector(`[data-product-price="${productId}"]`);
    const price = Number(priceInput.value);
    if (!Number.isFinite(price) || price <= 0) {
      window.showToast("Price must be greater than zero");
      return;
    }

    button.disabled = true;
    const rows = document.querySelector(`[data-product-row="${productId}"]`);
    const stockInput = rows.querySelector(`[data-inventory-stock]`);
    const reorderInput = rows.querySelector(`[data-inventory-reorder]`);
    const inventoryId = Number(stockInput.dataset.inventoryStock);

    try {
      await apiFetch(`/api/vendor/products/${productId}/`, {
        method: "PATCH",
        body: JSON.stringify({ price: price.toFixed(2) }),
      });
      await apiFetch(`/api/vendor/inventory/${inventoryId}/`, {
        method: "PATCH",
        body: JSON.stringify({
          quantity_on_hand: Number(stockInput.value),
          reorder_level: Number(reorderInput.value),
        }),
      });
      window.showToast("Product saved");
    } catch (error) {
      window.showToast(error.message || "Unable to save product");
    } finally {
      button.disabled = false;
    }
  });
});
