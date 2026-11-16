# MRS HOSUR 2027: Project Understanding Report

| Item | Value |
|---|---|
| Status | **Approved** by the project lead, 15 November 2026 (with the decisions in section 0) |
| Audience | Project owner (review) and backend developers new to the project |
| Sources | **(S)** *Mrs. Hosur 2027 – Backend Development Spec* (18 pages, FastAPI edition). **(B)** `docs/MRS_HOSUR_2027_DJANGO_BACKEND_BLUEPRINT.md` (section numbers given as §n). The `rotary_api_project` repository |
| Not available | The PRD and the Frontend Development Spec. Nothing here is taken from them |
| Scope | Understanding only. Nothing described here is implemented yet, unless stated |

Items marked **NEW** were found during this analysis and are not in the blueprint. They are **unresolved** and need decisions from the project owner. This report deliberately proposes no solutions for them.

---

## 0. Approved decisions and design concerns (15 November 2026)

### 0.1 Approved development order

This order **supersedes the phase numbering in blueprint §27**. The blueprint document itself has not been renumbered yet.

| New phase | Content | Blueprint phase |
|---|---|---|
| P1 | Environment and MySQL setup | P1 |
| P2 | Django API foundation | P2 |
| P3 | Database models and migrations | P3 |
| **P4** | **Contestant OTP authentication** | was P5 |
| **P5** | **Registration APIs** | was P6 |
| **P6** | **File uploads, mock payments and receipts** | was P7–P9 |
| P7+ | Remaining modules, in dependency order (admin auth, admin dashboard, payments admin, sessions and attendance, messaging, content/settings/users/audit, QR and check-in, audience passes, bank adapter, production messaging, security review, deployment) | was P10–P20 |

Each phase is implemented and tested, then approved, before the next one starts.

**Public APIs** may be developed independently wherever their contract is defined well enough. **Missing response structures will not be invented.**

| Public endpoint | Contract defined enough? |
|---|---|
| `GET /public/pages/{slug}` → `{title, body_markdown}` | Yes |
| `POST /public/sponsor-enquiries` `{name, company, phone, email, message}` → 201 | Yes |
| `GET /public/ticket-categories` | Yes (needs the ticket models from P3) |
| `GET /public/site` | **No.** The `event` object and the item shapes of `guests[]`, `gallery[]` and `faqs[]` are undefined (PD-18 / FQ-12, NEW-2) |

### 0.2 Design concerns recorded

| ID | Concern | Status |
|---|---|---|
| **DC-01** | `GET /me/registration` **creates a draft** on first call (S). A GET that changes server state goes against HTTP semantics: GET is meant to be safe and idempotent, and prefetching, retries or caching layers may trigger it unexpectedly. | **Flagged.** The original contract is preserved and implemented as written until the frontend developer and owner approve any change |
| **DC-02** | Registration seat capacity (**NEW-1**) | **CRITICAL business decision**, unresolved (section 10.3) |
| **DC-03** | A Payment must belong to **exactly one** of a Registration **or** a TicketOrder, consistent with its `purpose` | **Accepted as a design rule.** To be enforced in model validation and a database `CHECK` constraint (P3) |
| **DC-04** | **Viewer access to ID proofs.** S makes ID proofs visible to `super_admin`, `admin` **and `viewer`** | **Flagged for explicit owner approval.** S is followed unless the owner decides otherwise. A decision is needed before the admin file-access endpoint is built |
| **DC-05** | All changes to the original contract (CC-01…CC-08 and any future ones) | **Subject to approval** by the owner and the frontend developer. None will be built until approved |

---

## 1. Project overview

### What Mrs. Hosur 2027 is
Mrs. Hosur 2027 is a **pageant for married women** in and around Hosur, run by a club; the project is named the "Rotary Event Ticketing System". S never uses the word "pageant" in its description, but the evidence is consistent:

- only married applicants can submit (`marital_status` must be `married`, otherwise `not_eligible`);
- the form asks `pageant_before`, talents, an Instagram handle, a 100–150-word introduction and 1–5 photos;
- there are declarations for rehearsals and media consent;
- the site shows prizes, eligibility, guests and mentors;
- there is a **finale**, with contestant e-passes and paid audience passes.

### Purpose of the platform
It is one system that runs the event end to end:

1. **Publishes the event website content** through the API: hero, about, prizes, eligibility, guests, FAQs, gallery, sponsors, sessions, and legal pages (rules, terms, privacy, refund policy).
2. **Takes contestant applications online.** Applicants log in with a mobile OTP, fill in a multi-step form, upload documents, and pay a fee of ₹9,999 (999900 paise).
3. **Lets the organisers review and manage contestants:** statuses, notes, shortlisting, exports, offline payment checks and refunds.
4. **Runs the contestant programme:** up to four sessions (in person or online) with mentors, attendance, announcements, and WhatsApp/email notifications.
5. **Sells audience passes** in four categories (VIP, Platinum, Gold, Bronze), each with a fixed capacity and no seat selection.
6. **Runs event-day entry** by scanning contestant e-pass QR codes and audience pass QR codes.

### Problems it solves
| Today (implied by S) | With the platform |
|---|---|
| Applications on a Google Form (S: "from the club's Google Form") | A validated form with eligibility rules, duplicate checks, deadline and seat limit enforced on the server |
| Manual payment tracking | Bank gateway payments verified server-to-server, with offline payments verified by an admin, receipts, and refunds |
| Manual contestant communication | Template-based WhatsApp, email and SMS with a delivery log |
| Paper or spreadsheet shortlisting | Status workflow with history, notes, audit trail and exports |
| Entry control and ticket sales done by hand | QR e-passes and audience passes, protection against overselling, scan-once check-in |
| Developer needed for website edits | Admin-managed content with draft and publish |

### Who uses it
Public visitors, contestants, audience-pass buyers, and four kinds of club staff (`super_admin`, `admin`, `viewer`, `checkin`). There are also non-human actors: the bank's server, the background worker, and (only if CC-08 is approved) Meta's webhook.

