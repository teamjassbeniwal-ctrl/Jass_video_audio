import asyncio
import logging
from typing import Optional

log = logging.getLogger(__name__)


class JobCancelled(Exception):
    """Raised when the user cancels an active job."""


class Job:
    def __init__(self, job_id: str, user_id: int):
        self.job_id = job_id
        self.user_id = user_id
        self.cancel_event = asyncio.Event()
        self.proc: Optional[asyncio.subprocess.Process] = None

    def cancel(self) -> None:
        self.cancel_event.set()
        if self.proc and self.proc.returncode is None:
            try:
                self.proc.kill()
            except Exception:
                pass


class JobManager:
    def __init__(self):
        self._jobs: dict[str, Job] = {}

    def create(self, job_id: str, user_id: int) -> Job:
        job = Job(job_id, user_id)
        self._jobs[job_id] = job
        return job

    def get(self, job_id: str) -> Optional[Job]:
        return self._jobs.get(job_id)

    def cancel(self, job_id: str) -> bool:
        job = self._jobs.get(job_id)
        if not job:
            return False
        job.cancel()
        return True

    def remove(self, job_id: str) -> None:
        self._jobs.pop(job_id, None)


job_manager = JobManager()
