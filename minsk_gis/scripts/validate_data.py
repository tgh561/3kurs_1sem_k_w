import sys

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from minsk_gis.data.repository import (
    list_layers,
    read_layer,
)
from minsk_gis.settings import load_settings


def main():
    settings = load_settings(
        ROOT / "config" / "settings.toml"
    )

    path = ROOT / settings["data"]["geopackage_path"]

    layers = list_layers(path)

    print(f"GeoPackage: {path}")
    print("\nСлои:")

    for layer_name in sorted(layers):
        data = read_layer(
            path,
            layer_name,
            required=False,
        )

        print(
            f"{layer_name:25} "
            f"{len(data):8} объектов "
            f"CRS: {data.crs}"
        )


if __name__ == "__main__":
    main()