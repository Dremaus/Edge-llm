from __future__ import annotations

import csv
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
from kappa import cohen_kappa, load  # noqa: E402


def test_perfect_agreement():
    kappa, observed, _ = cohen_kappa([0, 0, 1, 2], [0, 0, 1, 2])
    assert observed == 1.0
    assert kappa == 1.0


def test_known_kappa_half():
    # po = 0.75, pe = 0.5 -> kappa = 0.5
    kappa, observed, expected = cohen_kappa([0, 0, 1, 1], [0, 0, 0, 1])
    assert observed == 0.75
    assert expected == 0.5
    assert kappa == pytest.approx(0.5)


def test_load_requires_valid_scores(tmp_path):
    path = tmp_path / "rater.csv"
    path.write_text("blind_id,score_0_1_2\nB01,2\nB02,\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load(path)


def test_load_reads_csv(tmp_path):
    path = tmp_path / "rater.csv"
    path.write_text("blind_id,score_0_1_2\nB01,2\nB02,1\n", encoding="utf-8")
    assert load(path) == {"B01": 2, "B02": 1}
