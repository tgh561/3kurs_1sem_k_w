import pandas as pd

from minsk_gis.analysis.ranking import rank_cells


def test_ranking_order():
    data = pd.DataFrame({
        "cell_id": ["cell_3", "cell_1", "cell_2"],
        "score": [0.5, 0.9, 0.7],
    })

    result = rank_cells(data)

    assert result["cell_id"].tolist() == [
        "cell_1",
        "cell_2",
        "cell_3",
    ]

    assert result["rank"].tolist() == [1, 2, 3]


def test_equal_scores_are_sorted_deterministically():
    data = pd.DataFrame({
        "cell_id": ["cell_3", "cell_1", "cell_2"],
        "score": [0.8, 0.8, 0.8],
    })

    result = rank_cells(data)

    assert result["cell_id"].tolist() == [
        "cell_1",
        "cell_2",
        "cell_3",
    ]