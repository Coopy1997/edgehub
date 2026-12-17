# EdgeHub

[![CI](https://github.com/Coopy1997/edgehub/actions/workflows/ci.yml/badge.svg)](https://github.com/Coopy1997/edgehub/actions/workflows/ci.yml)

A small IoT device management platform. Devices publish temperature and humidity over MQTT, a
FastAPI backend validates and stores the readings in PostgreSQL, and a React dashboard shows which
devices are online and how their readings change over time.

![EdgeHub dashboard](docs/dashboard.jpg)

**Live demo:** https://edgehub-dashboard.vercel.app. The demo is the dashboard only, with readings
simulated in the browser ([why](#the-hosted-demo)). Run the project locally for the real pipeline.

## Contents

- [Quick start](#quick-start)
- [Architecture](#architecture)
- [What happens to one reading](#what-happens-to-one-reading)
- [Project structure](#project-structure)
- [REST API](#rest-api)
- [MQTT contract](#mqtt-contract)
- [Configuration](#configuration)
- [Tests and CI](#tests-and-ci)
- [Technologies and why they were chosen](#technologies-and-why-they-were-chosen)
- [Design decisions](#design-decisions)
- [Limitations and next steps](#limitations-and-next-steps)
- [Things to try](#things-to-try)

For a guided tour of the code, read [docs/HOW_IT_WORKS.md](docs/HOW_IT_WORKS.md).

## Quick start

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/) and nothing else.

```bash
git clone https://github.com/Coopy1997/edgehub.git
cd edgehub
docker compose up --build
```

After about a minute:

| What | Where |
|---|---|
| Dashboard | http://localhost:3000 |
| Interactive API docs (Swagger) | http://localhost:8000/docs |
| Health check | http://localhost:8000/health |
| MQTT broker | `localhost:1883`, user `edgehub`, password `edgehub` |

Five simulated devices register themselves, upload six hours of buffered readings so the charts are
not empty, and then publish a new reading every three seconds. Now and then one of them goes silent
for a few minutes, so you can watch it turn offline and come back.

Stop with `Ctrl+C`. To also delete the stored data, run `docker compose down --volumes`.

## Architecture

```mermaid
flowchart LR
    subgraph Devices
        SIM["Simulator<br/>5 asyncio tasks"]
        ESP["ESP32 + DHT22<br/>(optional)"]
    end

    MQ["Mosquitto<br/>MQTT broker"]

    subgraph Backend["FastAPI backend (one process, one event loop)"]
        CON["MQTT consumer<br/>validates and stores"]
        MON["Status monitor<br/>marks silent devices offline"]
        API["REST API<br/>/api/v1"]
    end

    DB[("PostgreSQL")]
    WEB["React dashboard<br/>served by nginx"]

    SIM -- "publish (MQTT)" --> MQ
    ESP -. "publish (MQTT)" .-> MQ
    MQ -- "subscribe" --> CON
    SIM -- "register (HTTP)" --> API
    CON --> DB
    MON --> DB
    API --> DB
    WEB -- "poll (HTTP)" --> API
```

Five containers, started by one Compose file:

| Container | Image | Job |
|---|---|---|
| `db` | `postgres:17-alpine` | Stores devices and readings |
| `mosquitto` | `eclipse-mosquitto:2.0` | Passes messages from devices to the backend |
| `backend` | built from `backend/` | REST API, MQTT consumer and status monitor |
| `simulator` | built from `simulator/` | Pretends to be five devices |
| `frontend` | built from `frontend/` | nginx serving the dashboard and forwarding `/api` to the backend |

Devices talk to the system in two ways, and each protocol does what it is good at:

- **HTTP** for registration. It happens once and needs a clear answer: created, already exists, or
  invalid.
- **MQTT** for readings. They are small, frequent and one-way, and the device should not care
  whether the backend is up at that moment.

## What happens to one reading

1. A device publishes `{"temperature": 4.2, "humidity": 61.5, "timestamp": "..."}` to
   `edgehub/devices/cold-storage/telemetry` with QoS 1.
2. Mosquitto delivers it to the backend, which subscribed to `edgehub/devices/+/telemetry`.
3. `mqtt/handler.py` takes the device ID from the topic and validates the payload with Pydantic.
   Malformed JSON, missing fields, out-of-range values and timestamps in the future are logged and
   dropped.
4. `services/readings.py` inserts the reading and sets the device to online, in one transaction.
   A reading from an unregistered device is rejected. A duplicate is ignored by the database.
5. The dashboard asks `GET /api/v1/devices` every two seconds and shows the new value.
6. If the device stops sending, the status monitor marks it offline after 15 seconds. If its
   connection drops, the broker publishes the device's "last will" and it is marked offline at once.

## Project structure

```
backend/
  app/
    main.py              creates the app, starts the two background tasks
    config.py            settings from environment variables
    database.py          engine, sessions, the session dependency
    models.py            database tables (SQLAlchemy)
    schemas.py           request, response and MQTT payload shapes (Pydantic)
    errors.py            domain errors and their HTTP responses
    routers/             HTTP only: parse the request, call a service, return the result
    services/            the logic, usable from both HTTP and MQTT
    mqtt/                topics, the consumer loop, the message handler
  migrations/            Alembic database migrations
  tests/                 Pytest suite
simulator/               five simulated devices
frontend/                React dashboard (Vite, TypeScript) and its nginx config
firmware/esp32/          optional Arduino sketch for a real device
mosquitto/               broker configuration
docs/HOW_IT_WORKS.md     guided tour of the code
.github/workflows/ci.yml lint, tests and an end-to-end Docker Compose run
docker-compose.yml
```

The rule that keeps the backend tidy: **routers know HTTP, services know the rules, models know the
database.** The MQTT handler and the HTTP routers both call the same services.

## REST API

Base URL: `http://localhost:8000`. The interactive version, generated from the code, is at
[`/docs`](http://localhost:8000/docs).

| Method | Path | Purpose | Success | Errors |
|---|---|---|---|---|
| `GET` | `/health` | API, database and MQTT status | 200 | 503 if the database is down |
| `POST` | `/api/v1/devices` | Register a device | 201 | 409 duplicate, 422 invalid |
| `GET` | `/api/v1/devices` | List devices with their latest reading | 200 | 422 |
| `GET` | `/api/v1/devices/{device_id}` | One device | 200 | 404 |
| `PATCH` | `/api/v1/devices/{device_id}` | Change name or location | 200 | 404, 422 |
| `DELETE` | `/api/v1/devices/{device_id}` | Delete a device and its readings | 204 | 404 |
| `GET` | `/api/v1/devices/{device_id}/readings` | Raw readings, newest first | 200 | 404, 422 |
| `GET` | `/api/v1/devices/{device_id}/history` | Averaged readings for charts | 200 | 404, 422 |
| `GET` | `/api/v1/trends` | Recent temperatures of every device | 200 | 422 |

Query parameters:

| Endpoint | Parameter | Values | Default |
|---|---|---|---|
| `GET /devices` | `status` | `online`, `offline` | all |
| | `limit`, `offset` | 1 to 500, 0 or more | 100, 0 |
| `GET /devices/{id}/readings` | `start`, `end` | ISO 8601 with a timezone | none |
| | `limit` | 1 to 1000 | 100 |
| `GET /devices/{id}/history` | `range` | `15m`, `1h`, `24h`, `7d` | `1h` |
| `GET /trends` | `minutes` | 5 to 180 | 60 |

Errors always have the same shape: `{"detail": "Device 'x' was not found"}`. Validation errors (422)
carry a list in `detail` that says which field failed and why.

### Examples

Register a device:

```bash
curl -X POST http://localhost:8000/api/v1/devices \
  -H "Content-Type: application/json" \
  -d '{"device_id": "boiler-room", "name": "Boiler room", "location": "Building D"}'
```

```json
{
  "device_id": "boiler-room",
  "name": "Boiler room",
  "location": "Building D",
  "is_online": false,
  "last_seen_at": null,
  "created_at": "2026-12-17T23:08:37.173438Z",
  "latest_reading": null
}
```

`device_id` must be 2 to 63 lowercase letters, digits or hyphens. It becomes part of an MQTT topic,
so the characters that are special there (`/`, `+`, `#`) are not allowed.

Chart data for the last 24 hours:

```bash
curl "http://localhost:8000/api/v1/devices/cold-storage/history?range=24h"
```

```json
{
  "range": "24h",
  "start": "2026-12-16T23:09:13.539687Z",
  "end": "2026-12-17T23:09:13.539687Z",
  "bucket_seconds": 600,
  "points": [
    {"time": "2026-12-17T17:00:00Z", "temperature": 4.26, "humidity": 61.72},
    {"time": "2026-12-17T17:10:00Z", "temperature": 4.36, "humidity": 61.25}
  ],
  "temperature": {"min": 3.41, "avg": 4.02, "max": 4.77},
  "humidity": {"min": 60.1, "avg": 61.9, "max": 63.4}
}
```

Each point is the average of one time bucket. The bucket grows with the range (10 seconds for `15m`,
one hour for `7d`), so every range returns at most about 170 points.

## MQTT contract

| Topic | Payload | QoS | Retained |
|---|---|---|---|
| `edgehub/devices/{device_id}/telemetry` | JSON, see below | 1 | no |
| `edgehub/devices/{device_id}/status` | `online` or `offline` | 1 | yes |

```json
{"temperature": 21.5, "humidity": 45.0, "timestamp": "2026-12-17T23:09:11Z"}
```

| Field | Rule |
|---|---|
| `temperature` | Number from -60 to 150, in degrees Celsius |
| `humidity` | Number from 0 to 100, in percent |
| `timestamp` | Optional. ISO 8601 with a timezone, not in the future. Without it, the time of arrival is used |

A device should set `offline` on its status topic as its **last will** when it connects. The broker
then announces the device's death for it if the connection is lost.

Send a reading by hand:

```bash
docker compose exec mosquitto mosquitto_pub -u edgehub -P edgehub \
  -t edgehub/devices/boiler-room/telemetry -m '{"temperature": 61.5, "humidity": 30}'
```

## Configuration

Everything is set through environment variables. Compose has a default for each one, so no `.env`
file is needed to start. To change something, copy `.env.example` to `.env`.

| Variable | Default | Meaning |
|---|---|---|
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | `edgehub` | Database login and name |
| `MQTT_USERNAME`, `MQTT_PASSWORD` | `edgehub` | Broker login for backend, simulator and devices |
| `MQTT_BIND` | `127.0.0.1` | Set to `0.0.0.0` to let a real device on your network connect |
| `DEVICE_OFFLINE_AFTER_SECONDS` | `15` | Silence after which a device counts as offline |
| `CORS_ORIGINS` | empty | Extra origins allowed to call the API, comma-separated |
| `LOG_LEVEL` | `INFO` | `DEBUG` also logs ignored duplicates |
| `SIM_INTERVAL_SECONDS` | `3` | Time between simulated readings |
| `SIM_DROPOUT_CHANCE` | `0.004` | Chance per reading that a device goes silent. `0` disables it |
| `SIM_BACKFILL_HOURS` | `6` | History a new simulated device uploads on first start |

The default passwords are for local use only. Ports are bound to `127.0.0.1`, so nothing is
reachable from other computers unless you change that.

## Tests and CI

```bash
docker compose run --rm --build tests
```

The 44 tests run against a real PostgreSQL, in a separate `edgehub_test` database, because the
queries use PostgreSQL features (`date_bin`, `LATERAL`, `ON CONFLICT`) that SQLite does not have.
They cover:

- every endpoint, including validation errors, 404s and duplicate registration
- five simultaneous registrations of the same device producing exactly one
- MQTT payload validation: broken JSON, wrong types, out-of-range values, bad timestamps
- duplicate delivery being stored once
- the last will, and the silence timeout, marking a device offline
- history buckets and summaries being calculated correctly

HTTP tests call the app in-process through `httpx`, and MQTT tests call the message handler
directly, so the suite needs no broker and takes a few seconds.

GitHub Actions runs three jobs on every push:

| Job | What it proves |
|---|---|
| Backend | Ruff lint and format, the tests, and that the migrations match the models |
| Frontend | TypeScript type check and production build |
| Docker Compose | The real stack starts, all five devices come online through the broker, the dashboard reaches the API through nginx, and killing the simulator turns the devices offline |

### Working on the code without Docker for everything

```bash
docker compose up -d db mosquitto        # only the infrastructure

cd backend
python -m venv .venv && source .venv/bin/activate    # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
alembic upgrade head
uvicorn app.main:app --reload

cd frontend && npm install && npm run dev            # http://localhost:5173
```

The `db` service does not publish its port by default; add `ports: ["127.0.0.1:5432:5432"]` to it
for this. On Windows, start uvicorn with `--loop asyncio:SelectorEventLoop`, which the MQTT library
needs.

## Technologies and why they were chosen

**FastAPI.** Request validation, response serialisation and the OpenAPI docs are all generated from
Python type hints, so the documentation cannot drift from the code. It is built on asyncio, which
lets the API, the MQTT consumer and the status monitor share one process.

**asyncio.** The backend mostly waits: for the database, for the broker, for HTTP clients. With
`async`/`await`, one thread serves many of those waits at once. It would not help with CPU-heavy
work, which this project does not have.

**PostgreSQL.** A relational database fits data with relationships (a reading belongs to a device)
and gives real guarantees: the unique constraint that makes registration race-free, the foreign key
that deletes readings with their device, and transactions.

**SQLAlchemy 2 with asyncpg.** Tables are described as typed Python classes, and queries are
composable Python instead of SQL strings. The async engine keeps database calls from blocking the
event loop.

**Alembic.** Schema changes are versioned files in git, applied on startup. Without it, changing a
table on a database that already has data means hand-written SQL and hoping.

**Pydantic.** One library validates three kinds of untrusted input: HTTP bodies, MQTT payloads and
environment variables.

**MQTT and Mosquitto.** MQTT is a publish/subscribe protocol designed for small devices on
unreliable networks: a tiny header, three delivery guarantees (QoS 0, 1, 2), retained messages and
the last will. Devices and backend never talk to each other directly, only to the broker, so either
side can restart without the other noticing. Mosquitto is the standard small open-source broker.

**Docker and Docker Compose.** Each part runs in a container with its exact dependencies, so it
behaves the same on every machine. Compose describes all five, their network, their start order and
their health checks in one file.

**Pytest.** Fixtures set up the database and an HTTP client once and hand them to any test that asks
by name. `parametrize` runs one test over a table of bad inputs.

**GitHub Actions.** Runs the checks on every push, so a broken change is caught before anyone else
pulls it.

**React, TypeScript and Vite.** The dashboard is a small single-page app. TypeScript types mirror
the API schemas. The charts are hand-written SVG, so there is no charting library to download.

## Design decisions

**Online status has two sources.** The last will reports a dropped connection immediately, but it
does not fire for a device that is connected and frozen. A background task therefore also marks any
device offline after 15 seconds of silence. Only a reading turns a device online: a retained
`online` message could be hours old.

**Ingestion is idempotent.** QoS 1 means "at least once", so the same message can arrive twice. A
unique constraint on (device, time) with `ON CONFLICT DO NOTHING` makes the second copy harmless.
That same constraint is the index that makes time-range queries fast.

**Devices must be registered before their data is accepted.** Otherwise anyone who can reach the
broker could create devices and fill the database.

**History is aggregated in the database.** A device sending every three seconds produces 200,000
readings a week. `date_bin` groups them into buckets inside PostgreSQL, so the API sends about 150
points instead.

**The device list is one query.** Fetching each device's latest reading separately would be N+1
queries. A `LATERAL` join gets them all at once.

**The dashboard polls.** A request every two seconds is simple, has no connection state, and
recovers from any outage on its own. WebSockets or server-sent events would be the next step if
there were many viewers or sub-second updates mattered.

**One backend process.** The consumer uses a fixed MQTT client ID with a persistent session, so the
broker queues messages while the backend restarts. A client ID must be unique, so this design runs
as a single instance. Scaling out would mean MQTT 5 shared subscriptions, or moving ingestion into
its own service.

## Limitations and next steps

These are deliberate omissions to keep the project small, and the first things to add for real use:

- **No login on the REST API or dashboard.** Anyone who can reach port 8000 can delete devices.
- **One shared MQTT password, and no TLS.** Any device could publish as any other. Real deployments
  use per-device credentials or client certificates, topic ACLs and port 8883.
- **Readings are kept forever.** Needs a retention policy, or a time-series extension such as
  TimescaleDB.
- **A reading is lost if the database is down when it arrives.** The message is acknowledged to the
  broker before it is stored. The fix is manual acknowledgement after the commit.
- **No alerts.** Going offline or crossing a temperature limit is only logged.
- **Devices without a clock can produce duplicates.** They send no timestamp, so the arrival time is
  used and a redelivered message looks new.
- **No commands to devices.** Data flows one way.

## Things to try

Watch the backend logs in a second terminal with `docker compose logs -f backend`, then:

```bash
# Pull the plug on all devices. The broker publishes their last wills, and the
# dashboard shows them offline within a second or two.
docker compose kill simulator
docker compose start simulator

# Send something invalid. The backend logs why it was rejected and carries on.
docker compose exec mosquitto mosquitto_pub -u edgehub -P edgehub \
  -t edgehub/devices/cold-storage/telemetry -m '{"temperature": 999, "humidity": 50}'

# Stop the backend for a while. The broker queues the readings and delivers them
# when it returns, so the charts have no gap.
docker compose stop backend
docker compose start backend

# Look at the data directly.
docker compose exec db psql -U edgehub -c "SELECT count(*) FROM sensor_readings;"
```

## Optional: a real ESP32

[firmware/esp32](firmware/esp32) contains an Arduino sketch for an ESP32 with a DHT22 sensor. It
uses the same topics and payload as the simulator, so the backend treats it like any other device.
The sketch has not been tested on hardware.

## The hosted demo

Vercel serves static files and short-lived functions. It cannot run an MQTT broker or a process that
stays subscribed to one, so the hosted demo is the dashboard alone, built with `npm run build:demo`.
In that build, [`frontend/src/api/demo.ts`](frontend/src/api/demo.ts) replaces the HTTP client and
generates readings in the browser. Everything else in this README describes the real system that
`docker compose up` starts.
