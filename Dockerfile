FROM python:3.12-slim

WORKDIR /app

COPY backend/requirements.txt ./requirements.txt

ENV PIP_INDEX_URL=https://pypi-mirror.gitverse.ru/simple/
ENV PIP_DEFAULT_TIMEOUT=300

# Use the Debian system trust bundle for asyncpg SSL verification.
ENV PGSSLROOTCERT=/etc/ssl/certs/ca-certificates.crt
RUN python -c "import os, ssl; ssl.create_default_context(cafile=os.environ['PGSSLROOTCERT']); print('PostgreSQL TLS trust bundle OK')"

RUN pip install --upgrade pip && \
    pip install --retries 5 --no-cache-dir -r requirements.txt

# Fail the image build if the asynchronous database driver cannot import.
RUN python -c "import greenlet; from sqlalchemy.ext.asyncio import create_async_engine; print('SQLAlchemy asyncio dependency check OK')"

COPY backend .

RUN chmod +x start_bot.sh

CMD ["sh", "start_bot.sh"]