### Expected outcomes (from the S acceptance checklist)
- Every endpoint matches the shared contract.
- Every eligibility rule is enforced.
- Payments are marked successful only after server verification.
- Viewer and checkin roles are restricted.
- Contestants are isolated from each other.
- Files are handled safely.
- Every admin write is audited.
- Tests pass.
- **100 concurrent registrations and 1,000 landing-page reads complete without errors.**

---

## 2. User roles and permissions

Roles come only from S:

| Term | Role in S | How they authenticate |
|---|---|---|
| Public visitor | (none) | No login |
| Contestant | Contestant (`type: contestant` token) | Mobile + OTP |
| **Ticket purchaser** | **The same contestant account.** S: "Login is the same mobile OTP as contestants (one account per mobile)". **Buying passes is not a separate role** | Mobile + OTP |
| Super administrator | `super_admin` | Email + password |
| Administrator | `admin` | Email + password |
| View-only staff | `viewer` | Email + password |
| Check-in staff | `checkin` | Email + password |

**Non-human actors** (not roles):

- **The bank's server** calls `POST /payments/callback/{gateway}`, authenticated by the bank's signature or checksum.
- **The Celery worker and scheduler** run background and scheduled jobs.
- **Meta's delivery-status webhook** exists only if CC-08 is approved.

### What each role can do
- **Public visitor:**
  - Read `/public/site`, `/public/pages/{slug}` and `/public/ticket-categories`.
  - Submit a sponsor enquiry (rate-limited to 20 per minute per IP).
- **Contestant:**
  - Their own registration only: create a draft, edit it (in `draft` or `needs_changes`, before the deadline), upload and delete files, submit.
  - Pay.
  - See published sessions with their own attendance, and announcements.
  - Download their receipt (once paid) and e-pass (once shortlisted).
  - Buy audience passes, view their own orders, and download pass PDFs.
- **super_admin:** everything, including settings, admin users, refunds and the audit log.
- **admin:**
  - Contestants: change statuses, bulk status changes, notes.
  - Verify offline payments, but **not refunds**.
  - Sessions, attendance, messages, content, sponsors, enquiries, check-in.
  - Ticket categories, complimentary passes, cancelling a pass, resending confirmations, but **not ticket refunds**.
- **viewer:** read-only access to stats, lists, profiles (**including ID proofs, see DC-04**), payments, exports and ticket stats/lists. **Every write returns 403.**
- **checkin:** the check-in scan and check-in stats only, plus their own account endpoints. **403 everywhere else.**

The full matrix, endpoint group by role, is in B §21.2.

**Seed admins:** 3 accounts are created at launch with `create_admin`, which prints a one-time password. Names and emails come from the club (PD-25).

---

## 3. Module explanation

