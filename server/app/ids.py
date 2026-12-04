"""UUID version 7 (RFC 9562): time-ordered, so new rows land at the end of primary-key indexes.

Python 3.12 has no uuid.uuid7() and PostgreSQL 16 has no uuidv7(), so ids are made here.
"""

import secrets
import time
import uuid


def uuid7() -> uuid.UUID:
    unix_ms = time.time_ns() // 1_000_000
    raw = bytearray(unix_ms.to_bytes(6, "big") + secrets.token_bytes(10))
    raw[6] = (raw[6] & 0x0F) | 0x70  # version 7
    raw[8] = (raw[8] & 0x3F) | 0x80  # RFC 9562 variant
    return uuid.UUID(bytes=bytes(raw))
