"""Durable job queue on top of the database."""

from __future__ import annotations

import random
import time

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from ..domain.models import Job
from .db import write

LEASE = 90.0
LANES = {
    "ideas.generate": "io",
    "video.script": "io",
    "video.produce": "cpu",
    "video.check": "io",
    "alert.send": "io",
    "source.analyse": "cpu",
    "post.publish": "io",
    "metrics.sync": "io",
}


def enqueue(
    s: Session, kind: str, dedupe: str, payload: dict, run_at: float | None = None, max_attempts: int = 4
) -> Job | None:
    """Add a job unless an identical one is already waiting or running."""
    key = f"{kind}:{dedupe}"
    if s.scalar(select(Job.id).where(Job.dedupe == key, Job.status.in_(("queued", "running")))):
        return None
    job = Job(
        kind=kind,
        lane=LANES[kind],
        payload=payload,
        dedupe=key,
        run_at=run_at or time.time(),
        max_attempts=max_attempts,
    )
    s.add(job)
    s.flush()
    return job


def claim(lane: str, worker: str) -> Job | None:
    now = time.time()
    with write() as s:
        candidate = (
            select(Job.id)
            .where(Job.status == "queued", Job.lane == lane, Job.run_at <= now)
            .order_by(Job.run_at, Job.id)
            .limit(1)
            .with_for_update(skip_locked=True)
            .scalar_subquery()
        )
        return s.scalar(
            update(Job)
            .where(Job.id == candidate)
            .values(status="running", worker=worker, lease_until=now + LEASE, attempts=Job.attempts + 1)
            .returning(Job)
        )


def _owned(job: Job):
    # attempts acts as a fencing token: a worker that lost its lease cannot touch the new run
    return (Job.id == job.id, Job.status == "running", Job.worker == job.worker, Job.attempts == job.attempts)


def heartbeat(job: Job) -> bool:
    with write() as s:
        result = s.execute(update(Job).where(*_owned(job)).values(lease_until=time.time() + LEASE))
        return result.rowcount == 1


def finish(job: Job) -> None:
    with write() as s:
        s.execute(update(Job).where(*_owned(job)).values(status="done", finished_at=time.time(), error=""))


def wait(job: Job, message: str, delay: float) -> None:
    """Put a job back without using up an attempt."""
    with write() as s:
        s.execute(
            update(Job)
            .where(*_owned(job))
            .values(status="queued", run_at=time.time() + delay, attempts=Job.attempts - 1, error=message)
        )


def fail(job: Job, message: str, retry: bool) -> bool:
    """Record a failure. Returns True when the job will not run again."""
    final = not retry or job.attempts >= job.max_attempts
    values = {"status": "failed", "finished_at": time.time()}
    if not final:
        backoff = min(15 * 4 ** (job.attempts - 1), 3600) * random.uniform(0.8, 1.2)
        values = {"status": "queued", "run_at": time.time() + backoff}
    with write() as s:
        s.execute(update(Job).where(*_owned(job)).values(error=message[:2000], **values))
    return final


def reap() -> list[Job]:
    """Recover jobs whose worker died. Returns those that are out of attempts."""
    now = time.time()
    with write() as s:
        stale = s.scalars(
            select(Job).where(Job.status == "running", or_(Job.lease_until < now, Job.lease_until.is_(None)))
        ).all()
        dead = []
        for job in stale:
            job.error = "The worker stopped while running this."
            if job.attempts >= job.max_attempts:
                job.status, job.finished_at = "failed", now
                dead.append(job)
            else:
                job.status, job.run_at = "queued", now
        return dead
