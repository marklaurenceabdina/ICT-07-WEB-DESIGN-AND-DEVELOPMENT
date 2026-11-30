# API

## Authentication and CSRF

- JSON endpoints use Django session authentication (`SessionAuthentication`). A successful `POST /accounts/login/` sets the session cookie; no bearer-token header is used.
- For every `POST`, `PUT`, `PATCH`, or `DELETE`, read the `csrftoken` cookie and send it as `X-CSRFToken`. `static/js/csrf.js` exposes `csrfToken()`, and `apiFetch()` in `static/js/api.js` sets `Accept: application/json`, `X-CSRFToken`, `Content-Type: application/json`, and `credentials: "same-origin"` automatically.
- AJAX requests should send `X-Requested-With: XMLHttpRequest` (or `Accept: application/json`, which `apiFetch()` already sets). RBAC then returns JSON `401` when anonymous and `403` for a wrong role. Plain page requests redirect to `/accounts/login/` or render `errors/403.html` instead.
- Notification endpoints use the same session cookie. `EventSource('/api/notifications/stream/')` is same-origin and needs no CSRF token because it is a `GET`; anonymous requests return JSON `401` before the stream opens.
- The catalog is public; cart, customer, vendor, and admin routes are role-scoped.

## Endpoints

| Method | Path | Role | Request and response |
| --- | --- | --- | --- |
| `GET` | `/health/` | Public | `{"status": "ok"}` |
| `GET` | `/api/catalog/products/` | Public | Query: `q`, `category` (slug), `min_price`, `max_price`, `rating`, `sort` (`relevance`, `price_asc`, `price_desc`, `rating`, `newest`), `page`, `page_size` (1–48). Returns `products`, `total`, `page`, `page_size`, `has_more`. Invalid sort or reversed price range returns `400`. |
| `POST` | `/api/cart/items/` | Customer | JSON `{"product_id": 1, "quantity": 2}`; returns the cart summary (`count`, `items`, `total`, `subtotal`, `grand_total`, `vendor_subtotals`, `vendor_groups`). Invalid quantity or insufficient stock returns `400`. |
| `PATCH` | `/api/cart/items/<id>/` | Customer | JSON `{"quantity": 3}`; returns the cart summary. Items include `current_price`, `added_price`, `price_changed`, `unavailable`, `stock_shortage`, and `line_total`. |
| `DELETE` | `/api/cart/items/<id>/` | Customer | Returns the cart summary after removal. |
| `GET`, `PATCH` | `/api/vendor/products/<id>/` | Vendor | `GET` returns owned product fields including `stock`; `PATCH` accepts `price` and `is_active`. Other vendors receive `404`. |
| `PATCH` | `/api/vendor/inventory/<id>/` | Vendor | JSON `{"quantity_on_hand": 12, "reorder_level": 5}`; returns updated stock and `low_stock`. Negative values return `400`. |
| `GET` | `/api/vendor/metrics/` | Vendor | `daily`, `monthly`, `low_stock`, `recent_orders`, `approved` for Chart.js and the dashboard. |
| `PATCH` | `/api/vendor/orders/<id>/status/` | Vendor | JSON `{"status": "SHIPPED"}`; allowed values are `PENDING`, `PAID`, `PROCESSING`, `SHIPPED`, and `DELIVERED`. Returns `{"id": <id>, "status": "SHIPPED", "status_label": "Shipped", "updated_at": "..."}`. `CANCELLED` and invalid values return `400`; other vendors receive `404`. |
| `GET` | `/api/vendor/reports/sales.csv/` | Vendor | Streams `vendor-sales.csv` (`text/csv`). |
| `GET` | `/api/vendor/reports/sales.pdf/` | Vendor | Streams `vendor-sales.pdf` (`application/pdf`). |
| `GET` | `/api/customer/orders/` | Customer | Query: `status` (`all`, `PENDING`, `PAID`, `PROCESSING`, `SHIPPED`, `DELIVERED`, `CANCELLED`), `page`, `page_size` (1–24). Returns `orders`, `total`, `page`, `page_size`, `has_more`. Each order includes `display_id`, `order_number`, `placed_at_display`, `status_label`, `payment_status`, `item_count`, `total`, and `vendor_orders`. |
| `POST` | `/api/customer/orders/<id>/cancel/` | Customer | Cancels an owned `PENDING` or `PAID` order, restores stock atomically, refunds payment status, and returns `{"ok": true, "order": {...}}`. Other statuses return `400` with `{"detail": "...", "cancellable": false}`. |
| `GET` | `/api/notifications/` | Authenticated | Query: `limit` (1–50, default 20), `cursor` (last seen notification id, exclusive). Returns `{"items": [{"id": 42, "type": "ORDER_PLACED", "title": "...", "message": "...", "link": "/orders/9/", "created_at": "..."}], "next_cursor": 42 or null}`. |
| `POST` | `/api/notifications/<id>/read/` | Recipient | Marks one owned notification read; returns `{"ok": true, "id": <id>, "is_read": true}`. Other recipients receive `404`. |
| `POST` | `/api/notifications/read-all/` | Recipient | Marks all unread owned notifications read; returns `{"ok": true, "updated": <count>}`. |
| `GET` | `/api/notifications/stream/` | Authenticated | Long-lived SSE stream; see [Server-sent notifications](#server-sent-notifications). Anonymous requests return JSON `401`. |
| `POST` | `/api/admin/vendors/<id>/approval/` | Admin | JSON `{"action": "approve"}` or `{"action": "suspend"}`; returns `id`, `company_name`, `approval_status`. Invalid action returns `400`. |

Order pages remain server-rendered: `GET /orders/` lists the customer's orders and `GET /orders/<id>/` shows one owned order. The list uses `/api/customer/orders/` for filtering and pagination; the detail page uses the cancel endpoint. Checkout is `GET/POST /checkout/` with a Django form; server-side validation is authoritative there and on the JSON endpoints.

## Server-sent notifications

`GET /api/notifications/stream/` is a long-lived, single-recipient SSE response. It uses Django session authentication only: the browser sends the login cookie on the same-origin request and no CSRF token is needed for the `GET`. Client headers are `Accept: text/event-stream` and `Cache-Control: no-cache` (both set automatically by `EventSource`). The response uses `Content-Type: text/event-stream`, `Cache-Control: no-cache`, and `X-Accel-Buffering: no`. An unauthenticated request returns `401` with JSON `{"detail": "Authentication credentials were not provided."}` and does not open a stream.

Each event uses the notification id as the SSE `id`, the notification type as the event name, and this exact JSON object as `data` (only these six fields):

```text
id: 42
event: ORDER_PLACED
data: {"id":42,"type":"ORDER_PLACED","title":"New vendor order","message":"Order ORD-123456 contains 2 x Wireless Keyboard.","link":"/vendor/orders/7/","created_at":"2026-11-30T12:34:56+00:00"}

```

Supported event names and `type` values are `ORDER_PLACED`, `ORDER_STATUS`, `LOW_STOCK`, and `ORDER_CANCELLED`. `link` is an internal path such as `/orders/<id>/` or `/vendor/orders/<id>/`; `created_at` is an ISO 8601 timestamp.

On reconnect the browser sends `Last-Event-ID: 42`. The server responds with that recipient's notifications whose `id` is greater than 42, in ascending id order, and then continues live polling. The first connect does not replay existing notifications: the stream starts from the current maximum notification id for the recipient (or `0` when the inbox is empty) and emits only rows created after the connection starts. A keep-alive comment (`: keep-alive` followed by a blank line) is written every 15 seconds so proxies and browsers do not close an idle stream. New rows are detected by polling the database once per second.

Notification rows are created via `transaction.on_commit(...)`, so an event is emitted only after the checkout, cancellation, status update, or inventory update transaction commits. The SSE endpoint is excluded from rate limiting and audit logging; the REST notification endpoints and vendor status endpoint keep the normal rate-limit and audit rules.

For deployment, run an ASGI server from `backend/` because SSE connections are long-lived:

```powershell
uvicorn config.asgi:application
```

`daphne config.asgi:application` is equivalent. The development WSGI server (`python manage.py runserver 127.0.0.1:8000`) is acceptable for the local demo.
