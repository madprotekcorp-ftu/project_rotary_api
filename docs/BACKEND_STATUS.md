# Mrs. Hosur 2027 backend: build status

**Date:** 16 November 2026
**Stack:** Django 6.1 + Django REST Framework, MySQL 8.4 (InnoDB), Python 3.13
**Test status:** 32 automated tests, all passing on MySQL. They include real parallel-transaction tests.

This document covers:
- how to run the backend;
- what is built;
- what still runs on mock providers;
- which open decisions were given a **provisional assumption** so the build could go ahead.

Every assumption is listed in section 4 with an ID. Each can be changed once the project owner decides.

---

## 1. Running it locally

| Step | Command (PowerShell) |
|---|---|
| Start MySQL (portable dev server, after a reboot) | `C:\Users\ELCOT\mysql-dev\start-mysql.ps1` |
| Stop MySQL | `C:\Users\ELCOT\mysql-dev\stop-mysql.ps1` |
| Activate the venv | `D:\rotary_api_project\venv\Scripts\Activate.ps1` |
| Start the API | `cd D:\rotary_api_project\backend`, then `python manage.py runserver 127.0.0.1:8000` |
| Run the tests | `cd backend`, then `python -m pytest` |
| Seed data (safe to re-run) | `python manage.py seed_content` |
| Create an admin | `python manage.py create_admin --name "Name" --email you@example.com --role super_admin` (prints a one-time password) |
| Run scheduled jobs | `python manage.py run_jobs` (or `--loop`): expires 10-minute ticket holds, re-checks pending payments |

**MySQL credentials:**
- Root password: `C:\Users\ELCOT\mysql-dev\ROOT_PASSWORD.txt`. Move it to a password manager.
- App account password: only in the project `.env`, which is git-ignored.

**Useful URLs:**
- `http://127.0.0.1:8000/docs`: Swagger, listing all 68 API paths
- `http://127.0.0.1:8000/health`
- `http://127.0.0.1:8000/django-admin/`: Django admin site, super admins only

**Connecting the frontend:** in `mrs-hosur-web/.env`, set:
```
VITE_USE_MOCKS=false
VITE_API_BASE_URL=http://127.0.0.1:8000/api/v1
```
CORS already allows `http://localhost:5173`.

**Development behaviour:**
- **OTP codes** are printed in the API server console (`[DEV SMS] ...`). No SMS is sent.
- **Payments** go to a mock bank page (`/api/v1/payments/mock/<order_id>`) with **Pay successfully / Fail / Leave pending** buttons. That page then sends a signed server-to-server callback, exactly like a real bank. It exists only while `DEBUG=True`.
- **WhatsApp messages** are logged, not sent (mock provider). **Emails** print to the console. Every message appears in the admin Communication delivery log.

## 2. What is built

**Every endpoint in the shared contract v1 (A01–A75) plus P1 (admin logout) and P4 (announcements)** is implemented. All of them use:
- no trailing slashes;
- the `{items, page, page_size, total}` list format;
- the `{error:{code, message, fields}}` error format with lowercase codes and single-string field messages;
- money in paise;
- times in `+05:30`.

| Area | Built |
|---|---|
| Foundation | Custom admin user model; JWT (60 min) with opaque refresh tokens (30 days) **rotated on every refresh**, with reuse detection; role permissions on every admin route; rate limits; IST output; contract error handler and pagination; `/health`; `/docs` |
| Contestant login | OTP send/verify (hashed codes, 5-minute expiry, 5 attempts, send limits), refresh, logout |
| Registration | Draft, per-field validation on save, uploads (type checked from content, 10 MB, resized, EXIF/GPS removed, HEIC converted, 10-minute signed URLs), submit with every rule in the spec's order, `RCA27-0001` numbering under a row lock, waitlist, resubmission after "needs changes" |
| Payments | Gateway adapter + **mock gateway**; order reuse (no duplicate charges); signed callback + status check before success; idempotent updates; re-check job; offline verification; refunds; receipt PDF |
| Admin | Stats (cached 60 s), list/search/filter/sort, CSV/XLSX export, profile, status and bulk status, notes, file viewer, staff users (no self-demotion), audit log for every admin write |
| Sessions | Sessions 1–4, attendance (shortlisted only), contestant schedule with attendance, notify |
| Messaging | 13 templates (12 from the spec + `general`), broadcast with the same filters as the contestant list, delivery log |
| Content | 12 content keys including `event`, with draft and publish; public site composed from published content; legal pages; image upload; sponsors; enquiries; announcements |
| Tickets | 4 categories; 10-minute holds; capacity locking (no overselling, tested with parallel buyers); coupons; pass PDFs with QR; complimentary passes; cancelling a pass; refunds; late payment after expiry (honoured or auto-refunded); stats; export |
| Check-in | One scan endpoint for contestant e-passes and audience passes; scan-once; repeat-scan answers; stats |

