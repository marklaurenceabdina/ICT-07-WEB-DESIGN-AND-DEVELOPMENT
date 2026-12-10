# ICT07 Marketplace

A multi-vendor B2B commerce and inventory platform built for ICT 07: Web Design and Development.

## Quick start

From `project-root/`, run:

```powershell
.\dev.bat
```

`dev.bat` creates the virtual environment if needed, copies `.env.example` to `.env`, installs dependencies when imports are missing, applies migrations, seeds demo data, and serves `http://127.0.0.1:8000`.

## Manual setup

1. Create and activate a virtual environment:
   ```powershell
   py -3.13 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
2. Install dependencies:
   ```powershell
   python -m pip install -r requirements.txt
   ```
3. Create the local environment file:
   ```powershell
   Copy-Item .env.example .env
   ```
4. Apply migrations and seed demo data:
   ```powershell
   cd backend
   python manage.py migrate
   python manage.py seed_demo
   ```
5. Run the server:
   ```powershell
   python manage.py runserver 127.0.0.1:8000
   ```

The development WSGI server is acceptable for the SSE demo. For deployment, use an ASGI server from `backend/`, for example `uvicorn config.asgi:application` or `daphne config.asgi:application`, because notification streams are long-lived.

The project uses Python 3.13+ and Django 6.1.x with MySQL 8+ (or MySQL-compatible MariaDB 10.6+) through the pure-Python `PyMySQL` driver.

## Demo accounts

| Role | Username | Password |
| --- | --- | --- |
| Admin | `admin` | `AdminPass123!` |
| Vendor 1 | `vendor1` | `VendorPass123!` |
| Vendor 2 | `vendor2` | `VendorPass123!` |
| Customer | `customer` | `CustomerPass123!` |

## Feature map

- Customer: async catalog filtering by search, category, price, and rating.
- Customer: persistent anonymous cart merged into the user cart after login.
- Customer: async add, update, and remove cart operations.
- Customer: atomic checkout creating one parent order and one order per vendor.
- Vendor: product/inventory management and order fulfillment.
- Admin: vendor approval/suspension and audit log review.
- All roles: real-time SSE notifications with an unread bell, toasts, and a cursor-paginated inbox.
- Core security hardening: RBAC middleware, owner-scoped querysets, CSRF Fetch helper, rate limiting, audit logging.

## Optional features

1. Chart.js sales analytics on the vendor dashboard (`GET /api/vendor/metrics/`).
2. CSV/PDF sales reports (`GET /api/vendor/reports/sales.csv/`, `GET /api/vendor/reports/sales.pdf/`).
3. Real-time SSE notifications (`GET /api/notifications/stream/`) with `ORDER_PLACED`, `ORDER_STATUS`, `LOW_STOCK`, and `ORDER_CANCELLED` events.

## Pages

| Path | Purpose |
| --- | --- |
| `/` | Public catalog and filters |
| `/accounts/signup/` | Customer/vendor registration |
| `/accounts/login/` | Login with anonymous cart merge |
| `/cart/` | Cart detail |
| `/checkout/` | Checkout form |
| `/orders/` | Customer order history |
| `/vendor/` | Vendor dashboard and Chart.js sales chart |
| `/vendor/products/` | Vendor product/inventory management |
| `/vendor/orders/` | Vendor incoming orders |
| `/platform/` | Admin approvals and audit log |

## API

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/health/` | Health check |
| `GET` | `/api/catalog/products/` | Filtered product JSON |
| `POST` | `/api/cart/items/` | Add cart item |
| `PATCH`, `DELETE` | `/api/cart/items/<id>/` | Update/remove cart item |
| `GET` | `/api/customer/orders/` | Filtered, paginated customer orders |
| `POST` | `/api/customer/orders/<id>/cancel/` | Cancel a cancellable owned order |
| `GET` | `/api/notifications/` | Cursor-paginated notification inbox (`limit`, `cursor`) |
| `POST` | `/api/notifications/<id>/read/` | Mark one notification read |
| `POST` | `/api/notifications/read-all/` | Mark all unread notifications read |
| `GET` | `/api/notifications/stream/` | Authenticated SSE notification stream |
| `GET`, `PATCH` | `/api/vendor/products/<id>/` | Owned product detail |
| `PATCH` | `/api/vendor/inventory/<id>/` | Owned inventory update |
| `PATCH` | `/api/vendor/orders/<id>/status/` | Update owned vendor order status |
| `GET` | `/api/vendor/metrics/` | Chart data, inventory levels, recent orders |
| `GET` | `/api/vendor/reports/sales.csv/` | CSV sales export |
| `GET` | `/api/vendor/reports/sales.pdf/` | PDF sales export |
| `POST` | `/api/admin/vendors/<id>/approval/` | Approve or suspend vendor |

