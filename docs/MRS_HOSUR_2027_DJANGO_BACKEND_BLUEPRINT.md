<div class="cover">
<div class="cover-kicker">Rotary Event Ticketing System · Backend</div>
<div class="cover-title">MRS HOSUR 2027</div>
<div class="cover-subtitle">Complete Django Backend Architecture &amp; Development Blueprint</div>
<div class="cover-meta">
Version 1.0 (planning baseline) · 15 November 2026<br>
Repository: <code>rotary_api_project</code><br>
Stack: Django 6.1 · Django REST Framework 3.18 · MySQL (InnoDB)<br>
Status: <b>Planning document. Nothing described as Planned, Recommended or Pending is implemented yet.</b>
</div>
</div>

# MRS HOSUR 2027: Complete Django Backend Architecture and Development Blueprint

## Document control

| Item | Value |
|---|---|
| Document | Mrs. Hosur 2027: Complete Django Backend Architecture and Development Blueprint |
| Version | 1.0, planning baseline |
| Date | 15 November 2026 |
| Source of truth for the API | *Mrs. Hosur 2027 – Backend Development Spec* (FastAPI edition, 15 Nov 2026), section **"Shared API contract (v1)"**. Referred to in this document as **"the original spec"** |
| Sources **not** available to the author | The *PRD – Mrs. Hosur 2027 Event Platform* and the *Frontend Development Spec*. Nothing in this document is taken from them. Wherever they would be needed, the item is marked **[Pending Decision]** |
| Repository inspected | `rotary_api_project` (read-only inspection, 15 Nov 2026) |
| Change policy | This document proposes; it does not implement. Any change to the shared API contract needs written approval from the project owner **and** the frontend developer before it is built |

### Status labels used in this document

Every feature, decision and change carries one of these labels:

| Label | Meaning |
|---|---|
| [Existing / Verified] | Present in the repository today and checked during inspection |
| [Confirmed] | Decision confirmed by the project owner (for example MySQL, Django + DRF, the bank gateway, Meta WhatsApp Cloud API) |
| [Planned] | Required by the original spec. Will be built. Not implemented yet |
| [Recommended] | The author's technical recommendation. Adopt unless the team objects |
| [Pending Decision] | Needs a decision from the owner, the frontend developer or the club before it can be built as described |
| [External Integration Pending] | Depends on a third party (bank, Meta, SMS/DLT, email provider, hosting) that is not set up yet |
| [Approval Required] | A proposed change to the shared API contract. **Not to be built until both developers and the owner approve it** |

## Table of contents

