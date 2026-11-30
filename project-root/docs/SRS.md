# Software Requirements Specification

## 1. Project overview

The ICT07 Marketplace is a multi-vendor B2B commerce and inventory platform. Customers browse a filtered catalog, manage a persistent cart, and complete an atomic checkout. Vendors manage product catalogs, inventory levels, incoming orders, and sales analytics. Authenticated users receive real-time SSE notifications for order, status, cancellation, and low-stock events.

## 2. Users

### Customer

- Browse and filter products without page reloads.
- Add, update, and remove cart items asynchronously.
- Check out into per-vendor orders.
- View personal order history.
- Receive real-time order status and cancellation notifications.

### Vendor

- Manage owned products and inventory.
- Receive orders created from customer checkout.
- Update fulfillment status for owned vendor orders only.
- Receive real-time notifications for incoming orders and low stock.
- View sales analytics from JSON endpoints.

### Admin

- Approve or suspend vendor accounts.
- Review audit logs and platform activity.
- Access administrative reporting.

## 3. Functional requirements

- Role-based access control for all protected pages and endpoints.
- Ownership filtering on every vendor-scoped queryset.
- Dual-layer client and server validation.
- CSRF protection on all state-changing requests.
- Third-normal-form relational schema with explicit keys, constraints, and indexes.
- Atomic checkout with row locking and stock deduction.
- Historical price and product-name snapshots on order lines.
- Authenticated SSE stream at `GET /api/notifications/stream/` with session cookies, no CSRF token, and JSON `401` for anonymous clients.
- Notification events `ORDER_PLACED`, `ORDER_STATUS`, `LOW_STOCK`, and `ORDER_CANCELLED` with the JSON payload `{id, type, title, message, link, created_at}`.
- Cursor-paginated notification inbox at `GET /api/notifications/?limit=20&cursor=`, with read and read-all endpoints.
- Notification creation through `transaction.on_commit(...)` so events reflect committed state only.
- PDF and CSV sales exports.

## 4. Non-functional requirements

- Responsive Bootstrap 5 layouts at 1200px, 768px, and 375px.
- No horizontal scrolling at supported breakpoints.
- Passwords hashed with Django's PBKDF2 hasher.
- Secrets isolated in `.env` and excluded from Git.
- ORM-only database access; no concatenated raw SQL.
- Core security hardening: RBAC, CSRF, owner-scoped querysets, rate limiting, audit logging, hashed passwords.
- SSE streams use a 15-second keep-alive comment, a 1-second database poll, and `Last-Event-ID` resume; the first connect does not replay existing notifications.
- The SSE endpoint is excluded from rate limiting and audit logging; REST endpoints retain both.
- Production deployment uses ASGI (`uvicorn config.asgi:application` or `daphne`); the development WSGI server is acceptable for the local demo.
- MySQL 8+ or MariaDB 10.6+ with `utf8mb4` and `PyMySQL` as the Django driver.

## 5. Optional features

1. Chart.js sales analytics on the vendor dashboard, sourced from `/api/vendor/metrics/`.
2. CSV/PDF sales reports from the vendor report endpoints.
3. Real-time SSE notifications with an unread bell, toast alerts, and a cursor-paginated inbox.

## 6. Success criteria

- Automated tests pass on MySQL 8+ or MariaDB 10.6+.
- Checkout never oversells stock under concurrent requests.
- Notifications appear in the correct recipient's bell and toast without a page refresh, and resume from `Last-Event-ID` after reconnect.
- Cross-vendor object access is denied.
- Rubric requirements for backend, frontend, JavaScript, security, and documentation are demonstrable.

## 7. Acceptance trace

| Requirement | Implemented behavior |
| --- | --- |
| Multi-role authentication | `CUSTOMER`, `VENDOR`, and `ADMIN` roles enforced by `RoleAccessMiddleware` |
| Dynamic catalog filtering | `/api/catalog/products/` with search, category, price, and rating filters |
| Persistent cart | Anonymous `session_key` cart merged into the customer cart after login |
| Async cart updates | Fetch-based add, update, and remove operations with CSRF tokens |
| Atomic checkout | Locked stock rows, price snapshots, per-vendor orders, payments, stock movements |
| Vendor analytics | `/api/vendor/metrics/` powers the optional Chart.js revenue chart |
| Real-time notifications | `/api/notifications/stream/` streams session-authenticated SSE events with resume, keep-alive, and 1-second polling |
| Notification inbox | `/api/notifications/`, `/api/notifications/<id>/read/`, and `/api/notifications/read-all/` provide cursor pagination and read state |
| Vendor status updates | `PATCH /api/vendor/orders/<id>/status/` updates owned vendor orders and notifies the customer |
| Owner scoping | Vendor product, inventory, and order querysets are filtered by vendor profile |
| Reporting | CSV and PDF sales exports generated server-side as an optional feature |
| Security hardening | RBAC, CSRF, ownership checks, rate limiting, audit logging, hashed passwords (core hardening) |
| Responsive UI | Bootstrap 5 grids and reusable `app-card` components |
