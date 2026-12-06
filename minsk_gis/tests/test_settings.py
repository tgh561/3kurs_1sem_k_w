from pathlib import Path

from minsk_gis.settings import load_settings


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_settings_load():
    settings = load_settings(
        PROJECT_ROOT / "config" / "settings.toml"
    )

    assert settings["app"]["city"] == "Минск"
    assert settings["geo"]["grid_cell_size_m"] == 250
    assert settings["geo"]["working_crs"] == "EPSG:32635"