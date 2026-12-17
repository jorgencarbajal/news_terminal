"""Saves raw source responses (feeds, HTML pages) to disk under data/raw/.
Input: a file path and the bytes to save; output: the file written, with any missing folders created."""

from pathlib import Path

RAW_DIR =  Path("data/raw")


def save_raw(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)