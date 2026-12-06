import pandas as pd


def rank_cells(data: pd.DataFrame) -> pd.DataFrame:
    if "score" not in data.columns:
        raise ValueError(
            "В результатах отсутствует итоговая оценка."
        )

    result = data.sort_values(
        by=["score", "cell_id"],
        ascending=[False, True],
    ).reset_index(drop=True)

    result.insert(
        0,
        "rank",
        range(1, len(result) + 1),
    )

    return result