| # | Module | Responsibility | Django app | Connects to |
|---|---|---|---|---|
| 1 | **Public website APIs** | Landing-page document: event, registration availability (`is_open`, deadline, seats total and left, waitlist, fee, GST), content sections, published sessions, guests, sponsors, gallery, FAQs. Legal pages. Sponsor enquiries | `content` (+ `events`, `registrations` for seats) | Site content, settings, sessions, sponsors, registrations (seat count), cache |
| 2 | **Contestant authentication** | Mobile identity: create the contestant on first verify, issue tokens, refresh, logout, `last_login_at` | `accounts` | OTP, refresh tokens, every `/me/*` and ticket endpoint |
| 3 | **OTP verification** | 6-digit code stored hashed, 5-minute expiry, max 5 wrong tries per code. Send limits: 1 per 30 s, 5 per hour per mobile **and** per IP | `accounts` | SMS (and WhatsApp if enabled), rate limiter (Redis) |
| 4 | **Contestant profile** | S has **no separate profile entity**. The "profile" is the Registration plus its status history (S: status history "Shown on profile"). The contestant record holds only `mobile` and `last_login_at` | `registrations` | Registration |
| 5 | **Registration submission** | Draft → partial saves by step → full validation → ordered rule checks → `reg_no` → payment start → "registration received" message | `registrations` | Settings (deadline, seats, prefix, sequence), payments, messaging, history |
| 6 | **Documents and uploads** | Photos (1–5), ID proof (exactly 1), payment acknowledgements (1–5, offline payments only). Real type checked from file content, 10 MB limit, photos converted to JPG at max 2000 px with EXIF/GPS removed, HEIC supported, private bucket, 10-minute signed URLs | `registrations` + `api` storage | Object storage, admin file access |
| 7 | **Status and history** | `draft → submitted → payment_verified → under_review → shortlisted / not_selected`, plus `needs_changes` and `waitlisted`. Every change writes `status_history` (and `audit_log` when an admin makes it) | `registrations` | Admin management, messaging, e-pass |
| 8 | **Payments** | Gateway adapter (mock first, then the bank), order with the amount set by the server, callback verification and status inquiry, re-check every 10 minutes for 24 hours, offline verification, refunds, receipt PDF. One integration serves registrations **and** ticket orders (`purpose`). **A payment belongs to exactly one of them (DC-03)** | `payments` | Registrations, tickets, settings, messaging, PDFs |
| 9 | **Admin authentication and permissions** | Email + password; 5 failures lock the account for 15 minutes; login limited to 10 per minute per IP; change password; JWT with role; server-side role checks | `accounts` | Every `/admin/*` endpoint, audit |
| 10 | **Admin dashboard** | `/admin/stats`, cached 60 s: total, submitted, paid, payment pending, shortlisted, revenue, seats left, days to finale, per-day counts | `registrations` | Registrations, payments, settings, cache |
| 11 | **Registration management** | List (filters, search, sort, pages), detail (files, payments, notes, history), status, bulk status, notes, CSV/XLSX export, admin file access | `registrations` | Messaging (status templates), audit, storage |
| 12 | **Sessions and event management** | Sessions 1–4: mode, times, venue or meeting link, mentor, publish flag. Notify (`session_update`) and reminders | `events` | Attendance, messaging, public site, `/me/sessions` |
| 13 | **Attendance** | Mark the set of present registration IDs for a session; contestants see `attended` | `attendance` | Sessions, registrations |
| 14 | **Announcements** | Shown on the contestant dashboard (`/me/announcements`); have an `audience_filter`. **The contract has no admin endpoint to create them** (CC-07) | `content` | Registrations (audience) |
| 15 | **Content management** | Keyed content (hero, about, prizes, eligibility, guests, FAQs, gallery, `page:*`) with draft and published versions; public image upload | `content` | Public site, public bucket, cache |
| 16 | **Sponsors and enquiries** | Sponsors by tier (title, gold, silver, partner) with order and active flag. Enquiries with a follow-up status | `content` | Public site |
| 17 | **WhatsApp messaging** | Meta-approved templates, one task per recipient, 3 retries with backoff, every attempt logged | `messaging` | All modules that send messages |
| 18 | **Email and SMS** | Email (Resend or SES) for confirmations and PDFs. SMS (MSG91, DLT-registered) mainly for OTP | `messaging` | OTP, payments, tickets |
| 19 | **PDFs and QR** | Receipt; e-pass (photo, name, `reg_no`, finale date and venue, QR of `qr_token`); audience pass (QR of `tickets.code`). Tokens are random 32-byte URL-safe strings | `api` helpers + app templates | Payments, registrations, tickets, check-in |
| 20 | **Check-in** | One scan endpoint: look up the e-pass `qr_token` first, then the ticket `code`. Records the time once and reports repeat scans. Check-in stats | `attendance` | Registrations, tickets |
| 21 | **Ticket categories** | Exactly 4, seeded inactive with capacity 0. Admins edit price, capacity, max per order, sale window and active flag. No adding or deleting categories | `tickets` | Orders, public list |
| 22 | **Ticket purchasing** | Order of one category with quantity; buyer name and email; amount computed on the server; coupon optional | `tickets` | Payments, coupons, messaging |
| 23 | **Capacity and holds** | available = capacity − passes in paid orders − passes in unexpired pending orders. 10-minute hold; a job **every minute** expires holds | `tickets` | Worker, payments |
| 24 | **Ticket payment and refunds** | Same gateway rules. On success: one pass row each, PDFs, `ticket_confirmed`. A full refund cancels all passes; cancelling a single pass frees a place | `tickets` + `payments` | Messaging, check-in |
| 25 | **Complimentary passes** | Admin issues free passes immediately with no payment, recording the admin and a note. **They count against capacity** | `tickets` | Audit |
| 26 | **Audit logs** | Every admin write: actor, action, entity, before/after, IP. Visible to super_admin only | `audit` | All admin writes |
| 27 | **System settings** | Single row: fee, GST %, deadline, seat limit, waitlist flag, `reg_no` prefix (RCA27), next sequence number. Edited by super_admin | `events` | Registration, payments, public site |
| 28 | **Coupons** | `code`, discount in paise **or** percent, max uses, used count, valid until. **Optional** (S). Used on ticket orders (`coupon_code`); edited through `/admin/settings` (`coupons[]`). Whether they apply to registration fees is not stated (PD-14) | `events` | Tickets (and maybe registration) |

---

## 4. Business workflows

The modules involved are shown in brackets. Each workflow covers success, failure, retry and duplicate cases where S defines them. Where S is silent, that is stated.

### W1. Visitor opens the website
1. The frontend calls `GET /public/site` [Public]. The backend assembles published content, availability, published sessions, sponsors and so on.
2. Legal pages come from `GET /public/pages/{slug}`; ticket categories from `GET /public/ticket-categories`.
3. Optionally, the visitor submits a sponsor enquiry with `POST /public/sponsor-enquiries`, which returns 201.

- **Failure:** an enquiry that fails validation returns 422 `validation_error`. Too many requests returns 429 `rate_limited`.
- **Not in S:** the structure of the `event` object and of the items in `guests`, `gallery` and `faqs` (PD-18 / FQ-12, NEW-2).

### W2. Contestant logs in with a mobile OTP
1. `POST /auth/otp/send {mobile}` [OTP]. The server creates a code, stores its hash, sends it by SMS (and WhatsApp if enabled), and returns `{sent:true, resend_after_seconds:30}`.
2. `POST /auth/otp/verify {mobile, otp}` creates the contestant if new, sets `last_login_at`, and returns `{access_token, refresh_token, contestant{id, mobile}}`.
3. Later: `POST /auth/refresh` and `POST /auth/logout` (204).

- **Failure:**
  - wrong code → `otp_invalid`
  - expired code → `otp_expired`
  - 5 wrong tries lock that code
  - send limit exceeded → `rate_limited`
- **Retry:** the user requests a new code within the limits.
- **Duplicate:** a code can be consumed only once.
- **Open question:** whether refresh rotates the refresh token (CC-01, a conflict inside S).

### W3. Contestant completes the registration
1. `GET /me/registration` creates a draft on the first call (**DC-01**) [Registration].
2. Repeated `PATCH /me/registration` calls send any subset of fields plus `step`. Only the fields sent are validated. Allowed only in `draft` or `needs_changes` and before the deadline.
3. `POST /me/registration/files` with `kind` (photo, id_proof, payment_ack) and `file` returns `{id, kind, url (signed, 10 min), size_bytes}`. `DELETE /me/registration/files/{file_id}` returns 204 (draft or needs_changes only).

- **Failure:** a field fails validation → 422. Wrong type or over 10 MB → rejected. Editing after the deadline or in the wrong status → rejected (HTTP status per CC-04).
- **Duplicate:** `GET` never creates a second draft (one registration per contestant).

### W4. Submission: validation and eligibility (`POST /me/registration/submit {payment_mode}`)
Checks run **in the order S gives**:

