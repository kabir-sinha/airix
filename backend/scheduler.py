"""
scheduler.py
Runs the seven pipeline stages once a day at 02:00 local time with
APScheduler, and once at start-up. Each stage runs as a subprocess, so
this file adds scheduling only.
"""
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from apscheduler.schedulers.blocking import BlockingScheduler

HERE = Path(__file__).resolve().parent
PIPELINE_STAGES = [
    "generate_data.py",
    "clean_data.py",
    "calculate_dgca_weights.py",
    "calculate_index.py",
    "backtest_index.py",
    "load_to_database.py",
    "export_snapshot.py",
]

DAILY_RUN_HOUR = 2  # 02:00 local time


def run_pipeline():
    print(f"[{datetime.now().isoformat()}] Starting AIRIX daily pipeline run...")
    for stage in PIPELINE_STAGES:
        print(f"  -> {stage}")
        result = subprocess.run([sys.executable, str(HERE / stage)], cwd=HERE)
        if result.returncode != 0:
            print(f"  !! {stage} failed with exit code {result.returncode}; aborting run.")
            return
    print(f"[{datetime.now().isoformat()}] Pipeline run complete.")


if __name__ == "__main__":
    scheduler = BlockingScheduler()
    scheduler.add_job(run_pipeline, "cron", hour=DAILY_RUN_HOUR, id="airix_daily_pipeline")
    print(f"AIRIX scheduler started. Daily run scheduled at {DAILY_RUN_HOUR:02d}:00.")
    run_pipeline()  # run once immediately so a demo has fresh data
    scheduler.start()
