import { apiFetch } from "./api.js";

const toggle = document.getElementById("notificationsToggle");
const badge = document.getElementById("notificationBadge");
const list = document.getElementById("notificationsList");
const empty = document.getElementById("notificationsEmpty");
const markAll = document.getElementById("markAllNotificationsRead");
const status = document.getElementById("notificationsStatus");

const seenIds = new Set();
const streamEvents = ["ORDER_PLACED", "ORDER_STATUS", "LOW_STOCK", "ORDER_CANCELLED"];

let unreadCount = 0;
let stream = null;

function setStatus(message) {
  if (status) {
    status.textContent = message;
  }
}

function updateBadge(count) {
  unreadCount = Math.max(0, Number(count) || 0);
  if (!badge) {
    return;
  }
  badge.textContent = String(unreadCount);
  badge.hidden = unreadCount === 0;
  badge.setAttribute("aria-label", `${unreadCount} unread notifications`);
}

function updateEmptyState() {
  if (empty) {
    empty.hidden = list.childElementCount > 0;
  }
}

function relativeTime(value) {
  const timestamp = Date.parse(value);
  if (Number.isNaN(timestamp)) {
    return "";
  }
  const seconds = Math.max(0, Math.floor((Date.now() - timestamp) / 1000));
  if (seconds < 60) {
    return "just now";
  }
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) {
    return `${minutes} min ago`;
  }
  const hours = Math.floor(minutes / 60);
  if (hours < 24) {
    return `${hours} hr ago`;
  }
  return new Date(timestamp).toLocaleDateString();
}

async function markNotificationRead(id, item) {
  if (!item.classList.contains("is-unread")) {
    return;
  }
  item.classList.remove("is-unread");
  updateBadge(unreadCount - 1);
  try {
    const payload = await apiFetch(`/api/notifications/${encodeURIComponent(id)}/read/`, {
      method: "POST",
    });
    if (payload && typeof payload.unread_count === "number") {
      updateBadge(payload.unread_count);
    }
  } catch (error) {
    updateBadge(unreadCount + 1);
    item.classList.add("is-unread");
    window.showToast?.(error.message || "Unable to mark notification as read");
  }
}

function createNotification(notification) {
  const item = document.createElement("div");
  item.className = "notification-item";
  item.dataset.id = String(notification.id);

  const button = document.createElement("button");
  button.type = "button";
  button.className = "notification-item-button w-100 text-start";
  button.addEventListener("click", async () => {
    await markNotificationRead(notification.id, item);
    if (notification.link) {
      window.location.assign(notification.link);
    }
  });

  const title = document.createElement("span");
  title.className = "notification-title";
  title.textContent = notification.title || "";

  const message = document.createElement("span");
  message.className = "notification-message";
  message.textContent = notification.message || "";

  const time = document.createElement("span");
  time.className = "notification-meta";
  time.textContent = relativeTime(notification.created_at);

  button.append(title, message, time);
  item.append(button);

  if (!notification.is_read) {
    item.classList.add("is-unread");
  }
  return item;
}

function addNotification(notification, prepend) {
  if (!notification || notification.id === undefined || notification.id === null) {
    return false;
  }
  const key = String(notification.id);
  if (seenIds.has(key)) {
    return false;
  }
  seenIds.add(key);
  const item = createNotification(notification);
  if (prepend) {
    list.prepend(item);
  } else {
    list.append(item);
  }
  updateEmptyState();
  return true;
}

async function loadNotifications() {
  try {
    const payload = await apiFetch("/api/notifications/?limit=20");
    const notifications = payload && Array.isArray(payload.notifications) ? payload.notifications : [];
    notifications.forEach((notification) => addNotification(notification, false));
    if (payload && typeof payload.unread_count === "number") {
      updateBadge(payload.unread_count);
    }
    updateEmptyState();
  } catch (error) {
    setStatus("Unable to load notifications");
  }
}

async function markAllRead() {
  if (!markAll) {
    return;
  }
  markAll.disabled = true;
  try {
    const payload = await apiFetch("/api/notifications/read-all/", { method: "POST" });
    updateBadge(payload && typeof payload.unread_count === "number" ? payload.unread_count : 0);
    list.querySelectorAll(".notification-item.is-unread").forEach((item) => {
      item.classList.remove("is-unread");
    });
  } catch (error) {
    window.showToast?.(error.message || "Unable to mark all notifications as read");
  } finally {
    markAll.disabled = false;
  }
}

function handleStreamEvent(event) {
  let notification = null;
  try {
    notification = JSON.parse(event.data);
  } catch {
    return;
  }
  if (
    !notification ||
    !addNotification({ ...notification, is_read: false }, true)
  ) {
    return;
  }
  updateBadge(unreadCount + 1);

  const title = notification.title || "";
  const message = notification.message || "";
  if (notification.link) {
    window.showToast?.(`${title} — ${message}`, {
      link: { href: notification.link, text: "View" },
      delay: 5000,
    });
  } else {
    window.showToast?.(`${title} — ${message}`);
  }

  if (document.getElementById("lowStockList") || document.getElementById("recentOrdersBody")) {
    window.refreshVendorWidgets?.();
  }
}

function closeStream() {
  if (stream) {
    stream.close();
    stream = null;
  }
}

function connectStream() {
  if (stream || typeof EventSource === "undefined") {
    return;
  }
  stream = new EventSource("/api/notifications/stream/");
  streamEvents.forEach((type) => stream.addEventListener(type, handleStreamEvent));
  stream.onopen = () => setStatus("");
  stream.onerror = () => setStatus("Reconnecting…");
}

if (toggle && list && badge) {
  if (markAll) {
    markAll.addEventListener("click", markAllRead);
  }
  updateBadge(0);
  updateEmptyState();
  loadNotifications();
  connectStream();

  window.addEventListener("pagehide", closeStream);
  document
    .querySelectorAll('form[action*="logout"] button[type="submit"], a[href*="logout"], #logoutButton, #logoutLink')
    .forEach((control) => control.addEventListener("click", closeStream));
}
