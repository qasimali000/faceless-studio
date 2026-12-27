"""Command line: `studio up` runs everything; `web` and `worker` run the parts separately."""

from __future__ import annotations

import argparse
import logging
import signal
import socket
import subprocess
import sys
import time

from .infra import crypto, db
from .infra.settings import get_settings


def _web() -> None:
    import uvicorn

    uvicorn.run("studio.web.app:create_app", factory=True, host="127.0.0.1", port=get_settings().port,
                log_level="warning")  # fmt: skip


def _up() -> None:
    """Start the web server and workers, and restart any that die."""
    settings = get_settings()
    commands = [["web"]]
    commands += [["worker", "--lane", "cpu"]] * settings.cpu_workers
    commands += [["worker", "--lane", "io", *(["--plan"] if i == 0 else [])] for i in range(settings.io_workers)]
    stopping = False

    def stop(*_):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)

    def start(args: list[str]) -> subprocess.Popen:
        # own session, so Ctrl-C reaches only us and jobs in progress can finish
        return subprocess.Popen([sys.executable, "-m", "studio.cli", *args], start_new_session=True)

    running = [(args, start(args)) for args in commands]
    print("Starting...", flush=True)
    for _ in range(120):
        with socket.socket() as probe:
            if stopping or probe.connect_ex(("127.0.0.1", settings.port)) == 0:
                break
        time.sleep(0.5)
    if not stopping:
        print(f"Studio is running at {settings.base_url}  (Ctrl-C to stop)", flush=True)
    while not stopping:
        time.sleep(1)
        for i, (args, process) in enumerate(running):
            if process.poll() is not None and not stopping:
                logging.error("'%s' stopped (code %s), restarting", " ".join(args), process.returncode)
                time.sleep(2)
                running[i] = (args, start(args))
    print("Stopping...", flush=True)
    for _, process in running:
        process.terminate()
    deadline = time.time() + 20
    for _, process in running:
        try:
            process.wait(max(deadline - time.time(), 0.1))
        except subprocess.TimeoutExpired:
            process.kill()  # the job's lease expires and it is picked up on the next start


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # its request logs would include tokens in URLs
    parser = argparse.ArgumentParser(prog="studio")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("up", help="run the dashboard and workers")
    sub.add_parser("web", help="run only the dashboard")
    worker = sub.add_parser("worker", help="run one worker")
    worker.add_argument("--lane", choices=("cpu", "io"), required=True)
    worker.add_argument("--plan", action="store_true", help="also run the scheduler")
    args = parser.parse_args()
    crypto.seal({})  # create the key and tables before several processes start
    with db.read():
        pass
    if args.command == "up":
        _up()
    elif args.command == "web":
        _web()
    else:
        from .pipeline.worker import run

        run(args.lane, args.plan)


if __name__ == "__main__":
    main()
