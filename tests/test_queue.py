import threading
import time

from sqlalchemy import update

from studio.domain.models import Job
from studio.infra import queue
from studio.infra.db import read, write


def add(n=1, **kw):
    with write() as s:
        return queue.enqueue(s, "metrics.sync", str(n), {"n": n}, **kw)


def get(job):
    with read() as s:
        return s.get(Job, job.id)


def expire():
    with write() as s:
        s.execute(update(Job).values(lease_until=1))


def test_same_work_is_queued_once():
    assert add() is not None
    assert add() is None


def test_parallel_workers_never_share_a_job():
    for n in range(40):
        add(n)
    claimed, lock = [], threading.Lock()

    def work(name):
        while job := queue.claim("io", name):
            with lock:
                claimed.append(job.id)
            queue.finish(job)

    threads = [threading.Thread(target=work, args=(f"w{i}",)) for i in range(6)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert len(claimed) == len(set(claimed)) == 40


def test_crashed_job_is_recovered_and_old_worker_is_locked_out():
    add()
    first = queue.claim("io", "a")
    expire()
    assert queue.reap() == []
    second = queue.claim("io", "b")
    assert second.id == first.id and second.attempts == 2
    queue.finish(first)
    assert get(second).status == "running"
    assert not queue.heartbeat(first)


def test_job_that_keeps_crashing_is_given_up():
    add(max_attempts=1)
    queue.claim("io", "a")
    expire()
    assert [j.status for j in queue.reap()] == ["failed"]


def test_retry_backs_off_then_stops():
    add(max_attempts=2)
    job = queue.claim("io", "a")
    assert queue.fail(job, "x", retry=True) is False
    assert get(job).run_at > time.time() + 5
    with write() as s:
        s.execute(update(Job).values(run_at=0))
    assert queue.fail(queue.claim("io", "a"), "x", retry=True) is True


def test_waiting_does_not_use_up_attempts():
    add()
    job = queue.claim("io", "a")
    queue.wait(job, "processing", 0)
    assert get(job).attempts == 0
