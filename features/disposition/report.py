"""
The seam between "generate a report" and "which report".

The Transocean format (cvd.py) and HMH are two implementations of one
pipeline: search inspections, filter them, fetch details, look up riser data,
write a workbook. They are divergent rather than duplicated -- each reads,
filters and lays out its workbook its own way -- and what they share is small
and below them: the run's figures (statistics.ReportStatistics) and the
reading of inspection details (reading.py), both of which each path imports.
But they are the same shape, and the page
had to know which one it was talking to in order to call it, because their
entry points took different names for the same things.

Two implementations is what makes this a real seam rather than a speculative
one. The page now picks an implementation and calls one method on it.

Deliberately a thin interface over untouched implementations. The bodies behind
it produce documents that go to clients, so this change moved no report logic;
it only gave both paths the same front door. They have a baseline now --
tests/test_disposition_golden.py compares every cell of both workbooks.
"""

from typing import Protocol, runtime_checkable

from core.job_manager import Job
from features.disposition.request import ReportRequest


@runtime_checkable
class Report(Protocol):
    """A report the app can generate."""

    #: Shown in the UI and used to pick this report.
    name: str

    #: Distinguishes this report's output files, e.g. "HMH_Disposition".
    label: str

    def run(self, job: Job, request: ReportRequest, output_stem: str) -> str:
        """
        Generate the report and return the path written.

        Runs on a worker thread: it must not touch the request context, and it
        reports progress through `job`.

        `output_stem` is supplied by the caller rather than derived here,
        because naming needs the site roster and the roster is only readable
        from a request context. Uniqueness is handled at write time by
        core.files.reserve_unique_path, so this need not be unique.
        """
        ...
