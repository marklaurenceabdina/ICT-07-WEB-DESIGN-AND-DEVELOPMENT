import { apiFetch } from "./api.js";
import { updateCartCount } from "./navbar.js";

const DEBOUNCE_MS = 300;
const SELECTION_KEY = "cartSelectedItemIds";
const content = document.getElementById("cartContent");
const emptyState = document.getElementById("cartEmpty");
const headerCount = document.getElementById("cartHeaderCount");
const summarySubtotal = document.getElementById("cartSummarySubtotal");
const summaryTotal = document.getElementById("cartSummaryTotal");
const checkoutButton = document.getElementById("cartCheckoutButton");
const checkoutTotal = document.getElementById("cartCheckoutTotal");
const checkoutHint = document.getElementById("cartCheckoutHint");
const selectedLabel = document.getElementById("cartSelectedLabel");
const selectionSummary = document.getElementById("cartSelectionSummary");
const selectAll = document.getElementById("selectAllItems");
const removeSelectedButton = document.getElementById("removeSelectedButton");
const removeModalElement = document.getElementById("cartRemoveModal");
const removeModalText = document.getElementById("cartRemoveModalText");
const removeConfirm = document.getElementById("cartRemoveConfirm");
const controllers = new Map();
const debounceTimers = new WeakMap();
let pendingRemoval = null;
let pendingRemovalMode = "single";

function readStoredSelection() {
  try {
    const raw = window.sessionStorage.getItem(SELECTION_KEY);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? new Set(parsed.map((value) => Number(value)).filter((value) => Number.isInteger(value) && value > 0)) : new Set();
  } catch {
    return new Set();
  }
}

function writeStoredSelection(ids) {
  try {
    window.sessionStorage.setItem(SELECTION_KEY, JSON.stringify(Array.from(ids)));
  } catch {
    // sessionStorage may be unavailable.
  }
}

function formatPrice(value) {
  if (typeof window.formatCurrency === "function") {
    return window.formatCurrency(value);
  }
  return new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", minimumFractionDigits: 2 }).format(Number(value) || 0);
}

function setCurrency(element, value) {
  if (!element) {
    return;
  }
  element.dataset.currency = String(value);
  element.dataset.currencyFormatted = "true";
  element.textContent = formatPrice(value);
}

function rows() {
  return Array.from(document.querySelectorAll("[data-cart-row]"));
}

function rowById(id) {
  return document.querySelector(`[data-cart-row="${CSS.escape(String(id))}"]`);
}

function selectedIds() {
  return rows()
    .filter((row) => {
      const checkbox = row.querySelector("[data-item-select]");
      return checkbox && checkbox.checked && !checkbox.disabled;
    })
    .map((row) => Number(row.dataset.cartRow));
}

function selectableRows() {
  return rows().filter((row) => row.dataset.selectable === "true");
}

function syncStoredSelection() {
  writeStoredSelection(new Set(selectedIds()));
}

