# Service Request API

[![tests](https://github.com/chepmr/service-request-api/actions/workflows/tests.yml/badge.svg)](https://github.com/chepmr/service-request-api/actions/workflows/tests.yml)

A REST API for a small field-service business, such as an appliance-repair or building-maintenance company. Customers submit service requests, a manager assigns them to technicians, and technicians move them through the workflow until they are completed.

Built with Django 5.2, Django REST Framework and JWT authentication. It's documented with OpenAPI (Swagger UI and Redoc) and covered by a pytest suite.

> **Status:** v1 is feature-complete. See [PLAN.md](PLAN.md) for the scope, milestones and acceptance criteria.

## Features

- **JWT authentication:** customer self-registration, login, token refresh and a `/me` profile endpoint.
- **Three roles with different access:**
  - Customers see only their own requests.
  - Technicians see only the requests assigned to them.
  - Managers see everything.
  - A request you cannot see returns `404`, so the API never reveals that it exists.
- **Validated workflow:** status changes follow the diagram below. An impossible move returns `400`, and a move your role may not make returns `403`.
- **Filtering, search, ordering and pagination.** Sorting by priority follows urgency, not alphabetical order.
- **Rate limiting:** stricter limits on login and registration to slow down password guessing, plus per-user and per-IP limits elsewhere (`429 Too Many Requests`).
- **Interactive documentation** at `/api/docs/` (Swagger UI) and `/api/redoc/`.
- **Demo data in one command** and a ready-made **Postman collection**.
- **Automated tests** covering every acceptance criterion in [PLAN.md](PLAN.md), run by **GitHub Actions** on every push. The build fails if coverage drops below 90%.

## Screenshots

Swagger UI lists every endpoint. Click **Authorize**, paste a token, and try them in the browser:

![Swagger UI overview](docs/screenshots/swagger-overview.png)

Each endpoint documents its rules, examples and error codes. This one is the status workflow:

![Status endpoint documentation](docs/screenshots/swagger-status-endpoint.png)

## Quick start (about 5 minutes)

You need Python and git. The project is developed and tested on Python 3.14.

```bash
git clone <repository-url> service-request-api
cd service-request-api

python -m venv .venv
# Windows PowerShell:  .\.venv\Scripts\Activate.ps1
# macOS / Linux:       source .venv/bin/activate

pip install -r requirements.txt
```

Create your local settings file from the example, then put a real secret key in it:

```bash
cp .env.example .env          # Windows PowerShell: Copy-Item .env.example .env
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
# paste the printed key into .env as DJANGO_SECRET_KEY=...
```

Create the database, load the demo data and start the server:

```bash
python manage.py migrate
python manage.py seed_demo            # add --with-admin for a Django admin login
python manage.py runserver
```

Open **http://127.0.0.1:8000/api/docs/** and try the API:

1. Open `POST /api/v1/auth/token/`, click **Try it out**, and log in as a demo user (see the table below).
2. Copy the `access` value from the response.
3. Click **Authorize** at the top of the page, paste the token, and click **Authorize** again.
4. Every endpoint now runs as that user. Try `GET /api/v1/requests/`.

### Demo users

`seed_demo` creates these users. The password for all of them is `demo-pass-2026`. This is for local demos only, and the command refuses to run when `DEBUG` is off.

| Username | Role | Sees |
|---|---|---|
| `demo_customer` | Customer | Their own 4 requests |
| `demo_customer2` | Customer | Their own 4 requests |
| `demo_technician` | Technician | The 3 requests assigned to them |
| `demo_technician2` | Technician | The 2 requests assigned to them |
| `demo_manager` | Manager | All 8 requests |
| `demo_admin` (only with `--with-admin`) | Manager and superuser | Everything, plus the Django admin at `/admin/` |

Running `seed_demo` again resets the demo users and their requests. It never touches other data.

## API overview

All endpoints are under `/api/v1/`. Every endpoint except registration and login needs an `Authorization: Bearer <access token>` header.

| Method | Endpoint | Who | What it does |
|---|---|---|---|
| POST | `/auth/register/` | Anyone | Create a customer account |
| POST | `/auth/token/` | Anyone | Log in: returns `access` (30 min) and `refresh` (1 day) tokens |
| POST | `/auth/token/refresh/` | Anyone with a refresh token | Get a new access token |
| GET, PATCH | `/auth/me/` | Signed-in user | View or edit your own profile (name, email) |
| GET | `/requests/` | Signed-in user | List the requests you may see (filter, search, sort, paginate) |
| POST | `/requests/` | Customer | Create a request (starts as `new`) |
| GET | `/requests/{id}/` | Signed-in user | View one request |
| PATCH, PUT | `/requests/{id}/` | Customer (own, while `new`) or manager (open requests) | Edit title, description, address or priority |
| POST | `/requests/{id}/assign/` | Manager | Assign or reassign a technician |
| POST | `/requests/{id}/status/` | Depends on the move (see below) | Change the status |

There is no DELETE: requests are cancelled instead, so the business keeps a full history.

**Rate limits:** login, token refresh and registration allow 20 calls per minute per IP address. Other endpoints allow 1000 calls per hour per user, and public pages such as the schema allow 60 per minute per IP. Going over a limit returns `429` with a `Retry-After` header.

### Workflow

```
new ──(manager assigns)──> assigned ──(technician)──> in_progress ──(technician)──> completed
 │                            │                           │
 └──(customer or manager)─────┴──────(manager only)───────┴──> cancelled
```

| Move | Who |
|---|---|
| assigned → in_progress | The assigned technician |
| in_progress → completed | The assigned technician |
| new or assigned → cancelled | The customer who owns it, or a manager |
| in_progress → cancelled | A manager |

### Listing parameters

| Parameter | Example |
|---|---|
| Status (one or more) | `?status=new&status=assigned` |
| Priority (one or more) | `?priority=high&priority=urgent` |
| Technician or customer | `?technician=3`, `?customer=1` |
| Not yet assigned | `?unassigned=true` |
| Created between dates | `?created_after=2026-12-01&created_before=2026-12-31` |
| Search title, description and address | `?search=boiler` |
| Sort | `?ordering=-priority,created_at` (allowed: `created_at`, `updated_at`, `priority`, `status`, `title`) |
| Pages | `?page=2&page_size=50` (20 per page by default, at most 100) |

Lists return `{"count", "next", "previous", "results"}`.

## Postman

Import [`docs/postman/service-request-api.postman_collection.json`](docs/postman/service-request-api.postman_collection.json) into Postman. Then:

1. Run `seed_demo` and start the server.
2. Run a **Log in as ...** request. It saves the token for the other requests.
3. The **Workflow walkthrough** folder takes one request from customer to manager to technician, including a rejected move (`400`) and a forbidden one (`403`). Run it top to bottom, or use the Collection Runner.

## Running the tests

```bash
pytest                       # run all tests
pytest --cov                 # with a coverage report (settings in .coveragerc)
```

GitHub Actions ([.github/workflows/tests.yml](.github/workflows/tests.yml)) runs the same suite on every push and pull request. It also runs Django's system checks, checks for missing migrations, and validates the OpenAPI schema.

The suite uses real JWT tokens for API calls. It also checks that the OpenAPI schema is valid, that the request list always uses the same small number of database queries however many rows it shows, and that the demo data passes the same validation as real data.

## Project layout

```
config/               settings, root URLs, pagination
accounts/             custom User model with a role; register, login, /me
service_requests/
    models.py         ServiceRequest and visible_to(user): who sees what
    permissions.py    who may create and edit
    workflow.py       the status transition table and its rules
    filters.py        filters and urgency-aware ordering
    views.py          the API endpoints and their documentation
    management/commands/seed_demo.py
conftest.py           shared test fixtures (one user per role, API clients)
docs/postman/         Postman collection
docs/screenshots/     images used in this README
.github/workflows/    continuous integration (tests on every push)
```

## Design decisions

- **The role is stored on the user, not in Django groups.** Each user has exactly one role, so a single field is simpler to query and to explain.
- **404 instead of 403 for other people's requests.** Returning 403 would confirm that the request exists.
- **One transition table** in `workflow.py` defines the whole workflow. A change to the workflow is a change to that table and its tests.
- **Users with job history cannot be deleted** (`PROTECT`). Deactivate them instead, so the business always knows who requested and who did each job.
- **Status changes lock the request's database row**, so two people acting at the same moment cannot leave it in an invalid state.
- **Rate-limit counters use Django's cache.** The default in-memory cache works for a single process. A deployment with several processes should use a shared cache such as Redis.
- **SQLite for now.** A move to PostgreSQL is planned; with the Django ORM it is mainly a settings change.
