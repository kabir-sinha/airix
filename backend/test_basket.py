"""
test_basket.py
The basket file (config/basket.csv): its checks, the DGCA stage that writes
it, and pipeline.py --basket, which installs another basket.
"""

import shutil
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

import basket
import pipeline
from basket import BasketError, check_routes_in_data, read_basket

BACKEND = Path(__file__).resolve().parent
GOOD = "route,weight,source\nDEL-BOM,0.6,PSD\nDEL-BLR,0.4,PSD\n"


def write(tmp_path, text, name="basket.csv"):
    path = tmp_path / name
    path.write_text(text)
    return path


def test_the_published_basket_passes_every_check():
    table = read_basket()
    assert table["weight"].sum() == pytest.approx(1, abs=1e-9)
    assert set(table["source"]) == {basket.DGCA_SOURCE}
    assert len(table) == 10


def test_a_good_file_is_read(tmp_path):
    table = read_basket(write(tmp_path, GOOD))
    assert table.set_index("route")["weight"].to_dict() == {"DEL-BOM": 0.6, "DEL-BLR": 0.4}


def test_source_is_optional(tmp_path):
    table = read_basket(write(tmp_path, "route,weight\nDEL-BOM,0.5\nDEL-BLR,0.5\n"))
    assert list(table["source"]) == ["", ""]


@pytest.mark.parametrize("text, message", [
    ("route,share\nDEL-BOM,1\n", "missing column"),
    ("route,weight,notes\nDEL-BOM,1,x\n", "unknown column"),
    ("route,weight\n", "no routes"),
    ("route,weight\nDEL-BOM,0.5\nDEL-BOM,0.5\n", "duplicate route"),
    ("route,weight\nDELBOM,0.5\nDEL-BLR,0.5\n", "AAA-BBB"),
    ("route,weight\ndel-bom,0.5\nDEL-BLR,0.5\n", "AAA-BBB"),
    ("route,weight\nDEL-BOM,0.5\nDEL-BLR,0.49\n", "sum to"),
    ("route,weight\nDEL-BOM,0.5\nDEL-BLR,0.5000001\n", "sum to"),
    ("route,weight\nDEL-BOM,1.5\nDEL-BLR,-0.5\n", "above zero"),
    ("route,weight\nDEL-BOM,1\nDEL-BLR,0\n", "above zero"),
    ("route,weight\nDEL-BOM,half\nDEL-BLR,0.5\n", "a number"),
    ("route,weight\nDEL-BOM,\nDEL-BLR,1\n", "a number"),
])
def test_a_bad_file_is_rejected(tmp_path, text, message):
    with pytest.raises(BasketError, match=message):
        read_basket(write(tmp_path, text))


def test_sum_within_tolerance_is_accepted(tmp_path):
    read_basket(write(tmp_path, "route,weight\nDEL-BOM,0.5\nDEL-BLR,0.5000000001\n"))


def test_a_missing_file_is_rejected(tmp_path):
    with pytest.raises(BasketError, match="not found"):
        read_basket(tmp_path / "none.csv")


def test_routes_must_be_in_the_data(tmp_path):
    table = read_basket(write(tmp_path, GOOD))
    check_routes_in_data(table, ["DEL-BOM", "DEL-BLR", "BOM-BLR"])
    with pytest.raises(BasketError, match="not in the fare data: DEL-BLR"):
        check_routes_in_data(table, ["DEL-BOM", "BOM-BLR"])


# ---- pipeline.py --basket ----

def test_install_copies_a_good_file_unchanged(tmp_path, monkeypatch):
    target = tmp_path / "config" / "basket.csv"
    monkeypatch.setattr(basket, "BASKET_PATH", target)
    monkeypatch.setattr(pipeline, "HERE", tmp_path)          # no fares_cleaned.csv here
    source = write(tmp_path, GOOD, "psd.csv")
    pipeline.install_basket(source)
    assert target.read_text() == GOOD


def test_install_rejects_routes_not_in_the_data(tmp_path, monkeypatch):
    target = tmp_path / "config" / "basket.csv"
    monkeypatch.setattr(basket, "BASKET_PATH", target)
    monkeypatch.setattr(pipeline, "HERE", tmp_path)
    pd.DataFrame({"route": ["DEL-BOM", "BOM-BLR"]}).to_csv(tmp_path / "fares_cleaned.csv", index=False)
    with pytest.raises(BasketError):
        pipeline.install_basket(write(tmp_path, GOOD, "psd.csv"))
    assert not target.exists()


def test_a_bad_basket_stops_the_run_before_any_stage(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(pipeline, "run_pipeline", lambda stage_args=None: calls.append(stage_args) or True)
    bad = write(tmp_path, "route,weight\nDEL-BOM,0.7\n", "bad.csv")
    assert pipeline.main(["--basket", str(bad)]) == 1
    assert calls == []


def test_basket_dgca_asks_the_weights_stage_to_replace_the_file(monkeypatch):
    calls = []
    monkeypatch.setattr(pipeline, "run_pipeline", lambda stage_args=None: calls.append(stage_args) or True)
    assert pipeline.main(["--basket", "dgca"]) == 0
    assert calls == [{"calculate_dgca_weights.py": [pipeline.REPLACE_BASKET_FLAG]}]


# ---- the DGCA stage never overwrites another basket ----

@pytest.fixture
def weights_dir(tmp_path):
    for name in ("calculate_dgca_weights.py", "basket.py", "index_math.py"):
        shutil.copy(BACKEND / name, tmp_path / name)
    shutil.copytree(BACKEND / "dgca_data", tmp_path / "dgca_data")
    (tmp_path / "config").mkdir()
    return tmp_path


def run_weights_stage(work, *args):
    subprocess.run([sys.executable, "calculate_dgca_weights.py", *args], cwd=work, check=True, capture_output=True)
    return (work / "config" / "basket.csv").read_text()


def test_dgca_stage_writes_the_basket_when_there_is_none(weights_dir):
    text = run_weights_stage(weights_dir)
    assert text == (BACKEND / "config" / "basket.csv").read_text()


def test_dgca_stage_keeps_a_basket_from_another_source(weights_dir):
    write(weights_dir / "config", GOOD)
    assert run_weights_stage(weights_dir) == GOOD
    assert run_weights_stage(weights_dir, "--replace-basket") == (BACKEND / "config" / "basket.csv").read_text()
