"""Redis/RQ job queue (queue name from RQ_QUEUE, default "analysis")."""

from datetime import timedelta

from flask import current_app
from redis import Redis
from rq import Queue

from .extensions import db
from .models import Analysis, JobStatus, utcnow

STALE_MESSAGE = "The analysis took longer than 5 minutes and was stopped. Please try again."
LOST_MESSAGE = "The analysis could not be started. Please try again."


def get_queue() -> Queue:
    cfg = current_app.config
    return Queue(cfg["RQ_QUEUE"], connection=Redis.from_url(cfg["REDIS_URL"]))


def enqueue(analysis: Analysis) -> str:
    """Put the analysis on the queue; returns the RQ job id. Caller commits."""
    job = get_queue().enqueue(
        "app.pipeline.run.run_analysis",
        str(analysis.id),
        job_timeout=current_app.config["JOB_TIMEOUT_S"],  # REL-7
        result_ttl=3600,
        failure_ttl=7 * 24 * 3600,
    )
    analysis.job_id = job.id
    return job.id


def expire_stale_jobs(user_id: int | None = None) -> int:
    """REL-7 / REL-9: jobs stuck in Processing for > 5 min (worker crashed, server restarted) or
    lost in the queue are set to Failed. Runs whenever job status is read, so users see it within
    one poll. Returns the number of jobs changed."""
    cfg, now = current_app.config, utcnow()
    grace = timedelta(seconds=15)  # let the worker's own timeout handler win first
    q = Analysis.query
    if user_id is not None:
        q = q.filter(Analysis.user_id == user_id)
    stuck = q.filter(
        db.or_(
            db.and_(Analysis.status == JobStatus.PROCESSING,
                    Analysis.started_at < now - timedelta(seconds=cfg["JOB_TIMEOUT_S"]) - grace),
            db.and_(Analysis.status == JobStatus.QUEUED,
                    Analysis.created_at < now - timedelta(seconds=cfg["QUEUED_TIMEOUT_S"])),
        )
    ).all()  # fmt: skip
    for a in stuck:
        a.error_message = STALE_MESSAGE if a.status == JobStatus.PROCESSING else LOST_MESSAGE
        a.status, a.completed_at = JobStatus.FAILED, now
    if stuck:
        db.session.commit()
    return len(stuck)
