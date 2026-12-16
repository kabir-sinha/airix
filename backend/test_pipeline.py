from pathlib import Path
from unittest.mock import patch, MagicMock
from pipeline import run_pipeline, PIPELINE_STAGES, HERE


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
    with patch("pipeline.subprocess.run") as mock_run:
        mock_run.return_value = MagicMock(returncode=0)
        assert run_pipeline() is True
        called_stages = [Path(call.args[0][1]).name for call in mock_run.call_args_list]
        assert called_stages == PIPELINE_STAGES
        # Stages run from the backend folder, whatever the caller's working directory.
        assert all(call.kwargs["cwd"] == HERE for call in mock_run.call_args_list)
        assert all(Path(call.args[0][1]).parent == HERE for call in mock_run.call_args_list)

def test_run_pipeline_passes_stage_arguments():
    with patch("pipeline.subprocess.run") as mock_run:
        mock_run.return_value = MagicMock(returncode=0)
        run_pipeline({"calculate_dgca_weights.py": ["--replace-basket"]})
        args = {Path(call.args[0][1]).name: call.args[0][2:] for call in mock_run.call_args_list}
        assert args["calculate_dgca_weights.py"] == ["--replace-basket"]
        assert args["calculate_index.py"] == []

def test_run_pipeline_stops_on_first_failure():
    with patch("pipeline.subprocess.run") as mock_run:
        mock_run.side_effect = [
            MagicMock(returncode=0),
            MagicMock(returncode=1),  # clean_data.py fails
        ]
        assert run_pipeline() is False
        assert mock_run.call_count == 2  # never reaches later stages

def test_scheduler_runs_the_same_pipeline():
    import scheduler
    assert scheduler.run_pipeline is run_pipeline
