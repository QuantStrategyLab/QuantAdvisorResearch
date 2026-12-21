"""Static files published next to the pages: the icon, the fonts and their licences."""

from __future__ import annotations

from pathlib import Path

SITE_ICON_FILENAME = "favicon.svg"
SITE_ICON_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
  <rect x="4" y="4" width="56" height="56" rx="12" fill="#172033"/>
  <rect x="15" y="17" width="34" height="7" rx="1.5" fill="#f3f4f1"/>
  <rect x="15" y="29" width="24" height="7" rx="1.5" fill="#f3f4f1"/>
  <rect x="15" y="41" width="14" height="7" rx="1.5" fill="#4fb3a7"/>
</svg>
"""
SITE_ASSET_DIR = Path(__file__).with_name("site_assets")


def write_site_assets(output: Path) -> list[Path]:
    """Write the icon, the self-hosted fonts and their licences next to the pages."""
    icon = output / SITE_ICON_FILENAME
    icon.write_text(SITE_ICON_SVG, encoding="utf-8")
    written = [icon]
    for source in sorted(SITE_ASSET_DIR.iterdir()):
        target = output / source.name
        target.write_bytes(source.read_bytes())
        written.append(target)
    return written