All state-changing Fetch calls must use `static/js/api.js`, which sends the CSRF token. See `docs/API.md` for headers and payloads.

## Real-time notifications

`GET /api/notifications/stream/` is an authenticated SSE stream opened with `EventSource`. The same-origin session cookie authenticates it; a `GET` needs no CSRF token, and anonymous requests receive JSON `401`. Client headers are `Accept: text/event-stream` and `Cache-Control: no-cache` (set automatically by `EventSource`); response headers are `Content-Type: text/event-stream`, `Cache-Control: no-cache`, and `X-Accel-Buffering: no`. Event types are `ORDER_PLACED`, `ORDER_STATUS`, `LOW_STOCK`, and `ORDER_CANCELLED`, and each `data` payload is exactly:

```json
{"id":42,"type":"ORDER_PLACED","title":"New vendor order","message":"Order ORD-123456 contains 2 x Wireless Keyboard.","link":"/vendor/orders/7/","created_at":"2026-11-30T12:34:56+00:00"}
```

The first connect does not replay older notifications. On reconnect, `Last-Event-ID: 42` asks for only that recipient's rows with a larger id, in ascending order. The stream writes a keep-alive comment every 15 seconds and polls the database once per second. Notification rows are created via `transaction.on_commit(...)`, so events are emitted only after the originating transaction commits. The SSE endpoint is excluded from rate limiting and audit logging; other API endpoints keep the normal middleware rules.

The REST inbox backs the bell and badge:

| Endpoint | Response shape |
| --- | --- |
| `GET /api/notifications/?limit=20&cursor=42` | `{"items": [{"id": 42, "type": "ORDER_PLACED", "title": "...", "message": "...", "link": "/orders/9/", "created_at": "..."}], "next_cursor": 42 or null}` |
| `POST /api/notifications/<id>/read/` | `{"ok": true, "id": 42, "is_read": true}` |
| `POST /api/notifications/read-all/` | `{"ok": true, "updated": 3}` |
| `PATCH /api/vendor/orders/<id>/status/` | `{"id": 7, "status": "SHIPPED", "status_label": "Shipped", "updated_at": "..."}` |

Run `uvicorn config.asgi:application` or `daphne config.asgi:application` from `backend/` in production. The development command `python manage.py runserver 127.0.0.1:8000` is acceptable locally.

## Notification demo

1. Open two browser windows and log in as `vendor1` in one and `customer` in the other.
2. In the customer window, add a `vendor1` product to the cart and place the order through `/checkout/`.
3. In the vendor window, confirm the bell badge increments and an `ORDER_PLACED` toast appears without a refresh; its link opens `/vendor/orders/<id>/`.
4. Optionally, in the vendor window, update the order status with `PATCH /api/vendor/orders/<id>/status/` and `{"status": "SHIPPED"}`.
5. In the customer window, confirm an `ORDER_STATUS` toast and updated bell badge without a refresh; use the read or read-all endpoint to clear the badge.

## MySQL setup

Create a MySQL database, then set `DATABASE_URL` in `.env`. The default `.env.example` / fresh `dev.bat` setup uses local XAMPP/MariaDB root with an empty password:

```text
DATABASE_URL=mysql://root:@127.0.0.1:3306/ict07_marketplace
```

If your MySQL user/password differ, edit `.env` accordingly (for example `mysql://USER:PASSWORD@127.0.0.1:3306/ict07_marketplace`).

Example local command:

```sql
CREATE DATABASE ict07_marketplace CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

Then run:

```powershell
cd backend
python manage.py migrate
python manage.py seed_demo
python manage.py test
```

The checkout concurrency test uses `SELECT ... FOR UPDATE`, which is supported by MySQL and MariaDB.

## Structure

```text
project-root/
  backend/
    manage.py
    config/
    app/
  static/
    css/
    js/
  templates/
  docs/
  .env.example
  .gitignore
  database_seed.sql
  README.md
  dev.bat
```

## Verification

From `project-root/backend`:

```powershell
& "..\.venv\Scripts\ruff.exe" check ..\..
& "..\.venv\Scripts\python.exe" manage.py check
& "..\.venv\Scripts\python.exe" manage.py makemigrations --check --dry-run
& "..\.venv\Scripts\python.exe" manage.py test
```
