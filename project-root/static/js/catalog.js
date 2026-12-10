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

const detailModalEl = document.getElementById("productDetailModal");
const detailSkeleton = document.getElementById("productDetailSkeleton");
const detailError = document.getElementById("productDetailError");
const detailContent = document.getElementById("productDetailContent");
const detailRetry = document.getElementById("productDetailRetry");
const detailTitle = document.getElementById("productDetailTitle");
const detailName = document.getElementById("productDetailName");
const detailCategory = document.getElementById("productDetailCategory");
const detailVendor = document.getElementById("productDetailVendor");
const detailRatingText = document.getElementById("productDetailRatingText");
const detailStars = document.getElementById("productDetailStars");
const detailStarsFill = document.getElementById("productDetailStarsFill");
const detailPrice = document.getElementById("productDetailPrice");
const detailStock = document.getElementById("productDetailStock");
const detailDescription = document.getElementById("productDetailDescription");
const detailImage = document.getElementById("productDetailImage");
const detailPlaceholder = document.getElementById("productDetailPlaceholder");
const detailReviews = document.getElementById("productDetailReviews");
const detailQty = document.getElementById("productDetailQty");
const detailQtyMinus = document.getElementById("productDetailQtyMinus");
const detailQtyPlus = document.getElementById("productDetailQtyPlus");
const detailAddButton = document.getElementById("productDetailAddButton");
const detailAddLabel = document.getElementById("productDetailAddLabel");
const detailAddLoading = document.getElementById("productDetailAddLoading");
const detailSpinner = document.getElementById("productDetailSpinner");

const state = {
  page: 1,
  loaded: 0,
  total: 0,
  hasMore: false,
  controller: null,
  debounceTimer: null,
};

