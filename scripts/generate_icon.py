"""Programmatically generates the crisp Paper-Alabaster & Forest-Emerald/Cobalt-Ledger
multi-resolution Windows .ico icon for Receipt and Expense Categorization Engine.
"""

from pathlib import Path
from PIL import Image, ImageDraw


def draw_icon_canvas(size: int = 256) -> Image.Image:
    """Render a high-resolution serrated receipt + category-tag badge icon."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Palette (Light Theme: Paper-Alabaster, Forest-Emerald, Cobalt-Ledger)
    bg_alabaster = "#F4F6F8"
    card_white = "#FFFFFF"
    border_slate = "#CBD5E1"
    emerald = "#059669"
    cobalt = "#2563EB"
    charcoal = "#0F172A"
    muted_line = "#94A3B8"

    # Outer rounded square tile
    pad = int(size * 0.06)
    radius = int(size * 0.20)
    draw.rounded_rectangle(
        [pad, pad, size - pad, size - pad],
        radius=radius,
        fill=bg_alabaster,
        outline=border_slate,
        width=max(2, size // 48),
    )

    # Serrated receipt body (pure white)
    rx1 = int(size * 0.20)
    rx2 = int(size * 0.76)
    ry1 = int(size * 0.16)
    ry2 = int(size * 0.80)

    # Build serrated bottom polygon
    teeth = 6
    tooth_w = (rx2 - rx1) / teeth
    tooth_h = int(size * 0.045)
    polygon = [
        (rx1, ry1),
        (rx2, ry1),
        (rx2, ry2),
    ]
    for i in range(teeth, 0, -1):
        mid_x = rx1 + (i - 0.5) * tooth_w
        left_x = rx1 + (i - 1) * tooth_w
        polygon.append((mid_x, ry2 + tooth_h))
        polygon.append((left_x, ry2))

    # Subtle drop shadow
    shadow_offset = max(2, size // 64)
    shadow_poly = [(x + shadow_offset, y + shadow_offset) for x, y in polygon]
    draw.polygon(shadow_poly, fill=(15, 23, 42, 32))

    # Receipt paper fill & crisp outline
    draw.polygon(polygon, fill=card_white, outline=border_slate)

    # Top cobalt header bar on receipt
    header_h = int(size * 0.10)
    draw.rectangle(
        [rx1 + 2, ry1 + 2, rx2 - 2, ry1 + header_h],
        fill=cobalt,
    )

    # Receipt ledger lines
    line_y_start = ry1 + header_h + int(size * 0.08)
    line_gap = int(size * 0.085)
    line_h = max(2, size // 36)
    for idx, width_ratio in enumerate([0.62, 0.48, 0.56, 0.40]):
        ly = line_y_start + idx * line_gap
        lx1 = rx1 + int(size * 0.06)
        lx2 = lx1 + int((rx2 - rx1 - int(size * 0.12)) * width_ratio)
        fill_col = charcoal if idx == 0 else muted_line
        draw.rounded_rectangle([lx1, ly, lx2, ly + line_h], radius=line_h // 2, fill=fill_col)
        # Right-aligned amount tick
        ax2 = rx2 - int(size * 0.06)
        ax1 = ax2 - int(size * 0.09)
        draw.rounded_rectangle([ax1, ly, ax2, ly + line_h], radius=line_h // 2, fill=emerald if idx == 0 else cobalt)

    # Forest-Emerald category-tag / checkmark badge at bottom-right
    bx = int(size * 0.72)
    by = int(size * 0.72)
    br = int(size * 0.17)
    draw.ellipse(
        [bx - br, by - br, bx + br, by + br],
        fill=emerald,
        outline=card_white,
        width=max(2, size // 32),
    )

    # Crisp white checkmark inside badge
    ck_w = max(2, size // 26)
    p1 = (bx - int(br * 0.42), by + int(br * 0.02))
    p2 = (bx - int(br * 0.10), by + int(br * 0.34))
    p3 = (bx + int(br * 0.44), by - int(br * 0.30))
    draw.line([p1, p2, p3], fill=card_white, width=ck_w, joint="curve")

    return img


def generate_app_icon(output_path: Path | None = None) -> Path:
    """Generate multi-resolution assets/app_icon.ico and return its path."""
    project_root = Path(__file__).resolve().parent.parent
    target = output_path or (project_root / "assets" / "app_icon.ico")
    target.parent.mkdir(parents=True, exist_ok=True)

    base_img = draw_icon_canvas(256)
    sizes = [(16, 16), (32, 32), (48, 48), (256, 256)]
    base_img.save(target, format="ICO", sizes=sizes)
    return target


if __name__ == "__main__":
    out = generate_app_icon()
    print(f"Generated icon at: {out} ({out.stat().st_size} bytes)")
