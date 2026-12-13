# Project plan: Service Request API

Portfolio project 1 of the recommended plan in `../PROGRESS.md`.
Started: 2026-12-09. Status: milestones 0–6 done and milestone 7 nearly done on 2026-12-13. Rate limiting, CI workflow, coverage and README with screenshots are done; publishing to GitHub (and the first green CI run) is still to do.

## 1. Intended user and the problem

**Client:** a small field-service business, such as an appliance-repair or building-maintenance company with one dispatcher and a few technicians.

**Problem:** requests arrive by phone, email and chat. Nobody can see at a glance which jobs are new, who is working on what, or what is overdue. The owner wants a mobile app or a simple web front end. A front-end or mobile developer needs a **reliable backend API** to build it on.

**What this project delivers:** that backend. It is a REST API with authentication, role-based access, a status workflow, filtering, interactive documentation and automated tests. It is the kind of API Upwork clients ask applicants to show as a "Django/DRF sample".

### Roles

| Role | Can do |
|---|---|
| Customer | Register, create requests, see **only their own** requests, cancel their own request while it is not yet in progress |
| Technician | See **only requests assigned to them**, move them to `in_progress` and then to `completed` |
| Manager | See all requests, assign or reassign a technician (before work starts), cancel any open request, filter and search everything |

### Request workflow

```
new ──(manager assigns)──> assigned ──(technician)──> in_progress ──(technician)──> completed
 │                            │                           │
 └──(customer or manager)─────┴──────(manager only)───────┴──> cancelled
```

A move that is not in the diagram, such as `new → completed`, is rejected with **400 Bad Request**. A move that exists but that the user's role may not make, such as a customer cancelling once work has started, is rejected with **403 Forbidden**. The rules live in `service_requests/workflow.py`.

## 2. First version (v1): clear boundaries

**In scope**

- A custom user model with a `role` field: customer, technician or manager.
- A `ServiceRequest` model with title, description, address, priority (low/normal/high/urgent), status, customer, assigned technician and timestamps.
- JWT authentication (login and refresh), customer self-registration, and a `/me` endpoint.
- Request endpoints whose results depend on the user's role, plus object-level permissions.
- `assign` and `status` actions that enforce the workflow above.
- Filtering by status, priority and technician, plus search, ordering and pagination.
- OpenAPI docs: Swagger UI and Redoc via drf-spectacular.
- A `seed_demo` management command that creates demo users and requests.
- pytest tests with a coverage report, and GitHub Actions running them on every push.
- URL versioning (`/api/v1/`) and basic throttling.

**Out of scope for v1** (possible later upgrades)

- A front end (the Swagger page is the demo).
- Photo uploads, email or SMS notifications, comments, SLA deadlines.
- PostgreSQL. Start on SQLite and switch after the January 2027 course; it is mostly a settings change.
- Docker and hosting. Add them after the Containers and Cloud course (March 2027).

## 3. Tech stack

| Purpose | Package |
|---|---|
| Framework | Django (use the version from your Django Advanced course; 5.2 LTS is a safe default) |
| API | djangorestframework |
| JWT | djangorestframework-simplejwt |
| Filtering | django-filter |
| API docs | drf-spectacular |
| Tests | pytest, pytest-django, pytest-cov |
| Lint (optional) | ruff |

Local tools already installed: Python 3.14.3, pip 25.3, git 2.56.

### Suggested layout

```
service-request-api/
├── config/              # settings.py, urls.py (django-admin startproject config .)
├── accounts/            # custom User model, register, /me
├── service_requests/    # ServiceRequest model, views, serializers, permissions, filters
├── conftest.py          # shared pytest fixtures (users per role, API clients)
├── manage.py
├── requirements.txt
├── pytest.ini
├── .env.example
├── README.md
└── PLAN.md
```

> Do **not** name the app `requests`. That name shadows the popular `requests` library and causes confusing import errors later.

## 4. Milestones (in order)

Make at least one git commit per milestone. A clean history is part of the portfolio evidence.

