"""Runs queued jobs, one at a time per process, with a heartbeat so a crash is noticed."""

from __future__ import annotations

import logging
import os
import signal
import socket
import threading
import time

from ..domain.errors import RetryableError, StudioError, WaitError
from ..domain.models import Job, Post
from ..infra import queue
from ..infra.db import write
from .handlers import HANDLERS, on_final_failure
from .scheduler import tick

logger = logging.getLogger(__name__)
TICK_EVERY = 15


def _beat(job: Job, stop: threading.Event) -> None:
    while not stop.wait(queue.LEASE / 4):
        try:
            if not queue.heartbeat(job):
                logger.warning("Lost the lease on job %s", job.id)
                return
        except Exception:
            logger.exception("Heartbeat failed for job %s", job.id)


def _explain(job: Job, reason: str) -> None:
    """Show on the post itself why it is not out yet."""
    if job.kind == "post.publish":
        with write() as s:
            post = s.get(Post, job.payload["post_id"])
            if post:
                post.note = reason


def run_job(job: Job) -> None:
    stop = threading.Event()
    threading.Thread(target=_beat, args=(job, stop), daemon=True).start()
    try:
        HANDLERS[job.kind](job.payload)
    except WaitError as e:
        queue.wait(job, str(e), e.delay)
        _explain(job, str(e))
    except Exception as e:
        expected = isinstance(e, StudioError)
        if not expected:
            logger.exception("Job %s (%s) crashed", job.id, job.kind)
        message = str(e) if expected else f"Unexpected error: {type(e).__name__}: {e}"
        retry = isinstance(e, RetryableError) or not expected
        if queue.fail(job, message, retry):
            on_final_failure(job.kind, job.payload, message)
        else:
            _explain(job, message)
    else:
        queue.finish(job)
    finally:
        stop.set()


def run(lane: str, plan: bool = False) -> None:
    """Work until told to stop. A job in progress is finished first."""
    stopping = threading.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stopping.set())
    name = f"{socket.gethostname()}:{os.getpid()}:{lane}"
    logger.info("Worker %s started", name)
    last = 0.0
    while not stopping.is_set():
        try:
            if plan and time.time() - last > TICK_EVERY:
                last = time.time()
                tick()
            job = queue.claim(lane, name)
            if job is None:
                stopping.wait(1)
                continue
            logger.info("Job %s %s attempt %s", job.id, job.kind, job.attempts)
            run_job(job)
        except Exception:
            logger.exception("Worker loop error")
            stopping.wait(5)
