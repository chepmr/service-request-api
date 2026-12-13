# Service Request API

A REST API for a small field-service business. Customers submit service requests, a manager assigns them to technicians, and technicians move them through the workflow until they are completed.

Built with Django and Django REST Framework.

> **Status: in development.** The features below are planned and not yet built. See [PLAN.md](PLAN.md) for the scope, milestones and acceptance criteria.

## Planned features

- JWT authentication and customer self-registration
- Three roles (customer, technician, manager) with role-based and object-level permissions
- Validated status workflow: `new → assigned → in_progress → completed`, plus cancellation
- Filtering, search, ordering and pagination
- Interactive OpenAPI documentation (Swagger UI and Redoc)
- Demo data command for trying the API in minutes
- pytest test suite with coverage, run by GitHub Actions on every push

## Quick start

_To be written in milestone 0._

## API overview

_To be written as endpoints are built._

## Running the tests

_To be written in milestone 0._
