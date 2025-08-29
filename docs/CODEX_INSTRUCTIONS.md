# file: docs/CODEX_INSTRUCTIONS.md
# Guidance for AI Coding Assistant (VS Code “Codex”)

## Context
- Read: docs/ARCHITECTURE.md, docs/PROTOCOL_NOTES.md, docs/TESTING.md.
- Only modify files explicitly mentioned in the prompt.
- Prefer small, composable functions with docstrings and type hints.

## Conventions
- Services are pure where possible; isolate DB I/O.
- Use dependency injection for drivers (choose MOCK/HW by env).
- Raise precise exceptions; log via controller.util.logging.

## How to Ask

Good prompt:
Open controller/drivers/base.py and docs/PROTOCOL_NOTES.md.
Implement controller/drivers/fakes.py with a FakeCanBus that auto-ACKs in 50–150ms and emits heartbeats every 1s.
Create tests in tests/unit/test_fakes.py.

Bad prompt:
Build the whole worker.

## PR Quality Bar
- New code must have tests (unit/service) and pass pytest -q.
- Keep functions under ~50 lines where possible.
- Avoid circular imports; put shared types in protocol/ or util/.

## Don’ts
- Don’t edit templates without explicit instruction.
- Don’t hardcode environment-specific paths; use env vars.
- Don’t add heavy dependencies without justification.