1. **Full validation:** all required fields, intro of 100–150 words, all 6 declarations true, 1–5 photos, exactly 1 ID proof, acknowledgements if paying offline. Failure → 422.
2. **Deadline passed** → 409 `registration_closed`.
3. **`marital_status` is not married** → `not_eligible`.
4. **Duplicate mobile or email among submitted registrations** → 409 `duplicate_mobile` / `duplicate_email`.
5. **Seats used ≥ seat limit** → `waitlisted` if the waitlist is on, otherwise 409 `seats_full`.
   - "Seats used" means submitted registrations with payment `success` or `offline_pending`.
   - See **NEW-1 (CRITICAL)**.
6. **Success:**
   - `reg_no` is assigned as `RCA27-0042` (the next sequence number, under a row lock);
   - status becomes `submitted`;
   - online payment: a payment order is created; offline payment: `payment_status = offline_pending`;
   - a history row is written;
   - "registration received" is queued.

Age is computed **on the server** from `dob` on the submit date; any value the client sends is ignored. The six declarations are stored with the time and IP.

- **Duplicate submit:** the row lock and unique constraints stop a second `reg_no` or double counting (B §8.4.1).
- **Open questions:**
  - the HTTP response for `waitlisted` (CC-03);
  - whether waitlisted registrations get a `reg_no` or pay (PD-17);
  - NEW-1, NEW-3, NEW-4.

### W5. Payment initiation (online)
1. `POST /payments/orders` (contestant token) [Payments]. The amount comes from settings, never from the client, and the order is created with the bank adapter.
2. It returns `{order_id, amount_paise, redirect_url}` or `{order_id, amount_paise, form_post{action, fields}}`. The frontend redirects or auto-submits the form.
3. The user pays on the bank's page.

- **Failure:** the gateway can't create the order → `payment_failed`.
- **Duplicate:** a second "pay" click reuses the open order (B recommendation; FQ-13).
- **Pending externally:** the bank's actual flow (B §17.2, B-03).

### W6. Payment callback verification
1. The bank calls `POST /payments/callback/{gateway}`. **The frontend never calls this.**
2. The server checks the signature or checksum, **then** calls `fetch_status` and compares the order ID and amount.
3. Only if both agree, under a row lock: payment → `success`, `bank_txn_id` stored, raw payload kept, registration `payment_status = success`.
4. The frontend polls `GET /payments/orders/{order_id}`, which returns `{status: created|pending|success|failed, reg_no}`.

- **Duplicate callbacks:** no further effect (idempotent).
- **Retry:** a worker re-checks `pending` orders every 10 minutes for 24 hours.
- **Failure:**
  - bad signature → rejected, no state change;
  - mismatch → not marked success, flagged;
  - the user's redirect to a "success" page **never** counts as payment.
- **Offline payments:** `POST /admin/payments/{id}/verify {approved, note}` by an admin.

### W7. Confirmation and notification
After payment success: the receipt PDF is generated (number, name, `reg_no`, amount, GST split, bank transaction ID, date) and emailed, and `payment_success` is sent. `GET /me/receipt.pdf` works only when paid.

Messages go through `send_message(registration_id, template_key, channels)`: 3 retries with backoff, every attempt written to `message_log`.

**Not in S:** whether `payment_verified` is set automatically on payment success (PD-16).

### W8. Admin review and management
1. Admin logs in (`/admin/auth/login`).
2. Dashboard: `/admin/stats`.
3. List: `/admin/registrations` with filters `status`, `payment_status`, `payment_mode`, `city`, `age_min`, `age_max`, `q`, `sort`, `page`, `page_size`. Detail: `/admin/registrations/{id}`.
4. Status change: `POST /admin/registrations/{id}/status {status, note}`. This writes history and audit, then queues the matching template (shortlisted, needs_changes with the note, not_selected).
5. Bulk change `POST /admin/registrations/bulk-status {ids[], status, note}` returns `{updated}`.
6. Notes: `POST /admin/registrations/{id}/notes {text}`, internal only.
7. Export: `GET /admin/registrations/export` (CSV or XLSX), with file links signed for 24 hours. Large exports run in the worker.
8. Unpaid-draft reminders go out automatically at 24 h and 72 h.

- **`needs_changes` loop:** the contestant edits and resubmits. Details are open (NEW-4).
- **Failure:** viewer or checkin attempting a write → 403.
- **Not in S:** allowed transitions (PD-16); what "unpaid drafts" means (PD-19); bulk response when some IDs fail (FQ-14).

### W9. Contestant receives the e-pass
Once **shortlisted**, the contestant downloads `GET /me/epass.pdf`. It shows their photo, name, `reg_no`, finale date and venue, and a QR code of `qr_token`. The `finale_pass` template tells them it's ready.

**Open questions:** NEW-2 (where the finale date and venue are stored) and NEW-6 (when `qr_token` is created).

### W10. Staff scan the contestant QR at the event
`POST /admin/checkin/scan {qr_token}` (super_admin, admin, checkin):
1. Look up the registration by `qr_token`.
2. Set `checked_in_at` **once**.
3. Return the registration (ID, `reg_no`, name, photo URL, status), `checked_in_at`, and `already_checked_in`.

- **Repeat scan:** `already_checked_in: true`.
- **Unknown code:** `not_found`.
- **Open:** whether a contestant must still be `shortlisted` at scan time (PD-24).
- **Stats:** `GET /admin/checkin/stats` returns `{expected, checked_in}`. Whether `expected` includes audience passes is FQ-16.

### W11–W12. Audience buys passes: reservation, payment, confirmation
1. Browse `GET /public/ticket-categories`. It returns `tickets_on_sale` and the four items with `available` and a status of `on_sale`, `sold_out` or `closed`.
2. Log in with OTP (same account type as contestants).
3. `POST /tickets/orders {category_id, quantity, buyer{name, email}, coupon_code}`:
   - checks inside a transaction with a category row lock;
   - creates a `pending` order with `expires_at` 10 minutes ahead;
   - returns `{order_id, order_no, amount_paise, expires_at, status}` plus `redirect_url` or `form_post`.
   - Errors: 409 `sold_out`, `exceeds_max_per_order` or `sale_closed`.
