core/
  __init__.py
  asgi.py
  forms.py
  settings.py
  urls.py
  wsgi.py

controller/
  __init__.py
  settings.py            # picks MOCK/HW from env, polling rates
  workers/
    __init__.py
    main.py              # single entry to run all loops (or separate processes)
  services/
    __init__.py
    job_runner.py
    action_executor.py
    status_tracker.py
    temp_ingest.py
  drivers/
    __init__.py
    base.py              # abstract interfaces
    fakes.py             # FakeCanBus, FakeUartChain, FakeClock
    can_socketcan.py     # real CAN
    uart_serial.py       # real UART chain
  protocol/
    __init__.py
    frames.py            # encode/decode can/uart frames, CRC etc.
    addressing.py        # IDs for MC/HC modules
  util/
    __init__.py
    time.py              # monotonic, sleep, jitter backoff
    logging.py

home/                     # your Django app
  actions.py              # MODULE_ACTIONS
  models.py               # add models listed below
  services/
    system_stats.py       # already present

tests/
  __init__.py
  conftest.py
  factories.py
  unit/
    __init__.py
  service/
    __init__.py
  integration/
    __init__.py

docs/
  ARCHITECTURE.md
  PROTOCOL_NOTES.md
  REPO_LAYOUT.md
  RPI_SETUP.md
  TESTING.md
  TODO.md

.env.example
