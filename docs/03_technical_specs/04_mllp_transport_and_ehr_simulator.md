# MLLP Transport & Hospital EHR Simulator (Week 2 Deliverable)

Implemented in [app/mllp/](../../app/mllp/) and [simulators/ehr_sender.py](../../simulators/ehr_sender.py), with unit and integration tests in [test_mllp_framing.py](../../tests/test_mllp_framing.py) and [test_mllp_server_and_simulator.py](../../tests/test_mllp_server_and_simulator.py).

## 1. MLLP Framing Specification (`app/mllp/framing.py`)

HL7 v2 messages transmitted over TCP use **Minimal Lower Layer Protocol (MLLP)** envelopes:

```text
0x0B (SB)  +  <UTF-8 HL7 payload with 0x0D segment separators>  +  0x1C (EB)  +  0x0D (CR)
```

### Key Safeguards
- **Line-Ending Normalization (`normalize_hl7_payload`):** Sample files stored on disk use LF (`\n`) for readability. Before transmitting over TCP, `encode_mllp_frame` converts `\r\n` and `\n` to `\r` (`0x0D`) and terminates the payload with a single `\r`.
- **Incremental TCP Stream Decoding (`MLLPFrameDecoder` & `MLLPConnectionReader`):** Handles back-to-back frames arriving inside a single TCP packet as well as single frames split arbitrarily across network reads (including splitting between `0x1C` and `0x0D`).
- **Frame Validation & Safety Limits:**
  - Enforces a configurable `max_frame_bytes` limit (`1_048_576` bytes by default via `Settings.mllp_max_frame_bytes`) to prevent unbounded memory growth.
  - Rejects unexpected bytes before `0x0B`, nested `0x0B` inside an open frame, `0x1C` not followed by `0x0D`, empty frames, and truncated frames at EOF by raising `MLLPFramingError`.
  - Decodes payloads with UTF-8 `errors="replace"` so malformed byte sequences never crash the listener.

## 2. Async MLLP Server & Client (`app/mllp/server.py`, `app/mllp/client.py`)

```mermaid
sequenceDiagram
    participant EHR as EHR Simulator (MLLPClient)
    participant Srv as MLLPServer (TCP :2575)
    participant Hdl as MessageHandler (Week 2 Transport / Week 3 ADT)

    EHR->>Srv: 0x0B + ADT^A01 (CR-delimited) + 0x1C 0x0D
    Srv->>Srv: MLLPConnectionReader decodes frame
    Srv->>Hdl: handler(raw_message, peer)
    Hdl-->>Srv: ACK^A01 (MSA|AA|MSG001|...)
    Srv-->>EHR: 0x0B + ACK^A01 + 0x1C 0x0D
```

- **Concurrent Connections & Persistent Sockets:** `MLLPServer` uses `asyncio.start_server` (`Settings.mllp_host:mllp_port`, default `0.0.0.0:2575`) and processes multiple sequential messages on a single persistent TCP socket until EOF or `mllp_read_timeout` (`30.0s` default).
- **Pluggable Handler Hook:** Accepts any sync or async `MessageHandler(raw_message, peer) -> str | None` callback so Week 3 (`app/v2/` parser + `app/handlers/` ADT persistence) plugs directly in without modifying the transport layer.
- **Transport Error Isolation:**
  - Framing violations (`MLLPFramingError`) return a framed `AR` reply (`ERR|||100^^HL70357|E`) and close only that peer connection.
  - Unhandled exceptions inside a message handler return an `AE` reply (`ERR|||207^^HL70357|E`) so healthy concurrent clients continue uninterrupted.
- **Graceful Shutdown:** `MLLPServer.stop()` closes the listening socket, closes active client writers, and awaits/cancels active client tasks cleanly.
- **Reusable Client (`MLLPClient` / `send_mllp_message`):** Supports both persistent connection streaming and single-message send/receive with socket timeouts.

## 3. Hospital EHR Simulator & CLI (`simulators/ehr_sender.py`, `app/cli.py`)

- **CLI Commands:**
  - `hl7-gateway mllp-serve [--host HOST] [--port PORT]` — Starts the async MLLP listener with structured logging (logging control IDs and event codes only, never patient names).
  - `hl7-gateway ehr-simulate [--host HOST] [--port PORT] [--category adt|valid|invalid|all] [--file PATH] [--per-message] [--delay SEC]` — Transmits synthetic HL7 fixtures from [samples/manifest.json](../../samples/manifest.json) and prints `ACK` codes and round-trip latency.
  - `python -m simulators.ehr_sender` — Standalone CLI module with `--repeat` support for batch testing.

## 4. Week 2 Verification Summary

- `pytest -v`: **26 tests passed** covering MLLP framing edge cases, split-chunk delivery, persistent vs. per-message batching, 10 concurrent TCP clients, framing-error isolation, idle read timeouts, and CLI commands.
- `ruff check .`: **All checks passed**.
- Local two-process loopback test (`hl7-gateway mllp-serve` + `hl7-gateway ehr-simulate --category adt`): All 4 synthetic ADT samples (`MSG001`–`MSG004`) acknowledged (`AA`) in `0.60 ms`–`1.25 ms`.