4. Payment: same gateway rules as W6, with `purpose = ticket_order`.
5. On success:
   - the order becomes `paid`;
   - one ticket row per pass is created, each with a random `code`;
   - pass PDFs are rendered;
   - `ticket_confirmed` goes out by WhatsApp and email with the PDFs.
6. The buyer views `GET /tickets/orders/{order_id}`, `GET /me/tickets` and `GET /me/tickets/{ticket_id}.pdf`.

- **Hold expiry:** a job every minute expires unpaid orders past `expires_at`.
- **Late success after expiry:** honoured if capacity remains, otherwise auto-refunded and flagged to admins.
- **Duplicates and concurrency:** the category lock means two buyers can never both take the last pass.
- **Error code** `hold_expired` exists (HTTP status per CC-04).

### W13. Audience pass QR check-in
The same scan endpoint looks up `tickets.code` when no e-pass matches:
- **Valid pass:** marked `used`, with the time and the scanner.
- **Second scan:** `ticket_used`, with the first scan time.
- **Cancelled pass:** `ticket_cancelled`.

The response includes `kind: ticket` and `ticket{code, category, buyer_name, order_no}`.

### W14. Cancellation, failure, refund, reconciliation
| Case | What S defines |
|---|---|
| Registration payment failed | `payment_status = failed`; the contestant can pay again (implied by the order endpoint) |
| Registration refund | `POST /admin/payments/{id}/refund {amount_paise, reason}`, super_admin only. `refunded_paise` tracked; `refunded` status. **Effect on registration status and seat not defined (NEW-8)** |
| Offline payment rejected | Verify with `approved: false` and a note |
| Ticket order refund | `POST /admin/ticket-orders/{id}/refund`, super_admin only. A full refund cancels all passes |
| Cancel a single pass | `POST /admin/tickets/{ticket_id}/cancel {reason}`, which frees one place. **Whether money is refunded is not defined (PD-29)** |
| Expired hold | Order → `expired`; capacity is released |
| Resend confirmation | `POST /admin/ticket-orders/{id}/resend {channels[]}` |
| Reconciliation | S defines only the pending re-check (10 min for 24 h). A daily settlement reconciliation is a B **recommendation** that depends on the bank's report format |
| Message failure | 3 retries with backoff, each attempt logged |

---

## 5. Data and relationships

These follow the blueprint's data model (B §10, Appendix B), which mirrors S table for table. All tables use UUID primary keys and `created_at`/`updated_at`, with times stored in UTC and returned in IST. Where S gives a natural key, that key is the primary key instead.

| Entity (table) | Key relationships | Notes / needs confirmation |
|---|---|---|
| **AdminUser** (`admins`) | Writes notes, history, audit; verifies payments; issues complimentary passes; scans passes | Roles as in S. Extras recommended by B: lockout fields and `must_change_password` (CC-06) |
| **Contestant** (`contestants`) | 1 → 0..1 Registration; 1 → many TicketOrders | **Also the account for pass buyers who are not contestants (NEW-5)** |
| **OtpCode** (`otp_codes`) | By mobile (no foreign key) | |
| **RefreshToken** (`refresh_tokens`) | `subject_type` + `subject_id` (contestant or admin) | B adds `family_id` and `replaced_by_id` for rotation (internal only) |
| **Registration** (`registrations`) | Belongs to a Contestant; has Files, Payments, StatusHistory, AdminNotes, Attendance, MessageLog | Email unique among submitted registrations, enforced with the `submitted_email` column (B §8.3). Mobile uniqueness is automatic because a contestant has only one registration |
| **RegistrationFile** (`registration_files`) | Belongs to a Registration | Kinds: photo, id_proof, payment_ack |
| **Payment** (`payments`) | Belongs to **exactly one** of a Registration or a TicketOrder, matching `purpose` (**DC-03**) | `order_id` and `bank_txn_id` unique; `mode` online/offline; `verified_by` |
| **StatusHistory** (`status_history`) | Registration; acting admin optional | Shown to the contestant ("profile") |
| **AdminNote** (`admin_notes`) | Registration + AdminUser | Internal only |
| **EventSettings** (`settings`) | Single row | **No finale date or event details field (NEW-2).** B adds `next_ticket_order_seq` (internal) |
| **Session** (`sessions`) | Has Attendance | Number 1–4 |
| **Attendance** (`attendance`) | Session + Registration, unique pair | S says composite PK; B uses a surrogate key plus a unique constraint (same behaviour) |
| **TicketCategory** (`ticket_categories`) | Has Orders and Tickets | Exactly 4 |
| **TicketOrder** (`ticket_orders`) | Contestant (buyer), Category, Payment, Coupon; issuing admin for complimentary orders | `order_no` e.g. TKT27-000123. The sequence source is not in S (B adds it to settings) |
| **Ticket** (`tickets`) | Order + Category; scanned by an admin | `code` unique |
| **Coupon** (`coupons`) | Used by TicketOrders | Optional; scope PD-14 |
| **MessageTemplate** (`message_templates`) | Has MessageLog entries | PK `key`; `variables` list |
| **MessageLog** (`message_log`) | Registration (and ticket order, per B) | Ticket messages go to buyers who may have no Registration; B adds `ticket_order_id` for that |
| **AuditLog** (`audit_log`) | Actor (admin) | Before and after values as JSON |
| **SiteContent**, **Sponsor**, **SponsorEnquiry**, **Announcement** | Stand-alone | Announcement `audience_filter` structure not defined (NEW-9) |

---

## 6. API understanding

**Every endpoint is listed in B Appendix A, taken from S's contract.** No endpoints are added here.

