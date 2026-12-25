"""Every limit the audit obeys, in one place. They are printed in each report."""

from __future__ import annotations

from dataclasses import dataclass

KB = 1000
MB = 1000 * KB


@dataclass(frozen=True)
class Limits:
    request_timeout_s: float = 10.0
    audit_deadline_s: float = 30.0
    max_bytes: int = 12 * MB
    max_requests: int = 60  # redirects count too
    max_response_bytes: int = 4 * MB
    sample_windows: int = 10
    window_rows: int = 100
    concurrency: int = 4
    # Rows are read straight from Parquet when that costs no more than this.
    direct_bytes: int = 5 * MB
    # The row API blocks an address that asks too fast, so all audits share one pace.
    row_calls_per_minute: int = 30
    cooldown_s: float = 4.0
    queue_s: float = 12.0
    footer_files: int = 3
    footer_tail_bytes: int = 64 * KB
    max_footer_bytes: int = 2 * MB

    @property
    def max_sample_rows(self) -> int:
        return self.sample_windows * self.window_rows


DEFAULT_LIMITS = Limits()
