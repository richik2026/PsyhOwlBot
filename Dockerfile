FROM python:3.12-slim

WORKDIR /app

COPY backend/requirements.txt ./requirements.txt

ENV PIP_INDEX_URL=https://pypi-mirror.gitverse.ru/simple/
ENV PIP_DEFAULT_TIMEOUT=300

# Use the Debian system trust bundle for asyncpg SSL verification.
ENV PGSSLROOTCERT=/etc/ssl/certs/ca-certificates.crt
RUN python -c "import os, ssl; ssl.create_default_context(cafile=os.environ['PGSSLROOTCERT']); print('PostgreSQL TLS trust bundle OK')"

RUN apt-get update && apt-get install -y --no-install-recommends build-essential pkg-config && rm -rf /var/lib/apt/lists/*

RUN pip install --upgrade pip && \
    pip install --retries 5 --no-cache-dir -r requirements.txt

# Fail the image build if the asynchronous database driver cannot import.
RUN python -c "import greenlet; from sqlalchemy.ext.asyncio import create_async_engine; print('SQLAlchemy asyncio dependency check OK')"

# Swiss Ephemeris main asteroid file covers Chiron for 1800–2399.
ENV SE_EPHE_PATH=/app/ephe
RUN python -c "import pathlib, urllib.request; p=pathlib.Path('/app/ephe'); p.mkdir(exist_ok=True); urllib.request.urlretrieve('https://raw.githubusercontent.com/aloistr/swisseph/master/ephe/seas_18.se1', p/'seas_18.se1')"
RUN python -c "import swisseph as s; s.set_ephe_path('/app/ephe'); print(s.calc_ut(2451545.0,s.CHIRON))"

COPY backend .

RUN chmod +x start_bot.sh

CMD ["sh", "start_bot.sh"]