const detailState = {
  productId: null,
  controller: null,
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
    event.stopPropagation();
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

function stockBadgeState(stock) {
  if (stock > 10) {
    return { text: "In stock", className: "badge rounded-pill stock-in" };
  }
  if (stock > 0) {
    return { text: `Only ${stock} left`, className: "badge rounded-pill stock-low" };
  }
  return { text: "Out of stock", className: "badge rounded-pill stock-out" };
}

async function addProductToCart(productId, quantity, controls) {
  const stock = Number(controls.stock ?? 0);
  const safeQuantity = Math.max(1, Number(quantity) || 1);
  if (stock < 1 || safeQuantity > stock) {
    window.showToast("This product is out of stock");
    return false;
  }

  const button = controls.button;
  const spinner = controls.spinner;
  const label = controls.label;
  const loadingLabel = controls.loadingLabel;
  const input = controls.input;

  if (button) {
    button.disabled = true;
    button.setAttribute("aria-busy", "true");
  }
  spinner?.classList.remove("d-none");
  label?.classList.add("d-none");
  loadingLabel?.classList.remove("d-none");

  try {
    const summary = await apiFetch("/api/cart/items/", {
      method: "POST",
      body: JSON.stringify({ product_id: productId, quantity: safeQuantity }),
    });
    updateCartCount(summary.count);
    window.showToast("Added to cart", { link: { href: "/cart/", text: "View cart" } });
    return true;
  } catch (error) {
    if (error.status === 400 || /stock/i.test(error.message || "")) {
      window.showToast(error.message || "This product is out of stock");
    } else {
      window.showToast("Server error: unable to add item");
    }
    return false;
  } finally {
    if (button) {
      button.removeAttribute("aria-busy");
    }
    spinner?.classList.add("d-none");
    loadingLabel?.classList.add("d-none");
    label?.classList.remove("d-none");
    if (input) {
      updateStepperState(input);
    }
    if (button) {
      button.disabled = stock < 1;
    }
  }
}

function bindAddButton(button, card, product) {
  if (card.dataset.cartBound === "true") {
    return;
  }
  card.dataset.cartBound = "true";

  button.addEventListener("click", async (event) => {
    event.stopPropagation();
    const input = card.querySelector('[data-qty-input]');
    clampQuantityInput(input, false);
    await addProductToCart(product.id, Number(input.value) || 1, {
      stock: product.stock,
      button,
      input,
      spinner: card.querySelector('[data-field="spinner"]'),
      label: card.querySelector('[data-field="button-label"]'),
      loadingLabel: card.querySelector('[data-field="button-loading-label"]'),
    });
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
  const trigger = card.querySelector('.product-detail-trigger[data-field="name"]');
  const imageTrigger = card.querySelector('.product-image-shell.product-detail-trigger');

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
    image.alt = "";
    image.hidden = true;
    placeholder.hidden = false;
  }

  setField(card, "category", product.category);
  setField(card, "vendor", product.vendor);
  setField(card, "name", product.name);
  setField(card, "description", product.description);
  setField(card, "price", formatPrice(product.price));
  if (trigger) {
    trigger.setAttribute("aria-label", `View ${product.name} details`);
  }
  if (imageTrigger) {
    imageTrigger.setAttribute("aria-label", `View ${product.name} details`);
  }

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

  const badge = stockBadgeState(product.stock);
  stockBadge.textContent = badge.text;
  stockBadge.className = badge.className;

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
  catalogStatus.textContent = "Loading products.";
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
  const maxInput = filterForm?.elements?.max_price;
  if (maxInput) {
    maxInput.classList.toggle("is-invalid", invalid);
    maxInput.setAttribute("aria-invalid", String(invalid));
  }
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
    chip.textContent = `${label} x`;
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
    addChip(`${params.get("rating")}? & up`, ["rating"]);
  }
}

function syncUrl(params) {
  const query = params.toString();
  const hash = window.location.hash || "";
  history.replaceState(null, "", `${window.location.pathname}${query ? `?${query}` : ""}${hash}`);
}

function restoreFiltersFromUrl() {
  const params = new URLSearchParams(window.location.search);
  Array.from(filterForm.elements).forEach((element) => {
    if (element.name && params.has(element.name)) {
      element.value = params.get(element.name);
    }
  });
}

function setDetailState(mode) {
  detailSkeleton.classList.toggle("d-none", mode !== "loading");
  detailError.classList.toggle("d-none", mode !== "error");
  detailContent.classList.toggle("d-none", mode !== "ready");
}

function clearDetailContent() {
  detailTitle.textContent = "Product details";
  detailName.textContent = "";
  detailCategory.textContent = "";
  detailVendor.textContent = "";
  detailRatingText.textContent = "";
  detailPrice.textContent = "";
  detailDescription.textContent = "";
  detailStock.textContent = "";
  detailStock.className = "badge rounded-pill";
  detailImage.removeAttribute("src");
  detailImage.alt = "";
  detailImage.classList.add("d-none");
  detailPlaceholder.classList.remove("d-none");
  detailStarsFill.style.width = "0%";
  detailReviews.replaceChildren();
  detailQty.value = "1";
  detailQty.max = "1";
  detailQty.disabled = true;
  detailAddButton.disabled = true;
  detailAddButton.dataset.productId = "";
  detailAddButton.dataset.stock = "0";
  updateStepperState(detailQty);
}

function formatReviewDate(value) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return "";
  }
  return new Intl.DateTimeFormat("en-US", { year: "numeric", month: "short", day: "numeric" }).format(date);
}

