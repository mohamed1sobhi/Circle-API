# Shared infrastructure

- `shared/config/settings.py` exposes a single `BaseSettings` instance and
  reads all configuration from environment variables.
- `shared/exceptions/handlers.py` covers `HTTPException`,
  `RequestValidationError`, and unhandled 500 responses.
