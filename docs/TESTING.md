# file: docs/TESTING.md
# Testing Strategy

## Stack
- pytest, pytest-django
- factory_boy, faker
- Optional: pytest-asyncio
- Coverage:
    pytest --cov=controller --cov=home --cov-report=term-missing

## Markers
- @pytest.mark.mock – default tests with fakes (no hardware).
- @pytest.mark.rpi – hardware smoke tests on the Pi.
- @pytest.mark.service / @pytest.mark.view – optional categorization.

## Layers
1. Unit
   - protocol/frames: encode/decode, token propagation.
   - Math: exposure/ADC, temperature |Δ| and mean.
   - protocol/addressing: index↔column mapping for F/O.
2. Service
   - action_executor: PENDING→DONE on ACK; timeout→FAILED; EventLog.
   - job_runner: FSM paths for SINGLE/INFINITE/FIXED/BY_SAMPLES; PAUSE/RESUME/STOP.
   - status_tracker: stale hb → WARN/ERROR; transition events.
   - temp_ingest: poll cadence, 36-col flatten, |Δ| mean.
3. View/Endpoint
   - Control: start/pause/resume/stop flows; single-active guard.
   - Module actions: ALL expansion, ack polling endpoint.
   - Status page renders with empty + sample data.
4. Integration (mock)
   - Spin worker with drivers.fakes; click through UI → observe DB + UI updates.
5. Hardware Smoke (-m rpi)
   - Send one command; receive ACK.
   - Receive heartbeats and update ControllerStatus.

## How to Run
    pytest -q
    pytest -m mock -q
    pytest -m "not rpi" -q
    pytest -m rpi -q   # on Raspberry Pi only

## Fixtures & Factories
- tests/factories.py: factories for ControlJob, ModuleCommand, ControllerStatus, TemperatureSnapshot, EventLog, SystemSettings.
- conftest.py: DB setup, fake drivers, settings overrides (e.g., CONTROLLER_MODE=MOCK).

## CI Hints
- Run mock tests on every push.
- Run rpi tests manually or on a self-hosted runner.
