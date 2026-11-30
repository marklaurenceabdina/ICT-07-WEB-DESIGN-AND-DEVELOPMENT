import { apiFetch } from "./api.js";
import { updateCartCount } from "./navbar.js";

const DEBOUNCE_MS = 300;
const content = document.getElementById("cartContent");
const emptyState = document.getElementById("cartEmpty");
const headerCount = document.getElementById("cartHeaderCount");
const summaryCount = document.getElementById("cartSummaryCount");
const summarySubtotal = document.getElementById("cartSummarySubtotal");
const summaryTotal = document.getElementById("cartSummaryTotal");
const checkoutButton = document.getElementById("cartCheckoutButton");
const removeModalElement = document.getElementById("cartRemoveModal");
const removeModalText = document.getElementById("cartRemoveModalText");
const removeConfirm = document.getElementById("cartRemoveConfirm");
const controllers = new Map();
const debounceTimers = new WeakMap();
let pendingRemoval = null;

function formatPrice(value) {
  if (typeof window.formatCurrency === "function") {
    return window.formatCurrency(value);
  }
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: 2,
  }).format(Number(value) || 0);
}

function setCurrency(element, value) {
  if (!element) {
    return;
  }
  element.dataset.currency = String(value);
  element.dataset.currencyFormatted = "true";
  element.textContent = formatPrice(value);
}

function quantityMin(input) {
  const min = Number(input.min);
  return Number.isFinite(min) && min > 0 ? min : 1;
}

function quantityMax(input) {
  const min = quantityMin(input);
  const max = Number(input.max);
  return Number.isFinite(max) && max >= min ? max : min;
}

function updateStepperState(input) {
  const stepper = input.closest(".qty-stepper");
  if (!stepper) {
    return;
  }
  const value = Number(input.value) || quantityMin(input);
  const locked = input.disabled;
  const stock = Number(input.dataset.stock);
  const stockCap = Number.isFinite(stock) && stock > 0 ? stock : quantityMax(input);
  const upperBound = Math.min(stockCap, quantityMax(input));
  const minus = stepper.querySelector('[data-qty-action="decrement"]');
  const plus = stepper.querySelector('[data-qty-action="increment"]');

  if (minus) {
    const disabled = locked || value <= quantityMin(input);
    minus.disabled = disabled;
    minus.setAttribute("aria-disabled", String(disabled));
  }
  if (plus) {
    const disabled = locked || value >= upperBound;
    plus.disabled = disabled;
    plus.setAttribute("aria-disabled", String(disabled));
  }
}

function clampQuantityInput(input) {
  const min = quantityMin(input);
  const max = quantityMax(input);
  const raw = String(input.value ?? "").trim();
  const parsed = Number(raw);
  const requested = raw === "" || !Number.isFinite(parsed) ? min : Math.round(parsed);
  const next = String(Math.min(Math.max(requested, min), max));
  if (input.value !== next) {
    input.value = next;
  }
  updateStepperState(input);
}

function setQuantityValue(input, value) {
  const min = quantityMin(input);
  const max = quantityMax(input);
  input.value = String(Math.min(Math.max(value, min), max));
  updateStepperState(input);
  input.dispatchEvent(new Event("input", { bubbles: true }));
}

function updateSummaryLine(name, value) {
  const row = document.querySelector(`[data-summary-line="${name}"]`);
  if (!row) {
    return;
  }
  const hasValue = value !== undefined && value !== null && value !== "";
  row.hidden = !hasValue;
  const target = row.querySelector(`[data-summary-value="${name}"]`);
  if (hasValue) {
    setCurrency(target, value);
  }
}

function applySummary(summary) {
  const count = Number(summary.count) || 0;
  const items = Array.isArray(summary.items) ? summary.items : [];
  const isEmpty = items.length === 0;

  updateCartCount(count);
  for (const element of [headerCount, summaryCount]) {
    if (element) {
      element.textContent = String(count);
    }
  }

  setCurrency(summarySubtotal, summary.subtotal ?? summary.total ?? 0);
  setCurrency(summaryTotal, summary.grand_total ?? summary.total ?? 0);

  const vendorTotals = new Map(
    (Array.isArray(summary.vendor_subtotals) ? summary.vendor_subtotals : []).map(
      (entry) => [entry.vendor, entry.total],
    ),
  );
  document.querySelectorAll("[data-vendor-subtotal]").forEach((element) => {
    const value = vendorTotals.get(element.dataset.vendor);
    if (value !== undefined) {
      setCurrency(element, value);
    }
  });

  updateSummaryLine("shipping", summary.shipping);
  updateSummaryLine("tax", summary.tax);

  if (content) {
    content.classList.toggle("d-none", isEmpty);
  }
  if (emptyState) {
    emptyState.classList.toggle("d-none", !isEmpty);
  }
  if (checkoutButton) {
    checkoutButton.setAttribute("aria-disabled", String(isEmpty));
  }
}

