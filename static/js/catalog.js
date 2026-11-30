import { apiFetch } from "./api.js";
import { updateCartCount } from "./navbar.js";

const filterForm = document.querySelector("[data-catalog-filter]");
const productGrid = document.getElementById("productGrid");
const catalogStatus = document.getElementById("catalogStatus");
const activeFilters = document.getElementById("activeFilters");
const emptyState = document.getElementById("catalogEmpty");
const errorState = document.getElementById("catalogError");
const loadMoreWrap = document.getElementById("loadMoreWrap");
const loadMoreButton = document.getElementById("loadMore");
const priceError = document.getElementById("priceError");
const productTemplate = document.getElementById("productCardTemplate");
const skeletonTemplate = document.getElementById("skeletonCardTemplate");
const initialData = document.getElementById("catalogInitialProducts");

const state = {
  page: 1,
  loaded: 0,
  total: 0,
  hasMore: false,
  controller: null,
  debounceTimer: null,
};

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

function roundedRating(value) {
  return Math.round((Number(value) || 0) * 2) / 2;
}

function safeProduct(product) {
  return {
    id: product.id ?? "",
    name: product.name || "Untitled product",
    description: product.description || "No description available.",
    price: Number(product.price) || 0,
    vendor: product.vendor || "Unknown vendor",
    category: product.category || "Uncategorised",
    image_url: product.image_url || "",
    stock: Number(product.stock) || 0,
    rating: Number(product.rating) || 0,
    review_count: Number(product.review_count) || 0,
  };
}

function normalizePayload(payload) {
  const data = payload && typeof payload === "object" ? payload : {};
  const items =
    Array.isArray(data.products)
      ? data.products
      : Array.isArray(data.results)
        ? data.results
        : Array.isArray(data.items)
          ? data.items
          : Array.isArray(data.data)
            ? data.data
            : null;

  if (!items) {
    throw new Error("Unexpected catalog response");
  }

  const countValue = data.total ?? data.count ?? items.length;
  return {
    items,
    total: Number.isFinite(Number(countValue)) ? Number(countValue) : items.length,
    page: Number(data.page) || 1,
    hasMore: Boolean(data.has_more ?? data.hasMore ?? false),
  };
}

function setField(card, name, text) {
  const element = card.querySelector(`[data-field="${name}"]`);
  if (element) {
    element.textContent = text;
  }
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
  const minus = stepper.querySelector('[data-qty-action="decrement"]');
  const plus = stepper.querySelector('[data-qty-action="increment"]');
  const value = Number(input.value) || quantityMin(input);
  const isDisabled = input.disabled;

  if (minus) {
    const disabled = isDisabled || value <= quantityMin(input);
    minus.disabled = disabled;
    minus.setAttribute("aria-disabled", String(disabled));
  }
  if (plus) {
    const disabled = isDisabled || value >= quantityMax(input);
    plus.disabled = disabled;
    plus.setAttribute("aria-disabled", String(disabled));
  }
}

