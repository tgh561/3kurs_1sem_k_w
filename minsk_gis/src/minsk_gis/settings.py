import tomllib

from pathlib import Path


def load_settings(path: Path) -> dict:
    """Загружает и проверяет основные настройки приложения."""

    if not path.is_file():
        raise FileNotFoundError(
            f"Файл настроек не найден: {path}"
        )

    with path.open("rb") as file:
        settings = tomllib.load(file)

    required_sections = ("app", "geo", "data")

    for section in required_sections:
        if section not in settings:
            raise ValueError(
                f"В настройках отсутствует раздел '{section}'."
            )

    if not settings["app"].get("title"):
        raise ValueError("Не задано название приложения.")

    if not settings["app"].get("city"):
        raise ValueError("Не задан исследуемый город.")

    grid_size = settings["geo"].get("grid_cell_size_m")

    if (
        isinstance(grid_size, bool)
        or not isinstance(grid_size, (int, float))
        or grid_size <= 0
    ):
        raise ValueError("Размер ячейки должен быть положительным числом.")

    if not settings["geo"].get("working_crs"):
        raise ValueError("Не задана система координат.")

    if not settings["data"].get("geopackage_path"):
        raise ValueError("Не задан путь к GeoPackage.")

    return settings