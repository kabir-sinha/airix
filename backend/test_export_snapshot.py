from export_snapshot import snapshot_name


def test_snapshot_names_match_the_dashboard_rule():
    # The same rule as snapshotName() in frontend/src/lib/api.js.
    assert snapshot_name("/api/summary") == "summary.json"
    assert snapshot_name("/api/routes/DEL-BOM") == "routes-DEL-BOM.json"
    assert snapshot_name("/api/index/history?freq=weekly") == "index-history-weekly.json"
    assert snapshot_name("/api/heatmap?freq=daily") == "heatmap-daily.json"
