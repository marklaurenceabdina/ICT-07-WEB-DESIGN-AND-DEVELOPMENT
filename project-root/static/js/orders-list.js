import { apiFetch } from "./api.js";

const PAGE_SIZE = 6;
const FILTER_STATUSES = {
  all: ["all"],
  PENDING: ["PENDING"],
  CONFIRMED: ["PAID", "PROCESSING"],
  SHIPPED: ["SHIPPED"],
  DELIVERED: ["DELIVERED"],
  CANCELLED: ["CANCELLED"],
};
const STATUS_LABELS = {
  PENDING: "Pending",
  PAID: "Confirmed",
  PROCESSING: "Confirmed",
  SHIPPED: "Shipped",
  DELIVERED: "Delivered",
  CANCELLED: "Cancelled",
};
const STATUS_CLASSES = {
  PENDING: "status-pending",
  PAID: "status-confirmed",
  PROCESSING: "status-confirmed",
  SHIPPED: "status-shipped",
  DELIVERED: "status-delivered",
  CANCELLED: "status-cancelled",
};
const PAYMENT_LABELS = {
  PENDING: "Pending",
  PAID: "Paid",
  FAILED: "Failed",
  REFUNDED: "Refunded",
};
const PAYMENT_CLASSES = {
  PENDING: "payment-pending",
  PAID: "payment-paid",
  FAILED: "payment-failed",
  REFUNDED: "payment-refunded",
};

const grid = document.getElementById("ordersGrid");
const loadingPanel = document.getElementById("ordersLoading");
const emptyPanel = document.getElementById("ordersEmpty");
const countElement = document.getElementById("ordersCount");
const loadMoreWrap = document.getElementById("ordersLoadMoreWrap");
const loadMoreButton = document.getElementById("ordersLoadMore");
const cardTemplate = document.getElementById("orderCardTemplate");

let activeFilter = "all";
let state = null;
let requestToken = 0;
let isLoading = false;

function normalizeStatus(value) {
  return String(value ?? "").toUpperCase();
}

function titleCase(value) {
  return String(value || "")
    .toLowerCase()
    .replace(/(^|_)([a-z])/g, (_, prefix, letter) => letter.toUpperCase());
}

function labelFor(status, fallback) {
  const normalized = normalizeStatus(status);
  if (fallback && normalized !== "PAID" && normalized !== "PROCESSING") {
    return fallback;
  }
  return STATUS_LABELS[normalized] || titleCase(status);
}

function statusClass(status) {
  return STATUS_CLASSES[normalizeStatus(status)] || "status-pending";
}

function setStatusBadge(element, status, label) {
  const normalized = normalizeStatus(status);
  element.className = `badge order-status-badge ${statusClass(normalized)}`;
  element.textContent = label || labelFor(normalized);
  element.dataset.status = normalized;
}

function setPaymentBadge(element, value) {
  const normalized = normalizeStatus(value);
  element.className = `badge payment-badge ${PAYMENT_CLASSES[normalized] || "payment-pending"}`;
  element.textContent = PAYMENT_LABELS[normalized] || titleCase(value || "Unknown");
}

function shortenId(value) {
  const text = String(value || "");
  return text.length > 16 ? `${text.slice(0, 8)}...${text.slice(-7)}` : text;
}

function createState(filter) {
  const statuses = FILTER_STATUSES[filter] || FILTER_STATUSES.all;
  return {
    items: [],
    seen: new Set(),
    rendered: 0,
    total: 0,
    sources: statuses.map((status) => ({ status, page: 0, total: 0, hasMore: true })),
    hasMore: false,
  };
}

function addOrders(orders) {
  if (!Array.isArray(orders)) {
    return;
  }

  orders.forEach((order) => {
    const keyValue = order.id ?? order.order_number ?? order.display_id ?? "";
    const key = String(keyValue);
    if (!key || state.seen.has(key)) {
      return;
    }
    state.seen.add(key);
    state.items.push(order);
  });

  state.items.sort((left, right) => {
    const leftTime = Date.parse(left.placed_at_iso || "") || 0;
    const rightTime = Date.parse(right.placed_at_iso || "") || 0;
    return rightTime - leftTime;
  });
}

async function loadNextPage(token) {
  const pending = state.sources.filter((source) => source.hasMore);
  if (!pending.length) {
    return false;
  }

  const results = await Promise.allSettled(
    pending.map(async (source) => {
      const params = new URLSearchParams({
        status: source.status,
        page: String(source.page + 1),
        page_size: String(PAGE_SIZE),
      });
      const payload = await apiFetch(`/api/customer/orders/?${params.toString()}`);
      source.page += 1;
      source.total = Number(payload.total ?? 0) || 0;
      source.hasMore = Boolean(payload.has_more);
      addOrders(payload.orders);
    })
  );

  const failure = results.find((result) => result.status === "rejected");
  if (failure) {
    throw failure.reason;
  }
  return true;
}

function syncMeta() {
  state.total = state.sources.reduce((sum, source) => sum + source.total, 0);
  state.hasMore = state.rendered < state.items.length || state.sources.some((source) => source.hasMore);
  const total = Math.max(state.total, state.rendered);
  countElement.textContent = `Showing ${state.rendered} of ${total} orders`;
  emptyPanel.classList.toggle("d-none", state.rendered !== 0);
  loadMoreWrap.classList.toggle("d-none", !state.hasMore);
}