function clampQuantityInput(input, dispatch) {
  const min = quantityMin(input);
  const max = quantityMax(input);
  const raw = String(input.value ?? "").trim();
  const parsed = Number(raw);
  const requested = raw === "" || !Number.isFinite(parsed) ? min : Math.round(parsed);
  const next = String(Math.min(Math.max(requested, min), max));

  if (input.value !== next) {
    input.value = next;
    if (dispatch) {
      input.dispatchEvent(new Event("input", { bubbles: true }));
    }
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

function bindStepperDelegation() {
  if (!productGrid || productGrid.dataset.stepperBound === "true") {
    return;
  }
  productGrid.dataset.stepperBound = "true";

  productGrid.addEventListener("click", (event) => {
    const actionButton = event.target.closest?.('[data-qty-action]');
    if (!actionButton || !productGrid.contains(actionButton) || actionButton.disabled) {
      return;
    }
    const stepper = actionButton.closest(".qty-stepper");
    const input = stepper?.querySelector('[data-qty-input]');
    if (!input || input.disabled) {
      return;
    }
    const delta = actionButton.dataset.qtyAction === "increment" ? 1 : -1;
    setQuantityValue(input, (Number(input.value) || quantityMin(input)) + delta);
  });

  const handleQuantityChange = (event) => {
    const input = event.target.closest?.('[data-qty-input]');
    if (input && productGrid.contains(input)) {
      clampQuantityInput(input, false);
    }
  };

  productGrid.addEventListener("input", handleQuantityChange);
  productGrid.addEventListener("change", handleQuantityChange);
  productGrid.addEventListener("blur", handleQuantityChange, true);
}

function bindAddButton(button, card, product) {
  if (card.dataset.cartBound === "true") {
    return;
  }
  card.dataset.cartBound = "true";

  button.addEventListener("click", async () => {
    const input = card.querySelector('[data-qty-input]');
    clampQuantityInput(input, false);
    const quantity = Number(input.value) || 1;
    const stock = Number(product.stock) || 0;

    if (stock < 1 || quantity > stock) {
      window.showToast("This product is out of stock");
      return;
    }

    const spinner = card.querySelector('[data-field="spinner"]');
    const label = card.querySelector('[data-field="button-label"]');
    const loadingLabel = card.querySelector('[data-field="button-loading-label"]');
    button.disabled = true;
    button.setAttribute("aria-busy", "true");
    if (spinner) {
      spinner.classList.remove("d-none");
    }
    if (label) {
      label.classList.add("d-none");
    }
    if (loadingLabel) {
      loadingLabel.classList.remove("d-none");
    }

    try {
      const summary = await apiFetch("/api/cart/items/", {
        method: "POST",
        body: JSON.stringify({ product_id: product.id, quantity }),
      });
      updateCartCount(summary.count);
      window.showToast("Added to cart", {
        link: { href: "/cart/", text: "View cart" },
      });
    } catch (error) {
      if (error.status === 400 || /stock/i.test(error.message || "")) {
        window.showToast(error.message || "This product is out of stock");
      } else {
        window.showToast("Server error: unable to add item");
      }
    } finally {
      button.removeAttribute("aria-busy");
      if (spinner) {
        spinner.classList.add("d-none");
      }
      if (loadingLabel) {
        loadingLabel.classList.add("d-none");
      }
      if (label) {
        label.classList.remove("d-none");
      }
      updateStepperState(input);
      button.disabled = stock < 1;
    }
  });
}

function fillProductCard(card, product) {
  const image = card.querySelector('[data-field="image"]');
  const placeholder = card.querySelector('[data-field="placeholder"]');
  const ratingWrap = card.querySelector('[data-field="rating-wrap"]');
  const ratingStars = card.querySelector('[data-field="rating-stars"]');
  const starsFill = card.querySelector('[data-field="stars-fill"]');
  const stockBadge = card.querySelector('[data-field="stock"]');
  const quantityInput = card.querySelector('[data-qty-input]');
  const minusButton = card.querySelector('[data-qty-action="decrement"]');
  const plusButton = card.querySelector('[data-qty-action="increment"]');
  const addButton = card.querySelector('[data-field="add-button"]');

  if (!image || !placeholder || !ratingWrap || !ratingStars || !starsFill || !stockBadge || !quantityInput || !minusButton || !plusButton || !addButton) {
    throw new Error("Product card template is incomplete");
  }

  card.dataset.productId = product.id;
  if (product.image_url) {
    image.src = product.image_url;
    image.alt = product.name;
    image.hidden = false;
    placeholder.hidden = true;
  } else {
    image.removeAttribute("src");
    image.hidden = true;
    placeholder.hidden = false;
  }

  setField(card, "category", product.category);
  setField(card, "vendor", product.vendor);
  setField(card, "name", product.name);
  setField(card, "description", product.description);
  setField(card, "price", formatPrice(product.price));

  if (product.review_count > 0) {
    const average = roundedRating(product.rating);
    ratingStars.hidden = false;
    starsFill.style.width = `${(average / 5) * 100}%`;
    ratingWrap.classList.remove("is-empty");
    setField(card, "rating-text", `${average.toFixed(1)} (${product.review_count})`);
    ratingWrap.setAttribute("aria-label", `Rating ${average.toFixed(1)} out of 5 from ${product.review_count} reviews`);
  } else {
    ratingStars.hidden = true;
    starsFill.style.width = "0%";
    ratingWrap.classList.add("is-empty");
    setField(card, "rating-text", "No reviews yet");
    ratingWrap.setAttribute("aria-label", "No reviews yet");
  }

  if (product.stock > 10) {
    stockBadge.textContent = "In stock";
    stockBadge.className = "badge rounded-pill stock-in";
  } else if (product.stock > 0) {
    stockBadge.textContent = `Only ${product.stock} left`;
    stockBadge.className = "badge rounded-pill stock-low";
  } else {
    stockBadge.textContent = "Out of stock";
    stockBadge.className = "badge rounded-pill stock-out";
  }

  quantityInput.max = String(Math.max(product.stock, 1));
  quantityInput.value = "1";
  quantityInput.disabled = product.stock < 1;
  clampQuantityInput(quantityInput, false);

  addButton.disabled = product.stock < 1;
  addButton.setAttribute("aria-label", `Add ${product.name} to cart`);
  bindAddButton(addButton, card, product);
}

function createProductCard(rawProduct) {
  const product = safeProduct(rawProduct);
  const column = productTemplate.content.firstElementChild.cloneNode(true);
  fillProductCard(column, product);
  return column;
}

function renderProducts(products, append) {
  try {
    const fragment = document.createDocumentFragment();
    products.forEach((product) => fragment.append(createProductCard(product)));
    if (append) {
      productGrid.append(fragment);
    } else {
      productGrid.replaceChildren(fragment);
    }
    return true;
  } catch {
    showError();
    return false;
  }
}

function bindInitialCards() {
  if (!initialData) {
    return;
  }
  let products = [];
  try {
    products = JSON.parse(initialData.textContent || "[]");
  } catch {
    return;
  }
  products.forEach((rawProduct) => {
    const product = safeProduct(rawProduct);
    const card = productGrid.querySelector(`[data-product-id="${product.id}"]`);
    if (!card) {
      return;
    }
    const quantityInput = card.querySelector('[data-qty-input]');
    const addButton = card.querySelector('[data-field="add-button"]');
    if (quantityInput && addButton) {
      clampQuantityInput(quantityInput, false);
      bindAddButton(addButton, card, product);
    }
  });
}

function showEmpty() {
  productGrid.replaceChildren();
  emptyState.classList.remove("d-none");
  errorState.classList.add("d-none");
  loadMoreWrap.classList.add("d-none");
}

function showError() {
  productGrid.replaceChildren();
  emptyState.classList.add("d-none");
  errorState.classList.remove("d-none");
  loadMoreWrap.classList.add("d-none");
  catalogStatus.textContent = "Unable to load products";
}

function settleCards() {
  if (!productGrid.querySelector(".product-column")) {
    showEmpty();
    return false;
  }
  emptyState.classList.add("d-none");
  errorState.classList.add("d-none");
  return true;
}

function renderSkeletons() {
  if (!skeletonTemplate) {
    productGrid.replaceChildren();
    return;
  }
  const fragment = document.createDocumentFragment();
  for (let index = 0; index < 8; index += 1) {
    fragment.append(skeletonTemplate.content.firstElementChild.cloneNode(true));
  }
  productGrid.replaceChildren(fragment);
  emptyState.classList.add("d-none");
  errorState.classList.add("d-none");
  loadMoreWrap.classList.add("d-none");
  catalogStatus.textContent = "Loading products…";
}

function buildParams() {
  const params = new URLSearchParams(new FormData(filterForm));
  for (const [key, value] of Array.from(params.entries())) {
    if (!value) {
      params.delete(key);
    }
  }
  return params;
}

function validatePrices(params) {
  const min = Number(params.get("min_price"));
  const max = Number(params.get("max_price"));
  const invalid =
    params.has("min_price") && params.has("max_price") && Number.isFinite(min) && Number.isFinite(max) && min > max;
  priceError.classList.toggle("d-none", !invalid);
  return !invalid;
}

function labelForSelect(name, value) {
  const select = filterForm.elements[name];
  if (!select || !select.options) {
    return value;
  }
  const option = Array.from(select.options).find((item) => item.value === value);
  return option ? option.textContent : value;
}

function updateActiveFilters(params) {
  activeFilters.replaceChildren();

  function addChip(label, clearNames) {
    const chip = document.createElement("button");
    chip.type = "button";
    chip.className = "filter-chip";
    chip.textContent = `${label} ×`;
    chip.setAttribute("aria-label", `Remove filter ${label}`);
    chip.addEventListener("click", () => {
      clearNames.forEach((clearName) => filterForm.elements[clearName].value = "");
      applyFilters();
    });
    activeFilters.append(chip);
  }

  if (params.get("q")) {
    addChip(`"${params.get("q")}"`, ["q"]);
  }
  if (params.get("category")) {
    addChip(labelForSelect("category", params.get("category")), ["category"]);
  }
  if (params.get("min_price") && params.get("max_price")) {
    addChip(`${formatPrice(params.get("min_price"))}-${formatPrice(params.get("max_price"))}`, ["min_price", "max_price"]);
  } else if (params.get("min_price")) {
    addChip(`Min ${formatPrice(params.get("min_price"))}`, ["min_price"]);
  } else if (params.get("max_price")) {
    addChip(`Max ${formatPrice(params.get("max_price"))}`, ["max_price"]);
  }
  if (params.get("rating")) {
    addChip(`${params.get("rating")}★ & up`, ["rating"]);
  }
}

function syncUrl(params) {
  const query = params.toString();
  history.replaceState(null, "", `${window.location.pathname}${query ? `?${query}` : ""}`);
}

function restoreFiltersFromUrl() {
  const params = new URLSearchParams(window.location.search);
  Array.from(filterForm.elements).forEach((element) => {
    if (element.name && params.has(element.name)) {
      element.value = params.get(element.name);
    }
  });
}

async function fetchProducts(append) {
  if (state.controller) {
    state.controller.abort();
  }
  const params = buildParams();
  updateActiveFilters(params);
  syncUrl(params);

  if (!validatePrices(params)) {
    showError();
    catalogStatus.textContent = "Fix the price range to continue.";
    return;
  }

  state.controller = new AbortController();
  const requestPage = append ? state.page + 1 : 1;
  params.set("page", String(requestPage));
  params.set("page_size", "12");

  if (append) {
    loadMoreButton.disabled = true;
    loadMoreButton.textContent = "Loading…";
  } else {
    renderSkeletons();
  }

  try {
    const payload = await apiFetch(`/api/catalog/products/?${params}`, {
      signal: state.controller.signal,
    });
    const result = normalizePayload(payload);

    state.page = result.page;
    state.total = result.total;
    state.hasMore = result.hasMore;
    state.loaded = append ? state.loaded + result.items.length : result.items.length;

    catalogStatus.textContent = `Showing ${state.loaded} of ${state.total} products`;

    if (!renderProducts(result.items, append)) {
      return;
    }
    if (!settleCards()) {
      return;
    }

    loadMoreWrap.classList.toggle("d-none", !state.hasMore);
    loadMoreButton.disabled = false;
    loadMoreButton.textContent = "Load more";
  } catch (error) {
    if (error.name === "AbortError") {
      return;
    }
    showError();
    window.showToast("Server error: unable to load products");
  } finally {
    loadMoreButton.disabled = false;
    loadMoreButton.textContent = "Load more";
  }
}

function applyFilters() {
  state.page = 1;
  state.loaded = 0;
  fetchProducts(false);
}

if (filterForm && productGrid) {
  restoreFiltersFromUrl();
  bindStepperDelegation();
  bindInitialCards();
  updateActiveFilters(buildParams());
  applyFilters();

  filterForm.addEventListener("submit", (event) => {
    event.preventDefault();
    applyFilters();
  });
  filterForm.addEventListener("input", (event) => {
    clearTimeout(state.debounceTimer);
    const isTextLike = ["q", "min_price", "max_price"].includes(event.target.name);
    state.debounceTimer = setTimeout(applyFilters, isTextLike ? 300 : 0);
  });
  filterForm.addEventListener("change", applyFilters);
  filterForm.addEventListener("reset", () => {
    clearTimeout(state.debounceTimer);
    setTimeout(applyFilters, 0);
  });
  document.getElementById("clearFilters").addEventListener("click", () => {
    filterForm.reset();
  });
  document.getElementById("retryFilters").addEventListener("click", applyFilters);
  loadMoreButton.addEventListener("click", () => fetchProducts(true));
}

const filterToggle = document.querySelector('[data-bs-target="#catalogFilterOffcanvas"]');
const filterPanel = document.getElementById("catalogFilterOffcanvas");

if (filterToggle && filterPanel) {
  filterPanel.addEventListener("shown.bs.offcanvas", () => {
    filterToggle.setAttribute("aria-expanded", "true");
  });
  filterPanel.addEventListener("hidden.bs.offcanvas", () => {
    filterToggle.setAttribute("aria-expanded", "false");
  });
  window.addEventListener("resize", () => {
    if (window.innerWidth >= 992) {
      const instance = window.bootstrap?.Offcanvas?.getInstance?.(filterPanel);
      if (instance) {
        instance.hide();
      }
    }
  });
}
