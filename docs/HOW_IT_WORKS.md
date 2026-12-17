# How EdgeHub works

A guided tour for reading the code. It follows one sensor reading from the device to the screen and
explains each idea where it first appears. Read it with the files open.

Suggested order: about two hours, start to finish.

1. [The big picture](#1-the-big-picture)
2. [A device publishes a reading](#2-a-device-publishes-a-reading)
3. [The broker](#3-the-broker)
4. [The backend receives it](#4-the-backend-receives-it)
5. [Validation](#5-validation)
6. [Storing it](#6-storing-it)
7. [Online and offline](#7-online-and-offline)
8. [The REST API](#8-the-rest-api)
9. [Querying history](#9-querying-history)
10. [Async: how one process does three jobs](#10-async-how-one-process-does-three-jobs)
11. [Migrations](#11-migrations)
12. [Tests](#12-tests)
13. [Docker and Compose](#13-docker-and-compose)
14. [CI](#14-ci)
15. [The dashboard](#15-the-dashboard)
16. [Exercises](#16-exercises)

---

## 1. The big picture

There are three kinds of program here:

- **Devices** produce data. They are small, may lose their network at any time, and should not need
  to know anything about the backend.
- **The broker** (Mosquitto) is a post office. Devices hand it messages addressed to a *topic*.
  Anyone who subscribed to that topic gets a copy.
- **The backend** subscribes to the device topics, checks and stores what arrives, and answers
  questions about it over HTTP.

The broker in the middle is the important part. Devices and backend never connect to each other.
That is called *decoupling*, and it is why you can restart the backend without a single device
noticing.

## 2. A device publishes a reading

Open `simulator/simulator.py` and read `run_device`.

A device does three things:

1. **Registers** with `POST /api/v1/devices`. A 409 answer means "already registered", which is fine.
2. **Connects** to the broker and leaves a *last will* (more in section 7).
3. **Publishes** a JSON reading every few seconds.

Things to notice:

- `asyncio.TaskGroup` in `main` starts five devices that run at the same time in one thread. Each
  one spends nearly all its time in `await asyncio.sleep(...)`, and while it sleeps the others run.
- `qos=1` on `publish`. MQTT has three delivery levels:

  | QoS | Promise | Cost |
  |---|---|---|
  | 0 | At most once. May be lost | Cheapest |
  | 1 | At least once. May arrive twice | One acknowledgement |
  | 2 | Exactly once | Four messages per publish |

  QoS 1 is the usual choice for telemetry: losing data is bad, and duplicates are easy to handle on
  the receiving side (section 6).
- The topic is `edgehub/devices/<device_id>/telemetry`. Topics are hierarchical, like file paths.

## 3. The broker

Open `mosquitto/mosquitto.conf`. It is ten lines:

- `allow_anonymous false` and `password_file`: clients must log in. `mosquitto/start.sh` builds the
  password file from environment variables when the container starts, so no password is in git.
- `persistence true`: retained messages and queued messages survive a broker restart.

Two broker features to know by name:

- **Retained message.** The broker remembers the last message on a topic and gives it to every new
  subscriber immediately. Used for the `status` topic, so a subscriber does not have to wait for the
  next status change to learn the current one.
- **Persistent session.** If a client connects with a fixed ID and `clean_session=False`, the broker
  remembers its subscriptions and queues QoS 1 messages while it is away.

## 4. The backend receives it

Open `backend/app/mqtt/consumer.py`.

`MqttConsumer.run` is a loop around `_listen`. If the connection fails, it logs, waits three seconds
and tries again, forever. A backend that starts before the broker, or outlives a broker restart,
just reconnects.

`_listen` subscribes to two topics from `topics.py`:

```
edgehub/devices/+/telemetry
edgehub/devices/+/status
```

`+` is a wildcard for exactly one level, so this one subscription covers every device, including
ones that do not exist yet. (`#` matches any number of levels, and is only allowed at the end.)

Then `async for message in client.messages` waits for messages. Each one goes to `handle_message`.

**Why are consumer and handler separate files?** The consumer is network plumbing and hard to test.
The handler is a plain function: topic and bytes in, database changes out. Tests call it directly
with no broker.

## 5. Validation

Open `backend/app/mqtt/handler.py` and `backend/app/schemas.py`.

Everything from a device is untrusted. A sensor can glitch, firmware can have bugs, and a stranger
might be publishing. `TelemetryPayload` is the gate:

```python
temperature: float = Field(ge=-60, le=150)
humidity: float = Field(ge=0, le=100)
timestamp: AwareDatetime | None = None
```

`model_validate_json(payload)` either returns a valid object or raises `ValidationError` saying
exactly which field failed. The handler catches it, logs one warning line and returns.

The most important property of `handle_message` is in its docstring: **it never raises.** It runs
inside the consumer's `async for` loop. An uncaught exception there would end the loop, and one bad
message from one device would stop ingestion for all of them. Hence the broad `except Exception` at
the bottom, which is normally a bad habit and here is the point.

The `device_id` is validated too, in `DeviceCreate`, with the pattern `^[a-z0-9][a-z0-9-]{1,62}$`.
Since the ID is placed into a topic, allowing `/`, `+` or `#` in it would let someone register a
"device" whose topic matches other devices' messages.

## 6. Storing it

Open `backend/app/services/readings.py`, function `store_reading`, and `backend/app/models.py`.

**Two tables.** `devices` has one row per device. `sensor_readings` has one row per reading and a
foreign key `device_pk` pointing at its device.

**One transaction.** `store_reading` inserts the reading and updates the device's `is_online` and
`last_seen_at`, then calls `commit()` once. Both changes happen or neither does. You cannot end up
with a reading stored but the device still showing offline.

**Idempotency.** QoS 1 can deliver a message twice. Look at the model:

```python
UniqueConstraint("device_pk", "recorded_at", name="uq_reading_device_time")
```

and the insert:

```python
insert(SensorReading).values(...).on_conflict_do_nothing(constraint="uq_reading_device_time")
```

The database refuses a second reading for the same device and moment, and `ON CONFLICT DO NOTHING`
turns that refusal into a no-op instead of an error. An operation you can safely repeat is called
*idempotent*. It is the standard answer to at-least-once delivery.

**That constraint is also the index.** PostgreSQL enforces a unique constraint with a B-tree index
on `(device_pk, recorded_at)`. That is exactly the index needed for "readings of device X between A
and B" and "latest reading of device X". One declaration does both jobs.

**Two clocks.** `recorded_at` comes from the device (when the measurement was taken). `last_seen_at`
comes from the server (when we heard from it). Status must depend only on the server's clock,
because a device with a wrong clock would otherwise look permanently online or offline.

## 7. Online and offline

How do you know a device is dead? It cannot tell you. Two mechanisms, each covering what the other
misses:

**Last will** (`simulator.py`, the `aiomqtt.Will(...)` line). When connecting, a device gives the
broker a message to publish *if the connection is lost without a proper goodbye*. Ours is `offline`
on the status topic. Kill the simulator and the broker publishes five wills. The handler calls
`mark_offline`.

The will does not help when a device is still connected but stuck, or when its will was published
while nobody was subscribed.

**Silence timeout** (`backend/app/services/status_monitor.py`). Every five seconds, one SQL
statement marks every device offline whose `last_seen_at` is older than 15 seconds:

```sql
UPDATE devices SET is_online = false
WHERE is_online AND last_seen_at < :cutoff
RETURNING device_id
```

`RETURNING` gives back the IDs that actually changed, so each transition is logged once.

**What turns a device online?** Only a reading. The handler deliberately ignores `online` status
messages, because that topic is retained: the broker replays the last value whenever we reconnect,
so `online` might be stale. A reading is proof of life.

## 8. The REST API

Open `backend/app/routers/devices.py`. A whole endpoint:

```python
@router.post("", status_code=201, summary="Register a device")
async def create_device(data: DeviceCreate, session: SessionDep) -> DeviceOut:
    return await service.create_device(session, data)
```

From those type hints FastAPI:

- parses the JSON body into `DeviceCreate`, answering 422 with details if it is invalid
- provides a database session (see below)
- converts the returned value to JSON following `DeviceOut`
- documents all of it at `/docs`

**Layers.** The router contains no logic. `services/devices.py` contains no HTTP. That is why the
MQTT handler can call services too, and why services raise plain exceptions like
`DeviceNotFoundError`, which `errors.py` translates to a 404 for HTTP callers only.

**Dependency injection.** `SessionDep` (in `database.py`) is
`Annotated[AsyncSession, Depends(get_session)]`. FastAPI calls `get_session` for each request, hands
the session to the endpoint, and closes it afterwards, even if the endpoint raised. Tests replace
`get_session` with one that points at the test database (`app.dependency_overrides`).

**Schemas are not models.** `models.py` describes storage, `schemas.py` describes the API. If the
API accepted the model directly, a client could send `"is_online": true`. `DeviceCreate` simply has
no such field.

**Status codes used:** 200 OK, 201 Created, 204 No Content (delete), 404 Not Found, 409 Conflict
(duplicate), 422 Unprocessable (validation), 503 Service Unavailable (health check, database down).

**The race in registration** (`create_device`). The obvious code is "check if it exists, then
insert". Two requests at the same moment both see "does not exist" and both insert. Instead the code
just inserts and catches `IntegrityError` from the unique constraint. The database is the only place
that can decide this safely. `test_simultaneous_registrations_create_only_one_device` proves it.

**PATCH.** `data.model_dump(exclude_unset=True)` contains only the fields the client actually sent.
That is how `{"location": null}` (clear it) differs from `{}` (leave it alone).

## 9. Querying history

**The N+1 problem** (`list_devices` in `services/devices.py`). The dashboard wants every device
with its latest reading. Loading devices and then querying each one's latest reading costs 1 + N
queries. A `LATERAL` join is a for-each loop inside PostgreSQL: for each device, run the subquery
"newest reading of this device", which is one index lookup.

**Aggregation** (`get_history` in `services/readings.py`). Charting a week of raw data would send
200,000 points to a chart 900 pixels wide. Instead:

```sql
SELECT date_bin('1 hour', recorded_at, origin) AS bucket, avg(temperature), avg(humidity)
FROM sensor_readings
WHERE device_pk = :id AND recorded_at BETWEEN :start AND :end
GROUP BY bucket ORDER BY bucket
```

`date_bin` rounds each timestamp down to the start of its bucket, and `GROUP BY` averages each
bucket. The `WINDOWS` table picks a bucket size per range so the result is always around 100 to 170
points. The min/avg/max summary is a second query over the raw rows, since averages would hide
short spikes.

## 10. Async: how one process does three jobs

Open `backend/app/main.py`, function `lifespan`.

At startup it creates two tasks, the MQTT consumer and the status monitor, with
`asyncio.create_task`. Together with the HTTP server that makes three things running "at once" in
one thread.

How: an **event loop** runs one piece of code until it reaches an `await` on something slow (a
network read, a database answer, a sleep). At that point the code steps aside and the loop runs
something else that is ready. Nothing runs in parallel. Things take turns, and they only give up
their turn at `await`.

Consequences worth being able to explain:

- This suits **I/O-bound** work, where the program mostly waits. That is this whole backend.
- It does not speed up **CPU-bound** work. A long calculation without an `await` blocks everything.
- One blocking call freezes the whole server. That is why the code uses `asyncio.sleep` and not
  `time.sleep`, `asyncpg` and not a synchronous database driver, `aiomqtt` and not plain paho.
- Messages are handled one after another (`await handle_message(...)` inside the loop), which keeps
  each device's readings in order.

On shutdown, `lifespan` cancels both tasks and closes the database pool.

## 11. Migrations

Open `backend/migrations/versions/0001_create_tables.py`.

`models.py` says what the tables should look like. A **migration** is the step that changes a real
database to match: `upgrade()` to apply, `downgrade()` to undo. Alembic records which migrations a
database has had in a table called `alembic_version`.

The backend container runs `alembic upgrade head` before starting the server (see the `CMD` in
`backend/Dockerfile`), so the schema is always current.

To change the schema: edit `models.py`, run
`alembic revision --autogenerate -m "add battery level"`, read the generated file, commit it. CI
runs `alembic check`, which fails if models and migrations have drifted apart.

## 12. Tests

Open `backend/tests/conftest.py`, then the three test files.

**Fixtures** are reusable setup. A test that has a parameter named `client` receives whatever the
`client` fixture yields. They chain: `device` needs `client`, which needs `session_factory`, which
needs `prepared_database`.

- `prepared_database` runs once per test run: creates the `edgehub_test` database and its tables.
- `session_factory` runs for each test and empties the tables first, so tests cannot affect each
  other.
- `client` is an `httpx.AsyncClient` wired straight into the app with `ASGITransport`. No server and
  no network port are involved, which makes the tests fast.
- `send` delivers a reading through the real MQTT handler, as if it had come from the broker.

**Why a real PostgreSQL?** The code depends on `date_bin`, `LATERAL` and `ON CONFLICT`. Tests on
SQLite would be testing a different program.

**Parametrize.** `test_invalid_payload_is_ignored` is one function and eleven tests, one per bad
payload.

Each test follows *arrange, act, assert*, separated by blank lines.

## 13. Docker and Compose

Open `backend/Dockerfile`.

- **Layer caching.** `requirements.txt` is copied and installed *before* the source code. Docker
  reuses a layer when its inputs have not changed, so editing code does not reinstall packages.
- **Multi-stage build.** `base` has runtime packages, `test` adds pytest, `runtime` is what ships.
  The frontend Dockerfile builds with Node and ships only nginx plus static files.
- **Non-root user.** A compromised process has fewer rights.
- `exec uvicorn ...` replaces the shell with uvicorn, so Docker's stop signal reaches it and it
  shuts down cleanly.

Open `docker-compose.yml`.

- **Service names are hostnames.** The backend reaches the database at `db:5432` and the broker at
  `mosquitto:1883`.
- **`depends_on` with `condition: service_healthy`.** A started container is not a ready one.
  PostgreSQL needs a few seconds before it accepts connections. Each service has a `healthcheck`,
  and dependants wait for it.
- **Named volumes** (`db-data`) keep data when containers are removed.
- **`${VAR:-default}`** reads from `.env` and falls back to a default, so the project starts with no
  setup.
- **Ports are bound to `127.0.0.1`**, so the services are reachable from your computer only.

`frontend/nginx.conf` serves the built dashboard and forwards `/api/` to the backend. The browser
sees a single origin, which is why no CORS configuration is needed.

## 14. CI

Open `.github/workflows/ci.yml`. Three jobs run in parallel on every push:

1. **Backend**: lint, tests against a PostgreSQL *service container*, and the migration check.
2. **Frontend**: type check and build.
3. **Docker Compose**: starts the real stack, waits until all five devices are online (which proves
   simulator, broker, consumer, database and API work together), checks the dashboard through nginx,
   then kills the simulator and waits for the devices to go offline.

Unit tests show that the parts work. The third job shows that they work together.

## 15. The dashboard

Less important for a backend role, but here is the map of `frontend/src`:

- `api/types.ts` mirrors the Pydantic schemas. `api/client.ts` is a thin `fetch` wrapper.
  `api/demo.ts` implements the same interface with invented data for the hosted demo.
- `hooks/usePolling.ts` re-fetches on a timer, keeps the last good data if a request fails, and
  pauses while the tab is hidden.
- `components/Chart.tsx` draws the line as SVG and breaks it where a device was silent.

## 16. Exercises

Changing code is the fastest way to understand it. In rough order of difficulty:

1. **Add a `battery` field** (0 to 100, optional) to the telemetry payload. You will touch
   `schemas.py`, `models.py`, a new migration, `store_reading`, the simulator and a test.
2. **Add `GET /api/v1/devices/{id}/readings/latest`.** Decide what it returns for a device with no
   readings, and test that case.
3. **Add a retention task** that deletes readings older than 30 days, modelled on
   `status_monitor.py`.
4. **Add an alert**: log a warning when a reading is above a per-device `max_temperature`.
5. **Add API key authentication** as a FastAPI dependency that checks an `X-API-Key` header.
6. **Make ingestion lose nothing when the database is down.** Read about manual acknowledgement in
   paho-mqtt and think about what should happen to messages that keep failing.