function renderVendors(container, vendorOrders) {
  container.replaceChildren();

  if (!Array.isArray(vendorOrders) || vendorOrders.length === 0) {
    const muted = document.createElement("span");
    muted.className = "text-muted small";
    muted.textContent = "No vendor details";
    container.appendChild(muted);
    return;
  }

  vendorOrders.forEach((vendorOrder) => {
    const pair = document.createElement("span");
    pair.className = "vendor-pair";

    const vendorChip = document.createElement("span");
    vendorChip.className = "vendor-chip";
    vendorChip.textContent = String(vendorOrder.vendor ?? "Vendor");
    vendorChip.title = vendorChip.textContent;
    pair.appendChild(vendorChip);

    const statusChip = document.createElement("span");
    setStatusBadge(statusChip, vendorOrder.status, vendorOrder.status_label);
    pair.appendChild(statusChip);

    container.appendChild(pair);
  });
}

function buildCard(order) {
  const fragment = cardTemplate.content.cloneNode(true);
  const card = fragment.firstElementChild;
  const fullId = String(order.order_number || order.display_id || order.id || "");
  const displayId = String(order.display_id || shortenId(fullId) || fullId);

  const displayElement = card.querySelector("[data-order-display-id]");
  displayElement.textContent = displayId;
  displayElement.title = fullId;

  const copyButton = card.querySelector("[data-copy-order-id]");
  copyButton.dataset.copyOrderId = fullId;
  copyButton.title = `Copy ${fullId}`;
  copyButton.setAttribute("aria-label", `Copy order ID ${fullId}`);

  card.querySelector("[data-order-date]").textContent = String(
    order.placed_at_display || order.placed_at_iso || ""
  );
  card.querySelector("[data-order-items]").textContent = String(order.item_count ?? 0);
  card.querySelector("[data-order-total]").textContent = window.formatCurrency(order.total ?? 0);

  setStatusBadge(card.querySelector("[data-order-status]"), order.status, order.status_label);
  setPaymentBadge(card.querySelector("[data-payment-status]"), order.payment_status);
  renderVendors(card.querySelector("[data-vendor-list]"), order.vendor_orders);

  const detailLink = card.querySelector("[data-order-details]");
  detailLink.href = `/orders/${encodeURIComponent(String(order.id ?? ""))}/`;

  return fragment;
}

function renderNext() {
  const start = state.rendered;
  const end = Math.min(start + PAGE_SIZE, state.items.length);
  const fragment = document.createDocumentFragment();

  for (let index = start; index < end; index += 1) {
    fragment.appendChild(buildCard(state.items[index]));
  }

  grid.appendChild(fragment);
  state.rendered = end;
  syncMeta();
}

function setLoading(value) {
  isLoading = value;
  loadMoreButton.disabled = value;
  loadMoreButton.textContent = value ? "Loading..." : "Load more";
}

async function resetOrders() {
  const token = ++requestToken;
  state = createState(activeFilter);
  grid.replaceChildren();
  loadingPanel.classList.remove("d-none");
  emptyPanel.classList.add("d-none");
  loadMoreWrap.classList.add("d-none");
  countElement.textContent = "Loading orders...";
  setLoading(true);

  try {
    await loadNextPage(token);
    if (token !== requestToken) {
      return;
    }
    renderNext();
  } catch (error) {
    if (token !== requestToken) {
      return;
    }
    grid.replaceChildren();
    state.items = [];
    state.rendered = 0;
    countElement.textContent = "Unable to load orders";
    emptyPanel.classList.remove("d-none");
    loadMoreWrap.classList.add("d-none");
    window.showToast(error.message || "Unable to load orders");
  } finally {
    if (token === requestToken) {
      loadingPanel.classList.add("d-none");
      setLoading(false);
    }
  }
}

async function handleLoadMore() {
  if (isLoading || !state) {
    return;
  }

  if (state.rendered < state.items.length) {
    renderNext();
    return;
  }

  if (!state.sources.some((source) => source.hasMore)) {
    return;
  }

  const token = requestToken;
  setLoading(true);

  try {
    await loadNextPage(token);
    if (token !== requestToken) {
      return;
    }
    renderNext();
  } catch (error) {
    if (token !== requestToken) {
      return;
    }
    window.showToast(error.message || "Unable to load more orders");
  } finally {
    if (token === requestToken) {
      setLoading(false);
    }
  }
}

async function copyText(value) {
  if (navigator.clipboard && window.isSecureContext) {
    await navigator.clipboard.writeText(value);
    return;
  }

  const input = document.createElement("textarea");
  input.value = value;
  input.setAttribute("readonly", "");
  input.style.position = "fixed";
  input.style.opacity = "0";
  document.body.appendChild(input);
  input.select();
  const copied = document.execCommand("copy");
  input.remove();

  if (!copied) {
    throw new Error("Copy failed");
  }
}

document.querySelectorAll("[data-status-filter]").forEach((button) => {
  button.addEventListener("click", () => {
    const nextFilter = button.dataset.statusFilter || "all";
    if (nextFilter === activeFilter && state) {
      return;
    }

    activeFilter = nextFilter;
    document.querySelectorAll("[data-status-filter]").forEach((otherButton) => {
      const isActive = otherButton === button;
      otherButton.classList.toggle("active", isActive);
      otherButton.setAttribute("aria-pressed", String(isActive));
    });

    resetOrders();
  });
});

loadMoreButton.addEventListener("click", handleLoadMore);

grid.addEventListener("click", async (event) => {
  const button = event.target.closest("[data-copy-order-id]");
  if (!button) {
    return;
  }

  try {
    await copyText(button.dataset.copyOrderId || "");
    window.showToast("Order ID copied");
  } catch {
    window.showToast("Unable to copy order ID");
  }
});

resetOrders();