async function persistSelection(ids) {
  try {
    await apiFetch("/api/cart/selection/", {
      method: "POST",
      body: JSON.stringify({ selected_item_ids: ids }),
    });
  } catch {
    // Session selection is best-effort; checkout validates server-side.
  }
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

function updateSelectionUi() {
  const allRows = rows();
  const selected = selectedIds();
  const selectable = selectableRows();
  const selectedSet = new Set(selected);
  let selectedQuantity = 0;
  let selectedTotal = 0;

  allRows.forEach((row) => {
    const checkbox = row.querySelector("[data-item-select]");
    const isSelected = Boolean(checkbox && checkbox.checked && !checkbox.disabled);
    row.classList.toggle("is-unselected", !isSelected);
    if (isSelected) {
      const input = row.querySelector("[data-qty-input]");
      const quantity = Number(input ? input.value : 0) || 0;
      const line = row.querySelector("[data-line-total-id]");
      selectedQuantity += quantity;
      selectedTotal += Number(line?.dataset.currency || 0) || 0;
    }
  });

  if (selectAll) {
    selectAll.checked = selectable.length > 0 && selectable.every((row) => selectedSet.has(Number(row.dataset.cartRow)));
    selectAll.indeterminate = selected.length > 0 && !selectAll.checked;
    selectAll.disabled = selectable.length === 0;
  }

  document.querySelectorAll("[data-vendor-group]").forEach((group) => {
    const checkbox = group.querySelector("[data-vendor-select]");
    if (!checkbox) {
      return;
    }
    const groupRows = Array.from(group.querySelectorAll("[data-cart-row]")).filter((row) => row.dataset.selectable === "true");
    const groupSelected = groupRows.filter((row) => selectedSet.has(Number(row.dataset.cartRow)));
    checkbox.checked = groupRows.length > 0 && groupSelected.length === groupRows.length;
    checkbox.indeterminate = groupSelected.length > 0 && !checkbox.checked;
    checkbox.disabled = groupRows.length === 0;
  });

  const label = `Selected: ${selected.length} of ${allRows.length} items`;
  if (selectedLabel) selectedLabel.textContent = label;
  if (selectionSummary) selectionSummary.textContent = label;
  setCurrency(summarySubtotal, selectedTotal);
  setCurrency(summaryTotal, selectedTotal);
  setCurrency(checkoutTotal, selectedTotal);

  if (checkoutButton) {
    checkoutButton.disabled = selected.length === 0;
    checkoutButton.setAttribute("aria-disabled", String(selected.length === 0));
    checkoutButton.replaceChildren(
      document.createTextNode(`Check out (${selected.length}) \u00b7 `),
      (() => {
        const span = document.createElement("span");
        span.id = "cartCheckoutTotal";
        setCurrency(span, selectedTotal);
        return span;
      })(),
    );
  }
  if (checkoutHint) {
    checkoutHint.classList.toggle("d-none", selected.length > 0);
  }
  if (removeSelectedButton) {
    removeSelectedButton.disabled = selected.length === 0;
  }
  syncStoredSelection();
}

function applySummary(summary) {
  const count = Number(summary.count) || 0;
  const items = Array.isArray(summary.items) ? summary.items : [];
  const isEmpty = items.length === 0;
  updateCartCount(count);
  if (headerCount) headerCount.textContent = String(count);
  updateSummaryLine("shipping", summary.shipping);
  updateSummaryLine("tax", summary.tax);
  if (content) content.classList.toggle("d-none", isEmpty);
  if (emptyState) emptyState.classList.toggle("d-none", !isEmpty);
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
  if (!stepper) return;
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
  if (input.value !== next) input.value = next;
  updateStepperState(input);
}

function setQuantityValue(input, value) {
  const min = quantityMin(input);
  const max = quantityMax(input);
  input.value = String(Math.min(Math.max(value, min), max));
  updateStepperState(input);
  input.dispatchEvent(new Event("input", { bubbles: true }));
}

function updateBadges(row, item) {
  const host = row.querySelector("[data-item-badges]");
  if (!host) return;
  host.replaceChildren();
  const addBadge = (name, text, className) => {
    const badge = document.createElement("span");
    badge.className = `badge rounded-pill cart-badge ${className}`;
    badge.dataset.badge = name;
    badge.textContent = text;
    host.append(badge);
  };
  if (item.price_changed) addBadge("price-changed", "Price changed", "text-bg-warning");
  if (item.unavailable) addBadge("unavailable", "Unavailable", "text-bg-danger");
  else if (item.stock_shortage) addBadge("stock-shortage", `Only ${item.stock} available`, "text-bg-warning");
}

function updateRowFromItem(row, item) {
  const itemId = String(item.id);
  const input = row.querySelector("[data-qty-input]");
  const lineTotal = row.querySelector("[data-line-total-id]");
  const removeButton = row.querySelector("[data-remove-item]");
  const select = row.querySelector("[data-item-select]");
  row.dataset.cartRow = itemId;
  row.dataset.itemId = itemId;
  row.dataset.unavailable = String(Boolean(item.unavailable));
  row.dataset.selectable = String(Boolean(item.selectable));
  if (select) {
    select.dataset.itemSelect = itemId;
    select.disabled = !item.selectable;
    if (!item.selectable) select.checked = false;
  }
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
  if (removeButton) removeButton.dataset.removeItem = itemId;
  setCurrency(row.querySelector("[data-unit-price]"), item.current_price);
  updateBadges(row, item);
}

function setRowLoading(row, input, loading) {
  if (!row || !input) return;
  const spinner = row.querySelector("[data-item-spinner]");
  row.setAttribute("aria-busy", String(loading));
  input.disabled = loading || row.dataset.unavailable === "true";
  if (spinner) spinner.classList.toggle("d-none", !loading);
  updateStepperState(input);
}

function scheduleQuantityUpdate(input) {
  const itemId = Number(input.dataset.quantityInput);
  if (!Number.isInteger(itemId) || itemId < 1) return;
  window.clearTimeout(debounceTimers.get(input));
  const timer = window.setTimeout(() => {
    debounceTimers.delete(input);
    updateQuantity(input, itemId);
  }, DEBOUNCE_MS);
  debounceTimers.set(input, timer);
}

async function updateQuantity(input, itemId) {
  const row = input.closest("[data-cart-row]");
  if (!row) return;
  const quantity = Number(input.value);
  if (!Number.isInteger(quantity) || quantity < 1) {
    clampQuantityInput(input);
    return;
  }
  const previousController = controllers.get(itemId);
  if (previousController) previousController.abort();
  const controller = new AbortController();
  controllers.set(itemId, controller);
  setRowLoading(row, input, true);
  try {
    const summary = await apiFetch(`/api/cart/items/${itemId}/`, {
      method: "PATCH",
      body: JSON.stringify({ quantity }),
      signal: controller.signal,
    });
    if (controllers.get(itemId) !== controller) return;
    const item = summary.items.find((entry) => Number(entry.id) === itemId);
    if (item) {
      updateRowFromItem(row, item);
      const checkbox = row.querySelector("[data-item-select]");
      if (checkbox && !checkbox.disabled) checkbox.checked = Boolean(item.selected);
    }
    applySummary(summary);
    updateSelectionUi();
  } catch (error) {
    if (error.name === "AbortError" || controllers.get(itemId) !== controller) return;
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
      if (finished) return;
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
  if (!content) return;
  try {
    const summary = await apiFetch("/api/cart/items/", {
      method: "POST",
      body: JSON.stringify({ product_id: removed.productId, quantity: removed.quantity }),
    });
    const item = summary.items.find((entry) => Number(entry.product_id) === Number(removed.productId));
    if (item) {
      const group = Array.from(content.querySelectorAll("[data-vendor-group]")).find((element) => element.dataset.vendor === item.vendor);
      const row = removed.row.cloneNode(true);
      row.classList.remove("is-removing");
      updateRowFromItem(row, item);
      const list = group?.querySelector(".cart-items");
      if (list) list.append(row);
    }
    applySummary(summary);
    updateSelectionUi();
  } catch (error) {
    window.showToast?.(error.message || "Unable to restore item");
  }
}

function showUndoToast(name, removed) {
  if (typeof window.showToast !== "function") return;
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
  window.showToast(`${name} removed`, { link: { href: "#", text: "Undo" }, delay: 6000 });
}

function openRemoveModal(button) {
  const row = button.closest("[data-cart-row]");
  if (!row) return;
  const input = row.querySelector("[data-qty-input]");
  pendingRemovalMode = "single";
  pendingRemoval = {
    ids: [Number(row.dataset.cartRow)],
    productId: Number(row.dataset.productId),
    quantity: Number(input ? input.dataset.serverValue || input.value : 1),
    name: row.querySelector("[data-item-name]")?.textContent.trim() || "Item",
    row,
  };
  if (removeModalText) removeModalText.textContent = `${pendingRemoval.name} will be removed from your cart.`;
  if (removeConfirm) removeConfirm.textContent = "Remove item";
  window.bootstrap?.Modal?.getOrCreateInstance?.(removeModalElement)?.show();
}

function openRemoveSelectedModal() {
  const selected = selectedIds();
  if (!selected.length) return;
  pendingRemovalMode = "bulk";
  pendingRemoval = { ids: selected, name: `${selected.length} selected item${selected.length === 1 ? "" : "s"}` };
  if (removeModalText) removeModalText.textContent = `${pendingRemoval.name} will be removed from your cart.`;
  if (removeConfirm) removeConfirm.textContent = "Remove selected";
  window.bootstrap?.Modal?.getOrCreateInstance?.(removeModalElement)?.show();
}

async function confirmRemove() {
  if (!pendingRemoval) return;
  const removed = pendingRemoval;
  if (removeConfirm) removeConfirm.disabled = true;
  try {
    let summary = null;
    for (const id of removed.ids) {
      const previousController = controllers.get(id);
      if (previousController) previousController.abort();
      const controller = new AbortController();
      controllers.set(id, controller);
      summary = await apiFetch(`/api/cart/items/${id}/`, { method: "DELETE", signal: controller.signal });
      controllers.delete(id);
      const row = rowById(id);
      if (row) {
        row.classList.add("is-removing");
        await waitForAnimation(row);
        row.remove();
      }
    }
    pendingRemoval = null;
    window.bootstrap?.Modal?.getInstance?.(removeModalElement)?.hide();
    if (summary) applySummary(summary);
    document.querySelectorAll("[data-vendor-group]").forEach((group) => {
      if (!group.querySelector("[data-cart-row]")) group.remove();
    });
    updateSelectionUi();
    syncStoredSelection();
    await persistSelection(selectedIds());
    if (pendingRemovalMode === "single" && removed.name) {
      showUndoToast(removed.name, removed);
    } else if (removed.name) {
      window.showToast?.(`${removed.name} removed`);
    }
  } catch (error) {
    if (error.name !== "AbortError") window.showToast?.(error.message || "Unable to remove item");
  } finally {
    if (removeConfirm) {
      removeConfirm.disabled = false;
      removeConfirm.textContent = "Remove item";
    }
  }
}

async function goToCheckout(event) {
  const ids = selectedIds();
  if (!ids.length || !checkoutButton) {
    event?.preventDefault?.();
    return;
  }
  if (event) event.preventDefault();
  checkoutButton.disabled = true;
  checkoutButton.setAttribute("aria-disabled", "true");
  try {
    await apiFetch("/api/cart/selection/", {
      method: "POST",
      body: JSON.stringify({ selected_item_ids: ids }),
    });
  } catch {
    // Selection is also submitted by the form; continue to server-side fallback.
  }
  writeStoredSelection(new Set(ids));
  const form = document.getElementById("cartSelectionForm");
  if (form) {
    form.submit();
    return;
  }
  window.location.assign(checkoutButton.dataset.checkoutUrl || "/checkout-start/");
}

function initializeSelection() {
  updateSelectionUi();
  persistSelection(selectedIds());
}

if (content) {
  initializeSelection();

  content.addEventListener("input", (event) => {
    const input = event.target.closest?.("[data-qty-input]");
    if (!input || !content.contains(input)) return;
    clampQuantityInput(input);
    updateSelectionUi();
    scheduleQuantityUpdate(input);
  });

  content.addEventListener("change", (event) => {
    const checkbox = event.target.closest?.("[data-item-select]");
    if (checkbox && content.contains(checkbox)) {
      updateSelectionUi();
      persistSelection(selectedIds());
      return;
    }
    const input = event.target.closest?.("[data-qty-input]");
    if (!input || !content.contains(input)) return;
    clampQuantityInput(input);
    updateSelectionUi();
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

if (selectAll) {
  selectAll.addEventListener("change", () => {
    selectableRows().forEach((row) => {
      const checkbox = row.querySelector("[data-item-select]");
      if (checkbox) checkbox.checked = selectAll.checked;
    });
    updateSelectionUi();
    persistSelection(selectedIds());
  });
}

document.querySelectorAll("[data-vendor-select]").forEach((checkbox) => {
  checkbox.addEventListener("change", () => {
    const group = checkbox.closest("[data-vendor-group]");
    if (!group) return;
    group.querySelectorAll("[data-cart-row]").forEach((row) => {
      if (row.dataset.selectable !== "true") return;
      const itemCheckbox = row.querySelector("[data-item-select]");
      if (itemCheckbox) itemCheckbox.checked = checkbox.checked;
    });
    updateSelectionUi();
    persistSelection(selectedIds());
  });
});

const checkoutForm = document.getElementById("cartSelectionForm");
if (checkoutForm) checkoutForm.addEventListener("submit", goToCheckout);
if (checkoutButton && !checkoutForm) checkoutButton.addEventListener("click", goToCheckout);
if (removeSelectedButton) removeSelectedButton.addEventListener("click", openRemoveSelectedModal);
if (removeConfirm) removeConfirm.addEventListener("click", confirmRemove);
