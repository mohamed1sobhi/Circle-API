# Architecture

## Module layers and imports

Every module under `app/modules/<module>/` follows this layering:

| Layer | Responsibility | Allowed project and framework imports |
|---|---|---|
| `models/` | SQLAlchemy ORM entities | Its owning declarative base from `shared/database/base.py` and SQLAlchemy |
| `repositories/` | All SQL operations | Own `models/` and SQLAlchemy types |
| `services/` | Business logic over pure Python types | `shared/auth/jwt.py` for token issuance and password hashing; `shared/events/bus.py` and event classes from `shared/events/events.py` for publishing only |
| `clients/` | Outbound adapters to other modules | Own response schemas, as defined below |
| `public/` | Inbound facade for other modules | Own request schemas, as defined below |
| `api/` | FastAPI routes and HTTP entry points | FastAPI, own HTTP schemas as defined below, `shared/auth/dependencies.py`, and own `shared/dependencies/<module>_deps.py` |

Within a module, layers must not import each other except as listed above.
Module layers must never directly import another module. This applies to event
handlers as well. Provide cross-layer dependencies through constructor injection.

## Schema ownership and service purity

- `schemas/api_schemas.py` contains HTTP request and response Pydantic models
  used only by the owning module's `api/` layer.
- `schemas/public_schemas/requests.py` is owned by the receiving module and
  used only for ingress validation by its `public/` layer.
- `schemas/public_schemas/responses.py` is owned by the consuming module and
  used only for egress validation by its `clients/` layer.
- `public_schemas.py`, `dto.py`, and `dtos.py` are forbidden for inter-module contracts.
- Services accept and return only pure Python types, such as primitives,
  dataclasses, and plain dicts. Pydantic and SQLAlchemy ORM models may not cross
  the service boundary in either direction.

## Constructor injection and composition roots

Repositories, services, public facades, and clients receive their dependencies
in `__init__`; they must not instantiate their own dependencies.

| Component | Receives |
|---|---|
| Repository | `AsyncSession` |
| Service | Its own repositories and outbound clients |
| Public facade | Its own service |
| Outbound client | The other module's public facade |

`shared/dependencies/` is the only place where cross-layer and cross-module
wiring occurs. Each module has exactly one `<module>_deps.py`, which imports
concrete classes from its own module and wires them through FastAPI `Depends()`
chains. A composition root may import another module's `_deps.py` only for a
dependency in the [graph below](#dependency-graph), to reuse that module's
already-wired facade. Outside the composition roots, only module `api/` route
files and `main.py` during lifespan startup may import these providers.

Within each module phase, build in this order:
`models` → `repositories` → `services` → `clients` → `public` → `schemas` →
`api` → `shared/dependencies/<module>_deps.py`. The composition root is always
the last artifact built.

## Inter-module communication

The HTTP entry point maps its API schema to pure Python types before calling
the injected service and maps the result back to the API schema.

For inter-module calls, the flow is:
`A/services/` → `A/clients/` → `B/public/` → `B/services/`.

1. The calling service uses its injected outbound client, which calls the
   injected public facade.
2. The receiving facade validates ingress with its own `requests.py`, converts
   the input to pure Python types, calls its service, and returns a pure Python
   payload.
3. The calling client validates that payload with its own `responses.py`,
   converts the result to pure Python types, and returns it to its service.

These facade and client boundaries are the only places where Pydantic
validation occurs for inter-module calls. Each cross-module call is exactly one
hop from a client to a public facade. Chaining public facades is forbidden.

### Dependency graph

Only these outbound module dependencies are allowed:

| Module | Depends on |
|---|---|
| `users` | None |
| `admins` | None |
| `social_graph` | `users` |
| `communities` | `users` |
| `content` | `communities` |
| `notifications` | `communities`, `users` |
