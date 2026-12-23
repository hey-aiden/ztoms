"""Export helpers: zip the generated site code."""
from __future__ import annotations

import io
import zipfile
from pathlib import Path

EXCLUDE_DIRS = {"node_modules", "dist", ".git", "__pycache__", ".venv"}


def zip_dir(source: Path) -> bytes:
    """Zip a directory (excluding build artifacts) into bytes."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(source.rglob("*")):
            if path.is_dir():
                continue
            rel = path.relative_to(source)
            if any(part in EXCLUDE_DIRS for part in rel.parts):
                continue
            zf.write(path, rel)
    return buf.getvalue()
