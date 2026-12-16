from pathlib import Path
from unittest.mock import patch, MagicMock
from scheduler import run_pipeline, PIPELINE_STAGES, HERE


def test_pipeline_stages_are_in_dependency_order():
    assert PIPELINE_STAGES == [
        "generate_data.py",
        "clean_data.py",
        "calculate_dgca_weights.py",
        "calculate_index.py",
        "backtest_index.py",
        "load_to_database.py",
        "export_snapshot.py",
    ]

def test_run_pipeline_calls_every_stage_in_order():
    with patch("scheduler.subprocess.run") as mock_run:
        mock_run.return_value = MagicMock(returncode=0)
        run_pipeline()
        called_stages = [Path(call.args[0][1]).name for call in mock_run.call_args_list]
        assert called_stages == PIPELINE_STAGES
        # Stages run from the backend folder, whatever the caller's working directory.
        assert all(call.kwargs["cwd"] == HERE for call in mock_run.call_args_list)
        assert all(Path(call.args[0][1]).parent == HERE for call in mock_run.call_args_list)

def test_run_pipeline_stops_on_first_failure():
    with patch("scheduler.subprocess.run") as mock_run:
        mock_run.side_effect = [
            MagicMock(returncode=0),
            MagicMock(returncode=1),  # clean_data.py fails
        ]
        run_pipeline()
        assert mock_run.call_count == 2  # never reaches later stages