| Group | Endpoints (summary) |
|---|---|
| Public | `GET /public/site`, `GET /public/pages/{slug}`, `POST /public/sponsor-enquiries`, `GET /public/ticket-categories` |
| Contestant auth | `POST /auth/otp/send`, `/auth/otp/verify`, `/auth/refresh`, `/auth/logout` |
| Contestant (`/me`) | registration GET/PATCH, files POST/DELETE, submit, sessions, announcements, `receipt.pdf`, `epass.pdf`, tickets, `tickets/{ticket_id}.pdf` |
| Payments | `POST /payments/orders`, `GET /payments/orders/{order_id}`, `POST /payments/callback/{gateway}` (bank only) |
| Tickets (buyer) | `POST /tickets/orders`, `GET /tickets/orders/{order_id}` |
| Admin auth | login, refresh, `GET /admin/me`, change-password |
| Admin: registrations | stats, list, export, bulk-status, detail, status, notes, `files/{file_id}` |
| Admin: payments | list, verify, refund (super_admin only) |
| Admin: sessions and messaging | sessions CRUD, attendance PUT, notify, message templates, messages POST/GET |
| Check-in | `POST /admin/checkin/scan`, `GET /admin/checkin/stats` |
| Admin: content | `content/{key}` GET/PUT, `content/images`, sponsors CRUD, sponsor enquiries GET/PATCH |
| Admin: system | `settings` (super_admin), `users` (super_admin), `audit-log` (super_admin) |
| Admin: tickets | ticket categories GET/PUT, ticket orders list/export/detail/resend/refund, `tickets/{ticket_id}/cancel`, `tickets/complimentary`, `tickets/stats` |
| **Not in the contract (proposals, approval required)** | `POST /admin/auth/logout` (CC-02), `GET /admin/sessions/{id}/attendance` (CC-05), `/admin/announcements*` (CC-07), WhatsApp webhook and development-only mock payment page (CC-08) |

**Internal operations** (Celery tasks, not HTTP):
- message sending;
- receipt, e-pass and pass rendering;
- exports;
- hold expiry (every minute);
- payment re-check (every 10 minutes);
- reminders: payment at 24/72 h, sessions, tickets the day before the finale;
- ID-proof purge (finale + 90 days);
- token clean-up.

### Conventions (S)
| Topic | Rule |
|---|---|
| Base path | `/api/v1`. JSON; `snake_case` fields |
| Authentication | `Authorization: Bearer <access_token>` (JWT, 60 min). Refresh token valid 30 days |
| Pagination | `?page=1&page_size=25` returns `{"items":[…],"page":1,"page_size":25,"total":123}` |
| Errors | `{"error":{"code","message","fields":{field: message}}}` with HTTP 400/401/403/404/409/422/429. Fixed list of codes (B Appendix C) |
| Dates | ISO 8601 with `+05:30` (stored in UTC) |
| Money | Integer paise (`999900` = ₹9,999) |
| Live reference | OpenAPI at `/docs` once the API runs |

Django-specific notes from B: **no trailing slashes**, and a custom exception handler and paginator produce exactly the formats above.

---

## 7. External integrations

| Integration | Purpose | Confirmed | Pending |
|---|---|---|---|
| **Club's bank gateway** | Create orders, receive callbacks, check status, refunds | Use the club's bank behind an adapter; mock adapter for development | Which bank; API docs; sandbox; signature scheme; redirect or form post; refund API; settlement report; IP allow-lists (B §17.2, B-01…B-11) |
| **Meta WhatsApp Business Cloud API** | Template messages to contestants (and possibly pass buyers) | Meta Cloud API, called directly | Business verification, WhatsApp Business account, phone number, permanent token, template approvals, budget, **how opt-in is collected** (W-01…W-09, PD-21…PD-23) |
| **SMS (MSG91 + DLT)** | OTP delivery (primary) | MSG91 is named in S | DLT entity, sender ID and template registration; MSG91 account; whether WhatsApp is a second OTP channel (PD-05) |
| **Email (Resend or SES)** | Confirmations with PDF attachments | Provider kept replaceable (B: django-anymail) | Which provider; verified sending domain (SPF/DKIM/DMARC) (PD-04) |
| **Object storage** | Private bucket (photos, ID proofs, PDFs); public bucket (site images) | S3-compatible (S) | Provider (S3, R2 or Spaces); local development approach, since Docker/MinIO isn't available here (PD-06) |
| **Redis + background workers** | Queue, cache, rate limits, scheduled jobs | Celery + Redis (evaluated below) | How Redis runs on Windows for development (PD-07) |

### Evaluation of Celery + Redis
- **For:**
  - S needs reliable **scheduled** jobs: every minute for hold expiry, every 10 minutes for payment re-checks, plus reminders and purges;
  - S also needs **retries with backoff** for messages and **background exports**;
  - Celery + Beat covers all of this and is the standard choice for Django;
  - Redis is needed anyway for rate limits and the 60-second stats cache.
- **Against:**
  - one more piece of infrastructure (Redis, plus a worker and a Beat process);
  - Celery doesn't officially support Windows, so development needs `--pool=solo` or WSL;
  - Beat must run as exactly one instance.
- **Alternatives:**
  - **django-q2 or Huey:** lighter, smaller ecosystem.
  - **Django 6's Tasks framework:** ships only development backends; production needs a third-party backend.
- **Verdict:** keep Celery + Redis.

---

## 8. Security and reliability

