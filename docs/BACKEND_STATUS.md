# Mrs. Hosur 2027 backend: build status

**Date:** 17 November 2026
**Scope:** `BACKEND_BUILD_SPEC.md` (final scope, 17 Nov 2026)
**Stack:** Django 6.1 + Django REST Framework, PostgreSQL (driver psycopg 3), Python 3.13+
**Test status:** 61 automated tests on PostgreSQL: 59 passed, 2 skipped while the temporary demo OTP is on. They include real parallel-transaction tests.

This document covers:
- how to run the backend;
- what is built;
- what still runs on mock providers;
- which open decisions use a default until the project owner decides (section 4).

---

## 1. Running it locally

| Step | Command (PowerShell) |
|---|---|
| PostgreSQL | A local PostgreSQL server with a database and an application user (see `.env.example`) |
| Activate the venv | `D:\rotary_api_project\venv\Scripts\Activate.ps1` |
| Apply migrations | `cd D:\rotary_api_project\backend`, then `python manage.py migrate` |
| Start the API | `python manage.py runserver 127.0.0.1:8000` |
| Run the tests | `python -m pytest` |
| Seed data (safe to re-run) | `python manage.py seed_content` |
| Create an admin | `python manage.py create_admin --name "Name" --email you@example.com --role super_admin` (prints a one-time password) |
| Scheduled jobs | `python manage.py run_jobs --loop` in its own window (or every minute from Task Scheduler) |

**`run_jobs` does four things:**
- expires 10-minute ticket holds;
- retries WhatsApp and email deliveries;
- re-checks pending payments;
- completes requested refunds.

**Credentials:**
- **Database:** the app connects as the application user named in `.env` (`DB_USER`) to `DB_NAME` on PostgreSQL. The password is only in the project `.env`, which is git-ignored.
- **Superuser:** the PostgreSQL `postgres` password is never stored in the project.

**Useful URLs:**
- `http://127.0.0.1:8000/docs`: Swagger, listing every API path
- `http://127.0.0.1:8000/health`
- `http://127.0.0.1:8000/django-admin/`: Django admin site, super admins only

**Connecting the frontend:** in `mrs-hosur-web/.env`, set:
```
VITE_USE_MOCKS=false
VITE_API_BASE_URL=http://127.0.0.1:8000/api/v1
```
CORS already allows `http://localhost:5173`.

**Development behaviour:**
- **OTP codes** are printed in the API server console (`[DEV SMS] ...`).
  - Set `DEV_FIXED_OTP=123456` in `.env` to make every code `123456`. The frontend's browser tests need this.
  - It only works while `DEBUG=True`, and production refuses to start with it set.
- **Payments** use the mock bank page (`/api/v1/payments/mock/<order_id>`) with **Pay successfully / Fail / Leave pending** buttons.
  - That page sends a signed server-to-server callback, like a real bank.
  - It exists only while `DEBUG=True` and `PAYMENT_GATEWAY=mock`.
- **Real bank in test mode:** set `PAYMENT_GATEWAY=omniware` to use the Federal Bank / Omniware test kit (section 3).
- **WhatsApp messages** are logged, not sent (mock provider). **Emails** print to the console, with the PDF attached.

## 2. What is built

**Every active endpoint in the final spec (A01–A74, P1, P4)** is implemented. **The removed endpoints return 404:**
- the selection workflow and bulk status changes;
- offline payment verification;
- session attendance and session notify;
- the messaging module;
- complimentary passes.

**API conventions used throughout:**
- no trailing slashes;
- the `{items, page, page_size, total}` list format;
- the `{error:{code, message, fields}}` error format;
- money in paise;
- times in `+05:30`.

| Area | Built |
|---|---|
| Foundation | **Admin users:** custom admin user model, role permissions on every admin route. **Tokens:** JWT (60 min) with opaque refresh tokens (30 days), rotated on every refresh, with reuse detection. **Plumbing:** rate limits, contract error handler and pagination, `/health`, `/docs` |
| Contestant login | OTP send/verify (hashed codes, 5-minute expiry, 5 attempts, send limits), refresh, logout |
| Registration | **Lifecycle:** `draft` → `submitted` or `waitlisted` only. **Saving:** draft with per-field validation; editable only while a draft. **Uploads:** photo and ID proof only; type checked from content; 10 MB limit; resized; EXIF/GPS removed; HEIC converted. **Submit:** every rule in the spec's order; `RCA27-0001` numbering under a row lock; waitlist |
| Seats | A seat is taken by a submitted registration whose payment succeeded. Seats are re-checked when the payment order is created (`409 seats_full`) |
| Payments (online only) | **Gateway:** adapter with the mock and **Omniware (Federal Bank)**. **Safety:** order reuse (no double charges); success only after a verified callback **and** a status check; idempotent updates; every callback stored. **Jobs:** re-check of pending payments. **Refunds:** requested at the bank, counted when completed. **Receipt:** PDF |
| E-pass | Issued when the payment succeeds (QR token plus PDF). Download returns `403` until the payment has succeeded. A full refund invalidates it |
| Automatic delivery | **What:** the e-pass PDF, and one PDF per pass order. **Channels:** WhatsApp and email, each independent. **Duplicates:** an idempotency key per channel, so a repeated callback never sends twice. **Retries:** back-off of 1, 5, 15, 60 minutes, at most 5 attempts; permanent errors stop. **Visibility:** deliveries are shown on each audience order |
| Admin | **Dashboard and contestants:** stats (exactly the 4 spec fields, cached 60 s); list, search, filter and sort; CSV/XLSX export; profile with files, payments and notes; file viewer. **Staff and audit:** staff users (no self-demotion); audit log for every admin write |
| Sessions | **Schedule only:** numbered automatically, renumbered on delete. **Joining link:** visible to contestants with a submitted registration |
| Content | 12 content keys including `event`, with draft and publish. **Public site:** built from published content. **Pages:** legal pages. **Also:** image upload, sponsors, enquiries, announcements (everyone, submitted or waitlisted) |
| Tickets | **Buying:** 4 categories; 10-minute holds; capacity locking (no overselling, tested with parallel buyers); coupons counted when the order is paid; pass PDFs with QR. **Late payment:** a payment after the hold expired is honoured if seats remain, otherwise auto-refunded. **Admin:** cancel a pass (cancelling all passes cancels the order); refunds (a full refund cancels the passes); resend (a new delivery each time); stats with revenue; export (one row per pass) |
| Check-in | **One scan endpoint:** contestant e-pass (QR token **or typed reg no**, valid only once paid) and audience passes. **Repeats:** scan-once, with repeat-scan answers. **Stats:** expected = paid contestants |

