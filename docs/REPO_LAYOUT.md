controller/
  __init__.py
  settings.py            # picks MOCK/HW from env, polling rates
  workers/
    main.py              # single entry to run all loops (or separate processes)
  services/
    job_runner.py
    action_executor.py
    status_tracker.py
    temp_ingest.py
  drivers/
    base.py              # abstract interfaces
    fakes.py             # FakeCanBus, FakeUartChain, FakeClock
    can_socketcan.py     # real CAN
    uart_serial.py       # real UART chain
  protocol/
    frames.py            # encode/decode can/uart frames, CRC etc.
    addressing.py        # IDs for MC/HC modules
  util/
    time.py              # monotonic, sleep, jitter backoff
    logging.py

home/                     # your Django app
  models.py               # add models listed below
  actions.py              # MODULE_ACTIONS
  services/
    system_stats.py       # already present
tests/
  conftest.py
  factories.py
  unit/
  service/
  integration/
docs/
  ARCHITECTURE.md
  TODO.md
  TESTING.md
  REPO_LAYOUT.md
  RPI_SETUP.md
  PROTOCOL_NOTES.md
.env.example
