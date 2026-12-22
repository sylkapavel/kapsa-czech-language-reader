"""Download the Czech UDPipe 2 model into backend/data with SHA-1 verification.

Usage (from the project root):
    .venv\\Scripts\\python.exe scripts\\fetch_model.py [--force] [--check] [--dest PATH]

The model is not stored in Git (53 MB). The script tries the official LINDAT source first
and falls back to a verified Wayback Machine snapshot if LINDAT is unavailable.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
import urllib.error
import urllib.request
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
FILENAME = "czech-pdt-ud-2.5-191206.udpipe"
DEFAULT_DEST = PROJECT_ROOT / "backend" / "data" / FILENAME
SHA1 = "302143207949a85301320d7270c39806b0f8204d"
SIZE = 56_093_557

SOURCES = [
    (
        "LINDAT",
        "https://lindat.mff.cuni.cz/repository/xmlui/bitstream/handle/11234/1-3131/czech-pdt-ud-2.5-191206.udpipe",
    ),
    (
        "Wayback Machine (snapshot 2022-06-15)",
        "https://web.archive.org/web/20220615120543id_/http://lindat.mff.cuni.cz/repository/xmlui/bitstream/handle/11234/1-3131/czech-pdt-ud-2.5-191206.udpipe",
    ),
]
USER_AGENT = "Kapsa/1.0.0 model fetcher"
CHUNK_SIZE = 1024 * 1024


def sha1_file(path: Path) -> str:
    digest = hashlib.sha1()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(CHUNK_SIZE)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def is_valid(path: Path) -> bool:
    return path.is_file() and path.stat().st_size == SIZE and sha1_file(path) == SHA1


def download(url: str, part: Path) -> tuple[str, int]:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": "application/octet-stream, */*"},
    )
    with urllib.request.urlopen(request, timeout=60) as response, part.open("wb") as fh:
        total = int(response.headers.get("Content-Length") or 0)
        digest = hashlib.sha1()
        done = 0
        last_percent = -1
        while True:
            chunk = response.read(CHUNK_SIZE)
            if not chunk:
                break
            fh.write(chunk)
            digest.update(chunk)
            done += len(chunk)
            if total:
                percent = min(100, done * 100 // total)
                if percent >= last_percent + 20:
                    print(f"  {percent}% ({done / 1048576:.1f} / {total / 1048576:.1f} MB)", flush=True)
                    last_percent = percent
        if total and last_percent < 100:
            print(f"  100% ({done / 1048576:.1f} / {total / 1048576:.1f} MB)", flush=True)
        return digest.hexdigest(), done


def main() -> int:
    parser = argparse.ArgumentParser(description="Download the Czech UDPipe 2 model with SHA-1 verification.")
    parser.add_argument("--dest", type=Path, default=DEFAULT_DEST, help="target path (default: backend/data)")
    parser.add_argument("--force", action="store_true", help="re-download even if a valid model already exists")
    parser.add_argument("--check", action="store_true", help="only verify the existing file and exit")
    args = parser.parse_args()

    dest: Path = args.dest

    if dest.is_file() and is_valid(dest):
        print(f"Model OK: {dest}")
        return 0
    if args.check:
        print(f"Model missing or invalid: {dest}")
        return 1
    if args.force and dest.is_file():
        print(f"Re-downloading model (--force): {dest}")
    elif dest.is_file():
        print(f"Existing model is invalid, re-downloading: {dest}")

    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    errors: list[str] = []

    for name, url in SOURCES:
        print(f"Downloading {FILENAME} from {name}…", flush=True)
        try:
            digest, size = download(url, part)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            part.unlink(missing_ok=True)
            reason = f"HTTP {exc.code}" if isinstance(exc, urllib.error.HTTPError) else str(exc)[:120]
            print(f"  failed: {reason}", flush=True)
            errors.append(f"{name}: {reason}")
            continue

        if digest != SHA1 or size != SIZE:
            part.unlink(missing_ok=True)
            print(f"  SHA-1 mismatch (got {digest}, size {size}); trying next source…", flush=True)
            errors.append(f"{name}: SHA-1 mismatch")
            continue

        part.replace(dest)
        print(f"Saved {dest} ({size} bytes, SHA-1 {digest})")
        return 0

    print("ERROR: could not download a valid UDPipe model.", file=sys.stderr)
    for line in errors:
        print(f"  {line}", file=sys.stderr)
    print(f"Download it manually and put it at: {DEFAULT_DEST}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
