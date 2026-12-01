from io import BytesIO

import pytest
from PIL import Image

from tests.fixtures.synthetic_images import generate_synthetic_waste_scene


def test_scene_decodes_and_contains_normalized_annotations():
    image_bytes, boxes = generate_synthetic_waste_scene(
        width=96, height=64, num_objects=4, seed=21
    )

    with Image.open(BytesIO(image_bytes)) as image:
        image.load()
        assert image.size == (96, 64)
        assert image.mode == "RGB"
        colors = image.getcolors(maxcolors=16)
        # Pillow returns None when the image contains more than maxcolors colors.
        assert colors is None or len(colors) > 1

    assert len(boxes) == 4
    for annotation in boxes:
        left, top, right, bottom = annotation["bbox"]
        assert 0 <= left < right <= 1
        assert 0 <= top < bottom <= 1
        assert annotation["label"] in {"plastic_bottle", "metal_can", "paper_cardboard"}


def test_scene_is_repeatable_for_a_seed():
    scene = generate_synthetic_waste_scene(seed=7)
    assert scene == generate_synthetic_waste_scene(seed=7)
    assert scene != generate_synthetic_waste_scene(seed=8)


def test_scene_supports_empty_annotations_and_rejects_invalid_inputs():
    image_bytes, boxes = generate_synthetic_waste_scene(
        width=3, height=3, num_objects=0
    )
    assert image_bytes
    assert boxes == []
    with pytest.raises(ValueError, match="dimensions"):
        generate_synthetic_waste_scene(width=0)
    with pytest.raises(ValueError, match="num_objects"):
        generate_synthetic_waste_scene(num_objects=-1)
