import { apiFetch } from "./api.js";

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

function normalizeStatus(value) {
  return String(value ?? "").toUpperCase();
}

function statusLabelFor(status) {
  return STATUS_LABELS[normalizeStatus(status)] || String(status || "Unknown");
}

function statusClassFor(status) {
  return STATUS_CLASSES[normalizeStatus(status)] || "status-pending";
}

function applyStatusBadge(element, status, label) {
  if (!element) {
    return;
  }

  const normalized = normalizeStatus(status);
  element.className = `badge order-status-badge ${statusClassFor(normalized)}`;
  element.textContent = label || statusLabelFor(normalized);
  element.dataset.status = normalized;
}

function stageIndexForStatus(status) {
  const normalized = normalizeStatus(status);
  if (normalized === "PENDING") {
    return 0;
  }
  if (normalized === "PAID" || normalized === "PROCESSING") {
    return 1;
  }
  if (normalized === "SHIPPED") {
    return 2;
  }
  if (normalized === "DELIVERED") {
    return 3;
  }
  return -1;
}

function applyTracker(tracker, status) {
  if (!tracker) {
    return;
  }

  const normalized = normalizeStatus(status);
  const cancelled = normalized === "CANCELLED";
  const currentIndex = stageIndexForStatus(normalized);
  tracker.dataset.vendorStatus = normalized;
  tracker.classList.toggle("is-cancelled", cancelled);

  tracker.querySelectorAll("[data-tracker-stage]").forEach((step, index) => {
    step.classList.toggle("is-complete", !cancelled && index <= currentIndex);
    step.classList.toggle("is-current", !cancelled && index === currentIndex);
    step.classList.toggle("is-pending", cancelled || index > currentIndex);
  });
}

function setCurrency(element, value) {
  if (!element) {
    return;
  }

  const numeric = Number(value) || 0;
  element.dataset.currency = String(numeric);
  element.textContent = String(numeric);
}

function updateTotals() {
  let grandTotal = 0;
  let grandCount = 0;

  document.querySelectorAll("[data-vendor-order-card]").forEach((card) => {
    let subtotal = 0;
    let count = 0;

    card.querySelectorAll("[data-order-item]").forEach((row) => {
      const unitPrice = Number.parseFloat(row.dataset.unitPrice || "0") || 0;
      const quantity = Number.parseInt(row.dataset.quantity || "0", 10) || 0;
      const lineTotal = unitPrice * quantity;
      setCurrency(row.querySelector("[data-line-total]"), lineTotal);
      subtotal += lineTotal;
      count += quantity;
    });

    setCurrency(card.querySelector("[data-vendor-subtotal]"), subtotal);
    const countElement = card.querySelector("[data-vendor-item-count]");
    if (countElement) {
      countElement.textContent = String(count);
    }

    grandTotal += subtotal;
    grandCount += count;
  });

  setCurrency(document.getElementById("orderSubtotal"), grandTotal);
  setCurrency(document.getElementById("orderGrandTotal"), grandTotal);

  const itemCount = document.getElementById("orderItemCount");
  if (itemCount) {
    itemCount.textContent = String(grandCount);
  }

  if (typeof window.formatCurrencyElements === "function") {
    window.formatCurrencyElements(document);
  }
}

function findVendorUpdate(order, id) {
  const vendors = Array.isArray(order.vendor_orders) ? order.vendor_orders : [];
  return vendors.find((vendorOrder) => String(vendorOrder.id) === String(id)) || null;
}

function applyOrderUpdate(order) {
  const updated = order && typeof order === "object" ? order : {};
  const overallStatus = normalizeStatus(updated.status || "CANCELLED");
  applyStatusBadge(
    document.getElementById("orderStatusChip"),
    overallStatus,
    updated.status_label || statusLabelFor(overallStatus)
  );

  document.querySelectorAll("[data-vendor-status-chip]").forEach((chip) => {
    const vendorUpdate = findVendorUpdate(updated, chip.dataset.vendorStatusChip);
    const vendorStatus = normalizeStatus(vendorUpdate?.status || "CANCELLED");
    applyStatusBadge(
      chip,
      vendorStatus,
      vendorUpdate?.status_label || statusLabelFor(vendorStatus)
    );
  });

  document.querySelectorAll("[data-vendor-tracker]").forEach((tracker) => {
    const vendorUpdate = findVendorUpdate(updated, tracker.dataset.vendorTrackerId);
    applyTracker(tracker, vendorUpdate?.status || "CANCELLED");
  });

  document.querySelectorAll("[data-vendor-order-card]").forEach((card) => {
    card.dataset.vendorStatus = "CANCELLED";
  });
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

function setupCopyButtons() {
  document.querySelectorAll("[data-copy-order-id]").forEach((button) => {
    button.addEventListener("click", async () => {
      try {
        await copyText(button.dataset.copyOrderId || "");
        window.showToast("Order ID copied");
      } catch {
        window.showToast("Unable to copy order ID");
      }
    });
  });
}

function setupCancel() {
  const trigger = document.getElementById("cancelOrderTrigger");
  const modalElement = document.getElementById("cancelOrderModal");
  const confirmButton = document.getElementById("confirmCancelOrder");

  if (!trigger || !modalElement || !confirmButton) {
    return;
  }

  const modal = bootstrap.Modal.getOrCreateInstance(modalElement);

  trigger.addEventListener("click", () => modal.show());

  confirmButton.addEventListener("click", async () => {
    confirmButton.disabled = true;

    try {
      const payload = await apiFetch(
        `/api/customer/orders/${encodeURIComponent(confirmButton.dataset.orderId || "")}/cancel/`,
        { method: "POST" }
      );
      applyOrderUpdate(payload.order);
      modal.hide();
      trigger.hidden = true;
      window.showToast("Order cancelled");
    } catch (error) {
      modal.hide();
      window.showToast(error.message || "Unable to cancel order");
    } finally {
      confirmButton.disabled = false;
    }
  });
}

applyStatusBadge(
  document.getElementById("orderStatusChip"),
  document.getElementById("orderStatusChip")?.dataset.status,
  document.getElementById("orderStatusChip")?.textContent.trim()
);

document.querySelectorAll("[data-vendor-status-chip]").forEach((chip) => {
  applyStatusBadge(chip, chip.dataset.status, chip.textContent.trim());
});

document.querySelectorAll("[data-vendor-tracker]").forEach((tracker) => {
  applyTracker(tracker, tracker.dataset.vendorStatus);
});

updateTotals();
setupCopyButtons();
setupCancel();
