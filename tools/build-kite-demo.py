#!/usr/bin/env python3
"""Build the KiteMC demo into deterministic, self-contained release assets.

Usage: python3 tools/build-kite-demo.py
Source textures: tools/kite-demo/textures/
GUI attribution: Default Dark Mode by nebulr, CC BY-NC-SA 4.0.
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import re
import shutil
from pathlib import Path

from PIL import Image, ImageDraw


ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "tools" / "kite-demo"
TEXTURES = SOURCE / "textures"
ENGINE = SOURCE / "engine.html"
OUTPUT = ROOT / "demos" / "kite-mc"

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


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:8]


def png_bytes(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format="PNG", optimize=False, compress_level=9)
    return buffer.getvalue()


def fallback_item(name: str) -> Image.Image:
    """Create a stable 16px placeholder only for absent prototype item files."""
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


def build_atlas() -> tuple[str, dict[str, tuple[int, int, int, int]], int, int]:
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
    data = png_bytes(atlas)
    name = f"atlas-{digest(data)}.png"
    (OUTPUT / name).write_bytes(data)
    return name, positions, atlas.width, atlas.height


def build_background() -> str:
    image = Image.open(TEXTURES / "background.png").convert("RGB")
    if image.width > 1600:
        image = image.resize((1600, round(image.height * 1600 / image.width)), Image.Resampling.LANCZOS)
    overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    label = "KiteMC"
    x = image.width - 12 - len(label) * 6
    y = image.height - 14
    draw.text((x + 1, y + 1), label, fill=(0, 0, 0, 35))
    draw.text((x, y), label, fill=(255, 255, 255, 38))
    image = Image.alpha_composite(image.convert("RGBA"), overlay).convert("RGB")
    buffer = io.BytesIO()
    image.save(buffer, format="WEBP", quality=80, method=6)
    data = buffer.getvalue()
    name = f"bg-{digest(data)}.webp"
    (OUTPUT / name).write_bytes(data)
    return name


def copy_fonts() -> tuple[str, str]:
    names = []
    for source in (TEXTURES / "font" / "mc-bitmap.woff2", TEXTURES / "font" / "kite-pixel-cjk.woff2"):
        data = source.read_bytes()
        name = f"f-{digest(data)}.woff2"
        (OUTPUT / name).write_bytes(data)
        names.append(name)
    return names[0], names[1]


def minify_css(css: str) -> str:
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    css = re.sub(r"\s+", " ", css)
    return re.sub(r"\s*([{}:;,>])\s*", r"\1", css).strip()


def minify_js(js: str) -> str:
    js = re.sub(r"/\*.*?\*/", "", js, flags=re.S)
    js = re.sub(r"(^|\s)//[^\n\r]*", r"\1", js)
    js = re.sub(r"\s+", " ", js)
    return js.strip()


def xor_encode(source: str) -> str:
    raw = source.encode("utf-8")
    key = 0x5D
    encoded = bytes(byte ^ key for byte in raw)
    return base64.b64encode(encoded).decode("ascii")


def build_html(atlas_name: str, positions: dict[str, tuple[int, int, int, int]], atlas_width: int, atlas_height: int, bg_name: str, mc_font: str, cjk_font: str) -> str:
    html = ENGINE.read_text(encoding="utf-8")
    sprite_keys = {name: f"s{index}" for index, name in enumerate(positions)}
    sprite_url = f"/demos/kite-mc/{atlas_name}"
    sprite_css = [f'.sprite{{background-image:url({sprite_url})}}']
    for name, (x, y, width, height) in positions.items():
        key = sprite_keys[name]
        if name == "generic_54":
            sprite_css.append(
                f'[data-sprite="{key}"]{{background-position:calc(-{x}px * var(--gui-scale)) calc(-{y}px * var(--gui-scale));}}'
            )
        else:
            sprite_css.append(
                f'[data-sprite="{key}"]{{background-size:{atlas_width}px {atlas_height}px;background-position:-{x}px -{y}px;width:{width}px;height:{height}px;}}'
            )
    html = html.replace("__BACKGROUND__", f"/demos/kite-mc/{bg_name}")
    html = html.replace("__FONT_MC__", f"/demos/kite-mc/{mc_font}").replace("__FONT_CJK__", f"/demos/kite-mc/{cjk_font}")
    html = re.sub(r'url\(__SPRITE:generic_54__\)', f'url({sprite_url})', html)
    html = re.sub(r"<meta name=\"description\"[^>]*>", '<meta name="description" content="KiteMC interactive demo">', html)
    html = html.replace("<title>Minecraft · ArcPass / KiteMarket</title>", "<title>KiteMC Demo</title>")
    html = html.replace('aria-label="Minecraft 世界中的 ArcPass 箱子菜单"', 'aria-label="KiteMC demo"')
    html = re.sub(r'<h1 class="container-title" id="containerTitle">.*?</h1>', '<h1 class="container-title" id="containerTitle"></h1>', html)
    html = html.replace('<p class="inventory-label">物品栏</p>', '<p class="inventory-label"></p>')
    html = html.replace('placeholder="输入聊天或命令"', 'placeholder="Chat"')
    for name, key in sprite_keys.items():
        html = html.replace(f'__SPRITE:{name}__', key)
        html = html.replace(f'data-sprite="{name}"', f'data-sprite="{key}"')
    html = html.replace("</style>", minify_css("".join(sprite_css)) + "</style>")

    script_match = re.search(r"<script>(.*?)</script>", html, flags=re.S)
    if not script_match:
        raise ValueError("engine.html has no inline script")
    script = script_match.group(1)
    script = script.replace('icon.dataset.sprite = `item:${item.id}`;', 'icon.dataset.sprite = spriteKey(`item:${item.id}`);')
    script = script.replace('heart.dataset.sprite = "heart";', 'heart.dataset.sprite = spriteKey("heart");')
    script = script.replace('food.dataset.sprite = "food";', 'food.dataset.sprite = spriteKey("food");')
    script = script.replace('icon.dataset.sprite = `item:${item.id}`;', 'icon.dataset.sprite = spriteKey(`item:${item.id}`);')
    sprite_map = repr(sprite_keys).replace("'", '"')
    script = f"const SPRITE_KEYS={sprite_map};function spriteKey(name){{return SPRITE_KEYS[name]||name;}}\n{script}"
    payload = xor_encode(minify_js(script))
    loader = f'<script>(function(d){{const k=93,s=atob(d),b=Uint8Array.from(s,c=>c.charCodeAt(0)^k);new Function(new TextDecoder().decode(b))()}})({payload!r})</script>'
    html = html[:script_match.start()] + loader + html[script_match.end():]
    html = re.sub(r"\s+", " ", html).strip()
    return html


def main() -> None:
    if OUTPUT.exists():
        shutil.rmtree(OUTPUT)
    OUTPUT.mkdir(parents=True)
    atlas_name, positions, atlas_width, atlas_height = build_atlas()
    bg_name = build_background()
    mc_font, cjk_font = copy_fonts()
    html = build_html(atlas_name, positions, atlas_width, atlas_height, bg_name, mc_font, cjk_font)
    html_bytes = html.encode("utf-8")
    payload_name = f"payload-{digest(html_bytes)}.json"
    payload = {"d": base64.b64encode(html_bytes).decode("ascii")}
    (OUTPUT / payload_name).write_text(json.dumps(payload, separators=(",", ":")), encoding="ascii")
    print(f"payload {payload_name}")
    print(f"built {OUTPUT}")
    for path in sorted(OUTPUT.iterdir()):
        print(f"{path.name}\t{path.stat().st_size}")


if __name__ == "__main__":
    main()