function updateBadges(row, item) {
  const host = row.querySelector("[data-item-badges]");
  if (!host) {
    return;
  }
  host.replaceChildren();

  const addBadge = (name, text, className) => {
    const badge = document.createElement("span");
    badge.className = `badge rounded-pill cart-badge ${className}`;
    badge.dataset.badge = name;
    badge.textContent = text;
    host.append(badge);
  };

  if (item.price_changed) {
    addBadge("price-changed", "Price changed", "text-bg-warning");
  }
  if (item.unavailable) {
    addBadge("unavailable", "Unavailable", "text-bg-danger");
  } else if (item.stock_shortage) {
    addBadge("stock-shortage", `Only ${item.stock} available`, "text-bg-warning");
  }
}

function updateRowFromItem(row, item) {
  const itemId = String(item.id);
  const input = row.querySelector("[data-qty-input]");
  const lineTotal = row.querySelector("[data-line-total-id]");
  const removeButton = row.querySelector("[data-remove-item]");

  row.dataset.cartRow = itemId;
  row.dataset.itemId = itemId;
  row.dataset.unavailable = String(Boolean(item.unavailable));

  if (input) {
    input.dataset.quantityInput = itemId;
    input.dataset.serverValue = String(item.quantity);
    input.dataset.stock = String(item.stock);
    input.max = String(Math.max(Number(item.stock) || 0, Number(item.quantity) || 1));
    input.value = String(item.quantity);
    input.disabled = Boolean(item.unavailable);
    updateStepperState(input);
  }
  if (lineTotal) {
    lineTotal.dataset.lineTotalId = itemId;
    setCurrency(lineTotal, item.line_total);
  }
  if (removeButton) {
    removeButton.dataset.removeItem = itemId;
  }
  setCurrency(row.querySelector("[data-unit-price]"), item.current_price);
  updateBadges(row, item);
}

function setRowLoading(row, input, loading) {
  if (!row || !input) {
    return;
  }
  const spinner = row.querySelector("[data-item-spinner]");
  row.setAttribute("aria-busy", String(loading));
  input.disabled = loading || row.dataset.unavailable === "true";
  if (spinner) {
    spinner.classList.toggle("d-none", !loading);
  }
  updateStepperState(input);
}

function scheduleQuantityUpdate(input) {
  const itemId = Number(input.dataset.quantityInput);
  if (!Number.isInteger(itemId) || itemId < 1) {
    return;
  }
  window.clearTimeout(debounceTimers.get(input));
  const timer = window.setTimeout(() => {
    debounceTimers.delete(input);
    updateQuantity(input, itemId);
  }, DEBOUNCE_MS);
  debounceTimers.set(input, timer);
}

async function updateQuantity(input, itemId) {
  const row = input.closest("[data-cart-row]");
  if (!row) {
    return;
  }
  const quantity = Number(input.value);
  if (!Number.isInteger(quantity) || quantity < 1) {
    clampQuantityInput(input);
    return;
  }

  const previousController = controllers.get(itemId);
  if (previousController) {
    previousController.abort();
  }
  const controller = new AbortController();
  controllers.set(itemId, controller);
  setRowLoading(row, input, true);

  try {
    const summary = await apiFetch(`/api/cart/items/${itemId}/`, {
      method: "PATCH",
      body: JSON.stringify({ quantity }),
      signal: controller.signal,
    });
    if (controllers.get(itemId) !== controller) {
      return;
    }
    const item = summary.items.find((entry) => Number(entry.id) === itemId);
    if (item) {
      updateRowFromItem(row, item);
    }
    applySummary(summary);
  } catch (error) {
    if (error.name === "AbortError" || controllers.get(itemId) !== controller) {
      return;
    }
    input.value = input.dataset.serverValue || String(quantity);
    updateStepperState(input);
    window.showToast?.(error.message || "Unable to update item");
  } finally {
    if (controllers.get(itemId) === controller) {
      controllers.delete(itemId);
      setRowLoading(row, input, false);
    }
  }
}

function waitForAnimation(element) {
  return new Promise((resolve) => {
    let finished = false;
    let timer;
    const finish = () => {
      if (finished) {
        return;
      }
      finished = true;
      element.removeEventListener("transitionend", finish);
      window.clearTimeout(timer);
      resolve();
    };
    element.addEventListener("transitionend", finish, { once: true });
    timer = window.setTimeout(finish, 260);
  });
}

