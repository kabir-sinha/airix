"""
scheduler.py
Runs the pipeline (pipeline.py) once a day at 02:00 local time with
APScheduler, and once at start-up. This file adds scheduling only.
"""
from apscheduler.schedulers.blocking import BlockingScheduler

from pipeline import run_pipeline

DAILY_RUN_HOUR = 2  # 02:00 local time


if __name__ == "__main__":
    scheduler = BlockingScheduler()
    scheduler.add_job(run_pipeline, "cron", hour=DAILY_RUN_HOUR, id="airix_daily_pipeline")
    print(f"AIRIX scheduler started. Daily run scheduled at {DAILY_RUN_HOUR:02d}:00.")
    run_pipeline()  # run once immediately so a demo has fresh data
    scheduler.start()
