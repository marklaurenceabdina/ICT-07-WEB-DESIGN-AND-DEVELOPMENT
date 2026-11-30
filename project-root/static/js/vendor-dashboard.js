import { apiFetch } from "./api.js";

const rangeSelect = document.getElementById("salesRange");
const canvas = document.getElementById("salesChart");
const lowStockList = document.getElementById("lowStockList");
const recentOrdersBody = document.getElementById("recentOrdersBody");
let salesChart = null;

function textCell(text, className) {
  const cell = document.createElement("td");
  if (className) {
    cell.className = className;
  }
  cell.textContent = text;
  return cell;
}

function renderLowStock(items) {
  lowStockList.replaceChildren();
  if (!items.length) {
    lowStockList.textContent = "All inventory levels are healthy.";
    return;
  }
  items.forEach((item) => {
    const row = document.createElement("div");
    row.className = "d-flex justify-content-between border-bottom py-1";
    const name = document.createElement("span");
    name.textContent = item.product;
    const quantity = document.createElement("span");
    quantity.className = "stock-low";
    quantity.textContent = `${item.quantity} / ${item.reorder_level}`;
    row.append(name, quantity);
    lowStockList.append(row);
  });
}

function renderRecentOrders(orders) {
  recentOrdersBody.replaceChildren();
  orders.forEach((order) => {
    const row = document.createElement("tr");
    row.append(
      textCell(order.order_number),
      textCell(order.status),
      textCell(order.created_at.slice(0, 10)),
    );
    recentOrdersBody.append(row);
  });
}

function renderChart(points) {
  const data = {
    labels: points.map((point) => point.label),
    datasets: [
      {
        label: "Revenue",
        data: points.map((point) => point.value),
        borderColor: "#0d6efd",
        backgroundColor: "rgba(13, 110, 253, 0.2)",
        fill: true,
        tension: 0.3,
      },
    ],
  };

  if (salesChart) {
    salesChart.data = data;
    salesChart.update();
    return;
  }

  salesChart = new Chart(canvas, {
    type: "line",
    data,
    options: {
      responsive: true,
      interaction: { intersect: false, mode: "index" },
      scales: { y: { beginAtZero: true } },
    },
  });
}

async function loadMetrics() {
  try {
    const metrics = await apiFetch("/api/vendor/metrics/");
    renderChart(metrics[rangeSelect.value] || []);
    renderLowStock(metrics.low_stock);
    renderRecentOrders(metrics.recent_orders);
  } catch (error) {
    window.showToast(error.message || "Unable to load vendor metrics");
  }
}

window.refreshVendorWidgets = loadMetrics;

rangeSelect.addEventListener("change", loadMetrics);
loadMetrics();
