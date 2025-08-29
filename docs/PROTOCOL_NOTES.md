# file: docs/PROTOCOL_NOTES.md
# Protocol Notes

## Addressing
- **MC** (movement): `E1 .. E{levels+1}` (extra exit MC).
- **HC** (heater): `E{level}{side}{index}`, `side ∈ {F,O}`.
  - F side: 36 positions (columns 0..35).
  - O side: 9 pairs (Small + Large). Large spans 3 columns. Flatten to 36 columns for UI.

## Frame Types (CAN)
- `CMD{token, dst, op, params}` – worker → device
- `ACK{token, ok, err?, msg?}` – device → worker (mandatory within T_ack)
- `STATUS{src, state, msg?}` – periodic heartbeat
- `TEMP_BUF{src, chunk_idx, temps}` – segments for temperature buffer

Timing:
- `T_ack` ≤ 200 ms (configurable).
- Heartbeat period `T_hb` ≈ 1–2 s.
- Retry/backoff for transient misses.

## UART Chain (Init)
(Replace with your exact steps.)
1. Board discovery over the daisy-chain.
2. Address assignment or UID recognition.
3. Firmware/version exchange.
4. Sideband config before CAN starts.

## Tokens & Idempotency
- Every command gets a UUID token.
- Devices include the same token in ACK/NACK.
- Worker deduplicates on token; safe on retry.

## Errors & Levels
- Device-reported (ACK.ok=false) → EventLog(level=ERROR).
- Heartbeat stale thresholds:
  - WARN if no hb in 3×T_hb.
  - ERROR if no hb in 10×T_hb.

## Temperature Mapping
- F: 36 sensor slots → columns 0..35.
- O: each (S,L) pair → 1+3 columns to equalize total width.
- Store in TemperatureSnapshot.deltas[36] and optional raw temps, with a setpoint.

## Safety
- STOP sequence cools/disables in defined order.
- BY_SAMPLES mode will use movement occupancy once available.
