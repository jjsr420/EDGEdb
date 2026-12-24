"""Inline the shared EDGEkit theme so files work from disk without external requests."""
from pathlib import Path


def stylesheet():
    folder = Path(__file__).parent
    return ''.join((folder/name).read_text('utf8') for name in ('type.css','hud.css'))
