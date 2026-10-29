"""
Job Manager for background task processing
Handles job queue, state management, and progress tracking
"""

import threading
import uuid
import asyncio
from enum import Enum
from typing import Dict, Callable, Any, Optional
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from concurrent.futures import ThreadPoolExecutor
from core.logger import logger
from config.settings import settings


class JobStatus(Enum):
    """Job status enumeration"""
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class JobProgress:
    """Job progress information"""
    current: int = 0
    total: int = 0
    message: str = ""
    percentage: float = 0.0
    
    def update(self, current: int, total: int, message: str = ""):
        """Update progress"""
        self.current = current
        self.total = total
        self.message = message
        self.percentage = (current / total * 100) if total > 0 else 0


@dataclass
class Job:
    """Represents a background job"""
    id: str
    name: str
    #: Session that started this job. Jobs are listed per owner so one person's
    #: reports are not visible or downloadable by everyone sharing the process.
    owner: Optional[str] = None
    #: The feature that started it. Every page listed every job its owner had,
    #: so a page showed another page's work and read its result as its own
    #: shape: a report list rendering a run of certificates asked a list of
    #: filed names for its filename and stopped the page loading.
    kind: str = ''
    status: JobStatus = JobStatus.QUEUED
    progress: JobProgress = field(default_factory=JobProgress)
    result: Any = None
    error: Optional[str] = None
    #: What the job found, for showing afterwards. Counts the work already
    #: computes and used to only write to the log, so finishing a report told
    #: you a file exists but nothing about what went into it.
    summary: Dict[str, Any] = field(default_factory=dict)
    #: Whatever the feature that started this job needs to offer a follow up
    #: action on it. A run of certificates keeps the rows it generated from
    #: here, so filing them in Merit afterwards does not mean reading back out
    #: of the documents what was known before they were written.
    payload: Dict[str, Any] = field(default_factory=dict)
    #: Named distributions, e.g. how many joints came back at each condition
    #: grade. Ordered: the page draws them in the order they were added.
    breakdowns: Dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=datetime.now)
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None

    def record(self, key: str, value: Any):
        """Note a single figure worth telling the user when this finishes."""
        self.summary[key] = value

    def breakdown(self, name: str, bands: Any):
        """
        Note a distribution under `name`.

        Deliberately untyped here: what a band means belongs to whichever
        feature produced it, and this class carries results for all of them.
        """
        self.breakdowns[name] = bands

    def to_dict(self) -> Dict:
        """Convert job to dictionary"""
        return {
            'id': self.id,
            'name': self.name,
            'status': self.status.value,
            'progress': {
                'current': self.progress.current,
                'total': self.progress.total,
                'message': self.progress.message,
                'percentage': self.progress.percentage
            },
            'error': self.error,
            'created_at': self.created_at.isoformat(),
            'started_at': self.started_at.isoformat() if self.started_at else None,
            'completed_at': self.completed_at.isoformat() if self.completed_at else None
        }