## 3. Not built yet (waiting on decisions or providers)

| Item | Waiting for |
|---|---|
| Real bank gateway adapter | Bank documentation and sandbox (you will provide) |
| Real WhatsApp (Meta Cloud API), SMS (MSG91/DLT), email provider | Accounts and credentials (you will provide) |
| S3-compatible file storage (files currently on local disk under `var/`) | Storage provider decision (PD-06) |
| Celery + Redis (messages are currently sent synchronously; jobs run via `run_jobs`) | Redis on Windows decision (PD-07) |
| Automatic reminders: payment 24 h/72 h, session reminders, ticket day-before, ID-proof purge 90 days after the finale | PD-19 (meaning of "unpaid drafts"), PD-27 (lead times), finale date (NEW-2) |
| P2 coupon pre-check, P3 `GET /me`, P5 check-in lookup | Owner decisions (Q18, Q20/Q58, Q22) |
| WhatsApp delivery-status webhook | Meta account |

## 4. Provisional assumptions (change any of them on request)

| ID | Open item | What the code does now |
|---|---|---|
| A-01 | **NEW-1 seat capacity (critical)** | As the spec is written: seats used = submitted registrations with payment `success` or `offline_pending`, checked at submit. Online payments still pending are **not** counted |
| A-02 | GST (PD-11) | GST is **added on top of** the fee (matches the frontend display). The default GST is 0 % until the super admin sets it |
| A-03 | Status changes (PD-16) | A successful payment updates `payment_status` only. Admins set `payment_verified` themselves, and only when the payment has succeeded. Admins may also set `under_review` and `submitted` (used to promote someone from the waitlist) |
| A-04 | Resubmission (NEW-4, Q25) | Back to `submitted`; reg no and payment kept; admin note cleared; the deadline still applies |
| A-05 | Waitlist (PD-17) | Waitlisted registrations get a reg no and do not pay |
| A-06 | QR token (NEW-6) | Created when a contestant is shortlisted |
| A-07 | Finalist-only check-in (PD-24) | E-pass download and contestant check-in require `shortlisted`; otherwise 409 `not_eligible` ("not a finalist") |
| A-08 | Manual check-in (Q22) | Only QR tokens and pass codes are accepted; reg numbers are not (security) |
| A-09 | Viewer and ID proofs (DC-04) | As the spec says: viewers can open ID proofs. **Needs explicit owner approval** |
| A-10 | File types (Q10/Q11) | HEIC ID proofs accepted and converted to JPG; WEBP photos accepted |
| A-11 | Refresh rotation (CC-01) | On; the frontend stores the rotated token |
| A-12 | Password change | Ends the admin's other sessions |
| A-13 | Repeated holds (Q19) | A new order by the same buyer in the same category releases their earlier unpaid hold |
| A-14 | Coupons (Q18) | Passes only; counted when the order is paid; a used coupon removed in settings is deactivated, not deleted |
| A-15 | Complimentary recipients (Q20) | Linked to the OTP account for that mobile, so they see their passes after logging in |
| A-16 | Cancelling one pass (Q55) | No money refund |
| A-17 | Registration refund (NEW-8) | `payment_status` becomes `refunded`; registration status unchanged |
| A-18 | Exports (Q40) | Synchronous download |
| A-19 | Stats (Q41) | `total` includes drafts; revenue is net of refunds; `per_day` runs from the first submission to today, zero-filled; `days_to_finale` comes from the published event content (null until it's set) |
| A-20 | Announcement audience | Empty = everyone with a submitted registration; otherwise one status |
| A-21 | Meeting links (Q57) | Only shortlisted contestants receive `meeting_link` |
| A-22 | My passes (Q20) | Expired orders are not listed |
| A-23 | Sessions | At most 4; numbers assigned automatically; a session with attendance cannot be deleted |
| A-24 | Defaults | Seat limit 100 and no deadline until the super admin sets them (PD-09) |
| A-25 | Session notify (PD-26) | Goes to shortlisted contestants |
| A-26 | Broadcast | A `general` template was added; Meta approval is pending (Q28) |
| A-27 | New admins | Flagged `must_change_password`; not enforced, because the frontend has no screen for it (CC-06) |
| A-28 | Error statuses (CC-04) | `validation_error` 422, OTP errors 400, business conflicts 409, lockout 429 |

## 5. Bugs caught during the build

- **Lost security counters.** OTP attempt counts, admin lockout counts and refresh-token reuse revocation were saved and then an error was raised inside the same transaction, which rolled them back. All three now save before raising, and tests cover each.
- **Exports returned 404.** DRF used `?format=csv` as its own renderer switch. Turned off, so exports work.
- **Wrong error code.** Any database uniqueness clash at submit was reported as `duplicate_email`. Now only a real email clash is.
