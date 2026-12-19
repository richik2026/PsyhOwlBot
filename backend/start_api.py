"""Start the API after database migrations, with safe startup diagnostics."""
import os
import subprocess
import sys
import time

RETRY_SECONDS = 20


def log(message):
    print(f"[API_BOOT_V3] {message}", flush=True)


def main():
    log("Starting new API image")
    import greenlet
    from sqlalchemy.ext.asyncio import create_async_engine  # noqa: F401
    from sqlalchemy.engine import make_url

    log(f"Runtime greenlet import OK ({greenlet.__version__})")
    required = ("DATABASE_URL", "BOT_TOKEN")
    while any(not os.environ.get(key) for key in required):
        missing = [key for key in required if not os.environ.get(key)]
        log("Missing environment variables: " + ", ".join(missing))
        time.sleep(RETRY_SECONDS)
    log("DATABASE_URL and BOT_TOKEN are present (values hidden)")
    database_url = os.environ["DATABASE_URL"]
    secrets = [database_url, os.environ["BOT_TOKEN"]]
    try:
        url = make_url(database_url)
        if url.password:
            secrets.append(url.password)
        log("Database driver: " + url.drivername)
    except Exception:
        log("DATABASE_URL could not be parsed; check its format")

    def safe_output(output):
        if not output:
            return
        if isinstance(output, bytes):
            output = output.decode("utf-8", errors="replace")
        for value in sorted(set(secrets), key=len, reverse=True):
            if value:
                output = output.replace(value, "[REDACTED]")
        print(output, end="" if output.endswith("\n") else "\n", flush=True)

    while True:
        log("Running Alembic migrations")
        try:
            result = subprocess.run(
                [sys.executable, "-m", "alembic", "upgrade", "head"],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                timeout=180,
                check=False,
            )
            safe_output(result.stdout)
            if result.returncode == 0:
                log("Migrations completed; starting Uvicorn")
                os.execv(
                    sys.executable,
                    [sys.executable, "-m", "uvicorn", "admin_api:app",
                     "--host", "0.0.0.0", "--port", "8000", "--ws-max-size", "65536", "--no-access-log"],
                )
            log(f"Migrations failed (exit code {result.returncode}); retrying in {RETRY_SECONDS}s")
        except subprocess.TimeoutExpired as exc:
            safe_output(exc.stdout)
            log(f"Migrations timed out; retrying in {RETRY_SECONDS}s")
        time.sleep(RETRY_SECONDS)


if __name__ == "__main__":
    main()

