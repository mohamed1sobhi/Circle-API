import os


# Settings and the app engine are created on import. Database fixtures use their
# own container URL; any accidental use of the app engine must fail to connect.
os.environ.update(
    DATABASE_URL="postgresql+asyncpg://test:test@database.invalid/test",
    MIGRATION_DATABASE_URL="postgresql+psycopg2://test:test@database.invalid/test",
    TEST_DATABASE_URL="postgresql+asyncpg://test:test@database.invalid/test",
    SECRET_KEY="test-secret-key",
    ALGORITHM="HS256",
    ACCESS_TOKEN_EXPIRE_MINUTES="15",
    REFRESH_TOKEN_EXPIRE_DAYS="7",
    SMTP_HOST="",
    TWILIO_ACCOUNT_SID="",
    TWILIO_AUTH_TOKEN="",
    TWILIO_FROM_PHONE="",
)
