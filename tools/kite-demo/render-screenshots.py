#!/usr/bin/env python3
"""Render the KiteMC scene illustrations used by the documentation.

Usage: python3 tools/kite-demo/render-screenshots.py
"""

from __future__ import annotations

import hashlib
import io
import subprocess
import tempfile
import os
from pathlib import Path
from urllib.parse import urlencode

from PIL import Image, ImageDraw


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "tools" / "kite-demo"
TEXTURES = SOURCE / "textures"
ENGINE = SOURCE / "engine.html"
OUTPUT = ROOT / "images" / "kitemarket" / "generated"
FIREFOX = Path.home() / "firefox" / "firefox"
WIDTH = 1920
HEIGHT = 1080
COMPRESSED_WIDTHS = (1600, 1440, 1280)
QUANTIZE_COLORS = (256, 192, 128, 96, 64)
MAX_OUTPUT_BYTES = 800 * 1024

ITEMS = (
    "amethyst_shard",
    "apple",
    "barrier",
    "bread",
    "chest",
    "clock",
    "diamond",
    "diamond_sword",
    "emerald",
    "enchanted_book",
    "ender_chest",
    "experience_bottle",
    "gold_ingot",
    "iron_ingot",
    "nether_star",
    "paper",
    "sign",
)

ASSETS = {
    "generic_54": TEXTURES / "generic_54.png",
    "hotbar": TEXTURES / "hotbar.png",
    "hotbar_selection": TEXTURES / "hotbar_selection.png",
    "crosshair": TEXTURES / "hud" / "crosshair.png",
    "heart": TEXTURES / "hud" / "full.png",
    "food": TEXTURES / "hud" / "food_full.png",
    "xp_bg": TEXTURES / "hud" / "experience_bar_background.png",
    "xp_fg": TEXTURES / "hud" / "experience_bar_progress.png",
}
ASSETS.update({f"item:{name}": TEXTURES / "items" / f"{name}.png" for name in ITEMS})

SCENES = {
    "scoreboard": "scoreboard-information.png",
    "npc-entry": "npc-market-entry.png",
    "saved-search": "saved-search-subscription.png",
    "cloud-review": "cloud-review.png",
    "custom-theme": "custom-theme-actions.png",
    "claims-final": "claims-final-confirmation.png",
    "bundle-auction": "bundle-auction-confirmation.png",
    "imported-orders": "imported-orders-claims.png",
}


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:8]


def png_bytes(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format="PNG", optimize=False, compress_level=9)
    return buffer.getvalue()


def fallback_item(name: str) -> Image.Image:
    colors = {
        "apple": (207, 45, 45, 255),
        "barrier": (220, 220, 220, 255),
        "chest": (165, 96, 36, 255),
        "clock": (235, 191, 58, 255),
        "ender_chest": (44, 185, 173, 255),
        "sign": (187, 140, 74, 255),
    }
    image = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    color = colors.get(name, (180, 180, 180, 255))
    draw.rectangle((3, 3, 12, 12), fill=color)
    draw.rectangle((4, 4, 11, 11), outline=(255, 255, 255, 220))
    draw.point((5, 5), fill=(255, 255, 255, 180))
    draw.point((10, 10), fill=(45, 45, 45, 220))
    if name == "barrier":
        draw.line((3, 12, 12, 3), fill=(180, 35, 35, 255), width=2)
    elif name == "clock":
        draw.ellipse((3, 3, 12, 12), outline=(255, 235, 150, 255))
        draw.line((7, 7, 7, 4), fill=(70, 45, 20, 255))
        draw.line((7, 7, 10, 9), fill=(70, 45, 20, 255))
    return image


def load_asset(name: str, path: Path) -> Image.Image:
    if path.exists():
        return Image.open(path).convert("RGBA")
    if name.startswith("item:"):
        return fallback_item(name.removeprefix("item:"))
    raise FileNotFoundError(path)


def build_atlas(directory: Path) -> tuple[Path, dict[str, tuple[int, int, int, int]], int, int]:
    images = {name: load_asset(name, path) for name, path in ASSETS.items()}
    max_width = 512
    padding = 2
    positions: dict[str, tuple[int, int, int, int]] = {}
    x = y = row_height = 0
    for name, image in images.items():
        width, height = image.size
        if x and x + width > max_width:
            x = 0
            y += row_height + padding
            row_height = 0
        positions[name] = (x, y, width, height)
        x += width + padding
        row_height = max(row_height, height)
    atlas = Image.new("RGBA", (max_width, y + row_height), (0, 0, 0, 0))
    for name, image in images.items():
        atlas.alpha_composite(image, (positions[name][0], positions[name][1]))
    atlas_path = directory / f"atlas-{digest(png_bytes(atlas))}.png"
    atlas.save(atlas_path, format="PNG", optimize=False, compress_level=9)
    return atlas_path, positions, atlas.width, atlas.height