class JobManager:
    """Manages background jobs and task execution"""
    
    def __init__(self, max_workers: int = None):
        self.jobs: Dict[str, Job] = {}
        # Held for every change to `jobs` and every read of more than one
        # job. The housekeeping sweep removes old jobs from a worker thread
        # (asyncio.to_thread) while the pages' timers walk the same dict on
        # the event loop, and a dict that changes size while it is iterated
        # raises -- "dictionary changed size during iteration", in the middle
        # of drawing somebody's list of reports. Readers take a copy under
        # the lock and walk that.
        self._lock = threading.RLock()
        self.executor = ThreadPoolExecutor(
            max_workers=max_workers or settings.MAX_CONCURRENT_JOBS
        )
        self._cleanup_task: Optional[asyncio.Task] = None
        logger.info(f"JobManager initialized with {self.executor._max_workers} workers")
    
    def create_job(self, name: str, owner: Optional[str] = None,
                   kind: str = '') -> Job:
        """
        Create a new job

        Args:
            name: Job name
            owner: Session id of whoever started it, used to scope listings
            kind: The feature it belongs to, used to scope them further

        Returns:
            Created job instance
        """
        job = Job(
            id=str(uuid.uuid4()),
            name=name,
            owner=owner,
            kind=kind,
        )
        with self._lock:
            self.jobs[job.id] = job
        logger.info(f"Created job: {job.id} - {name}")
        return job
    
    async def submit_job(self, job: Job, func: Callable, *args, **kwargs) -> str:
        """
        Submit a job for execution
        
        Args:
            job: Job instance
            func: Function to execute
            *args: Function arguments
            **kwargs: Function keyword arguments
        
        Returns:
            Job ID
        """
        loop = asyncio.get_event_loop()
        
        def wrapped_func():
            """Wrapper to handle job execution and state updates"""
            try:
                job.status = JobStatus.RUNNING
                job.started_at = datetime.now()
                logger.info(f"Starting job: {job.id} - {job.name}")
                
                # Execute the function
                result = func(job, *args, **kwargs)

                # Cancelling only marks the job: the worker runs on until it
                # looks. Overwriting CANCELLED with COMPLETED here would hand
                # back a result somebody asked not to have, and say it finished.
                if job.status == JobStatus.CANCELLED:
                    logger.info(f"Job stopped after cancel: {job.id} - {job.name}")
                    return None

                # Mark as completed
                job.result = result
                job.status = JobStatus.COMPLETED
                job.completed_at = datetime.now()
                logger.info(f"Completed job: {job.id} - {job.name}")

                return result

            except Exception as e:
                # A worker that noticed it was cancelled and stopped by raising
                # was cancelled, not failed.
                if job.status == JobStatus.CANCELLED:
                    logger.info(f"Job stopped after cancel: {job.id} - {job.name}")
                    return None
                job.status = JobStatus.FAILED
                job.error = str(e)
                job.completed_at = datetime.now()
                logger.error(f"Job failed: {job.id} - {job.name}: {str(e)}")
                raise
        
        # Submit to executor
        future = loop.run_in_executor(self.executor, wrapped_func)
        
        return job.id
    
    def get_job(self, job_id: str) -> Optional[Job]:
        """Get job by ID"""
        with self._lock:
            return self.jobs.get(job_id)

    def _snapshot(self) -> list[Job]:
        """Every job, as a list nobody else is changing."""
        with self._lock:
            return list(self.jobs.values())

    def get_all_jobs(self) -> list[Job]:
        """Every job in the process. For diagnostics -- not for the UI."""
        return self._snapshot()

    def get_jobs_for(self, owner: Optional[str],
                     kind: Optional[str] = None) -> list[Job]:
        """
        Jobs started by one session, and optionally by one feature.

        The reports list used to render get_all_jobs(), so everyone sharing the
        process saw -- and could download -- everyone else's reports. An unset
        owner matches nothing rather than everything, so a job that forgets to
        claim one stays private instead of becoming visible to all.

        `kind` narrows it the same way and for the same reason. Owner alone is
        the person, not the page, so every page listed everything that person
        had run anywhere in the app. A job with no kind matches only a caller
        that asks for none.
        """
        if owner is None:
            return []
        return [job for job in self._snapshot()
                if job.owner == owner and (kind is None or job.kind == kind)]
    
    def get_active_jobs(self) -> list[Job]:
        """Get all active (queued or running) jobs"""
        return [
            job for job in self._snapshot()
            if job.status in [JobStatus.QUEUED, JobStatus.RUNNING]
        ]
    
    def cancel_job(self, job_id: str) -> bool:
        """
        Cancel a job
        
        Args:
            job_id: Job ID
        
        Returns:
            True if cancelled, False otherwise
        """
        job = self.get_job(job_id)
        if job and job.status in [JobStatus.QUEUED, JobStatus.RUNNING]:
            job.status = JobStatus.CANCELLED
            job.completed_at = datetime.now()
            logger.info(f"Cancelled job: {job_id}")
            return True
        return False
    
    def cleanup_old_jobs(self, hours: int = None) -> int:
        """
        Remove completed jobs older than specified hours
        
        Args:
            hours: Hours threshold (default from settings)

        Returns:
            How many were removed. Counted here, under the lock, rather than
            by the caller comparing lengths either side, which a job created
            in between would throw out.
        """
        hours = hours or settings.JOB_CLEANUP_HOURS
        cutoff = datetime.now() - timedelta(hours=hours)

        with self._lock:
            to_remove = [
                job_id for job_id, job in self.jobs.items()
                if job.status in [JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.CANCELLED]
                and job.completed_at and job.completed_at < cutoff
            ]
            for job_id in to_remove:
                del self.jobs[job_id]

        if to_remove:
            logger.info(f"Cleaned up {len(to_remove)} old jobs")
        return len(to_remove)
    
    async def start_cleanup_task(self):
        """Start periodic cleanup task"""
        async def cleanup_loop():
            while True:
                await asyncio.sleep(3600)  # Run every hour
                self.cleanup_old_jobs()
        
        self._cleanup_task = asyncio.create_task(cleanup_loop())
        logger.info("Started job cleanup task")
    
    def shutdown(self):
        """Shutdown the job manager"""
        if self._cleanup_task:
            self._cleanup_task.cancel()
        
        self.executor.shutdown(wait=True)
        logger.info("JobManager shut down")


# Global job manager instance
job_manager = JobManager()
