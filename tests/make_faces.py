"""Write test-card faces for a smoke test: ``python tests/make_faces.py <dir> <n>``."""

import sys
from pathlib import Path

from garmin_hero_generator.devices import get_device
from garmin_hero_generator.testcard import test_card


def main() -> None:
    directory, n = Path(sys.argv[1]), int(sys.argv[2])
    directory.mkdir(parents=True, exist_ok=True)
    device = get_device("epix2pro47mm")
    for k in range(1, n + 1):
        test_card(device, k).save(directory / f"face{k}.png")


if __name__ == "__main__":
    main()
