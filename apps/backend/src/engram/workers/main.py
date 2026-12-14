"""Idle foundation worker: validates config but does not claim or process jobs."""

import argparse
import signal
from threading import Event

from engram.core.config import Settings


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Validate config and exit")
    args = parser.parse_args()
    Settings.from_environment()
    if args.check:
        print("Status: configuration valid; job processing is not implemented.")
        return
    stopping = Event()

    def stop(_signum: int, _frame: object) -> None:
        stopping.set()

    for name in (signal.SIGINT, signal.SIGTERM):
        signal.signal(name, stop)
    print("Worker started idle; no queue polling or cloud calls.", flush=True)
    stopping.wait()
    print("Worker stopped.", flush=True)


if __name__ == "__main__":
    main()
