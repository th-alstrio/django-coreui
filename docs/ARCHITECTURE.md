# LIRAC System – Architecture

## Goal
A clean split between:
- **Web/UI (Django):** renders pages, accepts user intent, **only** reads/writes the DB.
- **Controller Worker:** a background process (mock or hardware) that talks to devices (CAN + UART chain), executes jobs and actions, and writes status/telemetry back to the DB.

## High-Level Flow
- User ▸ Django views/forms ▸ DB tables ◂ Controller Worker ◂ Drivers (CAN/UART)
- UI writes intent as **ControlJob**, **ControllerCommand**, **ModuleCommand** rows.
- Worker consumes those rows, interacts with hardware (or fakes in MOCK mode), and persists:
  - **ControllerStatus** (heartbeats + health),
  - **TemperatureSnapshot** (flattened per-side temps + |Δ to setpoint|),
  - **EventLog** (CAN frames, warnings, errors, audits),
  - updates to **ControlJob** progress/state.

## Runtime Modes
- **MOCK**: No hardware. Deterministic fakes simulate ACKs, heartbeats, temperature buffers.
- **HW**: Real SocketCAN + UART chain on the RPi.

Selected via `CONTROLLER_MODE=MOCK|HW` in environment. Drivers are dependency-injected.

## Services (in the worker)
- **Action Executor**  
  Consumes `ModuleCommand(status=PENDING)`, expands `ALL` targets, sends device commands, waits for ACKs, marks `DONE/FAILED`, logs to `EventLog`.

- **Job Runner**  
  Enforces one active job, executes modes (SINGLE, INFINITE, FIXED, BY_SAMPLES), handles `PAUSE/RESUME/STOP` via `ControllerCommand`, increments `cycles_completed`, finishes safely.

- **Status Tracker**  
  Consumes device heartbeats → updates `ControllerStatus` with `READY/RUNNING/WARN/ERROR/OFF`. Emits `EventLog` on transitions.

- **Temp Ingest**  
  Periodically pulls temperature buffers, maps to a 36-column grid per side (`E{level}F` & `E{level}O`), computes per-position `|Δ to setpoint|` and mean, stores `TemperatureSnapshot`.

## Persistence (summary)
- **SystemSettings**: parameters incl. cycle config, sensor (ASTEP/ATIME/AGAIN), `temp_poll_rate_s`.
- **ControlJob**, **ControllerCommand**, **ModuleCommand**: intent/queues.
- **ControllerStatus**: one row per physical module (MC/HC).
- **TemperatureSnapshot**: latest temps per side (flattened 36 columns).
- **EventLog**: unified stream (CAN/warnings/errors/system).

## Naming & Addressing
- Movement controllers (MC): `E1 .. E{levels+1}` (extra exit MC).
- Heater controllers (HC): `E{level}{side}{index}`
  - `side ∈ {F, O}`, F has 36 positions, O rendered as 9 pairs (S+L) but flattened to 36 columns.

## Failure Handling
- Command timeouts → mark `FAILED`, log event.
- Stale heartbeat → `WARN` / `ERROR` thresholds.
- Worker restarts are idempotent (re-reads queues/status).
