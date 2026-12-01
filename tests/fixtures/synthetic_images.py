"""Create deterministic synthetic scenes for offline vision tests."""

from io import BytesIO
from random import Random

from PIL import Image, ImageDraw

_ITEMS = (
    (
        "plastic_bottle",
        (75, 130, 170),
        (
            (0.35, 0),
            (0.65, 0),
            (0.65, 0.2),
            (1, 0.4),
            (1, 1),
            (0, 1),
            (0, 0.4),
            (0.35, 0.2),
        ),
    ),
    (
        "metal_can",
        (165, 65, 50),
        (
            (0.2, 0),
            (0.8, 0),
            (1, 0.15),
            (1, 0.85),
            (0.8, 1),
            (0.2, 1),
            (0, 0.85),
            (0, 0.15),
        ),
    ),
    ("paper_cardboard", (170, 125, 65), ((0, 0), (1, 0), (0.8, 1), (0.2, 1))),
)


def generate_synthetic_waste_scene(
    width: int = 640, height: int = 640, num_objects: int = 3, seed: int = 42
) -> tuple[bytes, list[dict[str, object]]]:
    """Return RGB PNG bytes and normalized XYXY boxes with dataset labels."""
    if width < 1 or height < 1:
        raise ValueError("image dimensions must be positive")
    if num_objects < 0:
        raise ValueError("num_objects must be non-negative")

    rng = Random(seed)
    image = Image.new("RGB", (width, height), color=(220, 220, 220))
    draw = ImageDraw.Draw(image)
    boxes: list[dict[str, object]] = []
    for _ in range(num_objects):
        label, color, outline = rng.choice(_ITEMS)
        box_width = max(1, round(width * rng.uniform(0.08, 0.2)))
        box_height = max(1, round(height * rng.uniform(0.08, 0.2)))
        left = rng.randrange(width - box_width + 1)
        top = rng.randrange(height - box_height + 1)
        right = left + box_width - 1
        bottom = top + box_height - 1
        draw.polygon(
            [
                (left + round(x * (right - left)), top + round(y * (bottom - top)))
                for x, y in outline
            ],
            fill=color,
        )
        boxes.append(
            {
                "bbox": [
                    left / width,
                    top / height,
                    (right + 1) / width,
                    (bottom + 1) / height,
                ],
                "label": label,
            }
        )

    output = BytesIO()
    image.save(output, format="PNG")
    return output.getvalue(), boxes
