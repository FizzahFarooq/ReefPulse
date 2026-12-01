"""Run the analysis worker natively on Windows (development only).

RQ's normal worker forks a process per job, which Windows cannot do. This one runs jobs in the
same process (SimpleWorker) and uses a timer instead of Unix signals for the 5-minute job
timeout (REL-7). In Docker / production use the normal worker:  rq worker analysis

    cd backend
    venv/Scripts/python scripts/dev_worker.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from redis import Redis  # noqa: E402
from rq import Queue, SimpleWorker  # noqa: E402
from rq.timeouts import TimerDeathPenalty  # noqa: E402

from app import create_app  # noqa: E402
from app.jobs import expire_stale_jobs  # noqa: E402


class WindowsWorker(SimpleWorker):
    death_penalty_class = TimerDeathPenalty


def main():
    app = create_app()
    with app.app_context():
        changed = expire_stale_jobs()  # REL-9: jobs interrupted by the last shutdown -> Failed
    if changed:
        print(f"marked {changed} interrupted job(s) as failed")
    redis = Redis.from_url(app.config["REDIS_URL"])
    queue = Queue(app.config["RQ_QUEUE"], connection=redis)
    print(f"worker listening on queue '{queue.name}' (Ctrl+C to stop)")
    WindowsWorker([queue], connection=redis).work()


if __name__ == "__main__":
    main()