function renderReviews(reviews) {
  detailReviews.replaceChildren();
  if (!Array.isArray(reviews) || reviews.length === 0) {
    const empty = document.createElement("p");
    empty.className = "text-muted mb-0";
    empty.textContent = "No reviews yet.";
    detailReviews.append(empty);
    return;
  }

  reviews.forEach((review) => {
    const card = document.createElement("article");
    card.className = "product-review-card";

    const header = document.createElement("div");
    header.className = "d-flex justify-content-between align-items-start gap-2 mb-1";

    const name = document.createElement("strong");
    name.textContent = review?.reviewer || "Anonymous";

    const rating = document.createElement("span");
    rating.className = "small text-muted";
    const ratingValue = Math.max(1, Math.min(5, Number(review?.rating) || 0));
    rating.textContent = `${ratingValue}/5`;

    header.append(name, rating);

    const meta = document.createElement("div");
    meta.className = "product-review-meta mb-2";
    meta.textContent = formatReviewDate(review?.date);

    const comment = document.createElement("p");
    comment.className = "mb-0";
    comment.textContent = review?.comment || "No comment provided.";

    card.append(header, meta, comment);
    detailReviews.append(card);
  });
}

function fillProductDetail(product) {
  const stock = Number(product.stock) || 0;
  const rating = Number(product.average_rating);
  const reviewCount = Number(product.review_count) || 0;

  detailTitle.textContent = product.name || "Product details";
  detailName.textContent = product.name || "Untitled product";
  detailCategory.textContent = product.category || "Uncategorised";
  detailVendor.textContent = product.vendor ? `Sold by ${product.vendor}` : "Vendor unavailable";
  detailPrice.textContent = formatPrice(product.price);
  detailDescription.textContent = product.description || "No description available.";

  if (product.image_url) {
    detailImage.src = product.image_url;
    detailImage.alt = product.name || "Product image";
    detailImage.classList.remove("d-none");
    detailPlaceholder.classList.add("d-none");
  } else {
    detailImage.removeAttribute("src");
    detailImage.alt = "";
    detailImage.classList.add("d-none");
    detailPlaceholder.classList.remove("d-none");
  }

  if (reviewCount > 0 && Number.isFinite(rating)) {
    const average = roundedRating(rating);
    detailStars.classList.remove("d-none");
    detailStarsFill.style.width = `${(average / 5) * 100}%`;
    detailRatingText.textContent = `${average.toFixed(1)} (${reviewCount} review${reviewCount === 1 ? "" : "s"})`;
  } else {
    detailStars.classList.add("d-none");
    detailStarsFill.style.width = "0%";
    detailRatingText.textContent = "No reviews yet";
  }

  const badge = stockBadgeState(stock);
  detailStock.textContent = badge.text;
  detailStock.className = badge.className;

  detailQty.max = String(Math.max(stock, 1));
  detailQty.value = "1";
  detailQty.disabled = stock < 1;
  clampQuantityInput(detailQty, false);

  detailAddButton.disabled = stock < 1;
  detailAddButton.dataset.productId = String(product.id || "");
  detailAddButton.dataset.stock = String(stock);
  detailAddButton.setAttribute("aria-label", `Add ${product.name || "product"} to cart`);

  renderReviews(product.reviews);
  setDetailState("ready");
}

async function loadProductDetail(productId) {
  if (!detailModalEl) return;
  if (detailState.controller) {
    detailState.controller.abort();
  }
  detailState.controller = new AbortController();
  detailState.productId = String(productId);
  clearDetailContent();
  setDetailState("loading");

  try {
    const product = await apiFetch(`/api/products/${productId}/`, {
      signal: detailState.controller.signal,
    });
    if (detailState.productId !== String(productId)) {
      return;
    }
    fillProductDetail(product);
  } catch (error) {
    if (error.name === "AbortError") {
      return;
    }
    setDetailState("error");
  }
}

function openProductDetail(productId, options = {}) {
  if (!detailModalEl || !window.bootstrap?.Modal) {
    return;
  }
  const normalized = String(productId || "").trim();
  if (!/^\d+$/.test(normalized)) {
    return;
  }
  if (options.updateHash !== false) {
    const next = `#product-${normalized}`;
    if (window.location.hash !== next) {
      history.replaceState(null, "", `${window.location.pathname}${window.location.search}${next}`);
    }
  }
  const modal = window.bootstrap.Modal.getOrCreateInstance(detailModalEl);
  modal.show();
  loadProductDetail(normalized);
}

