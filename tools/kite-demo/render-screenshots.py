#!/usr/bin/env python3
"""Render the KiteMC scene illustrations used by the documentation.

Usage: python3 tools/kite-demo/render-screenshots.py
"""

from __future__ import annotations

import argparse
import os
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import urlencode

from PIL import Image, ImageFilter


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "tools" / "kite-demo"
TEXTURES = SOURCE / "textures"
ENGINE = SOURCE / "engine.html"
OUTPUT = ROOT / "images" / "kitemarket" / "generated"
FIREFOX = Path.home() / "firefox" / "firefox"
WIDTH = 1600
HEIGHT = 900
MAX_OUTPUT_BYTES = 800 * 1024

ITEMS = """
    amethyst_shard apple arrow barrier bell book bow bread bundle chest_minecart
    clock_00 coal compass_16 copper_ingot diamond diamond_axe diamond_boots
    diamond_chestplate diamond_helmet diamond_pickaxe diamond_sword emerald
    enchanted_book ender_eye ender_pearl experience_bottle feather firework_rocket
    gold_ingot golden_apple golden_carrot gray_stained_glass iron_ingot lapis_lazuli
    map name_tag nether_star oak_sign paper quartz redstone spyglass water_bucket
    writable_book written_book
""".split()

ASSETS = {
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
    "bundle-auction": "bundle-auction-confirmation.png",
    "claims-final": "claims-final-confirmation.png",
    "imported-orders": "imported-orders-claims.png",
    "saved-search": "saved-search-subscription.png",
    "cloud-review": "cloud-review.png",
    "custom-theme": "custom-theme-actions.png",
    "npc-entry": "npc-market-entry.png",
    "scoreboard": "scoreboard-information.png",
}


def load_asset(name: str, path: Path) -> Image.Image:
    with Image.open(path) as source:
        image = source.convert("RGBA")
    if name.startswith("item:") and image.size != (16, 16):
        raise ValueError(f"Expected a 16×16 item texture: {path}")
    if name in ("heart", "food"):
        outline = Image.new("RGBA", image.size, "black")
        outline.putalpha(image.getchannel("A").filter(ImageFilter.MaxFilter(3)))
        outline.alpha_composite(image)
        return outline
    return image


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
    atlas_path = directory / "atlas.png"
    atlas.save(atlas_path, format="PNG", optimize=False, compress_level=9)
    return atlas_path, positions, atlas.width, atlas.height


def build_html(directory: Path, atlas_path: Path, positions: dict[str, tuple[int, int, int, int]], atlas_width: int, atlas_height: int) -> Path:
    html = ENGINE.read_text(encoding="utf-8")
    atlas_url = atlas_path.as_uri()
    generic_url = (TEXTURES / "generic_54.png").as_uri()
    background_url = (TEXTURES / "background.png").as_uri()
    mc_font_url = (TEXTURES / "font" / "mc-bitmap.woff2").as_uri()
    cjk_font_url = (TEXTURES / "font" / "kite-pixel-cjk.woff2").as_uri()

    sprite_css = [f'.sprite{{background-image:url("{atlas_url}")}}']
    for name, (x, y, width, height) in positions.items():
        sprite_css.append(
            f'[data-sprite="{name}"]{{background-size:{atlas_width}px {atlas_height}px;background-position:-{x}px -{y}px;width:{width}px;height:{height}px;}}'
        )

    html = html.replace("__BACKGROUND__", background_url)
    html = html.replace("__FONT_MC__", mc_font_url).replace("__FONT_CJK__", cjk_font_url)
    html = html.replace("url(__SPRITE:generic_54__)", f'url("{generic_url}")')
    html = html.replace("</style>", "".join(sprite_css) + "</style>")

    html_path = directory / "engine.html"
    html_path.write_text(html, encoding="utf-8")
    return html_path


def compress_screenshot(path: Path) -> None:
    with Image.open(path) as source:
        if source.size != (WIDTH, HEIGHT):
            raise ValueError(f"Unexpected screenshot size: {source.size}")
        original = source.convert("RGB")
    original.save(path, format="PNG", optimize=True)
    if path.stat().st_size > MAX_OUTPUT_BYTES:
        raise RuntimeError(f"Screenshot exceeds 800 KiB: {path}")


def contact_sheet(output_dir: Path, destination: Path) -> None:
    width, height, gap = 800, 450, 8
    sheet = Image.new("RGB", (width * 2 + gap, height * 4 + gap * 3), "#10131b")
    for index, filename in enumerate(SCENES.values()):
        with Image.open(output_dir / filename) as frame:
            thumbnail = frame.resize((width, height), Image.Resampling.LANCZOS)
            sheet.paste(thumbnail, (index % 2 * (width + gap), index // 2 * (height + gap)))
    destination.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(destination, format="PNG", optimize=True)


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
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--contact-sheet", type=Path)
    args = parser.parse_args()
    output_dir = args.output.resolve()
    if not FIREFOX.exists():
        raise SystemExit(f"Firefox executable not found: {FIREFOX}")
    output_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="kitemc-scenes-") as temporary:
        directory = Path(temporary)
        atlas_path, positions, atlas_width, atlas_height = build_atlas(directory)
        html_path = build_html(directory, atlas_path, positions, atlas_width, atlas_height)
        for index, (scene, filename) in enumerate(SCENES.items(), start=1):
            output = output_dir / filename
            render_scene(html_path, scene, output, directory / f"firefox-{index}")
            print(f"{output}\t{output.stat().st_size} bytes")
    if args.contact_sheet:
        contact_sheet(output_dir, args.contact_sheet)


if __name__ == "__main__":
    main()
