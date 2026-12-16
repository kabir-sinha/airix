"""
export_snapshot.py
Writes the latest pipeline run, as the API serves it, to JSON files in
frontend/public/snapshot/. When the live API is unavailable, the dashboard
shows this published snapshot instead.

File names follow snapshot_name(): "/api/routes/DEL-BOM" -> routes-DEL-BOM.json,
"/api/index/history?freq=weekly" -> index-history-weekly.json. The dashboard
uses the same rule (frontend/src/lib/api.js).
"""

import json
from pathlib import Path

import main

HERE = Path(__file__).resolve().parent
SNAPSHOT_DIR = HERE.parent / "frontend" / "public" / "snapshot"


def snapshot_name(path):
    return path.removeprefix("/api/").replace("?freq=", "-").replace("/", "-") + ".json"


def snapshot_responses():
    responses = {
        "/api/summary": main.get_summary(),
        "/api/contributions": main.get_contributions(),
        "/api/routes": main.get_routes(),
        "/api/data-quality": main.get_data_quality(),
        "/api/backtest": main.get_backtest(),
        "/api/sold-out": main.get_sold_out(),
    }
    for freq in main.FREQUENCIES:
        responses[f"/api/index/history?freq={freq}"] = main.get_index_history(freq)
        responses[f"/api/heatmap?freq={freq}"] = main.get_heatmap(freq)
    for row in responses["/api/routes"]:
        responses[f"/api/routes/{row['route']}"] = main.get_route_detail(row["route"])
    return responses


def main_export():
    SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
    responses = snapshot_responses()
    for old in SNAPSHOT_DIR.glob("*.json"):
        old.unlink()
    for path, body in responses.items():
        with open(SNAPSHOT_DIR / snapshot_name(path), "w") as f:
            json.dump(body, f, indent=1)
            f.write("\n")
    print(f"Saved {len(responses)} API responses to {SNAPSHOT_DIR.relative_to(HERE.parent)}/")


if __name__ == "__main__":
    main_export()