async function undoRemove(removed) {
  if (!content) {
    return;
  }
  try {
    const summary = await apiFetch("/api/cart/items/", {
      method: "POST",
      body: JSON.stringify({ product_id: removed.productId, quantity: removed.quantity }),
    });
    const item = summary.items.find(
      (entry) => Number(entry.product_id) === Number(removed.productId),
    );
    if (item) {
      const group = Array.from(content.querySelectorAll("[data-vendor-group]")).find(
        (element) => element.dataset.vendor === item.vendor,
      );
      const row = removed.row.cloneNode(true);
      row.classList.remove("is-removing");
      updateRowFromItem(row, item);
      const list = group?.querySelector(".cart-items");
      if (list) {
        list.append(row);
      }
    }
    applySummary(summary);
  } catch (error) {
    window.showToast?.(error.message || "Unable to restore item");
  }
}

function showUndoToast(name, removed) {
  if (typeof window.showToast !== "function") {
    return;
  }
  const link = document.getElementById("appToastLink");
  if (!link) {
    window.showToast(`${name} removed`);
    return;
  }
  const handler = async (event) => {
    event.preventDefault();
    link.removeEventListener("click", handler);
    window.clearTimeout(timeout);
    await undoRemove(removed);
  };
  const timeout = window.setTimeout(() => link.removeEventListener("click", handler), 6000);
  link.addEventListener("click", handler);
  window.showToast(`${name} removed`, {
    link: { href: "#", text: "Undo" },
    delay: 6000,
  });
}

function openRemoveModal(button) {
  const row = button.closest("[data-cart-row]");
  if (!row) {
    return;
  }
  const input = row.querySelector("[data-qty-input]");
  pendingRemoval = {
    id: Number(row.dataset.cartRow),
    productId: Number(row.dataset.productId),
    quantity: Number(input ? input.dataset.serverValue || input.value : 1),
    name: row.querySelector("[data-item-name]")?.textContent.trim() || "Item",
    row,
  };
  if (removeModalText) {
    removeModalText.textContent = `${pendingRemoval.name} will be removed from your cart.`;
  }
  window.bootstrap?.Modal?.getOrCreateInstance?.(removeModalElement)?.show();
}

async function confirmRemove() {
  if (!pendingRemoval) {
    return;
  }
  const removed = pendingRemoval;
  const previousController = controllers.get(removed.id);
  if (previousController) {
    previousController.abort();
  }
  const controller = new AbortController();
  controllers.set(removed.id, controller);
  if (removeConfirm) {
    removeConfirm.disabled = true;
  }

  try {
    const summary = await apiFetch(`/api/cart/items/${removed.id}/`, {
      method: "DELETE",
      signal: controller.signal,
    });
    removed.row.classList.add("is-removing");
    await waitForAnimation(removed.row);
    removed.row.remove();
    pendingRemoval = null;
    window.bootstrap?.Modal?.getInstance?.(removeModalElement)?.hide();
    applySummary(summary);
    showUndoToast(removed.name, removed);
  } catch (error) {
    if (error.name !== "AbortError") {
      window.showToast?.(error.message || "Unable to remove item");
    }
  } finally {
    if (controllers.get(removed.id) === controller) {
      controllers.delete(removed.id);
    }
    if (removeConfirm) {
      removeConfirm.disabled = false;
    }
  }
}

if (content) {
  content.addEventListener("input", (event) => {
    const input = event.target.closest?.("[data-qty-input]");
    if (!input || !content.contains(input)) {
      return;
    }
    clampQuantityInput(input);
    scheduleQuantityUpdate(input);
  });

  content.addEventListener("change", (event) => {
    const input = event.target.closest?.("[data-qty-input]");
    if (!input || !content.contains(input)) {
      return;
    }
    clampQuantityInput(input);
    scheduleQuantityUpdate(input);
  });

  content.addEventListener("click", (event) => {
    const actionButton = event.target.closest?.('[data-qty-action]');
    if (actionButton && !actionButton.disabled) {
      const stepper = actionButton.closest(".qty-stepper");
      const input = stepper?.querySelector("[data-qty-input]");
      if (input && !input.disabled) {
        const delta = actionButton.dataset.qtyAction === "increment" ? 1 : -1;
        setQuantityValue(input, (Number(input.value) || quantityMin(input)) + delta);
      }
      return;
    }
    const removeButton = event.target.closest?.("[data-remove-item]");
    if (removeButton && content.contains(removeButton)) {
      openRemoveModal(removeButton);
    }
  });

  content.querySelectorAll("[data-qty-input]").forEach((input) => {
    clampQuantityInput(input);
    updateStepperState(input);
  });
}

if (removeConfirm) {
  removeConfirm.addEventListener("click", confirmRemove);
}