| Topic | How it works (S + B) |
|---|---|
| **JWT** | HS256 access tokens, 60 minutes, claims `sub`, `type`, `role`. Opaque, hashed refresh tokens valid 30 days, rotated with reuse detection if CC-01 is approved. Revoked on logout, password change and deactivation. Active status re-checked on every request (B §13.4) |
| **OTP** | Code stored as an HMAC hash; 5-minute expiry; 5 tries; send limits per mobile and per IP; constant-time comparison; same response whether or not the mobile is registered; console provider in development only |
| **Admin roles** | Checked on the server for every admin route; the full matrix is tested. viewer and checkin restricted as specified. Viewer access to ID proofs flagged (DC-04) |
| **Object isolation** | Contestant endpoints never accept a registration ID from the client; everything is scoped to the logged-in contestant |
| **Files** | Real type from file content, 10 MB limit, re-encoded (metadata removed), private bucket, signed URLs (10 min; 24 h in exports) |
| **Payments** | Amount from the server only; success requires a verified callback **and** a matching status check; locked, idempotent updates; no card data stored. A payment belongs to exactly one of a registration or a ticket order (DC-03) |
| **Overselling** | Category row lock + count + 10-minute holds; unique ticket codes. Concurrency tests on MySQL |
| **QR** | Random 32-byte tokens with no personal data in them; scan-once semantics; cancelled or used passes fail |
| **Audit** | Every admin write, inside the same transaction; append-only |
| **Transactions** | Short `atomic()` blocks; `select_for_update` on the row that protects each rule; no external API calls while holding locks; deadlock retry; unique constraints as a backstop (B §8.4) |
| **Privacy and retention** | HTTPS and HSTS; secrets only in environment variables; declarations stored with time and IP; **ID proofs deleted 90 days after the finale** (DPDP Act 2023); daily backups kept 30 days. Other retention periods pending (PD-13) |

---

## 9. Development roadmap

The approved phase order is in **section 0.1**. Blueprint milestones mapped to the new numbering:

| Milestone | Phases (new numbering) |
|---|---|
| **M1 Foundation** | P1 environment and MySQL, P2 Django API foundation, P3 models and migrations |
| **M2 Contestant journey** | P4 OTP auth, P5 registration, P6 files + mock payments + receipts (+ public APIs where defined) |
| **M3 Admin operations** | Admin auth, dashboard and registration management, payments admin, sessions and attendance, messaging, content/settings/users/audit |
| **M4 Event day and tickets** | QR + check-in, audience passes |
| **M5 Go-live** | Bank adapter, production WhatsApp/SMS/email, security and load tests, deployment |

**What must be built first:** P1 → P2 → P3.
- MySQL must exist before any migration.
- The custom admin user model must be set **before the first migration**.
- The error format, pagination, `/api/v1` routes and `/docs` must exist before any endpoint.

**Dependencies:**
- **Contestant track:** OTP → registration → files → payments → receipt.
- **Tickets** need payments **and** check-in.
- **Check-in** needs the PDF and QR work.
- **Admin dashboard** needs admin auth and registration.
- **Messaging** is needed in production for status changes; development uses console providers from P4.

**Independent work** (after P3):
- public APIs whose contract is defined (section 0.1);
- admin auth.

**Needs external credentials:**
- bank adapter;
- production messaging (Meta, DLT/MSG91, email domain);
- production object storage;
- hosting and domain.

**Testable with mocks:** everything before the bank adapter and production messaging (mock gateway, console SMS/WhatsApp/email, local file storage).

**Before frontend integration:**
- the P2 skeleton (every contract route answering in contract format, `/docs`, CORS);
- decisions on CC-01…CC-08;
- answers to FQ-03 (error field keys), FQ-05 (token storage) and FQ-12 (content shapes).

**First API module:** contestant OTP authentication (P4). Its contract is fully specified in S, it unblocks every contestant and buyer endpoint, it can be tested with the console SMS provider, and it exercises the shared foundations (error format, throttling, JWT, refresh-token storage) early.

---

## 10. Risks, ambiguities and unanswered questions

### 10.1 Already recorded in the blueprint (unresolved)
- **Contract proposals CC-01…CC-08 (B §11.6), all subject to approval (DC-05):**
  - refresh rotation (a conflict inside S);
  - admin logout;
  - waitlisted response;
  - HTTP status per error code;
  - attendance read;
  - forced password change;
  - announcements admin;
  - non-frontend endpoints.
- **Frontend questions FQ-01…FQ-17** (B §11.8, §32).
- **Pending decisions PD-01…PD-31** (B §31). Most important:
  - bank (PD-02);
  - GST included in the fee or added (PD-11);
  - seat limit and deadline values (PD-09);
  - finale details (PD-10);
  - waitlist rules (PD-17);
  - status transitions (PD-16);
  - WhatsApp opt-in (PD-22);
  - storage provider (PD-06);
  - Redis on Windows (PD-07);
  - PDF engine (PD-08).
- **External onboarding:** bank B-01…B-11, Meta W-01…W-09, DLT S-01…S-05, email domain.

### 10.2 Technical risks
- **Weeks of external lead time:** bank, Meta verification and DLT registration all take time; DLT blocks OTP, which blocks login.
- **Development machine:** no MySQL, Redis or Docker yet.
- **WeasyPrint** needs GTK on Windows.
- **Celery** has Windows limitations.
- **Synchronous ORM** with slow third-party calls (mitigated by keeping calls outside transactions).
- **One VM** is a single point of failure.

### 10.3 Newly identified issues: unresolved, need project-owner decisions

**No solutions are proposed for these. Each one is a question for the project owner.**