| # | Milestone | Done when |
|---|---|---|
| 0 | **Setup:** `git init`, virtual environment, install packages, `startproject config .`, create the `accounts` app with a custom User model **before the first `migrate`**, keep the secret key in `.env`, configure pytest | `python manage.py runserver` works, `pytest` runs one passing smoke test, first commit made |
| 1 | **Models and admin:** User `role` field, `ServiceRequest` model, migrations, admin with list filters | You can create users and requests in the admin; model tests pass |
| 2 | **Authentication:** register, JWT token and refresh, `/me` | A new customer can register, log in and call `/me` with the token |
| 3 | **Request endpoints and permissions:** querysets per role, object-level permission classes | Role-visibility tests pass (see acceptance criteria) |
| 4 | **Workflow actions:** `assign` and `status` with transition validation | Every allowed transition works; every forbidden one returns 400 or 403 |
| 5 | **Filtering, search, ordering, pagination** | Query-parameter tests pass |
| 6 | **Docs and demo data:** drf-spectacular schema, Swagger and Redoc, request/response examples, `seed_demo` command, Postman collection | A stranger can follow the README and try the API in under 5 minutes |
| 7 | **Quality and publishing:** throttling, coverage ≥ 90%, GitHub Actions CI, finished README with screenshots, push to GitHub | CI is green on GitHub; README is complete |

Rough effort: 2–4 weeks full-time. The real timeline depends on your weekly hours (still an open question in `PROGRESS.md`).

## 5. Acceptance criteria (each one should become an automated test)

Authentication

- [x] An unauthenticated `GET /api/v1/requests/` returns 401.
- [x] A new customer can register, obtain an access and refresh token, and call `/api/v1/auth/me/`.

Visibility and permissions

- [x] Customer A's request list contains only A's requests.
- [x] Customer A gets **404** for customer B's request (not 403, so the API does not reveal that it exists).
- [x] A technician's list contains only requests assigned to them.
- [x] A manager's list contains all requests.
- [x] A customer or technician calling `assign` gets 403.

Workflow

- [x] A customer can create a request; it starts as `new` with no technician, and the customer is set from the token rather than the request body.
- [x] A manager can assign a technician; the status becomes `assigned`.
- [x] Assigning a user who is not a technician returns 400.
- [x] The assigned technician can move `assigned → in_progress → completed`.
- [x] A different technician cannot change the request.
- [x] `new → completed` and `completed → in_progress` return 400.
- [x] A customer can cancel their own request while it is `new` or `assigned`, but not once it is `in_progress`.

Listing

- [x] `?status=new&priority=high` returns only matching requests.
- [x] `?search=boiler` matches title or description.
- [x] `?ordering=-created_at` works; lists are paginated.

Docs and quality

- [x] `/api/docs/` lists every endpoint, and you can click **Authorize**, paste a token and call endpoints.
- [x] `python manage.py seed_demo` creates one demo user per role and sample requests.
- [x] `pytest --cov` passes with coverage ≥ 90%.
- [ ] GitHub Actions runs the tests on every push and shows green.

## 6. Portfolio evidence to keep

- Public GitHub repository with a readable commit history.
- README: problem, roles, endpoint table, quick start, test and coverage badges.
- Screenshots: Swagger UI overview, a request being created, a 403 or 404 permission check, the test run with coverage, the green CI run.
- A 2–3 minute screen recording that walks through one request from customer to manager to technician.
- Postman collection exported into the repository.

**Honest portfolio claim (to use only once it is true):**
"Built a REST API for a field-service business with Django REST Framework. It has JWT authentication, role-based and object-level permissions, a validated status workflow, filtering and search, OpenAPI/Swagger docs, and N pytest tests (≥ 90% coverage) running in GitHub Actions."

## 7. How we work

Since 2026-12-13, at your request, Claude writes the code and explains each milestone. A portfolio project counts as evidence only if you can explain every part of it to a client, so read each milestone's changes and ask about anything unclear before moving on.
