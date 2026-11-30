"""Private resume credentials for seats (ADR 0001).

A credential is a random 256-bit token handed to the client that claimed a seat. Only its
SHA-256 digest is kept, and lookups compare digests in constant time. Credentials are never
part of game state, domain events, or snapshots; durable storage of the digests waits for P14.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets

CREDENTIAL_BYTES = 32


def _digest(credential: str) -> bytes:
    return hashlib.sha256(credential.encode("utf-8")).digest()


class SeatCredentials:
    def __init__(self) -> None:
        self._digests: dict[str, bytes] = {}

    def issue(self, seat_id: str) -> str:
        if seat_id in self._digests:
            raise ValueError(f"{seat_id} already has a resume credential.")
        credential = secrets.token_urlsafe(CREDENTIAL_BYTES)
        self._digests[seat_id] = _digest(credential)
        return credential

    def seat_for(self, credential: str) -> str | None:
        """The seat this credential resumes, or None. Checks every seat, whatever matches."""
        digest = _digest(credential)
        match: str | None = None
        for seat_id, stored in self._digests.items():
            if hmac.compare_digest(stored, digest):
                match = seat_id
        return match

    def __repr__(self) -> str:
        return f"SeatCredentials(seats={sorted(self._digests)})"
