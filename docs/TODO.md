# file: docs/TODO.md
# TODO – Build Plan

## 0) Bootstrap
- Create folders per REPO_LAYOUT.md
- Add .env.example and copy to .env
- Commit docs (this file + ARCHITECTURE/PROTOCOL/TESTING/RPI_SETUP/CODEX_INSTRUCTIONS)

## 1) Models & Admin (Django)
- Implement models: SystemSettings, ControlJob, ControllerCommand, ModuleCommand, ControllerStatus, TemperatureSnapshot, EventLog
- Register in admin, make migrations, migrate
- Basic view tests render and constraints hold

## 2) Protocol & Fakes
- protocol/frames.py (tokened commands/acks)
- drivers/base.py interfaces (CanBus, UartChain, Clock)
- drivers/fakes.py (auto-ACK, heartbeats, temp buffers)
- Unit tests: encode/decode, fakes timings

## 3) Services (logic)
- action_executor.py – PENDING→(DONE|FAILED)
- job_runner.py – FSM, commands, progress
- status_tracker.py – heartbeats→states
- temp_ingest.py – 36-col mapping, |Δ| mean, cadence
- Service tests green

## 4) Wire to DB
- Replace in-mem queues with ORM polling/updating
- EventLog writes on failures & transitions
- Integration tests w/ MOCK worker

## 5) Worker Process
- controller/workers/main.py loops
- Django management command (optional) or systemd
- Manual end-to-end (MOCK): UI → DB → worker → DB → UI

## 6) Hardware Drivers
- can_socketcan.py (python-can or raw socketcan)
- uart_serial.py per UART chain init
- RPI_SETUP.md steps verified
- -m rpi smoke tests

## 7) Polish
- Retention policy for EventLog/TemperatureSnapshot
- Counters in settings page fed from EventLog
- Docstrings, logging, error messages