| ID | Severity | Issue | Question for the owner |
|---|---|---|---|
| **NEW-1** | **CRITICAL (DC-02)** | S counts seats as submitted registrations with payment `success` or `offline_pending`, checked **at submit**. Online submissions whose payment is still **pending** are not counted, so more applicants than the seat limit can pass the seat check and later pay. | How should the seat limit behave when several applicants have submitted and have online payments still pending? |
| **NEW-2** | High | The finale date, venue and event name are needed for `days_to_finale`, the e-pass, pass PDFs, ticket reminders and the ID-proof purge, but S has no column or content key for them. The `event` object in `/public/site` has no defined source or structure. | Where are the event details maintained, and what fields does the `event` object contain? |
| **NEW-3** | Medium | S stores age and lets admins filter by age, but defines **no age eligibility rule at submit**. Only marital status is checked. | Is there a minimum or maximum age for contestants? |
| **NEW-4** | Medium | Resubmission after `needs_changes` is not described. | On resubmission: is the `reg_no` kept, are the deadline and seat limit re-checked, and is payment affected? |
| **NEW-5** | Medium | Pass buyers become rows in `contestants` (one account per mobile), although a pass buyer is not a contestant. | Is that acceptable, and should statistics and exports count registrations only (not contestant accounts)? |
| **NEW-6** | Medium | S doesn't say when `qr_token` is created. | Should the e-pass QR token exist from submission, or only from shortlisting? |
| **NEW-7** | Medium | `payment_ack` files can be uploaded only in `draft` or `needs_changes`, but after an offline submit the status is `submitted`. | If an admin rejects an offline acknowledgement, how does the contestant provide a new one? |
| **NEW-8** | Medium | A registration refund sets `payment_status = refunded`, but the effect on the registration status and the seat is not defined. | What happens to a registration's status and seat when its payment is refunded? |
| **NEW-9** | Medium | The structure of `announcements.audience_filter` and of the `/admin/messages` audience filters is not defined. | Which audiences can be targeted (for example by status or payment status), and in what format? |
| **NEW-10** | Low | `GET /payments/orders/{order_id}` returns `reg_no`, but ticket payments may use the same flow. | What does this response contain for ticket-order payments? (Frontend confirmation) |

### 10.4 Design concerns
DC-01…DC-05 (section 0.2).

---

## 11. Final summary

### 11.1 Executive summary
Mrs. Hosur 2027 is a club-run pageant for married women. The backend runs:

- the public website content;
- contestant applications: mobile OTP, a multi-step form with uploads, eligibility and seat rules, ₹9,999 fee through the club's bank;
- contestant management by four staff roles;
- sessions and attendance;
- WhatsApp, email and SMS communication;
- receipts and QR e-passes;
- audience pass sales in four capacity-limited categories;
- QR check-in on event day.

The decisions are fixed: Django + DRF, MySQL, `/api/v1` with the spec's contract unchanged, the club's bank behind an adapter, Meta WhatsApp Cloud API, Celery + Redis, drf-spectacular.

The code today is a scaffold only. Development proceeds phase by phase in the approved order (section 0.1) and can be tested with mocks until the external integrations.

The main open items:
- 8 contract proposals;
- 17 frontend questions;
- 31 pending decisions;
- 10 newly identified issues, of which **NEW-1 (seat capacity) is critical**;
- 5 design concerns.

The schedule risk is in external onboarding (bank, Meta, DLT), not in the code.

### 11.2 Module checklist
- [ ] Public website APIs (defined parts first; `/public/site` blocked by NEW-2/PD-18)
- [ ] Contestant OTP auth
- [ ] Tokens (refresh, logout)
- [ ] Registration draft/patch
- [ ] Submission rules
- [ ] File uploads
- [ ] Status and history
- [ ] Payments (mock gateway)
- [ ] Offline verification
- [ ] Refunds
- [ ] Receipt PDF
- [ ] Admin auth and roles
- [ ] Dashboard stats
- [ ] Registration management and exports
- [ ] Sessions
- [ ] Attendance
- [ ] Announcements (needs CC-07)
- [ ] Content management
- [ ] Sponsors and enquiries
- [ ] Messaging framework and templates
- [ ] WhatsApp
- [ ] Email
- [ ] SMS
- [ ] E-pass and QR
- [ ] Check-in
- [ ] Ticket categories
- [ ] Ticket orders and holds
- [ ] Ticket payment and refunds
- [ ] Complimentary passes
- [ ] Pass PDFs and gate scan
- [ ] Audit log
- [ ] System settings
- [ ] Coupons (optional)
- [ ] Admin users
- [ ] Bank adapter
- [ ] Deployment

### 11.3 Workflow checklist
- [ ] W1 Visitor and website
- [ ] W2 OTP login
- [ ] W3 Registration drafting
- [ ] W4 Submission and eligibility
- [ ] W5 Payment initiation
- [ ] W6 Callback verification and re-check
- [ ] W7 Confirmation and notification
- [ ] W8 Admin review, status, bulk, notes, export, reminders
- [ ] W9 E-pass
- [ ] W10 Contestant check-in
- [ ] W11–W12 Pass purchase, hold, payment, confirmation
- [ ] W13 Pass check-in
- [ ] W14 Failures, cancellations, refunds, reconciliation

### 11.4 Confirmed decisions
- Python + Django + DRF
- MySQL only, with Django ORM and migrations
- `/api/v1` with the spec's Shared API Contract (v1) as the baseline
- The club's bank gateway behind an adapter, with a mock adapter for development
- Meta WhatsApp Business Cloud API, called directly
- Celery + Redis for background processing
- drf-spectacular / OpenAPI
- New apps `content`, `messaging` and `audit`
- Development order in section 0.1
- A payment belongs to exactly one of a registration or a ticket order (DC-03)

### 11.5 Pending decisions
- PD-01…PD-31 (B §31)
- CC-01…CC-08 (approval required)
- FQ-01…FQ-17 (frontend)
- NEW-1…NEW-10 (section 10.3)
- DC-01 and DC-04 (section 0.2)

### 11.6 API development order
After P1–P3 (MySQL, foundation, models):

1. P4: contestant OTP authentication
2. P5: registration APIs
3. P6: file uploads, mock payments and receipts
4. Admin auth
5. Admin dashboard and registration management
6. Payments admin, sessions and attendance
7. Messaging
8. Content, settings, users and audit
9. QR and check-in
10. Audience passes
11. Bank adapter
12. Production messaging
13. Security review and deployment

Public APIs with a defined contract can be built alongside, whenever convenient.

### 11.7 First API module
**Contestant OTP authentication (P4)**, for the reasons in section 9.