def build_html(directory: Path, atlas_path: Path, positions: dict[str, tuple[int, int, int, int]], atlas_width: int, atlas_height: int) -> Path:
    html = ENGINE.read_text(encoding="utf-8")
    sprite_keys = {name: f"sprite-{index}" for index, name in enumerate(positions)}
    atlas_url = atlas_path.as_uri()
    generic_url = (TEXTURES / "generic_54.png").as_uri()
    background_url = (TEXTURES / "background.png").as_uri()
    mc_font_url = (TEXTURES / "font" / "mc-bitmap.woff2").as_uri()
    cjk_font_url = (TEXTURES / "font" / "kite-pixel-cjk.woff2").as_uri()

    sprite_css = [f'.sprite{{background-image:url("{atlas_url}")}}']
    for name, (x, y, width, height) in positions.items():
        if name == "generic_54":
            continue
        key = sprite_keys[name]
        sprite_css.append(
            f'[data-sprite="{key}"]{{background-size:{atlas_width}px {atlas_height}px;background-position:-{x}px -{y}px;width:{width}px;height:{height}px;}}'
        )

    html = html.replace("__BACKGROUND__", background_url)
    html = html.replace("__FONT_MC__", mc_font_url).replace("__FONT_CJK__", cjk_font_url)
    html = html.replace("url(__SPRITE:generic_54__)", f'url("{generic_url}")')
    for name, key in sprite_keys.items():
        html = html.replace(f'data-sprite="{name}"', f'data-sprite="{key}"')
    html = html.replace("</style>", "".join(sprite_css) + "</style>")

    script_start = html.index("<script>") + len("<script>")
    script_end = html.index("</script>", script_start)
    script = html[script_start:script_end]
    script = script.replace('icon.dataset.sprite = `item:${item.id}`;', 'icon.dataset.sprite = spriteKey(`item:${item.id}`);')
    script = script.replace('heart.dataset.sprite = "heart";', 'heart.dataset.sprite = spriteKey("heart");')
    script = script.replace('food.dataset.sprite = "food";', 'food.dataset.sprite = spriteKey("food");')
    sprite_map = repr(sprite_keys).replace("'", '"')
    script = f"const SPRITE_KEYS={sprite_map};function spriteKey(name){{return SPRITE_KEYS[name]||name;}}\n{script}"
    html = html[:script_start] + script + html[script_end:]

    html_path = directory / "engine.html"
    html_path.write_text(html, encoding="utf-8")
    return html_path


def compress_screenshot(path: Path) -> None:
    with Image.open(path) as source:
        source.load()
        original = source.convert("RGB")

    for width in COMPRESSED_WIDTHS:
        height = round(original.height * width / original.width)
        resized = original.resize((width, height), Image.Resampling.LANCZOS)
        for colors in QUANTIZE_COLORS:
            indexed = resized.quantize(
                colors=colors,
                method=Image.Quantize.MEDIANCUT,
                dither=Image.Dither.FLOYDSTEINBERG,
            )
            indexed.save(path, format="PNG", optimize=True, compress_level=9)
            if path.stat().st_size <= MAX_OUTPUT_BYTES:
                return

    raise RuntimeError(f"Could not compress screenshot below 800 KiB: {path}")


def render_scene(html_path: Path, scene: str, output: Path, user_data_dir: Path) -> None:
    url = f"{html_path.as_uri()}?{urlencode({'scene': scene, 'lang': 'zh'})}"
    profile_dir = user_data_dir / "profile"
    profile_dir.mkdir(parents=True, exist_ok=True)
    command = [
        str(FIREFOX),
        "--headless",
        "--no-remote",
        "--profile",
        str(profile_dir),
        "--screenshot",
        str(output),
        "--window-size",
        f"{WIDTH},{HEIGHT}",
        url,
    ]
    environment = {**os.environ, "HOME": str(user_data_dir), "MOZ_DISABLE_CONTENT_SANDBOX": "1"}
    subprocess.run(command, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=environment)
    compress_screenshot(output)


def main() -> None:
    if not FIREFOX.exists():
        raise SystemExit(f"Firefox executable not found: {FIREFOX}")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    for path in OUTPUT.glob("*.png"):
        path.unlink()

    with tempfile.TemporaryDirectory(prefix="kitemc-scenes-") as temporary:
        directory = Path(temporary)
        atlas_path, positions, atlas_width, atlas_height = build_atlas(directory)
        html_path = build_html(directory, atlas_path, positions, atlas_width, atlas_height)
        for index, (scene, filename) in enumerate(SCENES.items(), start=1):
            output = OUTPUT / filename
            render_scene(html_path, scene, output, directory / f"chrome-{index}")
            print(f"{output.relative_to(ROOT)}\t{output.stat().st_size} bytes")


if __name__ == "__main__":
    main()
