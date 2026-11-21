"""Helpers shared by the source parsers."""

from __future__ import annotations

import csv
import io
import re
import zipfile
from pathlib import Path
from typing import Iterator


def num(value) -> float | None:
    """Parse the many 'number' notations used in food tables.
    '12,5' / '12.5' -> 12.5; '(11.3)' estimate -> 11.3; 'Tr' / 'traces' / '< 0,2' -> 0;
    '-', 'N', '', None, '*' -> None (not determined)."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip().strip("()[]").strip()
    if not s or s in {"-", "N", "*", "NA", "n/a", "—"}:
        return None
    low = s.lower()
    if low.startswith(("tr", "trace")) or s.startswith("<"):
        return 0.0
    s = s.replace(",", ".").replace(" ", "")
    m = re.match(r"^-?\d+(\.\d+)?", s)
    return float(m.group(0)) if m else None


class ArchiveFiles:
    """Look up files by base name inside zips and/or plain files/folders."""

    def __init__(self, paths: list[Path]):
        self._zips: dict[str, tuple[zipfile.ZipFile, str]] = {}
        self._files: dict[str, Path] = {}
        for p in paths:
            p = Path(p)
            if p.is_dir():
                for f in p.rglob("*"):
                    if f.is_file():
                        self._files[f.name.lower()] = f
            elif p.suffix.lower() == ".zip":
                z = zipfile.ZipFile(p)
                for n in z.namelist():
                    if not n.endswith("/"):
                        self._zips[Path(n).name.lower()] = (z, n)
            else:
                self._files[p.name.lower()] = p

    def has(self, name: str) -> bool:
        return name.lower() in self._zips or name.lower() in self._files

    def names(self) -> list[str]:
        return list(self._zips) + list(self._files)

    def read_bytes(self, name: str) -> bytes:
        key = name.lower()
        if key in self._zips:
            z, n = self._zips[key]
            return z.read(n)
        return self._files[key].read_bytes()

    def path(self, name: str) -> Path | None:
        return self._files.get(name.lower())

    def text(self, name: str) -> str:
        raw = self.read_bytes(name)
        for enc in ("utf-8-sig", "cp1252", "latin-1"):
            try:
                return raw.decode(enc)
            except UnicodeDecodeError:
                continue
        return raw.decode("utf-8", errors="replace")

    def csv_rows(self, name: str, delimiter: str = ",") -> Iterator[dict[str, str]]:
        yield from csv.DictReader(io.StringIO(self.text(name), newline=""), delimiter=delimiter)