1. [Document purpose and audience](#1-document-purpose-and-audience)
2. [Executive summary](#2-executive-summary)
3. [Current project status](#3-current-project-status)
4. [Technology decisions](#4-technology-decisions)
5. [Original FastAPI design vs new Django design](#5-original-fastapi-design-vs-new-django-design)
6. [Proposed Django architecture](#6-proposed-django-architecture)
7. [Recommended folder structure](#7-recommended-folder-structure)
8. [Database decision and MySQL design](#8-database-decision-and-mysql-design)
9. [Module breakdown](#9-module-breakdown)
10. [Data model overview](#10-data-model-overview)
11. [API compatibility strategy](#11-api-compatibility-strategy)
12. [Frontend and backend integration workflow](#12-frontend-and-backend-integration-workflow)
13. [Authentication architecture](#13-authentication-architecture)
14. [Registration workflow](#14-registration-workflow)
15. [File management architecture](#15-file-management-architecture)
16. [Payment architecture](#16-payment-architecture)
17. [Bank gateway integration plan](#17-bank-gateway-integration-plan)
18. [Meta WhatsApp integration plan](#18-meta-whatsapp-integration-plan)
19. [Email and SMS plan](#19-email-and-sms-plan)
20. [PDF and QR architecture](#20-pdf-and-qr-architecture)
21. [Admin dashboard and role permissions](#21-admin-dashboard-and-role-permissions)
22. [Sessions and attendance management](#22-sessions-and-attendance-management)
23. [Audience ticket management](#23-audience-ticket-management)
24. [Security and data protection](#24-security-and-data-protection)
25. [Background jobs and caching](#25-background-jobs-and-caching)
26. [Testing strategy](#26-testing-strategy)
27. [Development phases and milestones](#27-development-phases-and-milestones)
28. [Deployment architecture](#28-deployment-architecture)
29. [Environment variable plan](#29-environment-variable-plan)
30. [Risks and mitigation](#30-risks-and-mitigation)
31. [Pending decisions and required credentials](#31-pending-decisions-and-required-credentials)
32. [Frontend developer coordination checklist](#32-frontend-developer-coordination-checklist)
33. [Backend completion checklist](#33-backend-completion-checklist)
34. [Final implementation roadmap](#34-final-implementation-roadmap)

Appendices:
[A. Endpoint compatibility matrix](#appendix-a-endpoint-compatibility-matrix) ·
[B. MySQL data model reference](#appendix-b-mysql-data-model-reference) ·
[C. Error code catalogue](#appendix-c-error-code-catalogue) ·
[D. Technical changes compared with the FastAPI design](#appendix-d-technical-changes-compared-with-the-fastapi-design) ·
[E. Glossary](#appendix-e-glossary)

<div class="page-break"></div>

## 1. Document purpose and audience

### Purpose

The original spec describes the Mrs. Hosur 2027 backend as a FastAPI + PostgreSQL application. The project has since **[Confirmed]** two changes:

- the backend framework is **Django + Django REST Framework (DRF)**, because a Django foundation already exists in `rotary_api_project`;
- the only application database is **MySQL** (InnoDB).

This document translates the original design into a Django + DRF + MySQL architecture **without changing the product requirements or the frontend API contract**. It is the main blueprint for building, reviewing and maintaining the backend.

The guiding rule is:

> **Same project requirements + the same frontend API contract + a Django implementation.**

### Audience and how to read this document

| Reader | Most relevant sections |
|---|---|
| Backend developer | All sections. Especially 6–8, 13–25 and Appendices A–D |
| Frontend developer | 11, 12, 13 (token lifecycle), 32, Appendix A, Appendix C and every item marked **[Approval Required]** |
| Project owner / club | 2, 4, 8, 27, 30, 31, 34 |
| Future maintainers | 6, 7, 10, 24, 25, 28, 29, Appendix B, Appendix D |

### What this document is not

- It is **not** a product requirements document. Product rules are copied from the original spec and are not redesigned.
- It does **not** describe the frontend. The frontend spec was not available.
- It does **not** describe implemented features, except where marked [Existing / Verified].

## 2. Executive summary

**Where we are.** The repository contains a clean Django 6.1.3 project (`backend`) with seven scaffolded apps, DRF, CORS and OpenAPI tooling installed. **No models, endpoints, authentication or tests exist yet.** The database is still Django's default SQLite, and MySQL Server is not installed on the development machine. Because no migration has ever been run, foundational choices that must be made before the first migration (most importantly a custom admin user model) can still be made cleanly.

**What we will build.** The full backend from the original spec:

- public landing-page APIs
- contestant mobile-OTP login
- a multi-step registration with file uploads and server-side eligibility rules
- payments through the club's bank gateway behind an adapter (with a mock gateway first)
- WhatsApp, email and SMS messaging
- receipt, e-pass and ticket PDFs with QR codes
- a role-based admin API
- sessions and attendance
- QR check-in
- audience passes in four capacity-limited categories

**Key architecture decisions.**

| Area | Decision | Label |
|---|---|---|
| Framework | Django 6.1 + DRF 3.18, organised in apps, with a service layer for business rules | [Confirmed] |
| Database | MySQL 8.4 LTS (InnoDB, `utf8mb4`), Django ORM + Django migrations | [Confirmed] DB · [Recommended] version |
| API contract | The original spec's **Shared API contract (v1)** is the baseline and is preserved exactly: paths, methods, fields, pagination and error envelope | [Confirmed] |
| Auth | Contestant OTP + admin email/password. HS256 JWT access tokens (60 min) and opaque, hashed, rotating refresh tokens (30 days) with reuse detection | [Planned] + [Recommended] details |
| Background jobs | Celery + Redis + Celery Beat | [Recommended] |
| Payments | Gateway adapter interface + mock gateway. The bank adapter comes later | [Confirmed] approach · [External Integration Pending] bank |
| WhatsApp | Meta WhatsApp Business Cloud API (direct) behind a provider class | [Confirmed] provider · [External Integration Pending] account |
| Files | S3-compatible private and public buckets via `django-storages`. Signed URLs expire after 10 minutes | [Planned] |
| Docs | drf-spectacular OpenAPI schema shared with the frontend | [Existing / Verified] tooling |

**Contract issues found in the original spec.** Section 11.6 lists inconsistencies and gaps that need a decision: refresh-token rotation, admin logout, the waitlisted submit response, announcement admin endpoints, and others. Each comes with the old format, the proposed format, the reason and the frontend impact. **All are [Approval Required]. None will be built until approved.**

**Biggest risks.** The bank is not chosen; Meta WhatsApp business verification and SMS DLT registration take calendar time; MySQL, Redis and Docker are not yet installed on the development machine; and WeasyPrint needs extra system libraries on Windows. Section 30 covers mitigations.

**Roadmap.** Twenty phases (section 27), grouped into five milestones (section 34):

- **M1, Foundation:** environment, models, contract scaffolding.
- **M2, Contestant journey:** public APIs, OTP, registration, files, mock payment, receipt.
- **M3, Admin operations:** admin auth, dashboard, payments admin, sessions, messaging, content.
- **M4, Event day and tickets:** QR, check-in, audience passes.
- **M5, Go-live:** real bank, production WhatsApp and SMS, security review, load test, deployment.

<div class="page-break"></div>

## 3. Current project status

All findings below come from read-only inspection of `rotary_api_project` on 15 November 2026.

### 3.1 Environment

| Item | Verified value | Label |
|---|---|---|
| OS | Windows 11 (development machine) | [Existing / Verified] |
| Python | 3.13.15 (64-bit). The original spec targets 3.12; 3.13 is compatible with the chosen stack | [Existing / Verified] |
| Virtual environment | `rotary_api_project/venv` | [Existing / Verified] |
| Django | 6.1.3 | [Existing / Verified] |
| Django REST Framework | 3.18.3 | [Existing / Verified] |
| drf-spectacular | 0.30.0 | [Existing / Verified] |
| django-cors-headers | 4.9.0 | [Existing / Verified] |
| python-dotenv | 1.2.4 | [Existing / Verified] |
| mysqlclient | 2.3.1 (imports successfully; prebuilt Windows wheel) | [Existing / Verified] |
| MySQL Server | **Not installed.** No service, nothing listening on port 3306, no `mysql` executable | Gap |
| Redis | **Not installed** | Gap |
| Docker | **Not installed.** The original spec's local Docker Compose setup cannot run yet | Gap |

### 3.2 Repository structure (verified)

```text
rotary_api_project/
├── venv/
├── .env.example          # placeholders only; no real .env exists
├── .gitignore
├── requirements.txt      # 17 pinned packages
└── backend/
    ├── manage.py
    ├── backend/          # settings.py, urls.py, asgi.py, wsgi.py
    ├── api/              # scaffold only
    ├── accounts/         # scaffold only
    ├── events/           # scaffold only
    ├── registrations/    # scaffold only
    ├── payments/         # scaffold only
    ├── tickets/          # scaffold only
    └── attendance/       # scaffold only
```

### 3.3 Implementation status by area

| Area | Status | Detail |
|---|---|---|
| Django project and settings | [Existing / Verified] | `.env` loaded from the repo root via python-dotenv; `SECRET_KEY`, `DEBUG` and `ALLOWED_HOSTS` read from the environment with development fallbacks |
| Installed apps | [Existing / Verified] | `rest_framework`, `corsheaders`, `drf_spectacular` and the seven local apps are registered |
| CORS | [Existing / Verified] | `CorsMiddleware` is first. Allowed origins are hard-coded: `localhost`/`127.0.0.1` on ports 5173 and 3000 |
| OpenAPI | [Existing / Verified] | `/api/schema/`, `/api/docs/` (Swagger UI) and `/api/redoc/` work. The schema title still reads "Rotary Event Ticketing System API" |
| Database | [Existing / Verified] **SQLite** | Must be switched to MySQL in Phase 1 |
| Time zone | [Existing / Verified] `UTC` | Must become `Asia/Kolkata` so API times render with `+05:30` (section 11.4) |
| Seven apps | Scaffolded only | `models.py`, `views.py`, `admin.py` and `tests.py` are the untouched `startapp` stubs, identical in every app |
| Models, migrations | Not implemented | No models. No migration has ever been generated or applied |
| Serializers, app URLs, views | Not implemented | None exist |
| `/api/v1` routing | Not implemented | |
| Authentication (JWT, OTP) | Not implemented | Only Django's default session auth is configured |
| Error envelope, pagination | Not implemented | DRF defaults are active |
| Tests | Not implemented | Only empty stub `tests.py` files |
| `python manage.py check` | [Existing / Verified] | "System check identified no issues" |
| Frontend code | Not in this repository | |

### 3.4 Consequences for planning

1. **The custom user model can still be introduced cleanly.** Django requires `AUTH_USER_MODEL` to be set before the first migration. No migration exists, so Phase 2 must do this before anything else.
2. **MySQL must be installed before models are migrated.** The concurrency rules (row locks) cannot be tested on SQLite (section 8.7).
3. **The local service stack (MySQL, Redis, object storage) needs a Windows-friendly plan**, because Docker is not installed (section 28.4).

<div class="page-break"></div>

## 4. Technology decisions

### 4.1 Confirmed decisions

| # | Decision | Label |
|---|---|---|
| D-01 | Backend framework: **Django + Django REST Framework** | [Confirmed] |
| D-02 | Application database: **MySQL only** (InnoDB), Django ORM, Django migrations, `mysqlclient` driver | [Confirmed] |
| D-03 | Payments: **the club's bank payment gateway**, built behind an adapter, with a **mock adapter** for development | [Confirmed] |
| D-04 | WhatsApp: **Meta WhatsApp Business Cloud API**, called directly (no BSP) | [Confirmed] |
| D-05 | The original spec's **Shared API contract (v1)** is the frontend baseline | [Confirmed] |
| D-06 | New Django apps `content`, `messaging` and `audit` are added to the seven existing apps | [Confirmed] (approved for the plan) |

### 4.2 Recommended technology choices

| Concern | Recommendation | Why | Label |
|---|---|---|---|
| Python | 3.13 (already installed). Docker images on `python:3.13-slim` | Matches the dev machine; all chosen libraries publish 3.13 wheels | [Recommended] |
| MySQL version | **MySQL 8.4 LTS** | Long-term support; `SELECT … FOR UPDATE SKIP LOCKED/NOWAIT`, functional indexes, native JSON. Confirm against Django 6.1's supported versions at install time | [Recommended] |
| API layer | DRF `APIView` / `GenericAPIView`, explicit `path()` routes | Explicit paths keep the contract readable and exact (no router-generated paths) | [Recommended] |
| Schemas | DRF serializers (separate input and output serializers where shapes differ) | Equivalent to Pydantic request/response models | [Recommended] |
| JWT | **PyJWT** + our own `refresh_tokens` table | Two kinds of principal (contestants and admins). Contestants are not Django users, so `simplejwt`'s user-bound blacklist does not fit | [Recommended] |
| Password hashing | Django hashers, Argon2 (`argon2-cffi`) as primary, PBKDF2 fallback | Built into Django; equivalent to passlib[bcrypt] or stronger | [Recommended] |
| Background jobs | **Celery 5 + Redis + Celery Beat** | Mature retries, schedules and monitoring. Django 6's built-in Tasks framework ships only development backends | [Recommended] |
| Cache and rate limits | Django `RedisCache` + DRF throttles | Same Redis instance as Celery (different DB numbers) | [Recommended] |
| File storage | `django-storages[s3]` + `boto3` | One storage API for AWS S3, Cloudflare R2, DigitalOcean Spaces and MinIO | [Recommended] |
| File type detection | Pillow (decode and verify) + `filetype` (magic bytes, pure Python) | Avoids `libmagic`, which is painful on Windows | [Recommended] |
| Images | Pillow + `pillow-heif` | As in the original spec | [Planned] |
| PDFs | WeasyPrint (original spec). On Windows it needs the Pango/GTK runtime. Fallback: `xhtml2pdf` | See section 20.5 | [Pending Decision] PD-08 |
| QR | `qrcode[pil]` | As in the original spec | [Planned] |
| Exports | `openpyxl` + `csv` | As in the original spec | [Planned] |
| Email | `django-anymail` (Resend **or** Amazon SES backend) | Provider-independent; swap by configuration | [Recommended] |
| HTTP client (bank, Meta, SMS) | `httpx` (sync client) | Timeouts, retries, easy mocking in tests | [Recommended] |
| Tests | `pytest`, `pytest-django`, `factory_boy`, `freezegun` | Mirrors the original spec's pytest + factories | [Recommended] |
| Lint and format | Ruff | As in the original spec | [Planned] |
| App server | Gunicorn (WSGI) behind Nginx or Caddy | The ORM is synchronous; ASGI brings no benefit for this workload | [Recommended] |
| Error tracking | Sentry (free tier) on API and worker | As in the original spec | [Pending Decision] PD-15 |

> **Package installation is not part of this document's approval.** Every package above is installed only in the phase that needs it, after separate approval.

### 4.3 Decisions still open

All open items are listed in section 31. The ones that block the earliest phases are:

- **PD-01:** MySQL hosting (managed or self-hosted)
- **PD-06:** how object storage runs locally
- **PD-07:** how Redis runs on Windows
- **PD-08:** which PDF engine to use

<div class="page-break"></div>

## 5. Original FastAPI design vs new Django design

### 5.1 Technology mapping

| Original FastAPI design | Django design | Notes |
|---|---|---|
| FastAPI app (`main.py`) | Django project `backend` (`settings`, root `urls.py`) | Middleware, CORS and exception handling move to settings |
| FastAPI routers (`api/v1/*`) | Per-app `urls.py` (contestant/public) and `admin_urls.py` (admin), included under `/api/v1/` by the `api` app | Paths match the contract exactly; no trailing slashes |
| FastAPI dependencies (`Depends`) | DRF authentication classes, permission classes, throttles, plus plain service functions | Role checks become permission classes |
| Pydantic v2 models | DRF serializers | Validation rules mirror the frontend Zod rules listed in the original spec |
| SQLAlchemy 2.0 (async) | Django ORM (sync) | Transactions use `transaction.atomic()`; row locks use `select_for_update()` |
| Alembic | Django migrations | `alembic upgrade head` becomes `python manage.py migrate` |
| PostgreSQL 16 | **MySQL 8.4 (InnoDB)** | Type translation in section 8.3 |
| pydantic-settings | `os.environ` + python-dotenv (already in place), with typed helpers in `backend/settings/base.py` | No new dependency needed |
| PyJWT | PyJWT | Unchanged |
| passlib[bcrypt] | Django password hashers (Argon2 / PBKDF2) | |
| ARQ (Redis) | Celery + Redis + Celery Beat | Scheduled jobs move to Celery Beat |
| boto3 directly | `django-storages` (wraps boto3) | Signed URLs via storage options |
| Uvicorn / Gunicorn + Uvicorn workers | Gunicorn (sync or gthread workers) | |
| FastAPI OpenAPI at `/docs` | drf-spectacular. Swagger at `/docs` (to match the spec) **and** the existing `/api/docs/` | See section 11.7 |
| `cli.py create-admin`, `cli.py seed-content` | Django management commands: `python manage.py create_admin`, `python manage.py seed_content` | Same behaviour; Django naming convention |
| `services/payments/base.py, mock.py, <bank>.py` | `payments/gateways/base.py, mock.py, <bank>.py` | Same adapter idea |
| `workers/*` ARQ tasks | `<app>/tasks.py` Celery tasks | |
| `templates/receipt.html`, `epass.html`, `email/*.html` | App templates: `payments/templates/…`, `registrations/templates/…`, `tickets/templates/…`, `messaging/templates/email/…` | |
| Docker Compose: postgres, redis, minio, api, worker | Docker Compose: **mysql**, redis, minio, api, worker, **beat** | Beat is a separate Celery process for schedules |

### 5.2 Important differences and their implications

| Difference | Implication | Mitigation |
|---|---|---|
| **Sync ORM instead of async** | Long calls to the bank or Meta would block a worker thread | All third-party calls happen **outside** DB transactions, with short timeouts. Slow work goes to Celery. Gunicorn runs several workers/threads |
| **Django's trailing-slash convention** | Django and DRF routers expect `/path/`. `APPEND_SLASH` redirects cannot carry a POST body | Explicit `path('auth/otp/send', …)` without slashes, `APPEND_SLASH = False`, no DRF routers for contract paths |
| **DRF's default error and pagination shapes differ from the contract** | DRF returns `{"detail": …}` or `{"field": ["msg"]}` and `{"count","next","previous","results"}` | Custom exception handler and pagination class (sections 11.2 and 11.3) |
| **MySQL instead of PostgreSQL** | No `citext`, no partial unique indexes, no array columns; UUIDs stored as `CHAR(32)` | Section 8.3 |
| **Two kinds of principal** | DRF's `request.user` is normally a Django user | The custom auth class sets `request.user` to an `AdminUser` or a `ContestantPrincipal` wrapper; permissions check `request.auth["type"]` |
| **Celery on Windows** | Celery is not officially supported on Windows | Development worker runs with `--pool=solo`, or inside WSL. Production runs on Linux |
| **Django admin site at `/admin/`** | Easily confused with the API's `/api/v1/admin/*` | Move the Django admin site to `/django-admin/` (staff-only) or disable it in production [Recommended] |

### 5.3 What does not change

- All business rules, statuses, error codes, field names and limits in the original spec.
- The base path `/api/v1`, JSON bodies, `snake_case` fields, Bearer JWT, money as integer paise, ISO 8601 times with `+05:30`.
- The four ticket categories and the no-seat-map rule.
- The payment rule: **success only after a verified callback and a matching status check**.

<div class="page-break"></div>

## 6. Proposed Django architecture

### 6.1 Overall system architecture

```mermaid
flowchart TB
    FE["React frontend (Vercel / Netlify)<br/>public site, contestant area,<br/>admin panel, check-in scanner"]
    NG["Nginx or Caddy<br/>TLS, HSTS, body-size limit"]
    API["Django + DRF on Gunicorn<br/>/api/v1"]
    BANK["Club bank<br/>payment gateway"]
    DB[("MySQL 8.4 InnoDB")]
    S3[("Object storage<br/>private + public buckets")]
    RD[("Redis<br/>queue, cache, rate limits")]
    BT["Celery Beat<br/>schedules"]
    WK["Celery worker<br/>messages, PDFs, exports,<br/>payment re-checks"]
    MSG["Meta WhatsApp Cloud API,<br/>email provider, MSG91 SMS"]
    FE -- "HTTPS JSON" --> NG
    NG --> API
    API -- "orders, status, refunds" --> BANK
    BANK -. "server-to-server callback" .-> NG
    API --> DB
    API --> S3
    API -- "enqueue on commit" --> RD
    BT --> RD
    RD --> WK
    WK --> MSG
    WK -. "reads and writes" .-> DB
```

The worker also reads and writes object storage (PDFs, exports) and calls the bank's status API for pending payments. Those edges are left out of the diagram to keep it readable.

### 6.2 Layers inside the Django project

| Layer | Responsibility | Lives in | Rule |
|---|---|---|---|
| URL routing | Map contract paths to views | `api/urls.py`, `<app>/urls.py`, `<app>/admin_urls.py` | Paths copied verbatim from the contract |
| Views | HTTP concerns only: parse, authenticate, authorise, call a service, serialise | `<app>/views/public.py`, `me.py`, `admin.py` | **No business rules in views** |
| Serializers | Input validation (field rules) and output shaping (contract JSON) | `<app>/serializers.py` | Output field names equal contract names |
| Services | Business rules, state changes, transactions, locks, enqueuing tasks | `<app>/services.py` (or `services/` package) | Every write goes through a service; services are unit-tested without HTTP |
| Selectors | Read queries, filters, annotations for lists and stats | `<app>/selectors.py` | Keeps list/filter logic reusable for exports |
| Models | Tables, constraints, indexes, small invariants | `<app>/models.py` | Every table inherits `api.models.BaseModel` (UUID PK, `created_at`, `updated_at`) unless the spec gives a natural key |
| Integrations | Bank gateways, WhatsApp, email, SMS, storage, PDF | `payments/gateways/`, `messaging/providers/`, `api/pdf.py`, `api/storage.py` | Each behind an interface with a mock/console version |
| Tasks | Asynchronous and scheduled work | `<app>/tasks.py` | Enqueued with `transaction.on_commit()` so tasks never see uncommitted data |
| Cross-cutting | Errors, pagination, throttles, auth, permissions, audit | `api/` (shared), `accounts/` (auth), `audit/` | Registered in settings |

### 6.3 Request flow (frontend to backend)

```mermaid
sequenceDiagram
    autonumber
    participant FE as React frontend
    participant GW as Middleware, auth, permissions
    participant VW as DRF view and serializer
    participant SV as Service
    participant DB as MySQL
    participant Q as Redis and Celery
    FE->>GW: HTTPS JSON request with Bearer token
    GW->>GW: CORS, verify JWT signature, exp and type
    GW->>DB: load admin or contestant, check active
    GW->>GW: role check and rate limit
    GW->>VW: authorised request
    VW->>VW: validate input
    VW->>SV: call service
    SV->>DB: atomic transaction with row locks
    SV->>Q: on_commit enqueue tasks
    SV-->>VW: domain result
    VW-->>FE: contract JSON or error envelope
```

### 6.4 Cross-cutting components

| Component | Implementation | Label |
|---|---|---|
| Base model | Abstract `BaseModel`: `id = UUIDField(primary_key=True, default=uuid4)`, `created_at`, `updated_at` | [Planned] |
| Authentication | `accounts.authentication.JWTAuthentication` (contestant and admin tokens) | [Planned] |
| Permissions | `IsContestant`, `IsAdminRole(*roles)`, plus object-level ownership checks | [Planned] |
| Error envelope | `api.exceptions.contract_exception_handler` + `ApiError(code, message, status, fields)` domain exceptions | [Planned] |
| Pagination | `api.pagination.ContractPagination`, giving `{items, page, page_size, total}` | [Planned] |
| Throttles | `api.throttles.*` (OTP per mobile, OTP per IP, admin login per IP, public POST per IP) | [Planned] |
| Audit | `audit.services.record(actor, action, entity, before, after, ip)`, called by every admin write service | [Planned] |
| Health | `GET /health` checks DB and Redis connectivity | [Planned] |
| OpenAPI | drf-spectacular with `@extend_schema` on every view; error envelope registered as a shared component | [Existing / Verified] tooling · [Planned] annotations |

### 6.5 Settings organisation [Recommended]

The single `settings.py` is replaced, in Phase 2, by a package:

```text
backend/backend/settings/
├── __init__.py      # chooses the module from DJANGO_ENV (development | test | production)
├── base.py          # everything shared; reads .env
├── development.py   # DEBUG, console providers, local storage, mock gateway
├── test.py          # fast hashers, eager Celery, in-memory cache, MySQL test DB
└── production.py    # HTTPS, HSTS, S3, real providers, Sentry
```

<div class="page-break"></div>

## 7. Recommended folder structure

### 7.1 Project layout [Recommended]

```text
rotary_api_project/
├── .env.example                 # updated in Phase 1 (not now)
├── .gitignore
├── requirements.txt             # runtime dependencies (pinned)
├── requirements-dev.txt         # pytest, factory_boy, ruff … (new, Phase 2)
├── docker-compose.yml           # mysql, redis, minio, api, worker, beat (Phase P20; optional for dev)
├── docs/
│   ├── MRS_HOSUR_2027_DJANGO_BACKEND_BLUEPRINT.md
│   └── MRS_HOSUR_2027_DJANGO_BACKEND_BLUEPRINT.pdf
└── backend/
    ├── manage.py
    ├── conftest.py              # pytest fixtures shared by all apps
    ├── backend/                 # project configuration
    │   ├── settings/            # base / development / test / production
    │   ├── urls.py              # /api/v1, /health, /docs, /django-admin
    │   ├── celery.py            # Celery app + Beat schedule
    │   ├── asgi.py
    │   └── wsgi.py
    ├── api/                     # shared infrastructure + /api/v1 URL root
    ├── accounts/                # contestants, OTP, admins, tokens, roles
    ├── events/                  # event settings (singleton), sessions, coupons
    ├── content/                 # NEW: site content, pages, sponsors, enquiries, announcements
    ├── registrations/           # registrations, files, status history, notes, e-pass
    ├── payments/                # payments, gateway adapters, receipts
    ├── tickets/                 # categories, orders, passes
    ├── attendance/              # session attendance, check-in scanning
    ├── messaging/               # NEW: templates, message log, providers
    └── audit/                   # NEW: audit log
```

### 7.2 Standard layout inside each app

```text
<app>/
├── __init__.py
├── apps.py
├── models.py              # or models/ package when large (registrations, tickets)
├── serializers.py
├── services.py            # writes and business rules (transactions live here)
├── selectors.py           # read queries and filters
├── permissions.py         # app-specific object permissions (if any)
├── views/
│   ├── public.py          # unauthenticated endpoints
│   ├── me.py              # contestant endpoints
│   └── admin.py           # admin endpoints
├── urls.py                # public + contestant routes
├── admin_urls.py          # /api/v1/admin/* routes
├── tasks.py               # Celery tasks
├── admin.py               # Django admin site registration (optional)
├── management/commands/   # create_admin, seed_content (where relevant)
├── templates/<app>/       # PDF and email templates
├── migrations/
└── tests/
    ├── factories.py
    ├── test_services.py
    └── test_api.py
```

### 7.3 Responsibility of each app

| App | Owns (models) | Owns (endpoints) | Status |
|---|---|---|---|
| `api` | `BaseModel` (abstract) | URL root `/api/v1`, `/health`, error handler, pagination, throttles, storage and PDF/QR helpers | [Existing / Verified] scaffold · [Planned] contents |
| `accounts` | `Contestant`, `OtpCode`, `RefreshToken`, `AdminUser` (`AUTH_USER_MODEL`) | `/auth/*`, `/admin/auth/*`, `/admin/me`, `/admin/users*` | scaffold · [Planned] |
| `events` | `EventSettings` (table `settings`), `Session`, `Coupon` | `/me/sessions`, `/admin/sessions*`, `/admin/settings` | scaffold · [Planned] |
| `content` | `SiteContent`, `Sponsor`, `SponsorEnquiry`, `Announcement` | `/public/site`, `/public/pages/{slug}`, `/public/sponsor-enquiries`, `/me/announcements`, `/admin/content*`, `/admin/sponsors*`, `/admin/sponsor-enquiries*` | **new app** [Confirmed] · [Planned] |
| `registrations` | `Registration`, `RegistrationFile`, `StatusHistory`, `AdminNote` | `/me/registration*`, `/me/epass.pdf`, `/admin/registrations*`, `/admin/files/{file_id}`, `/admin/stats` | scaffold · [Planned] |
| `payments` | `Payment` | `/payments/*`, `/me/receipt.pdf`, `/admin/payments*` | scaffold · [Planned] |
| `tickets` | `TicketCategory`, `TicketOrder`, `Ticket` | `/public/ticket-categories`, `/tickets/orders*`, `/me/tickets*`, `/admin/ticket-*`, `/admin/tickets/*` | scaffold · [Planned] |
| `attendance` | `Attendance` | `/admin/sessions/{id}/attendance`, `/admin/checkin/*` | scaffold · [Planned] |
| `messaging` | `MessageTemplate`, `MessageLog` | `/admin/message-templates`, `/admin/messages`, `/admin/sessions/{id}/notify` (view lives in `events`, calls messaging) | **new app** [Confirmed] · [Planned] |
| `audit` | `AuditLog` | `/admin/audit-log` | **new app** [Confirmed] · [Planned] |

### 7.4 Dependency direction between apps

To avoid circular imports, apps depend only "downwards":

```mermaid
flowchart RL
    api["api (shared infrastructure)"]
    audit --> api
    accounts --> api
    accounts --> audit
    events --> accounts
    content --> accounts
    messaging --> accounts
    registrations --> events
    registrations --> messaging
    payments --> registrations
    tickets --> payments
    attendance --> registrations
    attendance --> tickets
```

> `payments` needs `tickets` for ticket-order payments, and `tickets` needs `payments` to create orders. This cycle is broken by having `payments` reference `TicketOrder` only through a string foreign key (`"tickets.TicketOrder"`) and by **post-payment hooks**: a small registry in `payments.services` that `registrations` and `tickets` register handlers with (`purpose → handler`).

<div class="page-break"></div>

## 8. Database decision and MySQL design

### 8.1 Decision

**MySQL is the exclusive application database. [Confirmed]** It is used through the Django ORM and Django's migration system, with the `mysqlclient` driver ([Existing / Verified]: version 2.3.1 imports correctly; the server connection is still to be verified once MySQL is installed).

| Setting | Value | Label |
|---|---|---|
| Server version | MySQL **8.4 LTS** (confirm Django 6.1's supported range when installing) | [Recommended] |
| Storage engine | InnoDB for every table (MySQL default; enforced with `init_command`) | [Confirmed] |
| Character set | `utf8mb4`, collation `utf8mb4_0900_ai_ci` | [Recommended] |
| Isolation level | `READ COMMITTED` (Django's default for MySQL; stated explicitly in `OPTIONS`) | [Recommended] |
| SQL mode | `STRICT_TRANS_TABLES` | [Recommended] |
| Time storage | `DATETIME(6)` in UTC (`USE_TZ = True`) | [Recommended] |
| Connection settings | From `.env`: `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` (names already in `.env.example`) | [Existing / Verified] names · [Planned] wiring |
| Database / user | `rotary_db` and a dedicated least-privilege app user; a separate `test_rotary_db` for tests | [Recommended] |
| Persistent connections | `CONN_MAX_AGE = 60`, `CONN_HEALTH_CHECKS = True` | [Recommended] |

Planned `DATABASES` block (Phase 1, **not applied yet**):

```python
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.mysql",
        "NAME": env("DB_NAME"),
        "USER": env("DB_USER"),
        "PASSWORD": env("DB_PASSWORD"),
        "HOST": env("DB_HOST", "127.0.0.1"),
        "PORT": env("DB_PORT", "3306"),
        "CONN_MAX_AGE": 60,
        "CONN_HEALTH_CHECKS": True,
        "OPTIONS": {
            "charset": "utf8mb4",
            "isolation_level": "read committed",
            "init_command": "SET sql_mode='STRICT_TRANS_TABLES', default_storage_engine=INNODB",
        },
        "TEST": {"NAME": "test_rotary_db", "CHARSET": "utf8mb4",
                 "COLLATION": "utf8mb4_0900_ai_ci"},
    }
}
```

### 8.2 Why MySQL fits the requirements

| Requirement | MySQL / InnoDB capability used |
|---|---|
| Registration number sequence without gaps or duplicates | `SELECT … FOR UPDATE` row lock on the single `settings` row |
| No overselling of ticket capacity | Row lock on the `ticket_categories` row while counting and creating the order |
| Idempotent payment callbacks | Row lock on the `payments` row + unique `order_id` and `bank_txn_id` |
| Flexible content and raw bank payloads | Native `JSON` columns (`JSONField`) |
| Reporting and exports | Indexed filters, aggregate queries, read in `REPEATABLE READ` snapshots for exports where consistency matters |
| Backups | `mysqldump --single-transaction` or managed snapshots (section 28) |

### 8.3 Translating the original spec's PostgreSQL features to MySQL

| Original spec (PostgreSQL) | MySQL implementation | Notes | Label |
|---|---|---|---|
| UUID primary keys (all tables) | `UUIDField(primary_key=True)`, stored as `CHAR(32)` | Acceptable for this data volume. Insert order is random, so time-ordered lists use `created_at` indexes | [Planned] |
| `timestamptz` | `DateTimeField` → `DATETIME(6)`, stored in UTC with `USE_TZ=True` | Rendered in IST (+05:30) by DRF because `TIME_ZONE='Asia/Kolkata'` | [Planned] |
| `jsonb` (`raw_callback`, `audience_filter`, `data`, `draft_data`, `before`, `after`) | `JSONField` → native `JSON` | MySQL JSON cannot be indexed directly; we never filter on these columns | [Planned] |
| `citext` email | `EmailField` normalised to lower case in the serializer, plus a case-insensitive collation | Prevents `A@x.com` and `a@x.com` both existing | [Planned] |
| "email unique **among submitted** registrations" (a conditional rule) | **MySQL has no partial indexes**; Django's conditional `UniqueConstraint` is not supported on MySQL. We add a nullable shadow column `submitted_email`, set only at submit and cleared if a registration leaves the submitted set. A normal `UNIQUE` index on it works because MySQL allows any number of `NULL`s | Same approach would apply to mobile, but mobile is already unique per contestant and a contestant has one registration | [Recommended] |
| `variables[]` (array) in `message_templates` | `JSONField` holding a list of strings | | [Planned] |
| Enums (`status`, `role`, `tier`, …) | `CharField(choices=…)` (`VARCHAR`) + a `CheckConstraint` (enforced by MySQL 8.0.16+) | Easier to evolve than MySQL `ENUM` | [Recommended] |
| Composite PK on `attendance (session_id, registration_id)` | UUID `id` + `UniqueConstraint(session, registration)` | Django 5.2+ supports `CompositePrimaryKey`, but a surrogate key keeps DRF, admin and FKs simple. Behaviour is identical | [Recommended] |
| Natural-key PKs: `message_templates.key`, `site_content.key`, `coupons.code` | `CharField(primary_key=True)` | Kept exactly as the spec defines | [Planned] |
| Single-row `settings` table | `EventSettings` model with `db_table='settings'`, a fixed PK and a `CheckConstraint` allowing only that PK | Prevents a second row | [Recommended] |

### 8.4 Transaction and locking strategy

General rules [Recommended]:

1. **Short transactions.** Never call the bank, Meta, email, SMS or storage while a transaction holds row locks. Do the network call first (or after commit), then open a short `transaction.atomic()` block for the state change.
2. **Lock with `select_for_update()`** on exactly the row that guards the invariant. With `READ COMMITTED`, InnoDB takes record locks without the gap locks of `REPEATABLE READ`, which keeps contention low.
3. **Consistent lock order** to avoid deadlocks: `settings` → `ticket_categories` → `ticket_orders` → `payments` → `registrations` → `tickets`.
4. **Deadlock retry.** MySQL error 1213 (deadlock) or 1205 (lock wait timeout) raises `OperationalError`. Service functions that lock rows are wrapped in a retry decorator (3 attempts, jittered backoff).
5. **Unique constraints are the final safety net.** Even with locks, `UNIQUE` on `reg_no`, `order_id`, `bank_txn_id`, `order_no`, `tickets.code`, `qr_token` and `submitted_email` guarantees no duplicates. An `IntegrityError` maps to the matching contract error.
6. **Side effects after commit.** Messages, PDFs and exports are enqueued with `transaction.on_commit()`.
7. **Workers use `skip_locked=True`** when sweeping (expiring holds, re-checking payments), so two workers never process the same row and never wait on each other.

#### 8.4.1 Registration number and seat limit (submit)

```python
@retry_on_deadlock
def submit_registration(registration_id, payment_mode, ip):
    validate_complete(registration_id)                    # no locks: full field validation
    with transaction.atomic():
        s = EventSettings.objects.select_for_update().get(pk=SETTINGS_PK)   # 1. global submit lock
        reg = Registration.objects.select_for_update().get(pk=registration_id)
        check_deadline(s)                                  # registration_closed
        check_married(reg)                                 # not_eligible
        check_duplicates(reg)                              # duplicate_mobile / duplicate_email
        used = seats_used()                                # counted while holding the settings lock
        if used >= s.seat_limit:
            if not s.waitlist_enabled:
                raise ApiError("seats_full", status=409)
            reg.status = "waitlisted"                      # see CC-03 (response semantics pending)
        else:
            reg.status = "submitted"
        reg.reg_no = f"{s.reg_no_prefix}-{s.next_reg_seq:04d}"
        s.next_reg_seq += 1
        reg.submitted_email = reg.email                    # unique index, final duplicate guard
        reg.submitted_at = now()
        s.save(update_fields=["next_reg_seq", "updated_at"])
        reg.save()
        StatusHistory.objects.create(...)
        transaction.on_commit(lambda: send_message.delay(reg.id, "registration_received"))
    # the payment order (online) is created after commit; see section 16
```

Why this is safe:

- **Only one submit can hold the `settings` row lock at a time.** The sequence is read and incremented inside that lock, so two submits can never get the same number.
- **The seat count is taken under the same lock.** Two submits can never both take the last seat.
- **No numbers are skipped.** If the transaction rolls back, the increment rolls back with it.
- **The cost is that submits run one at a time.** Each holds the lock for a few milliseconds, which is well within the spec's load target of 100 concurrent registrations.

Whether the seat count includes waitlisted registrations, and whether a waitlisted registration gets a `reg_no`, are **[Pending Decision] PD-17**. The original spec assigns `reg_no` "at submit".

#### 8.4.2 Payment callback (idempotent)

```python
def handle_callback(gateway_name, body, headers):
    gw = get_gateway(gateway_name)
    result = gw.verify_callback(body, headers)          # signature/checksum; NO DB lock held
    confirmed = gw.fetch_status(result.order_id)        # server-to-server check; NO DB lock held
    with transaction.atomic():
        p = Payment.objects.select_for_update().get(order_id=result.order_id)
        if p.status in FINAL_STATES:                     # success / failed / refunded
            return p                                     # duplicate callback: no effect
        if not matches(p, result, confirmed):            # order id + amount must match
            mark_suspicious(p, result); return p
        p.status = "success" if confirmed.status == "success" else map_status(confirmed)
        p.bank_txn_id = confirmed.bank_txn_id            # UNIQUE index
        p.raw_callback = result.raw
        p.paid_at = now() if p.status == "success" else None
        p.save()
        run_post_payment_hooks(p)                        # registration or ticket order, same transaction
    return p
```

Duplicate callbacks, user redirects that arrive at the same time, and the 10-minute re-check worker all go through the same locked transition. Only the first one changes state; the rest return without effect.

#### 8.4.3 Ticket capacity reservation

```python
@retry_on_deadlock
def create_ticket_order(contestant, category_id, quantity, buyer, coupon_code):
    with transaction.atomic():
        cat = TicketCategory.objects.select_for_update().get(pk=category_id)   # per-category lock
        check_active_and_in_window(cat)                          # sale_closed
        if not 1 <= quantity <= cat.max_per_order:
            raise ApiError("exceeds_max_per_order", status=409)
        held = sold_and_held(cat)        # passes in paid orders + pending orders with expires_at > now
        if cat.capacity - held < quantity:
            raise ApiError("sold_out", status=409)
        order = TicketOrder.objects.create(status="pending", expires_at=now() + 10 min, ...)
    init = start_payment(order)          # gateway call AFTER commit; no lock held
    return order, init
```

- The lock is per category, so buyers of different categories never block each other.
- Complimentary orders, cancellations, capacity edits and late callbacks for expired orders take the **same category lock** before changing counts.
- Capacity cannot be lowered below the number sold (409, as the spec requires).

#### 8.4.4 Other locked operations

| Operation | Row locked | Invariant protected |
|---|---|---|
| OTP verify | `otp_codes` row | Attempts counter; a code is consumed once |
| Refresh token rotation | `refresh_tokens` row | A refresh token is used at most once (section 13) |
| Admin login failure counter | `AdminUser` row | Lockout after 5 failures |
| Coupon redemption | `coupons` row | `used < max_uses` |
| Refund | `payments` row | `refunded_paise ≤ amount_paise` |
| QR check-in (contestant) | `registrations` row | `checked_in_at` set once |
| QR check-in (ticket) | `tickets` row | `valid → used` once |
| Hold expiry sweep | `ticket_orders` rows (`skip_locked`) | Never expire an order that a callback is completing |

### 8.5 Indexes, constraints and foreign keys

Recommended indexes beyond PKs and FKs (full list in Appendix B):

| Table | Index / constraint | Purpose |
|---|---|---|
| `contestants` | `UNIQUE(mobile)` | One account per mobile |
| `otp_codes` | `(mobile, created_at)` | Rate-limit and latest-code lookup |
| `refresh_tokens` | `UNIQUE(token_hash)`, `(subject_type, subject_id)`, `(family_id)` | Lookup, revoke-all, reuse detection |
| `registrations` | `UNIQUE(contestant_id)`, `UNIQUE(reg_no)`, `UNIQUE(qr_token)`, `UNIQUE(submitted_email)`, `(status, payment_status)`, `(city)`, `(submitted_at)` | Rules + admin filters |
| `payments` | `UNIQUE(order_id)`, `UNIQUE(bank_txn_id)`, `(status, created_at)`, `(registration_id)`, `(ticket_order_id)` | Callbacks, sweeps, lists |
| `ticket_orders` | `UNIQUE(order_no)`, `(category_id, status, expires_at)`, `(contestant_id)` | Capacity count, expiry sweep |
| `tickets` | `UNIQUE(code)`, `(order_id)`, `(category_id, status)` | Gate scan, stats |
| `attendance` | `UNIQUE(session_id, registration_id)` | One mark per contestant per session |
| `audit_log` | `(entity, entity_id)`, `(actor_id, created_at)`, `(action, created_at)` | Audit filters |
| `message_log` | `(registration_id, created_at)`, `(status)` | Delivery log |

Foreign-key delete behaviour [Recommended]:

- `PROTECT` for anything financial or audited (payments, orders, tickets, history, audit).
- `CASCADE` only for pure children: registration files, admin notes.
- `SET_NULL` for optional actor references (`verified_by`, `actor_admin_id`).

### 8.6 Migration policy [Recommended]

- One initial migration per app, generated **only after** MySQL is installed and `AUTH_USER_MODEL` is set.
- Migrations are committed to git and reviewed. They are never edited after being applied to a shared database.
- Data seeding (settings row, ticket categories, site content keys) goes in idempotent management commands (`seed_content`), not migrations, so it can be re-run safely.
- Production: `python manage.py migrate --noinput` runs as a deploy step before new code takes traffic. Destructive changes use a two-step expand/contract approach.

### 8.7 The role of SQLite

SQLite stays in the repository only until MySQL is installed (Phase 1). **No migrations are applied to SQLite**, and no feature is developed or tested against it. The reason: `select_for_update()` does nothing on SQLite, so every concurrency guarantee in section 8.4 would appear to pass without being tested. [Recommended]

<div class="page-break"></div>

## 9. Module breakdown

Each module lists its features and labels. Endpoint details are in Appendix A.

### 9.1 Public website APIs (`content`, `events`, `tickets`)

| Feature | Endpoint | Label |
|---|---|---|
| Event info, registration availability (open, deadline, seats total/left, waitlist, fee, GST), hero/about/prizes/eligibility sections, published sessions, guests/mentors, sponsors, gallery, FAQs | `GET /public/site` | [Planned] |
| Dynamic pages: rules, terms, privacy, refund-policy | `GET /public/pages/{slug}` | [Planned] |
| Sponsor enquiries | `POST /public/sponsor-enquiries` (rate-limited 20/min/IP) | [Planned] |
| Public ticket categories in order VIP, Platinum, Gold, Bronze | `GET /public/ticket-categories` | [Planned] |
| Content of the `event` object (name, dates, venue …) | — | [Pending Decision] PD-18: fields are defined in the PRD, which was not available |

### 9.2 Contestant authentication (`accounts`)

Six-digit OTP; 5-minute expiry; hashed storage; max 5 wrong tries per code; 1 send per 30 s and 5 per hour per mobile and per IP; JWT access token (60 min); refresh token (30 days) with rotation and revocation; logout; `last_login_at`. All **[Planned]** (section 13).

### 9.3 Contestant registration (`registrations`)

Draft creation, partial updates by step, server-side age, married-only eligibility, mobile from OTP (read-only), WhatsApp number, email, education, profession, hobbies, talents, awards, Instagram handle, 100–150-word introduction, ID proof type, six declarations with time and IP, submit, `reg_no`, deadline, duplicates, seat limit, waitlist, status history, admin notes. All **[Planned]** (section 14).

### 9.4 Registration files (`registrations`, `api.storage`)

Photos (1–5), ID proof (exactly 1), offline payment acknowledgement (1–5, only for offline). Type checked by content, 10 MB limit, resize to 2000 px, EXIF/GPS removed, HEIC support, private storage, 10-minute signed URLs, role-restricted ID-proof access, 90-day post-finale deletion of ID proofs. All **[Planned]** (section 15).

### 9.5 Payments (`payments`)

Adapter interface, mock gateway, bank adapter **[External Integration Pending]**, server-side amount and GST, redirect or form-post initiation, verified callbacks, server-side status confirmation, polling, idempotency, late callbacks, failures, refunds, offline verification, reconciliation, receipt PDF. **[Planned]** (sections 16–17).

### 9.6 Admin authentication and permissions (`accounts`, `audit`)

Email + password login, Argon2 hashing, lockout after 5 failures for 15 minutes, activation and deactivation, password change, JWT, four roles, server-side permission checks, `create_admin` command, audit log. **[Planned]** (sections 13 and 21).

### 9.7 Admin dashboard and management

Stats (cached 60 s), registration list/detail/search/filter/sort/paginate, status and bulk status, notes, exports (CSV/XLSX), payments list/verify/refund, sessions, attendance, content, sponsors, enquiries, settings, users, audit-log viewer. **[Planned]** (section 21).

**Announcement management** has no admin endpoint in the contract; see **CC-07 [Approval Required]**.

### 9.8 Sessions and attendance (`events`, `attendance`)

Sessions 1–4, in person or online, venue or meeting link, mentor, publish flag, contestant listing with `attended`, attendance marking, notifications and reminders. **[Planned]** (section 22).

### 9.9 Messaging (`messaging`)

WhatsApp (Meta Cloud API), email, SMS providers; templates; delivery log; retries; console providers for development. **[Planned]** · **[External Integration Pending]** for production accounts (sections 18–19).

### 9.10 PDFs and QR (`api.pdf`, per-app templates)

Receipt, contestant e-pass, audience pass PDFs; QR codes from random 32-byte tokens. **[Planned]** (section 20).

### 9.11 Check-in (`attendance`)

One scan endpoint for contestant e-passes and audience passes, duplicate-scan handling, statistics. **[Planned]** (sections 20.4 and 23).

### 9.12 Audience passes (`tickets`)

Four fixed categories, capacity, price, sale window, max per order, 10-minute holds, payment reuse, passes after verified payment, complimentary passes, refunds and cancellations, pass PDFs, confirmations, exports, stats. **No seat maps.** **[Planned]** (section 23).

<div class="page-break"></div>

## 10. Data model overview

The data model follows the original spec's "Data model" section table for table. The rules that apply to every table are:

- UUID primary keys, unless the spec gives a natural key.
- `created_at` and `updated_at` timestamps.
- Times stored in UTC and returned in IST (+05:30).

Column-level MySQL types are in Appendix B.

### 10.1 Entity relationship overview

#### (a) Contestant registration

```mermaid
erDiagram
    CONTESTANTS ||--o| REGISTRATIONS : "has one"
    REGISTRATIONS ||--o{ REGISTRATION_FILES : "uploads"
    REGISTRATIONS ||--o{ PAYMENTS : "pays"
    REGISTRATIONS ||--o{ STATUS_HISTORY : "logs"
    REGISTRATIONS ||--o{ ADMIN_NOTES : "annotated by"
    ADMINS ||--o{ ADMIN_NOTES : "writes"
    ADMINS ||--o{ STATUS_HISTORY : "acts"
```

#### (b) Sessions, attendance and messaging

```mermaid
erDiagram
    SESSIONS ||--o{ ATTENDANCE : "records"
    REGISTRATIONS ||--o{ ATTENDANCE : "attends"
    REGISTRATIONS ||--o{ MESSAGE_LOG : "receives"
    MESSAGE_TEMPLATES ||--o{ MESSAGE_LOG : "used by"
```

#### (c) Audience passes, payments and audit

```mermaid
erDiagram
    CONTESTANTS ||--o{ TICKET_ORDERS : "buys"
    TICKET_CATEGORIES ||--o{ TICKET_ORDERS : "sold in"
    TICKET_ORDERS ||--o{ TICKETS : "contains"
    TICKET_CATEGORIES ||--o{ TICKETS : "issued as"
    TICKET_ORDERS ||--o| PAYMENTS : "paid by"
    COUPONS ||--o{ TICKET_ORDERS : "applied to"
    ADMINS ||--o{ TICKET_ORDERS : "issues complimentary"
    ADMINS ||--o{ AUDIT_LOG : "performs"
```

The tables `otp_codes`, `refresh_tokens`, `settings`, `site_content`, `sponsors`, `sponsor_enquiries` and `announcements` stand alone. `refresh_tokens` refers to a contestant or an admin through a `subject_type` / `subject_id` pair.

### 10.2 Tables by app

| Table (spec name) | Django model | App | Key notes | Label |
|---|---|---|---|---|
| `contestants` | `Contestant` | accounts | `mobile` unique, `last_login_at` | [Planned] |
| `otp_codes` | `OtpCode` | accounts | `code_hash`, `expires_at`, `attempts`, `consumed_at` | [Planned] |
| `refresh_tokens` | `RefreshToken` | accounts | Spec columns + **`family_id`, `replaced_by_id`, `last_used_ip`, `user_agent`** for rotation and reuse detection. These are internal; not exposed in the API | [Planned] + [Recommended] extra columns |
| `admins` | `AdminUser` (`AUTH_USER_MODEL`) | accounts | `email` unique (login field), `name`, `role`, `is_active`, `last_login_at`; Django adds `password` (the spec's `password_hash`). Recommended extras: `failed_login_count`, `locked_until`, `must_change_password` | [Planned] + [Recommended] |
| `settings` | `EventSettings` | events | Single row: `fee_paise` (999900), `gst_percent`, `registration_deadline`, `seat_limit`, `waitlist_enabled`, `reg_no_prefix` ("RCA27"), `next_reg_seq` | [Planned] |
| `sessions` | `Session` | events | `number` 1–4, `mode`, times, venue, meeting link, mentor, `is_published` | [Planned] |
| `coupons` | `Coupon` | events | PK `code`; `discount_paise` **or** `percent`; `max_uses`, `used`, `valid_until`. Optional feature | [Planned] · scope [Pending Decision] PD-14 |
| `site_content` | `SiteContent` | content | PK `key` (hero, about, prizes, eligibility, guests, faqs, gallery, `page:*`); `data`, `draft_data`, `status`, `updated_by` | [Planned] |
| `sponsors` | `Sponsor` | content | `tier` (title/gold/silver/partner), `sort_order`, `is_active` | [Planned] |
| `sponsor_enquiries` | `SponsorEnquiry` | content | `follow_up_status` | [Planned] |
| `announcements` | `Announcement` | content | `audience_filter` (JSON), `published_at` | [Planned] |
| `registrations` | `Registration` | registrations | All form fields (section 14.2), `status`, `step`, payment fields, `qr_token`, timestamps, declarations + `declared_at`, `declared_ip`; extra column `submitted_email` (section 8.3) | [Planned] |
| `registration_files` | `RegistrationFile` | registrations | `kind` (photo / id_proof / payment_ack), `storage_key`, `original_name`, `mime`, `size_bytes` | [Planned] |
| `status_history` | `StatusHistory` | registrations | `from_status`, `to_status`, `note`, `actor_admin_id` | [Planned] |
| `admin_notes` | `AdminNote` | registrations | Internal only | [Planned] |
| `payments` | `Payment` | payments | `order_id` unique, `gateway`, `amount_paise`, `gst_paise`, `status`, `bank_txn_id`, `raw_callback`, `paid_at`, `refunded_paise`, `verified_by`, `mode`, **`purpose`**, **`ticket_order_id`** (from the ticketing addendum) | [Planned] |
| `ticket_categories` | `TicketCategory` | tickets | Exactly four rows, seeded inactive with capacity 0 | [Planned] |
| `ticket_orders` | `TicketOrder` | tickets | `order_no` (e.g. TKT27-000123), buyer fields, `status`, `expires_at`, `is_complimentary`, `issued_by_admin_id`, `payment_id` | [Planned] |
| `tickets` | `Ticket` | tickets | `code` unique (random 32 bytes, URL-safe), `status`, `checked_in_at`, `checked_in_by` | [Planned] |
| `attendance` | `Attendance` | attendance | Unique `(session, registration)`, `present`, `marked_by` | [Planned] |
| `message_templates` | `MessageTemplate` | messaging | PK `key`, `channel`, `name`, `body`, `whatsapp_template_name`, `variables` (JSON list) | [Planned] |
| `message_log` | `MessageLog` | messaging | `channel`, `template_key`, `to`, `status`, `provider_id`, `error`, `sent_at` | [Planned] |
| `audit_log` | `AuditLog` | audit | `actor_type`, `actor_id`, `action`, `entity`, `entity_id`, `before`, `after`, `ip` | [Planned] |

> **Ticket order number sequence.** The spec gives the format `TKT27-000123` but no sequence column. [Recommended] Add `next_ticket_order_seq` to `settings`, incremented under the same row lock as `next_reg_seq`. This is an internal column and does not change the API.

### 10.3 Status values (copied from the original spec)

| Entity | Values |
|---|---|
| Registration `status` | `draft`, `submitted`, `payment_verified`, `under_review`, `shortlisted`, `not_selected`, `needs_changes`, `waitlisted` |
| Registration `payment_status` | `unpaid`, `pending`, `success`, `failed`, `offline_pending`, `refunded` |
| `GET /payments/orders/{order_id}` `status` | `created`, `pending`, `success`, `failed` |
| Ticket order `status` | `pending`, `paid`, `failed`, `expired`, `refunded`, `cancelled` |
| Ticket `status` | `valid`, `used`, `cancelled` |
| Admin `role` | `super_admin`, `admin`, `viewer`, `checkin` |
| Site content `status` | `draft`, `published` |
| Ticket category `status` (public) | `on_sale`, `sold_out`, `closed` |

<div class="page-break"></div>

## 11. API compatibility strategy

### 11.1 Principles

1. **The original spec's Shared API contract (v1) is the baseline. [Confirmed]** Paths, methods, request bodies, response fields, pagination, the error envelope, status values and business rules are implemented exactly as written.
2. **Nothing changes silently.** Every deviation is listed in section 11.6, with the old format, the proposed format, the reason and the frontend impact, and is marked **[Approval Required]**.
3. **Additive changes are not assumed to be safe.** Adding a response field or a new endpoint is *usually* harmless. However, strict client-side validation (for example a Zod `.strict()` schema) or generated types could reject it. **Every additive change still needs frontend verification before it ships.**
4. **The contract is enforced by tests.** Contract tests (section 26.4) compare real responses with the contract shapes.
5. **OpenAPI is published early.** The drf-spectacular schema becomes the live reference once endpoints exist, as the spec requires.

### 11.2 Error envelope (exact contract format)

Contract format:

```json
{"error": {"code": "validation_error",
           "message": "Please check the highlighted fields",
           "fields": {"email": "Enter a valid email"}}}
```

DRF implementation [Planned]:

```python
# api/exceptions.py
class ApiError(APIException):
    def __init__(self, code, message=None, status=400, fields=None):
        self.status_code = status
        self.code, self.message, self.fields = code, message or DEFAULT_MESSAGES[code], fields

def contract_exception_handler(exc, context):
    if isinstance(exc, ApiError):
        return envelope(exc.code, exc.message, exc.status_code, exc.fields)
    if isinstance(exc, ValidationError):             # serializer errors -> 422 or 400 (see CC-04)
        return envelope("validation_error", "Please check the highlighted fields",
                        422, flatten_first_message(exc.detail))
    if isinstance(exc, (NotAuthenticated, AuthenticationFailed)):
        return envelope("unauthorized", "Please log in again", 401)
    if isinstance(exc, PermissionDenied):
        return envelope("forbidden", "You do not have access to this action", 403)
    if isinstance(exc, Http404 | NotFound):
        return envelope("not_found", "Not found", 404)
    if isinstance(exc, Throttled):
        return envelope("rate_limited", "Too many requests. Please try again later", 429,
                        headers={"Retry-After": exc.wait})
    return None   # unhandled -> 500 via a final middleware returning a generic envelope (no stack traces)
```

- `fields` maps each field to **one** message string (the first DRF message). Nested fields use dotted keys (`buyer.email`). Whether the frontend expects that for nested fields is **FQ-03**.
- Unexpected exceptions return HTTP 500 with a generic message and an error ID that is logged to Sentry. **Internal details are never exposed.**
- The DRF default `{"detail": …}` shape never reaches the client.

### 11.3 Pagination (exact contract format)

```python
# api/pagination.py
class ContractPagination(PageNumberPagination):
    page_query_param = "page"
    page_size_query_param = "page_size"
    page_size = 25
    max_page_size = 100            # FQ-09: confirm the maximum

    def get_paginated_response(self, data):
        return Response({"items": data,
                         "page": self.page.number,
                         "page_size": self.get_page_size(self.request),
                         "total": self.page.paginator.count})
```

An out-of-range page returns an empty `items` list rather than DRF's 404. [Recommended] This needs confirmation as **FQ-11**.

### 11.4 Other conventions and how they are met

| Contract convention | Django implementation | Label |
|---|---|---|
| Base URL `/api/v1` | `path("api/v1/", include("api.urls"))` | [Planned] |
| JSON only | `DEFAULT_RENDERER_CLASSES = [JSONRenderer]` in production (Browsable API in development only); `DEFAULT_PARSER_CLASSES = [JSONParser, MultiPartParser]` | [Planned] |
| `snake_case` fields | Serializer field names equal model and contract names. No camelCase conversion | [Planned] |
| `Authorization: Bearer <token>` | Custom `JWTAuthentication` (`keyword = "Bearer"`) | [Planned] |
| Money in integer paise | `PositiveIntegerField` / `BigIntegerField`; serializers expose integers. Never decimals or rupees | [Planned] |
| Dates ISO 8601 with `+05:30` | `TIME_ZONE = "Asia/Kolkata"`, `USE_TZ = True`; DRF renders aware datetimes in the current zone, e.g. `2026-12-02T10:15:00+05:30`. Date-only fields (`dob`) are `YYYY-MM-DD` | [Planned] |
| No trailing slashes | Explicit `path()` without `/`, `APPEND_SLASH = False` | [Planned] (backend alignment, not a contract change) |
| `.pdf` endpoints | Explicit routes such as `path("me/receipt.pdf", …)` and `path("me/tickets/<uuid:ticket_id>.pdf", …)` returning `application/pdf` | [Planned] |

### 11.5 Path parameters and route ordering

The original spec states **"All tables use UUID primary keys"**. So path parameters that are table IDs use Django's `<uuid:…>` converter:

| Parameter | Refers to | Converter | Label |
|---|---|---|---|
| `{id}` in `/admin/registrations/{id}`, `/admin/payments/{id}`, `/admin/sessions/{id}`, `/admin/sponsors/{id}`, `/admin/sponsor-enquiries/{id}`, `/admin/users/{id}`, `/admin/ticket-categories/{id}`, `/admin/ticket-orders/{id}` | Table UUID PK | `<uuid:id>` | [Planned] |
| `{file_id}`, `{ticket_id}` | Table UUID PK | `<uuid:…>` | [Planned] |
| `{order_id}` in `/tickets/orders/{order_id}` | Assumed to be `ticket_orders.id` (UUID) | `<uuid:order_id>` | **FQ-01** confirm |
| `{order_id}` in `/payments/orders/{order_id}` | `payments.order_id`, the **gateway order ID string** (format set by the bank), not the UUID PK | `<str:order_id>` | [Planned] · format [External Integration Pending] |
| `{gateway}` in `/payments/callback/{gateway}` | Adapter name, e.g. `mock` | `<slug:gateway>` | [Planned] |
| `{key}` in `/admin/content/{key}` | `site_content.key`, which can contain a colon (`page:rules`) | `<str:key>` + allow-list validation | [Planned] |
| `{slug}` in `/public/pages/{slug}` | rules, terms, privacy, refund-policy | `<slug:slug>` | [Planned] |

**Route ordering is still explicit.** Literal routes are declared before parameterised ones, as a second safeguard:

- `admin/registrations/export` and `admin/registrations/bulk-status` come before `admin/registrations/<uuid:id>`;
- `admin/ticket-orders/export` comes before `admin/ticket-orders/<uuid:id>`.

### 11.6 Proposed contract changes [Approval Required]

**None of these is built until the owner and the frontend developer approve it in writing.** If a change is rejected, the "If rejected" column says what the backend will do instead.

| ID | Area | Old (original spec) | Proposed | Reason | Frontend impact | If rejected |
|---|---|---|---|---|---|---|
| **CC-01** | Refresh responses | `POST /auth/refresh` and `/admin/auth/refresh` return `{access_token}` | Return `{access_token, refresh_token}`. The old refresh token is revoked | The spec's data model says refresh tokens are "Rotated on refresh". Rotation is impossible unless the new token is returned. Rotation enables reuse detection (section 13.4) | Frontend must store the new `refresh_token` after every refresh, and handle concurrent refreshes (single-flight) | No rotation: the refresh token stays valid until it expires or the user logs out. Reuse detection is not possible. The data model note is dropped |
| **CC-02** | Admin logout | No admin logout endpoint | `POST /admin/auth/logout` `{refresh_token}` → `204` (mirrors `/auth/logout`) | Admins on shared devices must be able to revoke their session server-side | New call in the admin "log out" action | Admin logout is client-side only; the refresh token stays valid for up to 30 days |
| **CC-03** | Waitlisted submit | Spec: seats full and waitlist on → `waitlisted`, but the HTTP response is not defined | `200` with the Registration object, `status: "waitlisted"`, `payment_status: "unpaid"`, **no payment order created** | `waitlisted` is a registration status, not an error code. Payment before a seat is confirmed would need refunds | Frontend shows a waitlist screen and does not redirect to payment | Need an owner decision (PD-17) before submit can be finished |
| **CC-04** | HTTP status per error code | Codes are listed, but the HTTP status is given only for submit (409 if closed, full or duplicate) | Mapping in Appendix C. For example `not_eligible` → 409, `otp_invalid`/`otp_expired` → 400, `validation_error` → 422, `hold_expired`/`ticket_used`/`ticket_cancelled` → 409, locked admin account → 429 `rate_limited` | The frontend needs a stable status for each code | Frontend branches on `error.code` (recommended) rather than on the HTTP status | Backend uses the Appendix C mapping anyway; the frontend must still confirm it |
| **CC-05** | Attendance read | Only `PUT /admin/sessions/{id}/attendance` exists | Add `GET /admin/sessions/{id}/attendance` → `{present_registration_ids[]}` [SA A] | The admin attendance screen cannot show existing marks without a read endpoint ("attendance history") | New call when opening the attendance screen | The frontend would have to cache marks locally; a reload loses them |
| **CC-06** | First-login password change | `create-admin` "prints a one-time password"; no field signals that a change is required | Add `must_change_password` (boolean) to the `admin` object in the login response and `/admin/me`. While true, other admin endpoints return 403 `forbidden` | A one-time password should be forced to change | Frontend redirects to a change-password screen when it is true | One-time passwords stay valid until the admin chooses to change them (weaker security) |
| **CC-07** | Announcements admin | `/me/announcements` exists, but there is no endpoint to create or manage announcements | `GET, POST /admin/announcements`, `PUT, DELETE /admin/announcements/{id}` [SA A], body `{title, body, audience_filter, published_at}` | Announcement management is in scope, but has no API | New admin screen | Announcements are managed through the Django admin site (staff only) |
| **CC-08** | Non-frontend endpoints | `/health` and `/docs` are mentioned. No webhook endpoint for WhatsApp delivery status | Add `GET/POST /api/v1/webhooks/whatsapp` (Meta verification and status callbacks), plus a **development-only** mock payment page `/api/v1/payments/mock/{order_id}` (not routed when `DEBUG=False`) | Delivery status updates the `message_log`. The mock page simulates the bank's hosted page | None (not called by the frontend) | Delivery status stays "sent" only; mock payments are simulated by an admin action |

### 11.7 Backend alignment items (no contract change)

These bring the Django defaults in line with the spec, without changing anything the frontend sends or receives:

| Item | Detail | Label |
|---|---|---|
| Trailing slashes | Removed everywhere (`APPEND_SLASH = False`) | [Planned] |
| Swagger location | The spec says the live reference is at `/docs`. Serve Swagger UI at `/docs` **and** keep `/api/docs/` and `/api/schema/` | [Planned] |
| Schema title | Change "Rotary Event Ticketing System API" to "Mrs. Hosur 2027 API" | [Planned] |
| Django admin site | Move from `/admin/` to `/django-admin/` (or disable in production) | [Recommended] |
| Time zone | `UTC` → `Asia/Kolkata` for rendering; storage stays UTC | [Planned] |

### 11.8 Questions for the frontend developer (clarifications, not changes)

| ID | Question |
|---|---|
| FQ-01 | In `/tickets/orders/{order_id}`, is `order_id` the order's UUID (`ticket_orders.id`)? (Assumed yes.) |
| FQ-02 | `/payments/orders/{order_id}` uses the gateway order ID string. Is that already assumed? |
| FQ-03 | Key format in `error.fields` for nested and list fields (`buyer.email`, `photos`)? |
| FQ-04 | The frontend route the bank should return the user to after payment (the `return_url`), per environment |
| FQ-05 | Where does the frontend store the refresh token? (Section 13.6 lists recommendations) |
| FQ-06 | Are PDF downloads fetched as authenticated blobs (Bearer header)? A plain `<a href>` cannot send the header |
| FQ-07 | Signed file URLs expire after 10 minutes. Will the frontend re-fetch the registration or file to get fresh URLs? |
| FQ-08 | Expected values for the `sort` query on `/admin/registrations` (proposed: field name, `-` prefix for descending, e.g. `-submitted_at`) |
| FQ-09 | Maximum `page_size` (proposed 100) |
| FQ-10 | Does the frontend send `step` as an integer (1–6 as in the sample)? |
| FQ-11 | For a page beyond the last page: empty `items` (proposed) or 404? |
| FQ-12 | Shape of each item in `guests[]`, `gallery[]`, `faqs[]` and the `event` object in `/public/site` (defined in the PRD / frontend spec, not available here) |

<div class="page-break"></div>

## 12. Frontend and backend integration workflow

### 12.1 Contract-first workflow

```mermaid
flowchart TD
    A["Shared API contract v1<br/>original spec"] --> B["Backend: serializers and<br/>OpenAPI annotations"]
    B --> C["drf-spectacular<br/>schema.yaml export"]
    C --> D["Frontend: compare with<br/>Zod schemas and mocks"]
    D --> E{"Mismatch?"}
    E -- "yes" --> F["Raise as CC or FQ item<br/>owner and both devs approve"]
    F --> A
    E -- "no" --> G["Frontend switches endpoint<br/>from mock to real API"]
    G --> H["Contract tests in CI<br/>keep it from drifting"]
```

### 12.2 Practical steps

1. **Phase 2 deliverable:** a running `/api/v1` skeleton with the error envelope, pagination, `/health` and `/docs`. Every contract endpoint is registered and returns a **contract-shaped stub** (`501` with the error envelope, or a fixed example). This lets the frontend point at the real server early.
2. The schema is exported each phase: `python manage.py spectacular --file docs/openapi/schema.yaml` (a file added during implementation, not now), and shared with the frontend developer.
3. The frontend switches from mocks to the real API **one endpoint at a time**, in the order in section 12.3.
4. Any mismatch is logged as a CC or FQ item. Neither side changes the contract alone.
5. CORS: the development origin `http://localhost:5173` is already allowed [Existing / Verified]. Production allows only the site domain.

### 12.3 Order in which the frontend can integrate

| Order | Endpoints | Available after phase |
|---|---|---|
| 1 | `GET /public/site`, `GET /public/pages/{slug}`, `POST /public/sponsor-enquiries` | P4 |
| 2 | `/auth/otp/send`, `/auth/otp/verify`, `/auth/refresh`, `/auth/logout` (OTP printed to the server console in development) | P5 |
| 3 | `GET/PATCH /me/registration`, `POST /me/registration/submit` | P6 |
| 4 | `POST/DELETE /me/registration/files…` | P7 |
| 5 | `/payments/orders`, `/payments/orders/{order_id}`, `/me/receipt.pdf` (mock gateway) | P8–P9 |
| 6 | Admin auth, `/admin/me`, `/admin/stats`, `/admin/registrations*` | P10–P11 |
| 7 | Admin payments, sessions, attendance, `/me/sessions`, `/me/announcements` | P12 |
| 8 | Messages and templates | P13 |
| 9 | Content, sponsors, enquiries, settings, users, audit log | P14 |
| 10 | `/me/epass.pdf`, `/admin/checkin/*` | P15 |
| 11 | All ticket endpoints | P16 |

<div class="page-break"></div>

## 13. Authentication architecture

### 13.1 Principals and token types

| Principal | Login | Model | Token `type` claim | Label |
|---|---|---|---|---|
| Contestant (also the audience-pass buyer, "one account per mobile") | Mobile + OTP | `Contestant` | `contestant` | [Planned] |
| Admin user | Email + password | `AdminUser` (`AUTH_USER_MODEL`) | `admin` | [Planned] |

Access-token claims (spec: "Tokens carry `sub`, `type`, `role`"):

| Claim | Value |
|---|---|
| `sub` | Contestant or admin UUID |
| `type` | `contestant` or `admin` |
| `role` | Admin role; absent (or `contestant`) for contestants |
| `iat`, `exp` | Issued at; expiry = issued + 60 min (`ACCESS_TOKEN_MINUTES`) |
| `jti` | Random ID (for logging and optional deny-listing) |
| `iss`, `aud` | `mrs-hosur-api`, `mrs-hosur-web` [Recommended] |

Signing: **HS256 with `JWT_SECRET`**, a secret separate from Django's `SECRET_KEY`. The header carries `kid` so the secret can be rotated without logging everyone out (old and new keys both accepted during the changeover). [Recommended]

### 13.2 Contestant OTP flow

```mermaid
sequenceDiagram
    autonumber
    participant FE as Frontend
    participant API as Django API
    participant DB as MySQL
    participant RL as Redis rate limits
    participant SMS as SMS or WhatsApp provider
    FE->>API: POST /auth/otp/send with mobile
    API->>RL: check 1 per 30 s and 5 per hour per mobile and per IP
    alt limit exceeded
        API-->>FE: 429 rate_limited
    else allowed
        API->>DB: invalidate earlier unused codes, store HMAC of new 6-digit code, expires in 5 min
        API->>SMS: enqueue OTP message after commit
        API-->>FE: 200 sent true, resend_after_seconds 30
    end
    FE->>API: POST /auth/otp/verify with mobile and otp
    API->>DB: lock latest unconsumed code row
    alt expired
        API-->>FE: 400 otp_expired
    else wrong code
        API->>DB: attempts plus 1, lock code at 5
        API-->>FE: 400 otp_invalid
    else correct
        API->>DB: consume code, get or create contestant, set last_login_at
        API->>DB: create refresh token family
        API-->>FE: 200 access_token, refresh_token, contestant
    end
```

OTP security details [Planned]:

- **Generation:** `secrets.randbelow(10**6)`, zero-padded to 6 digits.
- **Storage:** `HMAC-SHA256(OTP_PEPPER, mobile + ":" + code)`. Never the plain code. A slow hash is unnecessary because each code lives 5 minutes and allows only 5 tries.
- **Checking:** constant-time comparison (`hmac.compare_digest`).
- **Attempts:** after 5 wrong tries the code is locked. The user must request a new one (within the send limits).
- **One live code:** each new send invalidates earlier unused codes for that mobile.
- **No account enumeration:** `otp/send` gives the same response whether or not the mobile has an account.
- **Validation:** the mobile must match `^[6-9]\d{9}$` (Indian mobile pattern, as in the spec).
- **Development:** a **console provider** prints the code to the server log (`SMS_PROVIDER=console`), as the spec requires. It is never enabled in production; a settings check refuses to start otherwise.

### 13.3 Admin login

- `POST /admin/auth/login {email, password}` checks the password with Django's hasher (Argon2 recommended).
- **Lockout:** 5 failed logins lock the account for 15 minutes (`failed_login_count` and `locked_until`, updated under a row lock). The error response is CC-04 (proposed 429 `rate_limited`).
- **Rate limit:** 10 login attempts per minute per IP (DRF throttle).
- **Inactive admins** (`is_active=False`) cannot log in. Every authenticated request also re-checks `is_active`, so deactivation takes effect immediately, even for unexpired access tokens.
- **Login response:** `{access_token, refresh_token, admin{id, name, email, role}}`, plus `must_change_password` if CC-06 is approved.
- **Password policy:** Django validators. Minimum length 12 is [Recommended].

### 13.4 Token security lifecycle (access and refresh)

Refresh tokens are **opaque random strings** (`secrets.token_urlsafe(32)`), not JWTs. Only their **SHA-256 hash** is stored (`token_hash`), as the spec requires.

```mermaid
stateDiagram-v2
    [*] --> Active: issued at login or OTP verify
    Active --> Rotated: used at /refresh, new token issued in same family
    Active --> Revoked: logout, password change, admin deactivated
    Active --> Expired: 30 days passed
    Rotated --> FamilyRevoked: presented again, reuse detected
    FamilyRevoked --> [*]
    Revoked --> [*]
    Expired --> [*]
```

| Event | What the backend does | Label |
|---|---|---|
| **Issue** (login, OTP verify) | Create an access JWT (60 min) and a refresh token row: `subject_type`, `subject_id`, `token_hash`, `family_id` (new UUID), `expires_at` = now + 30 days (`REFRESH_TOKEN_DAYS`) | [Planned] |
| **Use access token** | Every request: verify signature, `exp` (30 s leeway), `type`; load the subject and check it is active. No DB lookup of the token itself | [Planned] |
| **Refresh** (with CC-01 approved) | Within a transaction, lock the refresh row by hash. If valid and not revoked or expired: set `revoked_at=now`, create a new row in the **same family**, link `replaced_by_id`, return the new access + refresh pair | [Planned] · response shape [Approval Required] CC-01 |
| **Refresh** (CC-01 rejected) | Validate the row and return only a new access token. The refresh token stays unchanged until expiry or logout | Fallback |
| **Reuse detection** (CC-01 approved) | If a refresh token that was already **rotated** is presented, someone else may hold a copy. **Revoke every token in that family**, return 401 `unauthorized`, write an audit entry | [Recommended] |
| **Concurrent refresh** | Two tabs refreshing at once would look like reuse. The frontend should refresh "single-flight" (FQ-05). Optionally, the backend allows a 10-second grace window in which the just-rotated token returns the same successor | [Recommended] |
| **Logout** | Revoke the presented refresh token (and, for CC-01, its family). Return 204. The access token expires naturally within 60 minutes | [Planned] |
| **Password change** | Revoke all refresh tokens of that admin. The current session gets a new pair | [Recommended] |
| **Admin deactivation / role change** | Revoke all refresh tokens. The `is_active` check blocks access tokens immediately. A role change takes effect on the next request because the role is read from the DB, not trusted from the token | [Recommended] |
| **Expiry clean-up** | A daily Celery Beat task deletes refresh rows expired more than 30 days ago | [Recommended] |
| **Secret rotation** | Add a new key with a new `kid`, keep accepting the old one for 60 minutes, then remove it | [Recommended] |

### 13.5 DRF authentication and permission classes [Planned]

```python
class JWTAuthentication(BaseAuthentication):
    keyword = "Bearer"
    def authenticate(self, request):
        token = bearer_token(request)              # None if no header -> anonymous
        if not token: return None
        claims = decode_access(token)              # raises AuthenticationFailed -> 401 unauthorized
        if claims["type"] == "admin":
            user = AdminUser.objects.filter(pk=claims["sub"], is_active=True).first()
        else:
            user = ContestantPrincipal.load(claims["sub"])
        if not user: raise AuthenticationFailed()
        return (user, claims)

class IsContestant(BasePermission):
    def has_permission(self, request, view):
        return bool(request.auth) and request.auth["type"] == "contestant"

def AdminRoles(*roles):                            # usage: permission_classes = [AdminRoles("super_admin", "admin")]
    class _P(BasePermission):
        def has_permission(self, request, view):
            return bool(request.auth) and request.auth["type"] == "admin" \
                   and request.user.role in roles
    return _P
```

- Contestant endpoints never take a registration ID from the client. They always resolve `request.user.registration`. This makes reading another contestant's data structurally impossible.
- Admin endpoints declare their roles exactly as the contract brackets list them (section 21).

### 13.6 Token storage guidance for the frontend [Recommended] (FQ-05)

The contract sends tokens in JSON bodies, so the browser cannot hold them in an httpOnly cookie without a contract change. Recommendations that need no change:

- Keep the access token **in memory only**.
- Keep the refresh token in `sessionStorage`, or in memory with a re-login on reload. **Avoid `localStorage`.**
- Use a strict Content Security Policy to reduce XSS risk.

Switching to httpOnly refresh cookies would be a contract change, so it is **not** proposed now.

<div class="page-break"></div>

## 14. Registration workflow

### 14.1 Lifecycle

```mermaid
stateDiagram-v2
    [*] --> draft: GET /me/registration (first call)
    draft --> draft: PATCH (partial save + step)
    draft --> submitted: submit OK, seat available
    draft --> waitlisted: submit OK, seats full, waitlist on
    submitted --> payment_verified: payment success or offline verified
    payment_verified --> under_review: admin
    under_review --> shortlisted: admin
    under_review --> not_selected: admin
    under_review --> needs_changes: admin with note
    submitted --> needs_changes: admin with note
    needs_changes --> submitted: contestant fixes and resubmits
    waitlisted --> submitted: admin promotes when a seat frees
    shortlisted --> [*]
    not_selected --> [*]
```

The **statuses** are from the original spec. The **transitions an admin may make**, and whether `payment_verified` is set automatically when a payment succeeds, are not fully defined there. The diagram is the [Recommended] state machine; its final form is **[Pending Decision] PD-16**. Services refuse any transition not in the agreed table and return 409 with an existing code, so impossible states cannot occur.

### 14.2 Fields and rules (from the original spec)

| Field | Type (MySQL) | Rule | Enforced in |
|---|---|---|---|
| `full_name`* | `VARCHAR(120)` | Trimmed | Serializer |
| `dob`* | `DATE` | Valid date | Serializer |
| `age`* | `SMALLINT` | **Computed on the server** from `dob` on the submit date; any client value is ignored (read-only field) | Service at submit |
| `marital_status`* | `VARCHAR` married/unmarried | Must be `married` to submit, else `not_eligible` | Service at submit |
| `occupation` | `VARCHAR(120)` | | |
| `city`* | `VARCHAR(80)` | | |
| `address` | `TEXT` | | |
| `mobile`* | `CHAR(10)` | Copied from the OTP account; read-only; unique among submitted | Service |
| `whatsapp`* | `CHAR(10)` | `^[6-9]\d{9}$` | Serializer |
| `email`* | `VARCHAR(254)` | Valid; lower-cased; unique among submitted (`submitted_email`) | Serializer + DB unique |
| `education`, `profession` | `VARCHAR(120)` | | |
| `hobbies`, `talents`, `awards` | `TEXT` | Max 1,000 characters each | Serializer |
| `pageant_before` | `BOOL` | | |
| `instagram`* | `VARCHAR(60)` | Stored without `@` or URL (normalised: strip `@`, strip `instagram.com/` prefixes) | Serializer |
| `intro`* | `TEXT` | 100–150 words | Serializer at submit |
| `id_proof_type`* | `VARCHAR` aadhaar/pan/dl/voter_id | | Serializer |
| `decl_info_correct`*, `decl_rules`*, `decl_rehearsals`*, `decl_media_consent`*, `decl_no_guarantee`*, `decl_terms`* | `BOOL` ×6 | All must be true; store `declared_at` and the IP | Service at submit |
| photos* | files | 1–5 of kind `photo` | Service at submit and upload |
| id_proof* | file | Exactly 1 | Service at submit and upload |
| payment_ack | files | 1–5; required only if `payment_mode = offline` | Service at submit |

\* required at submit. During draft, `PATCH` validates **only the fields sent**, as the spec requires.

### 14.3 Endpoint behaviour

| Endpoint | Behaviour | Label |
|---|---|---|
| `GET /me/registration` | Returns the contestant's registration; **creates a draft on the first call** (idempotent: `get_or_create` under the unique `contestant_id`) | [Planned] |
| `PATCH /me/registration` | Any subset of fields + `step`. Allowed only in `draft` or `needs_changes` and before the deadline; otherwise 409 `registration_closed` (or `forbidden` for the wrong status; CC-04 mapping). Read-only fields (`mobile`, `age`, `reg_no`, `status`, payment fields) are ignored or rejected | [Planned] |
| `POST /me/registration/files` | See section 15 | [Planned] |
| `DELETE /me/registration/files/{file_id}` | 204; only in `draft` or `needs_changes`; only the contestant's own file | [Planned] |
| `POST /me/registration/submit` `{payment_mode}` | Full validation, then the rule checks in the spec's order, then the locked transaction (section 8.4.1) | [Planned] |

### 14.4 Submission flow

```mermaid
flowchart TD
    S(["POST /me/registration/submit"]) --> V{"All required fields and<br/>files valid?"}
    V -- no --> E1["422 validation_error<br/>with fields"]
    V -- yes --> L["BEGIN, lock settings row,<br/>lock registration row"]
    L --> D{"Deadline passed?"}
    D -- yes --> E2["409 registration_closed"]
    D -- no --> M{"marital_status is married?"}
    M -- no --> E3["not_eligible<br/>status per CC-04"]
    M -- yes --> U{"Duplicate mobile or<br/>email among submitted?"}
    U -- yes --> E4["409 duplicate_mobile or<br/>duplicate_email"]
    U -- no --> C{"Seats used less than<br/>seat_limit?"}
    C -- no --> W{"Waitlist enabled?"}
    W -- no --> E5["409 seats_full"]
    W -- yes --> WL["status waitlisted<br/>response per CC-03"]
    C -- yes --> OK["Assign reg_no from next_reg_seq,<br/>status submitted, history row"]
    OK --> PM{"payment_mode"}
    PM -- online --> PO["After commit: create payment order,<br/>payment_status pending"]
    PM -- offline --> OF["payment_status offline_pending"]
    PO --> MSG["Queue registration_received"]
    OF --> MSG
    WL --> MSG
```

- **Seats used** (spec definition) = submitted registrations whose `payment_status` is `success` or `offline_pending`.
- **"On success"** (spec): assign `reg_no`, set status `submitted`, create the payment order (online) or set `offline_pending` (offline), log the history, queue the "registration received" message.

Two points the spec does not define:

- **Where the online payment redirect comes from.** The submit response is a Registration object. The redirect details come from a separate `POST /payments/orders` call, which the frontend makes next (section 16.3).
- **Whether submit pre-creates the order.** The spec says "create payment order (online)" at submit. [Recommended] Submit creates the `payments` row (`created`) inside the transaction, and `POST /payments/orders` returns the existing open order's redirect (idempotent). This needs confirmation as FQ-13 (section 32).

### 14.5 Admin side

- **Status change:** `POST /admin/registrations/{id}/status {status, note}` does the following in one transaction:
  - checks the transition is allowed (PD-16);
  - writes `status_history` and `audit_log`;
  - after commit, queues the matching template (approved/shortlisted, `needs_changes` with the note, `not_selected`).
- **Bulk status** applies the same service per ID inside one transaction and returns `{updated}`. IDs that fail the transition check are skipped and counted out. Whether to report skipped IDs is FQ-14.
- **Notes:** `POST /admin/registrations/{id}/notes {text}` creates an `admin_notes` row. Internal only, never shown to contestants.
- **Reminders for unpaid drafts:** WhatsApp reminders at 24 h and 72 h (Celery Beat, hourly sweep). Whether "unpaid drafts" means unsubmitted drafts, or submitted registrations with unpaid online payment, is **[Pending Decision] PD-19**.

<div class="page-break"></div>

## 15. File management architecture

### 15.1 Upload pipeline

```mermaid
flowchart TD
    U["POST /me/registration/files<br/>multipart kind + file"] --> A{"Status draft or<br/>needs_changes?"}
    A -- no --> X1["409 / 403"]
    A -- yes --> B{"Size 10 MB or less?"}
    B -- no --> X2["422 validation_error"]
    B -- yes --> C["Detect real type from<br/>magic bytes"]
    C --> D{"Allowed for kind?"}
    D -- no --> X2
    D -- yes --> E{"kind is photo?"}
    E -- yes --> F["Decode with Pillow, HEIC via pillow-heif,<br/>exif_transpose, resize max 2000 px,<br/>re-encode JPEG without EXIF or GPS"]
    E -- no --> G["Image: re-encode without metadata<br/>PDF: verify header, store as-is"]
    F --> H["Upload to private bucket<br/>registrations/reg_id/kind/uuid.jpg"]
    G --> H
    H --> I["Insert registration_files row"]
    I --> J["Return id, kind, signed url 10 min, size_bytes"]
```

### 15.2 Rules

| Rule | Value (original spec) | Implementation | Label |
|---|---|---|---|
| Photo types | JPG, PNG, HEIC, WEBP | `filetype` magic-byte check + Pillow decode (`Image.verify()` then reopen) | [Planned] |
| ID proof / acknowledgement types | JPG, PNG, PDF | Images as above; PDF: `%PDF-` header + size; no further PDF parsing | [Planned] |
| Max size | 10 MB each | `FILE_UPLOAD_MAX_MEMORY_SIZE` + explicit check; proxy `client_max_body_size 12m` | [Planned] |
| Count limits | photos 1–5, id_proof exactly 1, payment_ack 1–5 | Upload refuses a 6th photo or acknowledgement. A second ID proof replaces the first (atomic swap) [Recommended]. Minimums checked at submit | [Planned] |
| Photo processing | Convert to JPG, max 2000 px, strip EXIF/GPS | Pillow; `ImageOps.exif_transpose` first so orientation is preserved | [Planned] |
| Storage key | `registrations/{registration_id}/{kind}/{uuid}.jpg` | Non-image files keep their real extension (`.pdf`) [Recommended] | [Planned] |
| Bucket | Private | `django-storages` S3 storage named `private` (`default_acl=None`, `querystring_auth=True`) | [Planned] |
| URLs | Signed, valid 10 minutes | `storage.url(key)` with `querystring_expire=600`; generated at response time and never stored | [Planned] |
| ID-proof visibility | super_admin, admin, viewer only | `GET /admin/files/{file_id}` checks roles; checkin role gets 403 | [Planned] |
| Contestant access | Own files only | Lookups always filter by `registration__contestant=request.user` | [Planned] |
| Original filename | Stored in `original_name` (truncated, sanitised); never used for the storage key | | [Planned] |

### 15.3 Storage configuration

| Environment | Private storage | Public storage | Label |
|---|---|---|---|
| Production | S3-compatible private bucket (AWS S3, Cloudflare R2 or DigitalOcean Spaces) | Public bucket for site images (`/admin/content/images`) | [Planned] · provider [Pending Decision] PD-06 |
| Development (no Docker) | `FileSystemStorage` in a folder **outside** any static/media URL, served only through a signed-token view (`django.core.signing`, 10-minute max age) that mimics signed URLs | Local folder served in development only | [Recommended] |
| Development (with Docker or WSL) | MinIO (as in the original spec) | MinIO public bucket | Optional |

Both storages are configured through Django's `STORAGES` setting (`"private"` and `"public"` aliases), so code never changes between environments.

### 15.4 Retention and deletion

| Data | Rule | Mechanism | Label |
|---|---|---|---|
| ID proofs | Delete 90 days after the finale (DPDP Act 2023: keep only as long as needed) | Daily Celery Beat task. When `finale_date + 90 days` has passed, delete the objects and the rows, and write an audit entry | [Planned] · finale date [Pending Decision] PD-12 |
| Photos, acknowledgements | Not specified | — | [Pending Decision] PD-13 |
| Files removed by the contestant (draft) | Delete object + row immediately | Service | [Planned] |
| Generated PDFs | Regenerable; cached copies may be deleted at any time | Section 20 | [Recommended] |

<div class="page-break"></div>

## 16. Payment architecture

### 16.1 Principles (from the original spec)

1. The **amount always comes from server settings**, never from the client.
2. A payment is marked `success` **only after a verified callback AND a matching `fetch_status`** (same order ID and amount).
3. **Callbacks are idempotent.**
4. A worker **re-checks `pending` orders every 10 minutes for 24 hours**.
5. **No card data ever touches our server.** We store only the bank's order and transaction IDs.

A redirect of the user to a "success" page **never** changes payment state. The frontend polls `GET /payments/orders/{order_id}`, which reports only server-verified state.

### 16.2 Gateway adapter interface

The spec's async `Protocol` becomes a synchronous abstract class, because the Django ORM is synchronous:

```python
# payments/gateways/base.py
@dataclass
class OrderInit:                 # exactly one of redirect_url / form_post is set
    redirect_url: str | None = None
    form_post: dict | None = None        # {"action": url, "fields": {...}}

@dataclass
class CallbackResult:
    order_id: str
    status: str                  # success | failed | pending
    bank_txn_id: str | None
    amount_paise: int
    raw: dict

class PaymentGateway(ABC):
    name: str
    @abstractmethod
    def create_order(self, payment, customer: dict, return_url: str) -> OrderInit: ...
    @abstractmethod
    def verify_callback(self, request_body: bytes, headers: dict) -> CallbackResult: ...
    @abstractmethod
    def fetch_status(self, order_id: str) -> CallbackResult: ...
    @abstractmethod
    def refund(self, payment, amount_paise: int, reason: str) -> RefundResult: ...

GATEWAYS = {"mock": MockGateway}      # "<bank>": BankGateway added in Phase 17
def get_gateway(name=None) -> PaymentGateway:
    return GATEWAYS[name or settings.PAYMENT_GATEWAY]()
```

### 16.3 Payment verification flow

```mermaid
sequenceDiagram
    autonumber
    participant FE as Frontend
    participant API as Django API
    participant DB as MySQL
    participant BK as Bank gateway
    participant WK as Celery worker
    FE->>API: POST /payments/orders (contestant token)
    API->>DB: get or create payment row, amount from settings, status created
    API->>BK: create_order, no DB lock held
    BK-->>API: redirect_url or form_post
    API->>DB: status pending
    API-->>FE: order_id, amount_paise, redirect_url or form_post
    FE->>BK: user pays on the bank page
    BK->>API: POST /payments/callback/bank (server to server)
    API->>API: verify signature or checksum
    API->>BK: fetch_status order_id
    BK-->>API: confirmed status, amount, bank_txn_id
    API->>DB: lock payment row, idempotent transition, post-payment hooks
    API-->>BK: 200 acknowledged
    BK-->>FE: redirect user to return_url
    loop until final
        FE->>API: GET /payments/orders/order_id
        API-->>FE: status and reg_no
    end
    WK->>BK: every 10 min for 24 h, fetch_status for pending
    WK->>API: same locked transition if changed
```

### 16.4 Amount and GST

- `amount_paise` and `gst_paise` are computed from `settings.fee_paise` and `settings.gst_percent` at order creation, and stored on the payment row.
- Integer arithmetic only, with half-up rounding to the paisa. [Recommended]
- **Whether the ₹9,999 fee (999900 paise) includes GST or has GST added** is **[Pending Decision] PD-11**. This changes `amount_paise`, the receipt's GST split, and possibly the `fee_paise` shown on `/public/site`.
- For tickets, the amount is `unit_price_paise × quantity`, minus any coupon, all computed on the server.

### 16.5 Payment states and post-payment effects

| Payment `status` (internal) | Exposed in `GET /payments/orders/{order_id}` | Registration effect | Ticket-order effect |
|---|---|---|---|
| `created` | `created` | — | — |
| `pending` | `pending` | `payment_status = pending` | order stays `pending` |
| `success` | `success` | `payment_status = success`; status → `payment_verified` (PD-16); queue `payment_success` + receipt PDF | order → `paid`; create passes; render pass PDFs; queue `ticket_confirmed` |
| `failed` | `failed` | `payment_status = failed`; contestant may start a new order | order → `failed` |
| `refunded` / partial | `success` (unchanged) [Recommended] | `payment_status = refunded` when fully refunded | order → `refunded`; passes cancelled |

The mapping of internal `refunded` to the public status is FQ-15.

### 16.6 Edge cases

| Case | Handling | Label |
|---|---|---|
| Duplicate callback | Locked row already final → return 200, no effect | [Planned] |
| Callback with bad signature | 400; no state change; raw payload logged with a security flag | [Planned] |
| Callback amount or order mismatch | Not marked success; flagged for admin review; audit entry | [Planned] |
| Callback says success but `fetch_status` disagrees | Stay `pending`; the 10-minute re-check settles it | [Planned] |
| User closes browser | Callback and re-check worker settle it; the frontend shows the status next login | [Planned] |
| Late success for an **expired ticket order** | Lock the category: honour if capacity remains, otherwise auto-refund and flag to admins (spec) | [Planned] |
| Pending for over 24 h | Mark `failed` (no money confirmed); reconciliation report flags it | [Recommended] |
| Two "pay" clicks | `POST /payments/orders` reuses the open order for the registration (idempotent) | [Recommended] |
| Refund | `POST /admin/payments/{id}/refund` [SA] → lock row → check `refunded_paise + amount ≤ amount_paise` → gateway refund → record → audit | [Planned] |

### 16.7 Offline payments

1. Contestant submits with `payment_mode: "offline"` and uploads 1–5 `payment_ack` files.
2. `payment_status = offline_pending`, which counts as a used seat (spec).
3. An admin reviews and calls `POST /admin/payments/{id}/verify {approved, note}` [SA A].
   - **Approved:** `success`, `verified_by` = the admin, `mode=offline`, receipt generated.
   - **Rejected:** `failed`, with the note recorded.
   - Either way the change is audited.

### 16.8 Receipt PDF

Generated on success and emailed. It contains the receipt number, name, `reg_no`, amount, GST split, bank transaction ID and date (spec). It is available at `GET /me/receipt.pdf` only when paid (otherwise 404 `not_found` or 409, per CC-04). The receipt number format is **[Pending Decision] PD-20**.

### 16.9 Reconciliation [Recommended]

A daily report compares `payments` (success, refunded) with the bank's settlement report. Its format is **[External Integration Pending]**. Mismatches are listed for super admins.

<div class="page-break"></div>

## 17. Bank gateway integration plan

**Status: [External Integration Pending].** The bank and its technical documentation are not yet available. Everything up to Phase 16 is built and tested against the **mock gateway**, so the bank adapter is a single new file plus configuration.

### 17.1 Mock gateway (Phase 8) [Planned]

| Behaviour | Detail |
|---|---|
| `create_order` | Returns `redirect_url` to the development-only page `/api/v1/payments/mock/{order_id}` (CC-08; not routed when `DEBUG=False`) |
| Mock page | Buttons: **Pay successfully**, **Fail**, **Leave pending**. It posts a signed callback (HMAC with `BANK_SECRET`) to `/payments/callback/mock` and then redirects to `return_url` |
| `fetch_status` | Reads the mock state stored for the order |
| `refund` | Always succeeds; records a fake refund ID |
| Test hooks | Can send duplicate callbacks, out-of-order callbacks and mismatched amounts on demand |

### 17.2 Information required from the bank

| # | Item | Why |
|---|---|---|
| B-01 | Merchant onboarding: merchant ID, API keys, secret or certificate | Authentication |
| B-02 | Sandbox/UAT environment and test cards or UPI handles | Development and testing |
| B-03 | Order creation API: redirect URL or form-post (fields, encoding, encryption) | `create_order` → `redirect_url` or `form_post` |
| B-04 | Callback / webhook format, delivery method, retry policy and **signature or checksum algorithm** | `verify_callback` |
| B-05 | Status inquiry API and rate limits | `fetch_status`, 10-minute re-check |
| B-06 | Refund API (full and partial) and refund status inquiry | `refund` |
| B-07 | Order ID constraints (length, characters, uniqueness window) | `payments.order_id` format |
| B-08 | Settlement / reconciliation report format and delivery | Daily reconciliation |
| B-09 | IP allow-listing for callbacks (theirs) and API calls (ours) | Firewall and validation |
| B-10 | Supported methods (UPI, cards, net banking) and whether the bank shows its own receipt | Frontend messaging |
| B-11 | Go-live checklist and certification steps | Timeline |

### 17.3 Bank adapter delivery steps (Phase 17)

1. Implement `payments/gateways/<bank>.py` against the sandbox.
2. Contract-test the adapter with recorded sandbox responses (no live calls in CI).
3. Run the full payment test suite with `PAYMENT_GATEWAY=<bank>` in UAT, including duplicate and late callbacks.
4. Security review of signature verification and secret storage.
5. Production keys go into environment variables only. Switch `PAYMENT_GATEWAY` and run a ₹1 live test, refunded afterwards (with owner approval).

<div class="page-break"></div>

## 18. Meta WhatsApp integration plan

**Provider: Meta WhatsApp Business Cloud API, called directly. [Confirmed]**
**Account status: not set up. [External Integration Pending]** Nothing in this plan assumes an existing WhatsApp Business account, phone number, approved template or token.

### 18.1 Prerequisites (owner or club actions)

| # | Step | Notes |
|---|---|---|
| W-01 | Meta Business Portfolio (Business Manager) for the club | Owner account |
| W-02 | **Business verification** | Documents for the club. Required for higher messaging limits and production use. Takes calendar time |
| W-03 | WhatsApp Business Account (WABA) + Meta developer app with the WhatsApp product | |
| W-04 | A dedicated phone number **not in use on the WhatsApp mobile app**, and display-name approval | |
| W-05 | System user with a **permanent access token** (`WHATSAPP_TOKEN`) and the `whatsapp_business_messaging` permission | Never a personal or temporary token in production |
| W-06 | Phone number ID (`WHATSAPP_PHONE_NUMBER_ID`) and WABA ID | Configuration |
| W-07 | Payment method on the WABA (Meta charges per message by category) | Budget: [Pending Decision] PD-21 |
| W-08 | Webhook subscription (`messages` field) pointing to `/api/v1/webhooks/whatsapp` (CC-08), with a verify token and the app secret for signature checks | Delivery statuses |
| W-09 | **Opt-in**: Meta policy requires recipients to have opted in to WhatsApp messages. The registration form's declarations (spec) do not include a WhatsApp opt-in | [Pending Decision] PD-22. The PRD may cover it; it was not available |

### 18.2 Templates

Every message the platform sends starts the conversation (the user has not just written to us), so **every WhatsApp message must use a Meta-approved template**. Free-form text is allowed only within 24 hours of a user's own message, and our flows do not depend on that.

| Template key (spec) | Purpose | Likely Meta category | Variables (indicative) |
|---|---|---|---|
| `otp` | Login code | **Authentication** (fixed format with copy-code button) | code |
| `registration_received` | After submit | Utility | name, reg_no |
| `payment_success` | Payment confirmed | Utility | name, reg_no, amount |
| `payment_reminder` | Unpaid reminder (24 h / 72 h) | Utility (Meta may classify reminders as marketing) | name, link |
| `needs_changes` | Admin asks for changes | Utility | name, note |
| `shortlisted` | Shortlisted | Utility | name, reg_no |
| `not_selected` | Not selected | Utility | name |
| `session_update` | Session created or changed | Utility | session title, date/time, venue or link |
| `session_reminder` | Before a session | Utility | session title, time |
| `finale_pass` | E-pass ready | Utility | name, link |
| `ticket_confirmed` | Audience passes issued (with PDFs by email) | Utility | buyer name, order_no, category, quantity |
| `ticket_reminder` | Day before the finale | Utility | buyer name, date, venue |

- Final categories are assigned by Meta during review.
- Template wording and language (English/Tamil) are **[Pending Decision] PD-23**.
- Approval usually takes from minutes to a day, and templates can be rejected and need edits. Submit them early (Phase 13).

### 18.3 Messaging flow

```mermaid
sequenceDiagram
    autonumber
    participant SV as Service (e.g. status change)
    participant DB as MySQL
    participant Q as Redis queue
    participant WK as Celery worker
    participant PR as Channel provider
    participant META as Meta Cloud API
    SV->>DB: commit state change
    SV->>Q: on_commit send_message(registration_id, template_key, channels)
    Q->>WK: deliver task
    WK->>DB: load template and recipient, insert message_log queued
    WK->>PR: render variables
    PR->>META: POST phone_number_id/messages with template payload
    alt accepted
        META-->>PR: message id
        PR->>DB: message_log sent, provider_id
    else error
        META-->>PR: error
        PR->>DB: message_log failed with error
        WK->>Q: retry with backoff, max 3
    end
    META->>WK: webhook status delivered, read or failed
    WK->>DB: update message_log by provider_id
```

### 18.4 Provider design [Planned]

```python
class MessageProvider(ABC):
    channel: str                       # "whatsapp" | "email" | "sms"
    @abstractmethod
    def send(self, to: str, template: MessageTemplate, variables: dict,
             attachments: list | None = None) -> SendResult: ...

# messaging/providers/whatsapp_cloud.py  -> POST https://graph.facebook.com/{WHATSAPP_API_VERSION}/{PHONE_NUMBER_ID}/messages
# messaging/providers/console.py         -> logs the rendered message (development and tests)
```

- **One task per recipient per send**, as the spec requires: `send_message(registration_id, template_key, channels)`.
- **Retries:** 3 attempts with exponential backoff (for example 1, 5 and 25 minutes). Every attempt writes a `message_log` row (spec).
- **No duplicates:** an idempotency key (`registration_id + template_key + trigger_id`) prevents duplicate sends when a task is retried after a partial success. [Recommended]
- **Recipients:** WhatsApp goes only to contestants with `whatsapp` set (spec). Audience-pass buyers use `buyer_mobile`; whether WhatsApp goes to buyers' numbers depends on the opt-in decision PD-22.
- **Bulk sends:** `POST /admin/messages` resolves the audience filter to registrations and queues one task each (spec). A per-minute send cap protects Meta throughput limits.
- **Webhooks:** the `X-Hub-Signature-256` header is verified with the app secret before any update.
- **API version:** pinned in `WHATSAPP_API_VERSION` and reviewed quarterly.

### 18.5 OTP over WhatsApp

The spec sends OTP by SMS, "and WhatsApp if enabled". WhatsApp OTP needs an **Authentication** template. If WhatsApp delivery fails, SMS remains the primary channel. The final channel policy is **[Pending Decision] PD-05**.

<div class="page-break"></div>

## 19. Email and SMS plan

### 19.1 Email [Planned] · provider [Pending Decision] PD-04 · account [External Integration Pending]

| Topic | Plan |
|---|---|
| Library | `django-anymail`. It supports **Resend** and **Amazon SES** behind Django's standard email API, so switching provider is a configuration change |
| Recommendation | **Resend** for simple setup and low volume; **SES** if the club already uses AWS or expects high volume. Both are acceptable |
| Domain setup | Verified sending domain with **SPF, DKIM and DMARC** DNS records. `EMAIL_FROM="Mrs. Hosur 2027 <noreply@domain>"` (spec) |
| Templates | `messaging/templates/email/<template_key>.html` + plain-text versions, rendered with Django templates |
| Attachments | Receipt PDF, e-pass PDF, pass PDFs (ticket confirmations) |
| Sending | Celery task through the same `send_message` pipeline as WhatsApp. Logged in `message_log` with `channel=email` |
| Delivery events | Bounce and complaint webhooks via Anymail's tracking views (optional, Phase 18) [Recommended] |
| Development | Django console email backend (already in settings [Existing / Verified] under `MAILERS`) |

### 19.2 SMS [Planned] · provider MSG91 (spec) · account [External Integration Pending]

India's TRAI rules (TCCCPR 2018) require **DLT registration** before any commercial SMS can be sent:

| # | Step | Owner |
|---|---|---|
| S-01 | Register the club (Principal Entity) on a telecom operator's DLT portal | Club |
| S-02 | Register a **sender ID (header)** | Club |
| S-03 | Register **content templates** word-for-word, including the OTP template (variables marked as placeholders) | Club + backend developer (exact text) |
| S-04 | Link the DLT entity, header and template IDs in the MSG91 account | Club |
| S-05 | Configure `SMS_API_KEY`, `SMS_DLT_TEMPLATE_ID_OTP` (spec) and the sender ID | Backend developer |

- The SMS text sent must **exactly match** the registered template, apart from the variables. Otherwise operators block it.
- DLT approval takes calendar time, so start it at the beginning of the project (milestone M1).
- Development uses the **console SMS provider** (spec, build-order step 3).

### 19.3 Channel matrix [Recommended]

| Message | WhatsApp | Email | SMS |
|---|---|---|---|
| OTP | Optional (PD-05) | — | **Primary** |
| Registration received, payment success, status changes | Yes | Yes | — |
| Payment reminders | Yes | Optional | — |
| Session update / reminder | Yes | Optional | — |
| E-pass ready | Yes | Yes (PDF) | — |
| Ticket confirmed / reminder | Subject to PD-22 | Yes (PDFs) | — |

<div class="page-break"></div>

## 20. PDF and QR architecture

### 20.1 Documents

| Document | Content (original spec) | Available when | Endpoint | Label |
|---|---|---|---|---|
| Registration receipt | Receipt number, name, `reg_no`, amount, GST split, bank transaction ID, date | Payment `success` | `GET /me/receipt.pdf` (+ emailed) | [Planned] |
| Contestant e-pass | Photo, name, `reg_no`, finale date and venue, QR of `qr_token` | Status `shortlisted` | `GET /me/epass.pdf` | [Planned] |
| Audience pass | Event name, date, venue, category, buyer name, order no, QR of `tickets.code` | Order `paid` and the ticket not cancelled | `GET /me/tickets/{ticket_id}.pdf` (+ emailed) | [Planned] |

### 20.2 Generation design [Recommended]

- **One rendering helper:** `api/pdf.py: render_pdf(template_name, context) -> bytes`. It renders the HTML template, then converts it with the chosen engine (PD-08).
- **Template locations:** `payments/templates/payments/receipt.html`, `registrations/templates/registrations/epass.html`, `tickets/templates/tickets/pass.html`.
- **Images** (the photo, QR codes) are embedded as data URIs, so rendering never fetches remote URLs. This is safer and works offline.
- **Caching:** PDFs are generated on first request (or by the worker after payment) and cached in the private bucket at `pdf/<kind>/<id>-<version>.pdf`.
- **Regeneration:** the version number changes whenever the source data changes, for example a `full_name` correction after `needs_changes`, a photo change or a venue change. Old versions are ignored and can be deleted.
- **Downloads are always authorised.** The cached object is streamed through the API (or redirected to a 10-minute signed URL) only after the permission check.

### 20.3 QR codes

| Item | Rule | Label |
|---|---|---|
| Contestant token | `registrations.qr_token = secrets.token_urlsafe(32)`, unique. Created when the registration is shortlisted (or at submit) | [Planned] |
| Ticket code | `tickets.code = secrets.token_urlsafe(32)`, unique, one per pass | [Planned] |
| QR payload | The token string only, with no URL and no personal data | [Recommended] |
| Library | `qrcode[pil]`, error correction level M, rendered as PNG | [Planned] |
| Revocation | Cancelled tickets fail at the gate. A contestant who is no longer shortlisted fails at the gate [Recommended]. A token can be regenerated by an admin if leaked (new token, old one invalid) [Recommended] | |

### 20.4 Check-in flow

```mermaid
flowchart TD
    A(["POST /admin/checkin/scan<br/>qr_token, roles SA A C"]) --> B["Look up registrations.qr_token"]
    B --> C{"Found?"}
    C -- yes --> D["Lock registration row"]
    D --> E{"Eligible status?<br/>shortlisted, PD-24"}
    E -- no --> X1["409 forbidden or not_found<br/>per CC-04"]
    E -- yes --> F{"checked_in_at set?"}
    F -- no --> G["Set checked_in_at now, audit"]
    G --> H["kind contestant, registration,<br/>checked_in_at, already_checked_in false"]
    F -- yes --> I["kind contestant, registration,<br/>first checked_in_at, already_checked_in true"]
    C -- no --> J["Look up tickets.code"]
    J --> K{"Found?"}
    K -- no --> X2["404 not_found"]
    K -- yes --> L["Lock ticket row"]
    L --> M{"Ticket status"}
    M -- cancelled --> X3["ticket_cancelled"]
    M -- used --> X4["ticket_used with first scan time"]
    M -- valid --> N["Set used, checked_in_at, checked_in_by, audit"]
    N --> O["kind ticket, ticket code, category,<br/>buyer_name, order_no"]
```

- Contestant e-pass rules (spec): `checked_in_at` is set once, and a repeat scan returns `already_checked_in: true`.
- Audience pass rules (spec): the first valid scan marks the pass `used` with the time and the scanner; a second scan returns `ticket_used` with the first scan time; cancelled passes fail.
- Whether an e-pass scan also requires the `shortlisted` status is **[Pending Decision] PD-24** (recommended: yes).
- `GET /admin/checkin/stats` returns `{expected, checked_in}`. Whether `expected` includes audience passes is FQ-16.

### 20.5 PDF engine decision [Pending Decision] PD-08

| Option | Pros | Cons |
|---|---|---|
| **WeasyPrint** (original spec) | Excellent CSS support; matches the spec | On Windows it needs the Pango/GTK runtime (for example via MSYS2). On Linux/Docker it is straightforward |
| xhtml2pdf | Pure Python, installs anywhere | Limited CSS; layouts need simpler HTML |
| ReportLab (direct) | Precise layout, pure Python | Templates are code, not HTML |

**Recommendation:** WeasyPrint. Develop PDF templates in WSL or Docker, or install the GTK runtime on Windows. Production on Linux is unaffected. If Windows development without extra runtimes is required, use xhtml2pdf behind the same `render_pdf` helper.

<div class="page-break"></div>

## 21. Admin dashboard and role permissions

### 21.1 Roles (original spec)

| Role | Can do (spec wording) |
|---|---|
| `super_admin` | Everything, including settings, users, refunds, audit log |
| `admin` | Contestants, payment verification, sessions, messages, content, sponsors, check-in |
| `viewer` | Read-only: stats, lists, profiles, exports |
| `checkin` | Check-in scan and stats only |

### 21.2 Permission matrix (from the contract's role brackets)

✔ = allowed · — = 403 `forbidden`

| Endpoint group | super_admin | admin | viewer | checkin |
|---|:-:|:-:|:-:|:-:|
| `GET /admin/me`, change password, logout (CC-02) | ✔ | ✔ | ✔ | ✔ |
| `GET /admin/stats` | ✔ | ✔ | ✔ | — |
| `GET /admin/registrations`, `/{id}`, `/export` | ✔ | ✔ | ✔ | — |
| `POST /admin/registrations/{id}/status`, `bulk-status`, `/{id}/notes` | ✔ | ✔ | — | — |
| `GET /admin/files/{file_id}` (includes ID proofs) | ✔ | ✔ | ✔ | — |
| `GET /admin/payments` | ✔ | ✔ | ✔ | — |
| `POST /admin/payments/{id}/verify` | ✔ | ✔ | — | — |
| `POST /admin/payments/{id}/refund` | ✔ | — | — | — |
| `/admin/sessions*` (incl. attendance, notify) | ✔ | ✔ | — | — |
| `/admin/message-templates`, `/admin/messages` | ✔ | ✔ | — | — |
| `POST /admin/checkin/scan`, `GET /admin/checkin/stats` | ✔ | ✔ | — | ✔ |
| `/admin/content*`, `/admin/sponsors*`, `/admin/sponsor-enquiries*` | ✔ | ✔ | — | — |
| `/admin/announcements*` (CC-07) | ✔ | ✔ | — | — |
| `/admin/settings` | ✔ | — | — | — |
| `/admin/users*` | ✔ | — | — | — |
| `GET /admin/audit-log` | ✔ | — | — | — |
| `GET /admin/ticket-categories`, `/admin/ticket-orders`, `/{id}`, `/export`, `/admin/tickets/stats` | ✔ | ✔ | ✔ | — |
| `PUT /admin/ticket-categories/{id}`, `ticket-orders/{id}/resend`, `tickets/{id}/cancel`, `tickets/complimentary` | ✔ | ✔ | — | — |
| `POST /admin/ticket-orders/{id}/refund` | ✔ | — | — | — |

Acceptance rules (spec):

- `viewer` gets 403 on **every** write.
- `checkin` gets 403 **everywhere except** check-in (and its own account endpoints).

A parametrised test iterates over every admin route × role to prove the matrix (section 26).

### 21.3 Dashboard and list features

| Feature | Detail | Label |
|---|---|---|
| `GET /admin/stats` | `{total, submitted, paid, payment_pending, shortlisted, revenue_paise, seats_left, days_to_finale, per_day[{date, count}]}`, cached 60 s in Redis (spec). `per_day` is grouped by IST date | [Planned] |
| Registration list | Filters: `status`, `payment_status`, `payment_mode`, `city`, `age_min`, `age_max`, `q` (name, reg_no, mobile, email), `sort`, `page`, `page_size` (spec). Implemented in `registrations.selectors.filter_registrations()`, shared with exports | [Planned] · `sort` format FQ-08 |
| Registration detail | Registration + `files[]` (signed URLs) + `payments[]` + `notes[]` + `history[]` | [Planned] |
| Exports | Same filters + `format=csv\|xlsx`. One row per registration with all form fields, payment columns and file links signed for 24 h (spec). Large exports run in the worker and download when ready (spec) | [Planned] · async-export response FQ-17 |
| Payments list | Filters: `status`, `mode`, `date_from`, `date_to`, `page` | [Planned] |
| Settings | `GET/PUT /admin/settings {fee_paise, gst_percent, registration_deadline, seat_limit, waitlist_enabled, reg_no_prefix, coupons[]}` [SA] | [Planned] |
| Users | `GET, POST, PATCH /admin/users[/{id}]` `{name, email, role, is_active, password}` [SA]. A super admin cannot deactivate or demote themselves if they are the last active super admin [Recommended] | [Planned] |
| Audit log viewer | Filters: `actor`, `action`, `date_from`, `date_to`, `page` [SA] | [Planned] |

> **Signed URL lifetime in exports (24 h)** differs from the 10-minute rule elsewhere. This is a deliberate exception in the spec and is kept.

### 21.4 Initial admins

`python manage.py create_admin --name "…" --email … --role super_admin` (the Django equivalent of the spec's `cli.py create-admin`):

- prints a one-time password **once**;
- is run 3 times at launch, with names and emails from the club ([Pending Decision] PD-25);
- with CC-06 approved, sets `must_change_password=True`.

Further admins are added through `/admin/users`.

### 21.5 Audit logging [Planned]

- **Every admin write** is recorded: actor, action (e.g. `registration.status_change`), entity, entity ID, `before` and `after` JSON snapshots, IP and time.
- Audit entries are written **inside the same transaction** as the change, so they cannot be lost or orphaned.
- The audit log is append-only: no update or delete endpoint, and no edit rights in the Django admin site.
- Client IP comes from `REMOTE_ADDR`, or from `X-Forwarded-For` only when it was set by the trusted proxy.
- Sensitive values (passwords, tokens) are never written to `before`/`after`.

<div class="page-break"></div>

## 22. Sessions and attendance management

| Feature | Endpoint / mechanism | Label |
|---|---|---|
| Create, list, update, delete sessions | `GET, POST /admin/sessions`, `PUT, DELETE /admin/sessions/{id}` [SA A]. Fields: `number` (1–4), `title`, `mode` (`in_person`/`online`), `starts_at`, `ends_at`, `venue`, `meeting_link`, `mentor`, `is_published` | [Planned] |
| Validation | `ends_at > starts_at`; `venue` required for in person and `meeting_link` for online [Recommended]; `number` unique 1–4 [Recommended] | [Recommended] |
| Publishing | Only `is_published` sessions appear in `/public/site` and `/me/sessions` | [Planned] |
| Contestant view | `GET /me/sessions` → published sessions + `attended` for the caller | [Planned] |
| Mark attendance | `PUT /admin/sessions/{id}/attendance {present_registration_ids[]}` → `{present_count}`. This is a **full replacement** of the present set for that session: rows are upserted under the unique `(session, registration)` constraint and absent IDs are set `present=false`; `marked_by` is recorded; audited | [Planned] |
| Attendance history | `GET /admin/sessions/{id}/attendance` | [Approval Required] CC-05 |
| Notify | `POST /admin/sessions/{id}/notify {channels[]}` → `{queued}`. Sends `session_update` to all shortlisted (or all submitted, "as chosen" in the spec; the selector is [Pending Decision] PD-26, e.g. an `audience` field, which would itself be a contract change) | [Planned] |
| Reminders | `session_reminder` sent by Celery Beat before each published session. Lead time (for example 24 h and 2 h) is [Pending Decision] PD-27 | [Planned] |
| Deleting a session that has attendance | Refused (409) [Recommended] to protect history | [Recommended] |

Who may be marked present: only registrations in `shortlisted` status [Recommended]. Other IDs are rejected with `validation_error` listing the invalid IDs.

<div class="page-break"></div>

## 23. Audience ticket management

### 23.1 Rules (original spec)

- **Exactly four categories:** VIP, Platinum, Gold, Bronze. They are seeded once (inactive, capacity 0) by `seed_content`. Admins can change price, capacity, max per order, the sale window and on/off, but **cannot add or delete categories**. **No seat numbers or seat maps.**
- **Availability** = capacity − passes in paid orders − passes in pending orders not yet expired. Complimentary passes also count.
- **Order rules:**
  - the category must be active and inside its sale window;
  - 1 ≤ quantity ≤ `max_per_order`;
  - the amount is computed on the server;
  - login is the same mobile OTP as for contestants.
- **Hold:** a pending order holds its passes for **10 minutes** (`expires_at`). A worker job **every minute** marks unpaid orders past expiry as `expired`.
- **Late success for an expired order:** honoured if capacity remains, otherwise auto-refunded and flagged to admins.
- **On payment success:**
  - mark the order `paid`;
  - create one `tickets` row per pass with a random `code`;
  - render the pass PDFs;
  - send `ticket_confirmed` by WhatsApp and email with the PDFs.
- **Complimentary passes:** skip payment, are issued immediately, record `issued_by_admin_id` and a note, and count against capacity.
- **Refunds and cancellations:**
  - a full refund cancels all passes in the order;
  - cancelling one pass frees one place in its category;
  - cancelled or used codes fail at the gate.

### 23.2 Ticket purchase and capacity flow

```mermaid
sequenceDiagram
    autonumber
    participant FE as Buyer frontend
    participant API as Django API
    participant DB as MySQL
    participant BK as Bank gateway
    participant WK as Celery worker
    FE->>API: GET /public/ticket-categories
    API-->>FE: items with available and status
    FE->>API: POST /tickets/orders category_id, quantity, buyer, coupon_code
    API->>DB: BEGIN, SELECT category FOR UPDATE
    API->>DB: count paid plus unexpired pending passes
    alt not enough or closed
        API-->>FE: 409 sold_out, exceeds_max_per_order or sale_closed
    else available
        API->>DB: insert ticket_order pending, expires_at now plus 10 min, payment row, COMMIT
        API->>BK: create_order (after commit)
        API-->>FE: order_id, order_no, amount_paise, expires_at, status, redirect_url or form_post
    end
    BK->>API: callback, verify and fetch_status
    API->>DB: lock payment, lock order
    alt order still pending
        API->>DB: order paid, create one ticket per pass with random code
    else order already expired
        API->>DB: lock category, recount
        alt capacity remains
            API->>DB: honour, order paid, create tickets
        else no capacity
            API->>BK: auto-refund
            API->>DB: order refunded, flag for admins
        end
    end
    API->>WK: on_commit render pass PDFs, send ticket_confirmed
    WK->>DB: every minute, expire pending orders past expires_at (skip_locked)
```

### 23.3 Implementation notes [Planned]

| Topic | Plan |
|---|---|
| Public category list | `GET /public/ticket-categories` → `{tickets_on_sale, items[{id, name, description, price_paise, available, max_per_order, status}]}` in the fixed order VIP, Platinum, Gold, Bronze (`sort_order`). `status` = `closed` (inactive or outside the window), `sold_out` (available = 0) or `on_sale` |
| Order number | `TKT27-000123` style; sequence in `settings` (section 10.2) under a row lock |
| Buyer details | `buyer{name, email}` from the request; `buyer_mobile` from the OTP account |
| Coupons | Applied on the server; coupon row locked to enforce `max_uses` (scope PD-14) |
| Error codes | `sold_out`, `exceeds_max_per_order`, `sale_closed`, `hold_expired`, `ticket_used`, `ticket_cancelled` (spec); HTTP statuses per CC-04 |
| Capacity edits | `PUT /admin/ticket-categories/{id}` locks the row; 409 if `capacity < sold` (spec) |
| Complimentary passes | `POST /admin/tickets/complimentary {category_id, quantity, name, mobile, email, note}`: locks the category, checks capacity, creates an order with `is_complimentary=true` and amount 0, then passes, PDFs and messages. Whether `max_per_order` applies is PD-28 |
| Cancel one pass | `POST /admin/tickets/{ticket_id}/cancel {reason}`: lock order, then ticket; set `cancelled`; capacity frees automatically (cancelled passes are not counted); audit. Whether a money refund follows is PD-29 |
| Refund an order | `POST /admin/ticket-orders/{id}/refund {amount_paise, reason}` [SA]: gateway refund; a full refund cancels all passes (spec) |
| Resend | `POST /admin/ticket-orders/{id}/resend {channels[]}` → `{queued}` |
| Buyer views | `GET /tickets/orders/{order_id}` (owner only), `GET /me/tickets`, `GET /me/tickets/{ticket_id}.pdf` |
| Stats | `GET /admin/tickets/stats` → `per_category[{id, name, capacity, sold, remaining, revenue_paise, checked_in}]`, `per_day[{date, count}]` |
| Export | One row per pass: order no, category, buyer, mobile, email, amount, status, checked-in time (spec) |
| Reminder | `ticket_reminder` the day before the finale to all paid pass holders (spec) |

<div class="page-break"></div>

## 24. Security and data protection

| Area | Control | Label |
|---|---|---|
| Transport | HTTPS only at the proxy; `SECURE_PROXY_SSL_HEADER`; `SECURE_SSL_REDIRECT`; **HSTS** (`SECURE_HSTS_SECONDS` raised gradually up to 1 year, then subdomains, then preload) | [Planned] |
| CORS | Production: only the site domain. Development: `http://localhost:5173` (spec). Allowed origins move from hard-coded values to `CORS_ORIGINS` in `.env` | [Planned] |
| JWT | HS256, 60-minute access tokens, separate `JWT_SECRET`, `kid` rotation, `type` checks, active-subject check on every request | [Planned] |
| Refresh tokens | Opaque, hashed (SHA-256), 30-day expiry, rotation with reuse detection (CC-01), revoked on logout, password change and deactivation | [Planned] / [Approval Required] |
| OTP | HMAC-hashed with a pepper, 5-minute expiry, 5 attempts, send limits per mobile and IP, constant-time compare, no enumeration | [Planned] |
| Rate limits (Redis) | OTP as above; admin login 10/min/IP; public POSTs 20/min/IP (spec); 429 `rate_limited` with `Retry-After` | [Planned] |
| Passwords | Argon2; Django validators; lockout after 5 failures for 15 minutes; forced change for one-time passwords (CC-06) | [Planned] |
| Authorisation | Role permission classes on every admin view; object-level ownership for contestants (lookups always scoped to `request.user`); default permission `IsAuthenticated` and default-deny for new views | [Planned] |
| File uploads | Magic-byte type check, decode check, 10 MB limit, re-encoding strips metadata, random storage keys, private bucket, no execution or serving from the app domain | [Planned] |
| Signed URLs | 10-minute expiry (24 h for export links, as specified) | [Planned] |
| Payments | No card data stored; callback signature and checksum verified; server-side `fetch_status` confirmation; idempotent locked transitions; amounts from server settings only | [Planned] |
| Secrets | Environment variables only; never in git (`.env` already git-ignored [Existing / Verified]); production secrets in the host's secret store or a root-only env file; separate secrets per environment | [Planned] |
| Logging | No OTPs, tokens, passwords or full ID numbers in logs; mobile numbers partially masked in application logs | [Recommended] |
| Errors | Contract envelope only; no stack traces or SQL in responses (`DEBUG=False`); Sentry with personal-data scrubbing | [Planned] |
| Audit | Every admin write recorded in the same transaction; append-only | [Planned] |
| Consent | The six declarations stored with `declared_at` and IP (spec) | [Planned] |
| Data retention | ID proofs deleted 90 days after the finale (DPDP Act 2023); other retention periods PD-13 | [Planned] / [Pending Decision] |
| Backups | Daily database backups kept 30 days (spec), encrypted at rest; restore test before launch and monthly | [Planned] |
| Django hardening | `SECURE_CONTENT_TYPE_NOSNIFF`, `X_FRAME_OPTIONS=DENY`, `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE`, Django admin site moved or disabled, `manage.py check --deploy` clean in CI | [Planned] |
| Dependencies | Pinned versions; `pip-audit` in CI; monthly update review | [Recommended] |
| Personal data in the DPDP Act sense | Purpose limitation, a documented contact for data requests, and a breach response plan are owner responsibilities | [Pending Decision] PD-30 |

<div class="page-break"></div>

## 25. Background jobs and caching

### 25.1 Celery setup [Recommended]

| Item | Plan |
|---|---|
| Broker / result backend | Redis DB 0 (broker). Results are not stored, except for export jobs, which store their output in the private bucket |
| Processes | `worker` (default queue + `messages` queue + `pdf` queue) and `beat` (scheduler, exactly one instance) |
| Transaction safety | Tasks are enqueued with `transaction.on_commit()`. Tasks take IDs, never model instances, and re-read the database |
| Retries | `autoretry_for` network errors, `retry_backoff=True`, `max_retries=3` for messages (spec) |
| Idempotency | Every task can run twice safely (locked state checks, idempotency keys) |
| Windows development | `celery -A backend worker --pool=solo`, or run the worker inside WSL. Tests run tasks eagerly (`CELERY_TASK_ALWAYS_EAGER=True` in test settings) |
| Monitoring | Flower (optional) behind admin auth, or Sentry task monitoring [Recommended] |

### 25.2 Tasks and schedules

| Task | Trigger | Schedule (spec where given) | App |
|---|---|---|---|
| `send_message(registration_id, template_key, channels)` | Status changes, payments, admin messages | On demand | messaging |
| `send_ticket_message(order_id, template_key, channels)` | Ticket paid, resend, reminder | On demand | messaging |
| `render_receipt(payment_id)` | Payment success | On demand | payments |
| `render_epass(registration_id)` | Shortlisted | On demand | registrations |
| `render_ticket_passes(order_id)` | Order paid | On demand | tickets |
| `export_registrations(filters, format, admin_id)` / `export_ticket_orders(...)` | Large export | On demand | registrations / tickets |
| `expire_ticket_holds` | Beat | **Every minute** (spec) | tickets |
| `recheck_pending_payments` | Beat | **Every 10 minutes**, for payments up to 24 h old (spec) | payments |
| `send_payment_reminders` | Beat | Hourly sweep; sends at **24 h and 72 h** (spec); definition PD-19 | registrations |
| `send_session_reminders` | Beat | Every 15 minutes; lead time PD-27 | events |
| `send_ticket_reminders` | Beat | Daily; sends the day before the finale (spec) | tickets |
| `purge_id_proofs` | Beat | Daily; finale + 90 days (spec) | registrations |
| `cleanup_expired_tokens_and_otps` | Beat | Daily | accounts |
| `daily_reconciliation_report` | Beat | Daily | payments · [External Integration Pending] |

### 25.3 Caching [Recommended]

| What | Where | TTL | Invalidation |
|---|---|---|---|
| `GET /admin/stats` | Redis cache | 60 s (spec) | Time-based |
| `GET /public/site` | Redis cache | 60 s | Cleared on content publish, sponsor change, session publish or settings change. **`seats_left` is computed live** and merged into the cached document, so it is never stale |
| `GET /public/ticket-categories` | Not cached (availability must be live) | — | — |
| Rate-limit counters | Redis | Window length | — |

This supports the spec's acceptance target of "1,000 landing-page API reads … without errors".

<div class="page-break"></div>

## 26. Testing strategy

### 26.1 Tooling [Recommended]

- `pytest` + `pytest-django`
- `factory_boy` (factory data, as in the spec)
- DRF `APIClient`
- `freezegun` (deadlines, expiry)
- `responses` or `respx` (to stub bank, Meta and SMS HTTP)
- Celery eager mode
- Coverage target **≥ 85 %** on services

**Tests run on MySQL** (`test_rotary_db`), never SQLite, because the locking behaviour must be real.

### 26.2 Test layers

| Layer | What | Examples |
|---|---|---|
| Unit (services) | Business rules without HTTP | Age from DOB on the submit date; `reg_no` format; amount and GST rounding; state-machine transitions |
| API | Each endpoint: status codes, contract shapes, error envelope | `PATCH /me/registration` validates only the fields sent |
| Authentication | OTP limits, expiry, attempts; JWT expiry and signature; refresh rotation and reuse; logout | A reused rotated refresh token revokes the family |
| Permissions | Every admin route × every role; contestant ownership | Viewer → 403 on every write; checkin → 403 outside check-in |
| Registration rules | Every submit rule in the spec's order | Unmarried → `not_eligible`; past deadline → `registration_closed`; duplicates → 409; seats full → `seats_full` / `waitlisted` |
| Files | Type, size, count, EXIF removal, signed URL expiry | Renamed `.exe` → rejected; 11 MB → rejected; output has no EXIF/GPS |
| Payments | Mock gateway flows; signature failure; mismatch; duplicate and late callbacks; re-check worker; refunds | Callback sent 5 times → one state change, one message, one receipt |
| QR / check-in | Valid, repeated, invalid, cancelled and used scans | Second scan → `already_checked_in: true` / `ticket_used` |
| Tickets | Availability, holds, expiry, complimentary passes, cancellation, capacity edits | Capacity cannot be lowered below sold |
| **Concurrency** | Real parallel transactions on MySQL (`TransactionTestCase` + threads) | 20 parallel buyers for the last 5 passes → exactly 5 passes sold; 50 parallel submits → unique, gap-free `reg_no`s and no seat overrun |
| Integration | Celery tasks + providers (console and stubbed HTTP) | `registration_received` logged in `message_log` |
| **Contract** | Responses vs contract shapes (section 26.4) | Every endpoint in Appendix A |
| Load | Spec target: 100 concurrent registrations, 1,000 landing-page reads | Locust or k6 against staging |
| Production smoke | After each deploy | `/health`, `/public/site`, OTP send (test number), admin login, mock-free payment status read |

### 26.3 Acceptance conditions (spec + project requirements)

| # | Condition | Test type |
|---|---|---|
| AC-01 | Every endpoint matches the shared contract (names, shapes, error codes); OpenAPI at `/docs` | Contract |
| AC-02 | Unmarried applicants cannot submit (`not_eligible`) | API |
| AC-03 | An expired registration deadline blocks submission (`registration_closed`) | API |
| AC-04 | Seats full → `seats_full`, or `waitlisted` when the waitlist is on | API + concurrency |
| AC-05 | Duplicate mobile or email among submitted registrations is rejected (`duplicate_mobile` / `duplicate_email`) | API + concurrency |
| AC-06 | Age is computed on the server; a client-sent age is ignored | API |
| AC-07 | A payment is marked success only after a verified callback **and** a status check | Payments |
| AC-08 | Repeated callbacks do nothing extra | Payments |
| AC-09 | Viewer gets 403 on every write | Permissions |
| AC-10 | Checkin role gets 403 outside check-in | Permissions |
| AC-11 | Contestant A cannot read contestant B's registration or files | Permissions |
| AC-12 | Wrong file type or > 10 MB is rejected; EXIF removed; URLs expire after 10 minutes | Files |
| AC-13 | Every admin write appears in the audit log | API (parametrised over all write endpoints) |
| AC-14 | Repeated QR scans are handled safely | Check-in |
| AC-15 | Ticket capacity cannot be oversold under concurrent orders | Concurrency |
| AC-16 | The pytest suite passes; core flows covered (OTP, submit, payment, status change, check-in) | CI |
| AC-17 | 100 concurrent registrations and 1,000 landing-page reads complete without errors | Load |

### 26.4 Contract tests

- A fixture file holds the contract's example shapes, for example the Registration object sample and the list envelope.
- Tests assert that **key sets and types** match. Extra keys fail the test unless whitelisted through an approved CC item.
- The drf-spectacular schema is exported in CI and compared against the last approved version. Any diff needs a reviewer's sign-off.

### 26.5 Continuous integration [Recommended]

On every push: Ruff → `manage.py check --deploy` (production settings) → `makemigrations --check` → pytest on a MySQL 8.4 service container → `pip-audit` → schema export and diff.

<div class="page-break"></div>

## 27. Development phases and milestones

The 20 phases follow the spec's build order (steps 1–9), adjusted for Django and for the current environment. The changes from the suggested order are:

- **Environment first (P1).** MySQL must exist before any migration.
- **Foundation before models (P2).** The custom user model must be set before the first migration.
- **Receipt PDF (P9) right after mock payments (P8).**
- **External integrations last (P17–P18), but started early in calendar time.** Bank onboarding, Meta verification and DLT registration take weeks, so the owner starts them during M1.

### 27.1 Phase dependency flow

```mermaid
flowchart TD
    P1["P1 Decisions and environment"] --> P2["P2 Django foundation"]
    P2 --> P3["P3 Models and migrations"]
    P3 --> P4["P4 Public APIs and content seed"]
    P3 --> P5["P5 OTP auth and tokens"]
    P5 --> P6["P6 Registration workflow"]
    P6 --> P7["P7 Files and storage"]
    P7 --> P8["P8 Mock payments"]
    P8 --> P9["P9 Receipt PDF"]
    P3 --> P10["P10 Admin auth and roles"]
    P10 --> P11["P11 Admin dashboard APIs"]
    P6 --> P11
    P11 --> P12["P12 Payments admin, sessions, attendance"]
    P8 --> P12
    P12 --> P13["P13 Messaging framework"]
    P4 --> P14["P14 Content, sponsors, settings, users, audit"]
    P11 --> P14
    P9 --> P15["P15 QR, e-pass, check-in"]
    P12 --> P15
    P15 --> P16["P16 Audience passes"]
    P8 --> P16
    P16 --> P17["P17 Real bank gateway"]
    P13 --> P18["P18 Production WhatsApp, SMS, email"]
    P17 --> P19["P19 Security review and load test"]
    P18 --> P19
    P14 --> P19
    P19 --> P20["P20 Deployment and launch"]
    EXT1(["Bank onboarding, owner"]) -.-> P17
    EXT2(["Meta verification and templates, owner"]) -.-> P18
    EXT3(["DLT registration, owner"]) -.-> P18
```

### 27.2 Phase details

#### P1. Architecture decisions and environment

| Item | Detail |
|---|---|
| Objective | Approve this blueprint and make the development machine able to run the full stack |
| Features | — |
| Backend tasks | Install MySQL 8.4 (separate approval); create `rotary_db`, `test_rotary_db` and the app user; switch `DATABASES` to MySQL; create a real `.env` (the owner enters secrets); decide on Redis for Windows (PD-07); update `.env.example` |
| Endpoints | None |
| Dependencies | Owner approval of this document; PD-01, PD-07 |
| Frontend coordination | Review section 11.6 (CC-01…CC-08) and 11.8 (FQ items); return decisions |
| Testing | `manage.py check`; a DB connection check; `showmigrations` |
| Completion criteria | Django connects to MySQL; CC/FQ decisions recorded; external onboarding (bank, Meta, DLT, email domain) **started** |
| Risks / pending | MySQL install permissions on Windows; slow external onboarding |

#### P2. Django foundation and configuration

| Item | Detail |
|---|---|
| Objective | Contract-ready skeleton **before** the first migration |
| Features | `/api/v1` root, error envelope, pagination, throttling infrastructure, `/health`, `/docs` |
| Backend tasks | Settings package (base/development/test/production); `AdminUser` as `AUTH_USER_MODEL`; `BaseModel`; JWT auth class (skeleton); permission classes; exception handler; pagination; `APPEND_SLASH=False`; `TIME_ZONE='Asia/Kolkata'`; CORS from env; Celery app; create apps `content`, `messaging`, `audit`; `requirements-dev.txt`; pytest + Ruff; CI |
| Endpoints | `/health`, `/docs`, every contract route registered, returning contract-shaped `501` stubs |
| Dependencies | P1 |
| Frontend coordination | Share the base URL and `/docs`; the frontend can point at the server and see contract-shaped errors |
| Testing | Error-envelope tests (401/403/404/422/429/500); pagination envelope test; route-table test against Appendix A |
| Completion criteria | All contract paths resolve; envelope and pagination match the contract; CI green |
| Risks / pending | Package installs need approval (Celery, redis, PyJWT, argon2, pytest…) |

#### P3. Database and initial models

| Item | Detail |
|---|---|
| Objective | All tables from the spec, with MySQL constraints and indexes |
| Features | Models for every table in section 10 / Appendix B |
| Backend tasks | Models, `CheckConstraint`s, unique constraints, indexes; initial migrations; `seed_content` (settings row: fee 999900, prefix RCA27; four ticket categories inactive with capacity 0; site content keys); factories |
| Endpoints | None new |
| Dependencies | P2 |
| Frontend coordination | None |
| Testing | Migration test on a clean MySQL; constraint tests (duplicate `reg_no`, `submitted_email`, `ticket.code`) |
| Completion criteria | `migrate` on an empty MySQL succeeds; `seed_content` is idempotent; `makemigrations --check` clean |
| Risks / pending | PD-11 (GST), PD-17 (waitlist numbering) may add columns later; that is a normal migration |

#### P4. Public APIs and content

| Item | Detail |
|---|---|
| Objective | Landing page served from the API (spec step 2) |
| Features | Site document, pages, sponsor enquiries, registration availability |
| Backend tasks | `content` selectors and serializers; `seats_left` computation; cache + invalidation; public POST throttle |
| Endpoints | `GET /public/site`, `GET /public/pages/{slug}`, `POST /public/sponsor-enquiries` |
| Dependencies | P3 |
| Frontend coordination | FQ-12 (shapes of `event`, `guests`, `gallery`, `faqs`); first switch from mocks |
| Testing | Contract shapes; draft content not exposed; enquiry validation and rate limit |
| Completion criteria | Frontend landing page runs on the real API |
| Risks / pending | PRD content structure unknown (PD-18) |

#### P5. Contestant OTP authentication

| Item | Detail |
|---|---|
| Objective | Contestant login (spec step 3) |
| Features | OTP send/verify, tokens, refresh, logout, rate limits |
| Backend tasks | `OtpCode`, `RefreshToken` services; HMAC OTP; throttles keyed by mobile and IP; JWT issue/verify; rotation and reuse detection (if CC-01 approved); **minimal `messaging` provider interface + console SMS provider** |
| Endpoints | `/auth/otp/send`, `/auth/otp/verify`, `/auth/refresh`, `/auth/logout` |
| Dependencies | P3 |
| Frontend coordination | CC-01 decision; FQ-05 token storage; the frontend reads OTPs from the server console in development |
| Testing | Every OTP limit; expiry; attempts; enumeration-safe responses; token expiry; rotation and reuse |
| Completion criteria | Frontend login works end to end in development |
| Risks / pending | CC-01, PD-05 (OTP channel) |

#### P6. Registration workflow

| Item | Detail |
|---|---|
| Objective | Draft, patch and submit with every rule (spec step 4) |
| Features | Section 14 |
| Backend tasks | Serializers with per-field rules; draft `get_or_create`; partial validation; submit service with locks (section 8.4.1); status history; state machine |
| Endpoints | `GET/PATCH /me/registration`, `POST /me/registration/submit` |
| Dependencies | P5 |
| Frontend coordination | CC-03 (waitlisted), CC-04 (statuses), FQ-03, FQ-10, FQ-13 |
| Testing | AC-02 to AC-06; concurrency test for `reg_no` and seats |
| Completion criteria | Multi-step form saves and submits against the real API |
| Risks / pending | PD-16, PD-17 |

#### P7. File uploads and storage

| Item | Detail |
|---|---|
| Objective | Secure file handling (spec "Files") |
| Features | Section 15 |
| Backend tasks | Storage aliases; magic-byte detection; Pillow / pillow-heif pipeline; signed URLs; development signed-file view; count limits |
| Endpoints | `POST /me/registration/files`, `DELETE /me/registration/files/{file_id}`; file URLs inside the Registration object |
| Dependencies | P6; PD-06 (storage) |
| Frontend coordination | FQ-07 (URL refresh) |
| Testing | AC-12; HEIC conversion; ownership |
| Completion criteria | Uploads work end to end; no metadata in stored images |
| Risks / pending | Object storage provider choice |

#### P8. Mock payment integration

| Item | Detail |
|---|---|
| Objective | Full payment lifecycle with the mock gateway (spec step 5) |
| Features | Section 16 |
| Backend tasks | Gateway interface; `MockGateway` + mock page (CC-08); order creation; callback; status endpoint; re-check worker; post-payment hooks; offline flow |
| Endpoints | `POST /payments/orders`, `GET /payments/orders/{order_id}`, `POST /payments/callback/{gateway}` |
| Dependencies | P6, P7 (payment_ack) |
| Frontend coordination | FQ-04 (`return_url`), FQ-13, FQ-15; redirect/form-post handling |
| Testing | AC-07, AC-08; duplicate, out-of-order and mismatched callbacks; 24 h expiry |
| Completion criteria | Frontend completes registration + mock payment |
| Risks / pending | PD-11 (GST) |

#### P9. Receipt PDF

| Item | Detail |
|---|---|
| Objective | Receipts generated and downloadable |
| Features | Section 20 |
| Backend tasks | `render_pdf` helper; receipt template; caching and versioning; email attachment via the console email backend |
| Endpoints | `GET /me/receipt.pdf` |
| Dependencies | P8; PD-08 (engine), PD-20 (receipt number) |
| Frontend coordination | FQ-06 (authenticated blob download) |
| Testing | Only when paid; content fields present; ownership |
| Completion criteria | A paid contestant downloads a correct receipt |
| Risks / pending | WeasyPrint on Windows |

#### P10. Admin authentication and permissions

| Item | Detail |
|---|---|
| Objective | Secure admin access (spec step 6, first half) |
| Features | Login, refresh, me, change password, lockout, roles, `create_admin`, audit service |
| Backend tasks | `AdminUser` services; role permission classes; `create_admin` command; `audit.record()`; CC-02 and CC-06 if approved |
| Endpoints | `/admin/auth/login`, `/admin/auth/refresh`, `/admin/me`, `/admin/auth/change-password` (+ `/admin/auth/logout` if CC-02) |
| Dependencies | P3 |
| Frontend coordination | CC-02, CC-06 |
| Testing | Lockout; inactive admin; parametrised role matrix scaffold |
| Completion criteria | Admin panel login works; role matrix test exists |
| Risks / pending | PD-25 (seed admins) |

#### P11. Admin dashboard APIs

| Item | Detail |
|---|---|
| Objective | Manage registrations (spec step 6, second half) |
| Features | Stats, list/detail, status, bulk status, notes, exports, admin file access |
| Backend tasks | Selectors with filters/sort/search; stats with cache; status service + messages hook; CSV/XLSX export (sync small, async large) |
| Endpoints | `/admin/stats`, `/admin/registrations*`, `/admin/files/{file_id}` |
| Dependencies | P6, P10 |
| Frontend coordination | FQ-08 (sort), FQ-14 (bulk result), FQ-17 (async export) |
| Testing | AC-09, AC-10, AC-13; filters; export columns |
| Completion criteria | Admin can review and move registrations through statuses |
| Risks / pending | PD-16 |

#### P12. Payments admin, sessions and attendance

| Item | Detail |
|---|---|
| Objective | Finance and session operations (spec step 7, part) |
| Features | Payments list/verify/refund; sessions CRUD; attendance; `/me/sessions` |
| Backend tasks | Offline verification; refund via the gateway; sessions; attendance upsert; CC-05 if approved |
| Endpoints | `/admin/payments*`, `/admin/sessions*`, `/admin/sessions/{id}/attendance`, `/me/sessions` |
| Dependencies | P8, P11 |
| Frontend coordination | CC-05 |
| Testing | Refund bounds; offline verify audit; attendance replacement semantics |
| Completion criteria | Admin can verify offline payments and run sessions |
| Risks / pending | PD-26, PD-29 |

#### P13. Messaging framework (WhatsApp and email)

| Item | Detail |
|---|---|
| Objective | Templated multi-channel messaging (spec step 7, part) |
| Features | Section 18–19 |
| Backend tasks | `MessageTemplate` seed with all spec keys; providers (console, WhatsApp Cloud, Anymail email, MSG91); `send_message` task with retries; `message_log`; bulk audience resolution; session notify; announcements (CC-07 if approved); **submit WhatsApp templates to Meta** |
| Endpoints | `/admin/message-templates`, `/admin/messages` (GET/POST), `/admin/sessions/{id}/notify`, `/me/announcements` |
| Dependencies | P12; Meta and email accounts for real sends (not for development) |
| Frontend coordination | CC-07 |
| Testing | Retries and logging; WhatsApp only when the number is set; no duplicate sends |
| Completion criteria | All templates send through console providers; Meta templates submitted |
| Risks / pending | PD-04, PD-21, PD-22, PD-23 |

#### P14. Content, sponsors, settings, users and audit log

| Item | Detail |
|---|---|
| Objective | Admin-managed site and configuration (spec step 8, part) |
| Features | Content draft/publish, image upload, sponsors, enquiries, settings, users, audit viewer |
| Backend tasks | Content versioning (`data` vs `draft_data`); public image storage; cache invalidation; settings validation (deadline, seat limit vs current usage); last-super-admin guard |
| Endpoints | `/admin/content/{key}`, `/admin/content/images`, `/admin/sponsors*`, `/admin/sponsor-enquiries*`, `/admin/settings`, `/admin/users*`, `/admin/audit-log` |
| Dependencies | P4, P11 |
| Frontend coordination | Content JSON shapes (FQ-12) |
| Testing | Publish flow; SA-only endpoints; audit coverage |
| Completion criteria | The club can edit the landing page without a developer |
| Risks / pending | PD-14 (coupons) |

#### P15. QR, e-pass and contestant check-in

| Item | Detail |
|---|---|
| Objective | Event-day entry for contestants (spec step 8, part) |
| Features | Section 20 |
| Backend tasks | `qr_token` issuance; e-pass template; scan service; check-in stats |
| Endpoints | `/me/epass.pdf`, `/admin/checkin/scan`, `/admin/checkin/stats` |
| Dependencies | P9, P12 |
| Frontend coordination | Scanner UX: responses for repeat and invalid scans; FQ-16 |
| Testing | AC-14; concurrent double scan; role access |
| Completion criteria | Scanner checks in shortlisted contestants reliably |
| Risks / pending | PD-24 |

#### P16. Audience ticket management

| Item | Detail |
|---|---|
| Objective | Sell and admit audience passes (spec: after step 8) |
| Features | Section 23 |
| Backend tasks | Category admin; order service with locks; hold expiry worker; payment hooks; complimentary passes; cancellation and refunds; pass PDFs; scan extension; stats; export |
| Endpoints | All ticket endpoints in Appendix A |
| Dependencies | P8, P15 |
| Frontend coordination | FQ-01; error statuses (CC-04) |
| Testing | AC-15; hold expiry; late callback honour or refund; capacity edits |
| Completion criteria | Concurrent purchase test passes; gate scan works for passes |
| Risks / pending | PD-14, PD-28, PD-29 |

#### P17. Real bank gateway integration

| Item | Detail |
|---|---|
| Objective | Live payments through the club's bank (spec step 9) |
| Features | Section 17 |
| Backend tasks | `<bank>.py` adapter; signature verification; status inquiry; refund; reconciliation report |
| Endpoints | `/payments/callback/<bank>` |
| Dependencies | **[External Integration Pending]** bank onboarding B-01…B-11 |
| Frontend coordination | Form-post vs redirect handling; return page behaviour |
| Testing | Sandbox suite; recorded-response adapter tests; UAT with duplicate and late callbacks |
| Completion criteria | UAT sign-off; live ₹1 test with refund (owner approved) |
| Risks / pending | Bank timelines and API quality |

#### P18. Production WhatsApp, SMS and email

| Item | Detail |
|---|---|
| Objective | Real message delivery |
| Features | Meta Cloud API, MSG91 with DLT, Anymail provider |
| Backend tasks | Production credentials in env; webhook verification (CC-08); delivery-status updates; bounce handling; throughput caps |
| Endpoints | `/api/v1/webhooks/whatsapp` (if CC-08 approved) |
| Dependencies | **[External Integration Pending]** W-01…W-09, S-01…S-05, email domain |
| Frontend coordination | None |
| Testing | Test sends to staff numbers for every template; DLT template match |
| Completion criteria | Every template delivered on every channel to test recipients |
| Risks / pending | Template rejection; opt-in (PD-22) |

#### P19. Security review and testing

| Item | Detail |
|---|---|
| Objective | Launch-readiness |
| Features | — |
| Backend tasks | Review against section 24; `check --deploy`; dependency audit; permission-matrix and contract suites complete; load test (AC-17); backup restore drill |
| Endpoints | All |
| Dependencies | P14, P16, P17, P18 |
| Frontend coordination | Joint end-to-end test of every journey on staging |
| Testing | Full suite + load + manual pen-test checklist |
| Completion criteria | All AC-01…AC-17 pass; no open high-severity findings |
| Risks / pending | Time pressure before registration opens |

#### P20. Deployment and production launch

| Item | Detail |
|---|---|
| Objective | Production go-live |
| Features | Section 28 |
| Backend tasks | Provision VM; TLS; Compose stack; production MySQL; backups; Sentry; `create_admin` ×3; `seed_content`; monitoring and uptime checks on `/health` |
| Endpoints | All, at `https://api.<domain>/api/v1` |
| Dependencies | P19; PD-31 (hosting and domain) |
| Frontend coordination | Production API base URL and CORS origin |
| Testing | Production smoke tests |
| Completion criteria | Live; first real registration and payment verified; on-call plan agreed |
| Risks / pending | DNS, TLS and hosting access |

<div class="page-break"></div>

## 28. Deployment architecture

### 28.1 Production topology (original spec, translated) [Planned]

| Component | Plan |
|---|---|
| Host | Cloud VM, e.g. 2 vCPU / 4 GB, **Mumbai region** (spec). Ubuntu LTS |
| Orchestration | Docker Compose: `proxy` (Caddy or Nginx), `api` (Gunicorn + Django), `worker` (Celery), `beat` (Celery Beat), `redis`, `mysql` (**or managed MySQL**, PD-01) |
| Domain | `api.<domain>` for the API; the frontend is hosted separately (Vercel/Netlify) and calls `https://api.<domain>/api/v1` (spec) |
| TLS | Automatic certificates (Caddy) or certbot (Nginx); HSTS |
| Static files | Admin and docs static files collected (`collectstatic`) and served by the proxy |
| Object storage | S3-compatible buckets (PD-06) |
| Error tracking | Sentry on API and worker (spec; PD-15) |
| Uptime | External monitor on `/health` |

### 28.2 Deploy procedure [Recommended]

1. Build the image (`python:3.13-slim` + system libraries for mysqlclient and WeasyPrint).
2. Run `python manage.py migrate --noinput` (replaces the spec's `alembic upgrade head`) as a one-off container.
3. Run `python manage.py collectstatic --noinput`.
4. Restart `api`, `worker` and `beat` (beat: exactly one instance).
5. Run smoke tests (section 26.2).
6. Roll back by redeploying the previous image tag. Migrations follow expand/contract, so the previous code stays compatible.

### 28.3 Backups and recovery [Planned]

- Daily logical backups (`mysqldump --single-transaction --routines`), or managed snapshots, **kept for 30 days** (spec).
- Backups are encrypted and stored off the VM.
- Binary logs enabled for point-in-time recovery [Recommended].
- A restore drill before launch, then monthly.
- Object storage: bucket versioning on the private bucket [Recommended].

### 28.4 Local development on Windows (no Docker today)

| Service | Option A (no Docker) | Option B |
|---|---|---|
| MySQL | MySQL 8.4 Windows installer (service) | Docker Desktop / WSL |
| Redis | Memurai (Redis-compatible for Windows) or Redis inside WSL | Docker Desktop |
| Object storage | Local filesystem storage + signed-token view (section 15.3) | MinIO in Docker |
| Celery worker | `--pool=solo` | Linux container |
| PDFs | GTK runtime for WeasyPrint, or xhtml2pdf (PD-08) | Linux container |

Any installation needs separate approval (PD-07).

<div class="page-break"></div>

## 29. Environment variable plan

The original spec's `.env` list is translated below. Values shown are **placeholders**. `.env.example` is updated in Phase 1 and **was not modified by this document**.

| Variable | Purpose | Example placeholder | Status |
|---|---|---|---|
| `DJANGO_ENV` | development / test / production (spec: `APP_ENV`) | `development` | New |
| `SECRET_KEY` | Django signing key | `change-me` | [Existing / Verified] in `.env.example` |
| `DEBUG` | Debug mode | `True` | [Existing / Verified] |
| `ALLOWED_HOSTS` | Hostnames | `localhost,127.0.0.1` | [Existing / Verified] |
| `DB_NAME` | MySQL database (replaces the spec's `DATABASE_URL`) | `rotary_db` | [Existing / Verified] name |
| `DB_USER` | MySQL user | `rotary_user` | [Existing / Verified] name |
| `DB_PASSWORD` | MySQL password | — | [Existing / Verified] name |
| `DB_HOST` | MySQL host | `127.0.0.1` | [Existing / Verified] |
| `DB_PORT` | MySQL port | `3306` | [Existing / Verified] |
| `REDIS_URL` | Celery broker + cache | `redis://localhost:6379/0` | New (spec) |
| `JWT_SECRET` | Access-token signing | `change-me` | New (spec) |
| `JWT_KEY_ID` | Current key ID for rotation | `k1` | New [Recommended] |
| `ACCESS_TOKEN_MINUTES` | Access lifetime | `60` | New (spec) |
| `REFRESH_TOKEN_DAYS` | Refresh lifetime | `30` | New (spec) |
| `OTP_PEPPER` | OTP HMAC key | `change-me` | New [Recommended] |
| `CORS_ORIGINS` | Allowed origins | `http://localhost:5173` | New (spec); replaces hard-coded list |
| `SITE_URL` | Frontend base URL (links, return URLs) | `http://localhost:5173` | New (spec) |
| `S3_ENDPOINT` | Object storage endpoint | `http://localhost:9000` | New (spec) |
| `S3_ACCESS_KEY` / `S3_SECRET_KEY` | Storage credentials | — | New (spec) |
| `S3_PRIVATE_BUCKET` / `S3_PUBLIC_BUCKET` | Bucket names | `mrs-hosur-private` / `mrs-hosur-public` | New (spec) |
| `STORAGE_BACKEND` | `s3` or `local` (development without object storage) | `local` | New [Recommended] |
| `PAYMENT_GATEWAY` | Adapter name | `mock` | New (spec) |
| `BANK_MERCHANT_ID` / `BANK_API_KEY` / `BANK_SECRET` | Bank credentials | — | New (spec) · [External Integration Pending] |
| `WHATSAPP_TOKEN` | Meta system-user token | — | New (spec) · [External Integration Pending] |
| `WHATSAPP_PHONE_NUMBER_ID` | Sender number ID | — | New (spec) |
| `WHATSAPP_BUSINESS_ACCOUNT_ID` | WABA ID | — | New [Recommended] |
| `WHATSAPP_API_VERSION` | Graph API version pin | `vXX.0` | New [Recommended] |
| `WHATSAPP_APP_SECRET` | Webhook signature check | — | New [Recommended] |
| `WHATSAPP_WEBHOOK_VERIFY_TOKEN` | Webhook verification | — | New [Recommended] |
| `EMAIL_PROVIDER` | `resend` / `ses` / `console` | `console` | New (spec) |
| `EMAIL_API_KEY` | Provider key (Resend) or AWS credentials (SES) | — | New (spec) |
| `EMAIL_FROM` | Sender | `"Mrs. Hosur 2027 <noreply@domain>"` | New (spec) |
| `SMS_PROVIDER` | `msg91` / `console` | `console` | New (spec) |
| `SMS_API_KEY` | MSG91 key | — | New (spec) |
| `SMS_SENDER_ID` | DLT header | — | New [Recommended] |
| `SMS_DLT_TEMPLATE_ID_OTP` | DLT template ID | — | New (spec) |
| `SENTRY_DSN` | Error tracking | — | New [Recommended] (PD-15) |

A startup check refuses to run production with `DEBUG=True`, console providers, the mock gateway, local storage or placeholder secrets. [Recommended]

<div class="page-break"></div>

## 30. Risks and mitigation

| # | Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|---|
| R-01 | Bank not chosen, or API docs arrive late | High | High: no live payments | Build everything on the mock gateway; the adapter isolates the bank; owner starts onboarding in M1; offline payment flow exists as a fallback |
| R-02 | Meta business verification or template approval delays | Medium | High: no WhatsApp at launch | Start W-01…W-09 in M1; submit templates in P13; email + SMS fallback |
| R-03 | SMS DLT registration delays block OTP | Medium | **Critical**: no login | Start DLT in M1; WhatsApp authentication template as a second channel (PD-05); keep the console provider for staging only |
| R-04 | Frontend built against the spec diverges from the backend | Medium | High | Contract-first workflow, contract tests, early `/docs`, CC/FQ process (section 11) |
| R-05 | CC items not approved in time | Medium | Medium | Each CC item has a documented "if rejected" fallback |
| R-06 | Ticket overselling or duplicate `reg_no` under load | Low (with design) | High | Row locks + unique constraints + concurrency tests on MySQL (section 8.4) |
| R-07 | Duplicate payment effects from repeated callbacks | Low (with design) | High | Locked idempotent transitions; AC-08 tests |
| R-08 | MySQL, Redis and object storage not available on the Windows dev machine | High (today) | Medium: delays P1–P3 | Section 28.4 options; approve installs early |
| R-09 | WeasyPrint system dependencies on Windows | Medium | Low | PD-08 fallback (xhtml2pdf) behind the same helper |
| R-10 | Celery is unsupported on Windows | Medium | Low | `--pool=solo` or WSL in development; Linux in production |
| R-11 | Personal-data exposure (ID proofs, photos) | Low | **Critical** | Private bucket, signed URLs, role checks, purge job, audit, no PII in logs |
| R-12 | Missing PRD details (event object, content shapes, retention) | High | Medium | Marked [Pending Decision]; nothing invented; resolved via PD/FQ lists |
| R-13 | Sync ORM blocked by slow third-party calls | Medium | Medium | No external calls inside transactions; timeouts; Celery for slow work |
| R-14 | Launch-day load spikes | Medium | Medium | Cache `/public/site`; load test (AC-17); horizontal Gunicorn workers |
| R-15 | Single VM is a single point of failure | Medium | Medium | Backups + restore drill; managed MySQL option (PD-01); documented rebuild procedure |
| R-16 | Admin account compromise | Low | High | Strong passwords, lockout, forced change (CC-06), audit, quick deactivation that revokes tokens |

<div class="page-break"></div>

## 31. Pending decisions and required credentials

### 31.1 Pending decisions

| ID | Decision | Owner | Needed by |
|---|---|---|---|
| PD-01 | MySQL hosting in production: managed service or a container on the VM | Project owner | P20 (dev install in P1) |
| PD-02 | Which bank provides the gateway | Club / owner | P17 (onboarding starts M1) |
| PD-03 | WhatsApp sender phone number and Meta business account ownership | Club / owner | P18 (start M1) |
| PD-04 | Email provider: Resend or Amazon SES; sending domain | Owner | P13 |
| PD-05 | OTP channels: SMS only, or SMS + WhatsApp authentication template | Owner | P5 (provider design), P18 (live) |
| PD-06 | Object storage provider (AWS S3, Cloudflare R2, DigitalOcean Spaces) and local development approach | Owner + backend dev | P7 |
| PD-07 | How Redis runs on the Windows dev machine (Memurai, WSL, Docker Desktop) | Backend dev (install approval: owner) | P2 |
| PD-08 | PDF engine: WeasyPrint (+ GTK on Windows) or xhtml2pdf | Backend dev | P9 |
| PD-09 | Seat limit and registration deadline values | Owner | P4 (display), P6 (rules) |
| PD-10 | Finale date, venue and other event details (`event` object) | Owner (PRD) | P4, P15 |
| PD-11 | Is the ₹9,999 fee GST-inclusive or GST-exclusive; GST percentage | Owner / accountant | P8 |
| PD-12 | ID-proof purge start date (finale + 90 days) | Depends on PD-10 | P7 |
| PD-13 | Retention period for photos, acknowledgements, message logs, audit logs | Owner | P19 |
| PD-14 | Coupons: in use at all? For registration, tickets or both? | Owner | P14 / P16 |
| PD-15 | Use Sentry (free tier) | Owner | P20 |
| PD-16 | Allowed admin status transitions; whether `payment_verified` is set automatically on payment success | Owner + frontend | P6 / P11 |
| PD-17 | Waitlist: do waitlisted registrations get a `reg_no`? Do they pay? How are they promoted? | Owner | P6 |
| PD-18 | Fields of the `event` object and of `guests[]`, `gallery[]`, `faqs[]` items | Owner / frontend (PRD) | P4 |
| PD-19 | Meaning of "unpaid drafts" for 24 h / 72 h reminders | Owner | P13 |
| PD-20 | Receipt number format | Owner / accountant | P9 |
| PD-21 | WhatsApp messaging budget (Meta per-message charges) | Owner | P18 |
| PD-22 | How WhatsApp opt-in is collected (contestants and ticket buyers) | Owner (legal) | P13 |
| PD-23 | Template wording and language(s) | Owner | P13 |
| PD-24 | Must a contestant still be `shortlisted` at scan time | Owner | P15 |
| PD-25 | Names and emails of the 3 seed super admins | Club | P20 (staging: P10) |
| PD-26 | Session notify audience: shortlisted or all submitted (spec "as chosen") | Owner + frontend | P13 |
| PD-27 | Session reminder lead times | Owner | P13 |
| PD-28 | Does `max_per_order` apply to complimentary passes | Owner | P16 |
| PD-29 | Does cancelling a single pass refund money | Owner | P16 |
| PD-30 | DPDP Act responsibilities: privacy contact, data requests, breach plan | Owner (legal) | P19 |
| PD-31 | Hosting provider, API domain, frontend domain | Owner | P20 |

### 31.2 Required credentials and accounts (none exist yet)

| Credential / account | Used for | Who provides | Status |
|---|---|---|---|
| MySQL admin access + app user password | Database | Owner / dev (local); hosting (prod) | [External Integration Pending] |
| Redis | Queue, cache | Dev / hosting | Not installed |
| S3-compatible keys + buckets | File storage | Owner | [External Integration Pending] |
| Bank merchant ID, API key, secret, sandbox | Payments | Bank | [External Integration Pending] |
| Meta system-user token, phone number ID, WABA ID, app secret | WhatsApp | Owner via Meta | [External Integration Pending] |
| Email API key + verified domain | Email | Owner | [External Integration Pending] |
| MSG91 key, DLT entity, header, template IDs | SMS | Club via DLT + MSG91 | [External Integration Pending] |
| Sentry DSN | Error tracking | Owner | Optional |
| VM / hosting access, DNS | Deployment | Owner | [External Integration Pending] |

<div class="page-break"></div>

## 32. Frontend developer coordination checklist

**Contract decisions to return (approve or reject each):**

- [ ] CC-01: refresh responses include a rotated `refresh_token`
- [ ] CC-02: `POST /admin/auth/logout`
- [ ] CC-03: waitlisted submit returns 200 with `status: "waitlisted"` and no payment
- [ ] CC-04: HTTP status for each error code (Appendix C)
- [ ] CC-05: `GET /admin/sessions/{id}/attendance`
- [ ] CC-06: `must_change_password` on the admin object
- [ ] CC-07: announcement admin endpoints
- [ ] CC-08: awareness of the non-frontend endpoints (WhatsApp webhook, development mock payment page)

**Clarifications to answer:**

- [ ] FQ-01: `/tickets/orders/{order_id}` uses the order UUID
- [ ] FQ-02: `/payments/orders/{order_id}` uses the gateway order ID string
- [ ] FQ-03: key format in `error.fields` for nested and list fields
- [ ] FQ-04: payment `return_url` route per environment
- [ ] FQ-05: refresh-token storage and single-flight refresh
- [ ] FQ-06: PDFs downloaded as authenticated blobs
- [ ] FQ-07: re-fetching expired signed URLs
- [ ] FQ-08: `sort` parameter format
- [ ] FQ-09: maximum `page_size`
- [ ] FQ-10: `step` as an integer
- [ ] FQ-11: page beyond the end → empty `items`
- [ ] FQ-12: shapes of `event`, `guests[]`, `gallery[]`, `faqs[]`
- [ ] FQ-13: submit pre-creates the payment row; `POST /payments/orders` is idempotent
- [ ] FQ-14: whether the bulk-status response should report skipped IDs (contract: `{updated}` only)
- [ ] FQ-15: public payment status after a refund
- [ ] FQ-16: whether check-in `expected` includes audience passes
- [ ] FQ-17: async export response when an export runs in the worker ("download when ready")

**Working agreements:**

- [ ] Frontend branches on `error.code`, not only on the HTTP status
- [ ] All dates are parsed as ISO 8601 with offset; `dob` as `YYYY-MM-DD`
- [ ] Money is handled as integer paise in all calculations
- [ ] Requests to contract paths are sent without trailing slashes
- [ ] The frontend reviews the exported OpenAPI schema at the end of each phase
- [ ] Mocks are retired endpoint by endpoint in the section 12.3 order
- [ ] Neither side changes the contract without a CC item approved by both developers and the owner

<div class="page-break"></div>

## 33. Backend completion checklist

**Foundation**

- [ ] MySQL 8.4 connected; InnoDB; `utf8mb4`; READ COMMITTED
- [ ] `AUTH_USER_MODEL` set before the first migration
- [ ] Settings package; production startup safety checks
- [ ] Error envelope, pagination, throttles, no trailing slashes, IST rendering
- [ ] `/health`, `/docs`, schema export

**Features**

- [ ] Public APIs (`/public/*`)
- [ ] OTP auth with all limits; tokens with the agreed rotation policy
- [ ] Registration draft/patch/submit with every rule in order
- [ ] Files: type, size, count, EXIF removal, private storage, signed URLs, purge job
- [ ] Payments: adapter, mock, callbacks, status, re-check, refunds, offline verify, receipt
- [ ] Admin auth, lockout, roles, `create_admin`, audit on every write
- [ ] Stats, lists, detail, status, bulk, notes, exports
- [ ] Sessions, attendance, notifications, reminders
- [ ] Messaging providers, templates, logs, retries
- [ ] Content, sponsors, enquiries, settings, users, audit viewer
- [ ] QR, e-pass, check-in (contestants and passes)
- [ ] Audience passes: categories, holds, expiry, payments, complimentary passes, cancellations, refunds, PDFs, stats, export
- [ ] Real bank adapter (P17); production WhatsApp, SMS and email (P18)

**Quality**

- [ ] AC-01 … AC-17 pass
- [ ] Permission matrix test covers every admin route × role
- [ ] Concurrency tests (registration and tickets) pass on MySQL
- [ ] Contract tests pass; schema diff approved
- [ ] `check --deploy` clean; `pip-audit` clean
- [ ] Backup restore drill done
- [ ] Sentry and uptime monitoring live

<div class="page-break"></div>

## 34. Final implementation roadmap

### 34.1 Milestones and deliverables

| Milestone | Phases | Deliverables | Exit criteria |
|---|---|---|---|
| **M1: Foundation** | P1–P3 | MySQL-backed project; settings package; custom admin user; contract skeleton with envelope, pagination, `/health`, `/docs`; all models + migrations; `seed_content`; CI | Frontend can call every contract path and receive contract-shaped responses; CC/FQ decisions recorded; external onboarding started |
| **M2: Contestant journey** | P4–P9 | Public APIs; OTP login; registration; files; mock payments; receipts | A contestant can register, upload, pay (mock) and download a receipt against the real API |
| **M3: Admin operations** | P10–P14 | Admin auth and roles; dashboard; exports; payments admin; sessions and attendance; messaging (console + submitted templates); content, sponsors, settings, users, audit | The club can run the whole contest from the admin panel in staging |
| **M4: Event day and tickets** | P15–P16 | E-pass, QR check-in; audience passes end to end | Concurrency tests pass; gate scans work for both pass types |
| **M5: Go-live** | P17–P20 | Bank adapter; production WhatsApp, SMS and email; security review; load test; production deployment | AC-01…AC-17 pass; launch sign-off by owner |

### 34.2 Critical path

```mermaid
flowchart TD
    A["Approve blueprint<br/>and CC items"] --> B["Install MySQL<br/>P1"]
    B --> C["Foundation + models<br/>P2-P3"]
    C --> D["OTP + registration<br/>P5-P6"]
    D --> E["Files + mock payment<br/>P7-P8"]
    E --> F["Admin + QR + tickets<br/>P10-P16"]
    F --> G["Bank + Meta + DLT live<br/>P17-P18"]
    G --> H["Security, load test,<br/>deploy P19-P20"]
    X(["External onboarding<br/>bank, Meta, DLT, email<br/>start in M1"]) -.-> G
```

The calendar risk sits in the **external onboarding track**, not in the code. Starting bank, Meta, DLT and email-domain work during M1 is the most important schedule action for the owner.

### 34.3 Immediate next steps (each needs separate approval)

1. Owner and frontend developer review sections 11.6 and 11.8 and return decisions on CC-01…CC-08 and FQ-01…FQ-17.
2. Owner approves the MySQL 8.4 installation on the development machine and the database and user creation (P1).
3. Owner decides PD-07 (Redis on Windows) and approves the P2 package list.
4. Owner starts bank onboarding, Meta Business verification, DLT registration and email-domain setup.
5. Backend developer starts P2 **only after** steps 2–3 are approved.

<div class="page-break"></div>

## Appendix A. Endpoint compatibility matrix

Paths are relative to `/api/v1`. **Contract** = from the original spec's Shared API contract (v1). Roles: SA super_admin, A admin, V viewer, C checkin. "Contestant" = contestant OTP token (also used by ticket buyers).

### A.1 Public and contestant

| Method | Path | Auth | App | Phase | Source |
|---|---|---|---|---|---|
| GET | `/public/site` | None | content | P4 | Contract |
| GET | `/public/pages/{slug}` | None | content | P4 | Contract |
| POST | `/public/sponsor-enquiries` | None (20/min/IP) | content | P4 | Contract |
| GET | `/public/ticket-categories` | None | tickets | P16 | Contract |
| POST | `/auth/otp/send` | None (rate-limited) | accounts | P5 | Contract |
| POST | `/auth/otp/verify` | None | accounts | P5 | Contract |
| POST | `/auth/refresh` | Refresh token | accounts | P5 | Contract · response per CC-01 [Approval Required] |
| POST | `/auth/logout` | Refresh token | accounts | P5 | Contract |
| GET | `/me/registration` | Contestant | registrations | P6 | Contract |
| PATCH | `/me/registration` | Contestant | registrations | P6 | Contract |
| POST | `/me/registration/files` | Contestant | registrations | P7 | Contract |
| DELETE | `/me/registration/files/{file_id}` | Contestant | registrations | P7 | Contract |
| POST | `/me/registration/submit` | Contestant | registrations | P6 | Contract · waitlist response CC-03 |
| GET | `/me/sessions` | Contestant | events | P12 | Contract |
| GET | `/me/announcements` | Contestant | content | P13 | Contract |
| GET | `/me/receipt.pdf` | Contestant | payments | P9 | Contract |
| GET | `/me/epass.pdf` | Contestant | registrations | P15 | Contract |
| GET | `/me/tickets` | Contestant | tickets | P16 | Contract |
| GET | `/me/tickets/{ticket_id}.pdf` | Contestant (owner) | tickets | P16 | Contract |
| POST | `/payments/orders` | Contestant | payments | P8 | Contract |
| GET | `/payments/orders/{order_id}` | Contestant (owner) | payments | P8 | Contract |
| POST | `/payments/callback/{gateway}` | Bank signature | payments | P8 / P17 | Contract |
| POST | `/tickets/orders` | Contestant | tickets | P16 | Contract |
| GET | `/tickets/orders/{order_id}` | Contestant (owner) | tickets | P16 | Contract |

### A.2 Admin

| Method | Path | Roles | App | Phase | Source |
|---|---|---|---|---|---|
| POST | `/admin/auth/login` | None (10/min/IP) | accounts | P10 | Contract |
| POST | `/admin/auth/refresh` | Refresh token | accounts | P10 | Contract · CC-01 |
| POST | `/admin/auth/logout` | Any admin | accounts | P10 | **CC-02 [Approval Required]** |
| GET | `/admin/me` | Any admin | accounts | P10 | Contract · CC-06 field |
| POST | `/admin/auth/change-password` | Any admin | accounts | P10 | Contract |
| GET | `/admin/stats` | SA A V | registrations | P11 | Contract |
| GET | `/admin/registrations` | SA A V | registrations | P11 | Contract |
| GET | `/admin/registrations/export` | SA A V | registrations | P11 | Contract |
| POST | `/admin/registrations/bulk-status` | SA A | registrations | P11 | Contract |
| GET | `/admin/registrations/{id}` | SA A V | registrations | P11 | Contract |
| POST | `/admin/registrations/{id}/status` | SA A | registrations | P11 | Contract |
| POST | `/admin/registrations/{id}/notes` | SA A | registrations | P11 | Contract |
| GET | `/admin/files/{file_id}` | SA A V | registrations | P11 | Contract |
| GET | `/admin/payments` | SA A V | payments | P12 | Contract |
| POST | `/admin/payments/{id}/verify` | SA A | payments | P12 | Contract |
| POST | `/admin/payments/{id}/refund` | SA | payments | P12 | Contract |
| GET, POST | `/admin/sessions` | SA A | events | P12 | Contract |
| PUT, DELETE | `/admin/sessions/{id}` | SA A | events | P12 | Contract |
| PUT | `/admin/sessions/{id}/attendance` | SA A | attendance | P12 | Contract |
| GET | `/admin/sessions/{id}/attendance` | SA A | attendance | P12 | **CC-05 [Approval Required]** |
| POST | `/admin/sessions/{id}/notify` | SA A | events → messaging | P13 | Contract |
| GET | `/admin/message-templates` | SA A | messaging | P13 | Contract |
| POST | `/admin/messages` | SA A | messaging | P13 | Contract |
| GET | `/admin/messages` | SA A | messaging | P13 | Contract |
| GET, POST | `/admin/announcements` | SA A | content | P13 | **CC-07 [Approval Required]** |
| PUT, DELETE | `/admin/announcements/{id}` | SA A | content | P13 | **CC-07 [Approval Required]** |
| POST | `/admin/checkin/scan` | SA A C | attendance | P15 / P16 | Contract |
| GET | `/admin/checkin/stats` | SA A C | attendance | P15 | Contract |
| GET, PUT | `/admin/content/{key}` | SA A | content | P14 | Contract |
| POST | `/admin/content/images` | SA A | content | P14 | Contract |
| GET, POST | `/admin/sponsors` | SA A | content | P14 | Contract |
| PUT, DELETE | `/admin/sponsors/{id}` | SA A | content | P14 | Contract |
| GET | `/admin/sponsor-enquiries` | SA A | content | P14 | Contract |
| GET, PATCH | `/admin/sponsor-enquiries/{id}` | SA A | content | P14 | Contract |
| GET, PUT | `/admin/settings` | SA | events | P14 | Contract |
| GET, POST | `/admin/users` | SA | accounts | P14 | Contract |
| GET, PATCH | `/admin/users/{id}` | SA | accounts | P14 | Contract |
| GET | `/admin/audit-log` | SA | audit | P14 | Contract |
| GET | `/admin/ticket-categories` | SA A V | tickets | P16 | Contract |
| PUT | `/admin/ticket-categories/{id}` | SA A | tickets | P16 | Contract |
| GET | `/admin/ticket-orders` | SA A V | tickets | P16 | Contract |
| GET | `/admin/ticket-orders/export` | SA A V | tickets | P16 | Contract |
| GET | `/admin/ticket-orders/{id}` | SA A V | tickets | P16 | Contract |
| POST | `/admin/ticket-orders/{id}/resend` | SA A | tickets | P16 | Contract |
| POST | `/admin/ticket-orders/{id}/refund` | SA | tickets | P16 | Contract |
| POST | `/admin/tickets/{ticket_id}/cancel` | SA A | tickets | P16 | Contract |
| POST | `/admin/tickets/complimentary` | SA A | tickets | P16 | Contract |
| GET | `/admin/tickets/stats` | SA A V | tickets | P16 | Contract |

### A.3 Non-frontend endpoints

| Method | Path | Purpose | Source |
|---|---|---|---|
| GET | `/health` (outside `/api/v1`) | Uptime checks | Original spec |
| GET | `/docs` | Swagger UI (also `/api/docs/`, `/api/schema/`, `/api/redoc/` [Existing / Verified]) | Original spec + existing |
| GET, POST | `/api/v1/webhooks/whatsapp` | Meta verification + delivery status | **CC-08 [Approval Required]** |
| GET, POST | `/api/v1/payments/mock/{order_id}` | Development-only mock bank page (`DEBUG=True` only) | **CC-08 [Approval Required]** |

<div class="page-break"></div>

## Appendix B. MySQL data model reference

All tables: InnoDB, `utf8mb4`.

Unless stated otherwise, every table has:

- `id CHAR(32)` (UUID) as the primary key;
- `created_at DATETIME(6)` and `updated_at DATETIME(6)` (UTC).

**FK** marks a foreign key, followed by its on-delete rule.

| Table | Columns (MySQL type) | Constraints and indexes |
|---|---|---|
| `contestants` | `mobile CHAR(10)`, `last_login_at DATETIME(6) NULL` | `UNIQUE(mobile)` |
| `otp_codes` | `mobile CHAR(10)`, `code_hash CHAR(64)`, `expires_at DATETIME(6)`, `attempts SMALLINT`, `consumed_at DATETIME(6) NULL`, `ip VARCHAR(45)` | `(mobile, created_at)` |
| `refresh_tokens` | `subject_type VARCHAR(12)`, `subject_id CHAR(32)`, `token_hash CHAR(64)`, `family_id CHAR(32)`, `replaced_by_id CHAR(32) NULL`, `expires_at`, `revoked_at NULL`, `last_used_ip VARCHAR(45)`, `user_agent VARCHAR(255)` | `UNIQUE(token_hash)`, `(subject_type, subject_id)`, `(family_id)` |
| `admins` | `email VARCHAR(254)`, `name VARCHAR(120)`, `password VARCHAR(128)`, `role VARCHAR(16)`, `is_active BOOL`, `last_login_at NULL`, `failed_login_count SMALLINT`, `locked_until NULL`, `must_change_password BOOL` (CC-06) | `UNIQUE(email)`, `CHECK(role IN …)` |
| `settings` | `fee_paise INT UNSIGNED` (999900), `gst_percent DECIMAL(5,2)`, `registration_deadline DATETIME(6)`, `seat_limit INT UNSIGNED`, `waitlist_enabled BOOL`, `reg_no_prefix VARCHAR(16)` ("RCA27"), `next_reg_seq INT UNSIGNED`, `next_ticket_order_seq INT UNSIGNED` [Recommended] | Single row (`CHECK` on PK) |
| `sessions` | `number SMALLINT`, `title VARCHAR(200)`, `mode VARCHAR(10)`, `starts_at`, `ends_at`, `venue VARCHAR(255)`, `meeting_link VARCHAR(500)`, `mentor VARCHAR(200)`, `is_published BOOL` | `CHECK(number BETWEEN 1 AND 4)`, `(is_published, starts_at)` |
| `coupons` | PK `code VARCHAR(32)`, `discount_paise INT NULL`, `percent DECIMAL(5,2) NULL`, `max_uses INT`, `used INT`, `valid_until DATETIME(6)` | `CHECK(exactly one of discount_paise / percent)` |
| `site_content` | PK `key VARCHAR(64)`, `data JSON`, `draft_data JSON`, `status VARCHAR(10)`, `updated_by` FK admins SET_NULL | |
| `sponsors` | `name`, `tier VARCHAR(10)`, `logo_url VARCHAR(500)`, `link VARCHAR(500)`, `sort_order INT`, `is_active BOOL` | `(is_active, tier, sort_order)` |
| `sponsor_enquiries` | `name`, `company`, `phone`, `email`, `message TEXT`, `follow_up_status VARCHAR(16)` | `(follow_up_status, created_at)` |
| `announcements` | `title VARCHAR(200)`, `body TEXT`, `audience_filter JSON`, `published_at DATETIME(6) NULL` | `(published_at)` |
| `registrations` | `contestant_id` FK PROTECT, `reg_no VARCHAR(20) NULL`, `status VARCHAR(20)`, `step SMALLINT`, form fields (section 14.2), `payment_mode VARCHAR(8) NULL`, `payment_status VARCHAR(16)`, `admin_note TEXT NULL`, `submitted_at NULL`, `shortlisted_at NULL`, `checked_in_at NULL`, `qr_token VARCHAR(64) NULL`, `declared_at NULL`, `declared_ip VARCHAR(45)`, `submitted_email VARCHAR(254) NULL` | `UNIQUE(contestant_id)`, `UNIQUE(reg_no)`, `UNIQUE(qr_token)`, `UNIQUE(submitted_email)`, `(status, payment_status)`, `(city)`, `(submitted_at)` |
| `registration_files` | `registration_id` FK CASCADE, `kind VARCHAR(12)`, `storage_key VARCHAR(300)`, `original_name VARCHAR(255)`, `mime VARCHAR(100)`, `size_bytes INT UNSIGNED` | `(registration_id, kind)` |
| `status_history` | `registration_id` FK PROTECT, `from_status`, `to_status`, `note TEXT`, `actor_admin_id` FK SET_NULL | `(registration_id, created_at)` |
| `admin_notes` | `registration_id` FK CASCADE, `admin_id` FK PROTECT, `text TEXT` | `(registration_id, created_at)` |
| `payments` | `registration_id` FK PROTECT NULL, `ticket_order_id` FK PROTECT NULL, `purpose VARCHAR(16)`, `order_id VARCHAR(64)`, `gateway VARCHAR(32)`, `amount_paise INT UNSIGNED`, `gst_paise INT UNSIGNED`, `status VARCHAR(16)`, `bank_txn_id VARCHAR(100) NULL`, `raw_callback JSON NULL`, `paid_at NULL`, `refunded_paise INT UNSIGNED`, `verified_by` FK SET_NULL, `mode VARCHAR(8)` | `UNIQUE(order_id)`, `UNIQUE(bank_txn_id)`, `(status, created_at)`, `CHECK(refunded_paise <= amount_paise)`, `CHECK(exactly one of registration_id / ticket_order_id matches purpose)` |
| `ticket_categories` | `name VARCHAR(16)`, `description TEXT`, `price_paise INT UNSIGNED`, `capacity INT UNSIGNED`, `max_per_order SMALLINT`, `sale_starts_at NULL`, `sale_ends_at NULL`, `sort_order SMALLINT`, `is_active BOOL` | `UNIQUE(name)` |
| `ticket_orders` | `order_no VARCHAR(20)`, `contestant_id` FK PROTECT NULL, `category_id` FK PROTECT, `quantity SMALLINT`, `unit_price_paise`, `buyer_name`, `buyer_mobile CHAR(10)`, `buyer_email`, `status VARCHAR(12)`, `amount_paise`, `coupon_code` FK NULL, `is_complimentary BOOL`, `issued_by_admin_id` FK NULL, `note TEXT NULL`, `expires_at NULL`, `payment_id` FK NULL | `UNIQUE(order_no)`, `(category_id, status, expires_at)`, `(contestant_id)` |
| `tickets` | `order_id` FK PROTECT, `category_id` FK PROTECT, `code VARCHAR(64)`, `status VARCHAR(10)`, `checked_in_at NULL`, `checked_in_by` FK SET_NULL | `UNIQUE(code)`, `(category_id, status)` |
| `attendance` | `session_id` FK PROTECT, `registration_id` FK PROTECT, `present BOOL`, `marked_by` FK SET_NULL | `UNIQUE(session_id, registration_id)` |
| `message_templates` | PK `key VARCHAR(64)`, `channel VARCHAR(10)`, `name`, `body TEXT`, `whatsapp_template_name VARCHAR(100)`, `variables JSON` | |
| `message_log` | `registration_id` FK SET_NULL NULL, `ticket_order_id` FK NULL [Recommended], `channel`, `template_key`, `to VARCHAR(254)`, `status VARCHAR(12)`, `provider_id VARCHAR(128) NULL`, `error TEXT NULL`, `sent_at NULL`, `idempotency_key VARCHAR(128)` [Recommended] | `(registration_id, created_at)`, `(provider_id)`, `UNIQUE(idempotency_key, attempt)` |
| `audit_log` | `actor_type VARCHAR(12)`, `actor_id CHAR(32) NULL`, `action VARCHAR(64)`, `entity VARCHAR(64)`, `entity_id VARCHAR(64)`, `before JSON NULL`, `after JSON NULL`, `ip VARCHAR(45)` | `(entity, entity_id)`, `(actor_id, created_at)`, `(action, created_at)` |

## Appendix C. Error code catalogue

The codes come from the original spec. **HTTP statuses marked "proposed" are part of CC-04 [Approval Required].**

| Code | HTTP | Status source | When |
|---|---|---|---|
| `validation_error` | 422 | Proposed (spec lists 400 and 422) | Serializer validation fails; `fields` populated |
| `unauthorized` | 401 | Spec | Missing, invalid or expired token; refresh token reuse |
| `forbidden` | 403 | Spec | Role not allowed; contestant acting outside allowed status |
| `not_found` | 404 | Spec | Unknown or not-owned resource; unknown QR |
| `registration_closed` | 409 | Spec ("409 if closed") | Deadline passed (submit, patch) |
| `seats_full` | 409 | Spec ("409 if … full") | Seat limit reached, waitlist off |
| `duplicate_mobile` | 409 | Spec ("409 if … duplicate") | Mobile already submitted |
| `duplicate_email` | 409 | Spec ("409 if … duplicate") | Email already submitted |
| `not_eligible` | 409 | Proposed | `marital_status` ≠ married at submit |
| `otp_invalid` | 400 | Proposed | Wrong code or code locked after 5 attempts |
| `otp_expired` | 400 | Proposed | Code older than 5 minutes or superseded |
| `rate_limited` | 429 | Spec | Throttle exceeded; also locked admin account (proposed) |
| `payment_failed` | 409 | Proposed | Gateway order creation fails or a payment action is not possible |
| `sold_out` | 409 | Spec ("409 sold_out") | Not enough passes |
| `exceeds_max_per_order` | 409 | Spec | Quantity > `max_per_order` |
| `sale_closed` | 409 | Spec | Category inactive or outside the sale window |
| `hold_expired` | 409 | Proposed | Paying for an order whose hold expired (and could not be honoured) |
| `ticket_used` | 409 | Proposed | Pass already scanned (response includes the first scan time) |
| `ticket_cancelled` | 409 | Proposed | Cancelled pass scanned |
| (unhandled) | 500 | Recommended | Generic message + error reference; no internal details |

## Appendix D. Technical changes compared with the FastAPI design

| # | Area | FastAPI spec | Django blueprint | Contract impact |
|---|---|---|---|---|
| T-01 | Framework | FastAPI + Uvicorn | Django 6.1 + DRF 3.18 + Gunicorn | None |
| T-02 | Database | PostgreSQL 16 | **MySQL 8.4 InnoDB** | None |
| T-03 | ORM / migrations | SQLAlchemy async + Alembic | Django ORM (sync) + Django migrations | None |
| T-04 | Validation | Pydantic v2 | DRF serializers | None |
| T-05 | Background jobs | ARQ | Celery + Redis + Celery Beat | None |
| T-06 | Config | pydantic-settings, `DATABASE_URL` | python-dotenv + typed settings; `DB_*` variables | None (environment only) |
| T-07 | Password hashing | passlib[bcrypt] | Django hashers (Argon2) | None |
| T-08 | Storage | boto3 directly | django-storages (boto3) | None |
| T-09 | Email | Resend/SES SDK | django-anymail | None |
| T-10 | CLI | `cli.py create-admin`, `seed-content` | `manage.py create_admin`, `seed_content` | None |
| T-11 | Case-insensitive email | `citext` | Lower-casing + collation | None |
| T-12 | "Unique among submitted" | Partial unique index | `submitted_email` shadow column + unique index | None |
| T-13 | Attendance PK | Composite PK | UUID + unique pair | None |
| T-14 | Refresh tokens table | Spec columns | + `family_id`, `replaced_by_id`, `last_used_ip`, `user_agent` | None (internal) |
| T-15 | Admins table | Spec columns | Django user model (`password`), + lockout fields, + `must_change_password` | Only via CC-06 |
| T-16 | Settings table | Spec columns | + `next_ticket_order_seq` | None (internal) |
| T-17 | Message log | Spec columns | + `ticket_order_id`, `idempotency_key` | None (internal) |
| T-18 | Payment gateway interface | Async `Protocol` | Sync abstract class, same methods | None |
| T-19 | Local services | Docker Compose with postgres/redis/minio | Windows options (section 28.4); Compose with MySQL in production | None |
| T-20 | URL style | FastAPI default (no slash) | Explicit paths, `APPEND_SLASH=False` | None (alignment) |
| T-21 | API docs | `/docs` | drf-spectacular at `/docs` + `/api/docs/` | None (alignment) |
| T-22 | Django admin site | n/a | Moved to `/django-admin/` or disabled | None |
| T-23 | Contract clarifications | — | CC-01 … CC-08 | **[Approval Required]** |

## Appendix E. Glossary

| Term | Meaning |
|---|---|
| Contract | The original spec's Shared API contract (v1) |
| CC-xx | Proposed contract change ([Approval Required]) |
| FQ-xx | Question for the frontend developer (clarification, not a change) |
| PD-xx | Pending decision |
| AC-xx | Acceptance condition |
| DRF | Django REST Framework |
| Service layer | Python functions holding business rules and transactions, called by views and tasks |
| Selector | Function that builds read queries (lists, filters, stats) |
| Row lock | `SELECT … FOR UPDATE` via Django's `select_for_update()` |
| Idempotent | Repeating the same request or callback has no extra effect |
| Paise | 1/100 rupee; all money is an integer number of paise |
| IST | India Standard Time, UTC+05:30 |
| DLT | Distributed Ledger Technology registration required by TRAI for commercial SMS in India |
| WABA | WhatsApp Business Account |
| DPDP Act | India's Digital Personal Data Protection Act, 2023 |
| E-pass | Contestant's finale entry PDF with QR |
| Pass / ticket | Audience entry pass (VIP, Platinum, Gold, Bronze) |

<div class="end-note">End of document. This blueprint proposes an architecture and plan; it does not implement any of it. All items marked [Planned], [Recommended], [Pending Decision], [External Integration Pending] or [Approval Required] are not yet built.</div>
