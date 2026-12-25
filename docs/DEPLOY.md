# Deploying the demo

One host, two containers. Only the web container is published, on `127.0.0.1:${DEMO_PORT}`.
TLS and the public name belong to the reverse proxy of the host.

## Requirements

| | CPU limit | Memory limit |
|---|---|---|
| api | 1 | 512 MB |
| web | 0.5 | 128 MB |

Images take about 300 MB, logs at most 60 MB (rotation is configured). State is one SQLite
file in the named volume `data`. Docker with Compose 2.24 or newer.

## Install

```bash
git clone https://github.com/GhostCorpTech/agent-policy-guard.git /opt/agent-policy-guard
```

```bash
cd /opt/agent-policy-guard && cp .env.example .env && chmod 600 .env
```

Fill in `.env`. Without `LLM_API_KEY` and both budgets only the open mode works.

```bash
docker compose -f docker-compose.demo.yml up -d --build --wait
```

```bash
curl -fsS http://127.0.0.1:5015/api/health
```

## Reverse proxy

```nginx
server {
    listen 443 ssl;
    server_name agent-policy-guard.ghostcorp.online;
    # ssl_certificate ...; ssl_certificate_key ...;

    client_max_body_size 256k;

    location / {
        proxy_pass http://127.0.0.1:5015;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        # The access key travels in Authorization. Do not strip it.
        proxy_set_header Authorization $http_authorization;
        # The live mode streams for minutes.
        proxy_buffering off;
        proxy_read_timeout 900s;
    }
}
```

- `web/nginx.conf` believes `X-Forwarded-For` only from private addresses. If a proxy or WAF
  with a public address stands in front, add it with `set_real_ip_from`. Without that all
  visitors share one address, and with it one request limit and one lockout.
- **WAF:** visitors write attack texts here on purpose. Exclude `POST /api/live/runs`,
  `/api/live/reports` and `/api/play` from body inspection, or ordinary use will be blocked.

## Access keys

```bash
docker compose -f docker-compose.demo.yml exec api python -m mailroom.server.admin create-key --label "Company X"
```

It prints a link with the key in the URL fragment, once. Options: `--days 30`,
`--daily-runs 10`.

```bash
docker compose -f docker-compose.demo.yml exec api python -m mailroom.server.admin list-keys
```

`revoke-key ID`, `extend-key ID --days 30`, `list-reports` and `delete-report ID` work the same
way.

## Money

- `DEMO_RUN_BUDGET` stops one run, `DEMO_DAILY_BUDGET` closes the live mode until 00:00 UTC.
  Both use the currency of `LLM_PRICE_*`.
- The daily budget is checked before a run starts, so it can be exceeded by at most
  `DEMO_MAX_PARALLEL_RUNS` × `DEMO_RUN_BUDGET`, plus the calls that were in flight.
- Cost is computed from the usage the endpoint reports. If it reports none, spending cannot
  be counted. Set a limit at the provider as well.
- Nothing runs in the background. A run starts when a visitor presses the button and stops
  when they leave.

## Privacy

Letters and requests go to the configured endpoint and are neither logged nor stored. The log
has a run id, key id, duration, cost and error kind. A visitor can send us a run with explicit
consent; it stays in the database until `delete-report`.

## Update and backup

```bash
git pull && docker compose -f docker-compose.demo.yml up -d --build --wait
```

```bash
docker compose -f docker-compose.demo.yml exec api python -c "import sqlite3; sqlite3.connect('/data/access.sqlite3').execute(\"VACUUM INTO '/data/backup.sqlite3'\")"
```

After restoring a backup, check it:

```bash
docker compose -f docker-compose.demo.yml exec api python -c "import sqlite3; print(sqlite3.connect('/data/access.sqlite3').execute('PRAGMA integrity_check').fetchone())"
```