function closeProductDetailHash() {
  if (/^#product-\d+$/.test(window.location.hash)) {
    history.replaceState(null, "", `${window.location.pathname}${window.location.search}`);
  }
}

function bindProductDetailTriggers() {
  if (!productGrid || productGrid.dataset.detailBound === "true") {
    return;
  }
  productGrid.dataset.detailBound = "true";

  productGrid.addEventListener("click", (event) => {
    if (event.target.closest('[data-qty-action], [data-qty-input], [data-field="add-button"]')) {
      return;
    }
    const trigger = event.target.closest("[data-product-detail-trigger]");
    if (!trigger || !productGrid.contains(trigger)) {
      return;
    }
    const card = trigger.closest("[data-product-id]");
    const productId = card?.dataset.productId;
    if (productId) {
      openProductDetail(productId);
    }
  });

  productGrid.addEventListener("keydown", (event) => {
    if (event.key !== "Enter" && event.key !== " ") {
      return;
    }
    if (event.target.closest('[data-qty-action], [data-qty-input], [data-field="add-button"]')) {
      return;
    }
    const trigger = event.target.closest("[data-product-detail-trigger]");
    if (!trigger || !productGrid.contains(trigger)) {
      return;
    }
    event.preventDefault();
    const card = trigger.closest("[data-product-id]");
    const productId = card?.dataset.productId;
    if (productId) {
      openProductDetail(productId);
    }
  });
}

function bindProductDetailModal() {
  if (!detailModalEl) {
    return;
  }

  detailModalEl.addEventListener("hidden.bs.modal", () => {
    if (detailState.controller) {
      detailState.controller.abort();
      detailState.controller = null;
    }
    detailState.productId = null;
    clearDetailContent();
    setDetailState("loading");
    closeProductDetailHash();
  });

  detailRetry?.addEventListener("click", () => {
    if (detailState.productId) {
      loadProductDetail(detailState.productId);
    }
  });

  detailQty?.addEventListener("input", () => clampQuantityInput(detailQty, false));
  detailQty?.addEventListener("change", () => clampQuantityInput(detailQty, false));
  detailQtyMinus?.addEventListener("click", () => {
    if (detailQty.disabled || detailQtyMinus.disabled) return;
    setQuantityValue(detailQty, (Number(detailQty.value) || 1) - 1);
  });
  detailQtyPlus?.addEventListener("click", () => {
    if (detailQty.disabled || detailQtyPlus.disabled) return;
    setQuantityValue(detailQty, (Number(detailQty.value) || 1) + 1);
  });

  detailAddButton?.addEventListener("click", async () => {
    const productId = detailAddButton.dataset.productId;
    const stock = Number(detailAddButton.dataset.stock || 0);
    if (!productId) return;
    clampQuantityInput(detailQty, false);
    const added = await addProductToCart(productId, Number(detailQty.value) || 1, {
      stock,
      button: detailAddButton,
      input: detailQty,
      spinner: detailSpinner,
      label: detailAddLabel,
      loadingLabel: detailAddLoading,
    });
    if (added) {
      const modal = window.bootstrap?.Modal?.getOrCreateInstance(detailModalEl);
      modal?.hide();
    }
  });
}

function openProductFromHash() {
  const match = window.location.hash.match(/^#product-(\d+)$/);
  if (match) {
    openProductDetail(match[1], { updateHash: false });
  }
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
    loadMoreButton.textContent = "Loading.";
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
  bindProductDetailTriggers();
  bindProductDetailModal();
  bindInitialCards();
  updateActiveFilters(buildParams());
  applyFilters();
  openProductFromHash();

  window.addEventListener("hashchange", () => {
    const match = window.location.hash.match(/^#product-(\d+)$/);
    if (match) {
      openProductDetail(match[1], { updateHash: false });
    }
  });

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
