"""Restore optional browser assets from pack receipts without committing binaries."""
import hashlib
import io
import json
from pathlib import Path
import tarfile
from urllib.request import urlopen


def install(live):
    receipt = Path(__file__).parent / "notes/spatial-lab/DEPENDENCY_RECEIPT.json"
    cache = {}
    for record in json.loads(receipt.read_text(encoding="utf8")):
        name = record["path"]
        if name.endswith(".txt"):
            continue
        url = record["source"]
        if url not in cache:
            with urlopen(url, timeout=120) as response:
                cache[url] = response.read()
        data = cache[url]
        if url.endswith(".tgz"):
            with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
                entry = ("package/build/" if record["package"] == "three" else "package/") + name
                data = tar.extractfile(entry).read()
        if hashlib.sha256(data).hexdigest() != record["sha256"]:
            raise ValueError("Unexpected asset bytes: " + name)
        for folder in ("_virtual_lab_assets", "_spatial_engineer_assets"):
            target = live / "features" / folder / "vendor" / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        print("Verified", name)
