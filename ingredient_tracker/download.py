"""Fetch USDA release zips and unpack the two files we use."""
import shutil
import urllib.request
import zipfile
from pathlib import Path

from .config import RAW, URL

WANTED = ("branded_food.csv", "food.csv")


def fetch(release: str, raw: Path = RAW) -> Path:
    """Download one release. A partial download never looks like a finished one."""
    raw.mkdir(parents=True, exist_ok=True)
    target = raw / f"{release}.zip"
    if not target.exists():
        part = target.with_suffix(".part")
        with urllib.request.urlopen(URL.format(release), timeout=60) as src, part.open("wb") as dst:
            shutil.copyfileobj(src, dst, 1 << 20)
        with zipfile.ZipFile(part) as z:
            bad = z.testzip()
        if bad:
            raise ValueError(f"{release}: corrupt file in zip: {bad}")
        part.rename(target)
    return target


def unpack(zip_path: Path) -> dict[str, Path]:
    """Extract only the wanted CSVs, ignoring any folder names inside the zip."""
    out = zip_path.with_suffix("")
    out.mkdir(exist_ok=True)
    paths = {}
    with zipfile.ZipFile(zip_path) as z:
        members = {Path(i.filename).name: i for i in z.infolist() if not i.is_dir()}
        for name in WANTED:
            if name not in members:
                raise FileNotFoundError(f"{zip_path.name} has no {name}")
            dest = out / name
            if not dest.exists() or dest.stat().st_size != members[name].file_size:
                part = dest.with_suffix(".part")
                with z.open(members[name]) as src, part.open("wb") as dst:
                    shutil.copyfileobj(src, dst, 1 << 20)
                part.rename(dest)
            paths[name] = dest
    return paths
