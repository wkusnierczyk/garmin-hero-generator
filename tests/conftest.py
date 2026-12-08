import json

import pytest
from PIL import Image


@pytest.fixture
def make_layout(tmp_path):
    """A function writing a solid-colour layout with the given slots under ``tmp_path``."""

    def make(layout_id, corners_list, size=(800, 400), background="#ffffff"):
        directory = tmp_path / layout_id
        directory.mkdir(parents=True)
        Image.new("RGB", size, background).save(directory / "layout.png")
        data = {
            "id": layout_id,
            "description": f"test layout {layout_id}",
            "device": "epix2pro47mm",
            "size": list(size),
            "background": background,
            "source": {"model": "test", "date": "2026-12-08"},
            "made_from": None,
            "roll_limit": 15,
            "slots": [
                {"corners": [list(c) for c in corners], "note": f"slot {k}"}
                for k, corners in enumerate(corners_list, 1)
            ],
        }
        (directory / "layout.json").write_text(json.dumps(data))
        return directory

    return make