**Database migrations:** only additions; nothing is dropped.
- **Kept read-only:** old columns and rows for offline payments, `payment_ack` files, complimentary orders and attendance.
- **Mapped:** old registration statuses become `submitted`, with the old value recorded in the status history.

## 3. Payment gateway: Omniware (Federal Bank)

**Built and tested against the bank's test kit on 17 Nov 2026:**
- the payment link;
- browser return with a hash check (success and failure);
- status API;
- refund and refund status;
- protection against double refunds.

**Settings (`.env`):** `PAYMENT_GATEWAY`, `OMNIWARE_BASE_URL`, `OMNIWARE_API_KEY`, `OMNIWARE_SALT`, `OMNIWARE_MODE` (TEST/LIVE), `OMNIWARE_LINK_MINUTES`, `OMNIWARE_DEFAULT_CITY`, `OMNIWARE_DEFAULT_ZIP`. Production requires LIVE mode.

**Addresses:**
- **Browser return:** `/api/v1/payments/return/omniware`. It verifies, records, then redirects with a 303 to the frontend's `/payment/return` or `/tickets/return` page.
- **Server-to-server callback:** set this in the Omniware portal: `https://<api-domain>/api/v1/payments/callback/omniware`.

**Open with the bank:**
- who pays the gateway charges;
- the status-API hash format;
- whether the webhook also fires for failed payments;
- IP whitelisting in live;
- the city/PIN defaults;
- the live kit, which needs the production domain, a server with a fixed IP, and the Shipping & Delivery and Disclaimer pages.

## 4. Not built yet (waiting on decisions or providers)

| Item | Waiting for |
|---|---|
| Real WhatsApp (Meta Cloud API or a BSP), SMS (DLT) and email provider | Accounts and credentials; Meta approval of the `finale_pass` and `ticket_confirmed` templates with a PDF header (spec D4) |
| WhatsApp / email delivery-status webhooks (`delivered`, `read`) | The provider accounts |
| S3-compatible file storage (files are currently on local disk under `var/`) | Storage provider decision |
| Celery + Redis (jobs currently run through `run_jobs`) | Optional; the job functions are ready for a worker |
| Ticket reminder the day before the finale | Optional (spec 11) |

## 5. Defaults in use until the owner decides (spec section 14)

| # | Question | What the code does now |
|---|---|---|
| D1 | How a waitlisted contestant gets a seat | Waitlist is off by default. If switched on, a freed seat (full refund) moves the oldest waitlisted registration to `submitted` and asks them to pay |
| D2 | GST | Registration: `gst_percent` from settings, added on top and shown on the receipt. Passes: price inclusive |
| D5 | Who sees the session joining link | Contestants with a submitted (non-draft) registration |
| D7 | Signed link lifetime | Photo thumbnails 24 h; ID proofs and documents 10 min |
| D8 | Exports | Synchronous download |
| D9 | When a coupon counts as used | At payment success |
| D10 | Late payment after the hold expired, category full | Automatic refund; order marked `refunded` |
| D11 | Check-in volunteers seeing audience totals | No (`A66` stays SA, A, V) |
| — | Payments list for viewers | Not allowed (SA, A only, per spec 3.4) |
| — | Check-in by typed reg no | Allowed (spec 5.5); staff only and audited |

## 6. Bugs caught during the build

- **Lost security counters.** OTP attempt counts, admin lockout counts and refresh-token reuse revocation were saved and then an error was raised inside the same transaction, which rolled them back. All three now save before raising, and tests cover each.
- **Exports returned 404.** DRF used `?format=csv` as its own renderer switch. Turned off, so exports work.
- **Wrong error code.** Any database uniqueness clash at submit was reported as `duplicate_email`. Now only a real email clash is.
