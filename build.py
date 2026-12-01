#!/usr/bin/env python3
"""
Local Builder for Universal Root AIO (AROMA-Next Edition).
Zero external dependencies (Python 3 stdlib only).

Usage:
  # Full local build (fetches latest upstream root assets + latest ANI release):
  python build.py

  # Build with local caches (fast rebuilds):
  python build.py --cache

  # Dry-run template build (skips fetching root payloads, packages AK3 + ANI only):
  python build.py --skip-fetch --aroma-zip /path/to/AROMA-Next-Installer.zip
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "scripts"))
import fetch_assets  # noqa: E402

UPSTREAM_ANI_REPO = "Miustone/AROMA-Next-Installer"
UPSTREAM_ANI_ASSET = "AROMA-Next-Installer.zip"

LF_SUFFIXES = {".sh", ".edify", ".prop", ".lang", ".txt", ".rc", ".json"}
LF_NAMES = {"aroma-config", "updater-script", "update-binary", "update-binary-installer"}
EXEC_NAMES = {
    "update-binary",
    "update-binary-installer",
    "aroma_installer-arm64",
    "aroma_installer-arm32",
    "aroma_installer-x86_64",
    "busybox",
    "magiskboot",
    "magiskpolicy",
    "fec",
    "httools_static",
    "lptools_static",
    "snapshotupdater_static",
    "ksud",
    "kptools",
}


def gh_request(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "RootAIO-ANI-Builder/1.0"})
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=120) as resp:
        return resp.read()


def resolve_ani_zip(version: str, cache_dir: Path) -> tuple[Path, str]:
    cache_dir.mkdir(parents=True, exist_ok=True)
    api_url = (
        f"https://api.github.com/repos/{UPSTREAM_ANI_REPO}/releases/latest"
        if version.lower() == "latest"
        else f"https://api.github.com/repos/{UPSTREAM_ANI_REPO}/releases/tags/{version}"
    )
    meta = json.loads(gh_request(api_url).decode("utf-8"))
    tag = meta.get("tag_name", version)
    cached = cache_dir / f"AROMA-Next-Installer-{tag}.zip"
    if cached.is_file() and cached.stat().st_size > 0:
        print(f"[ani] Using cached {cached.name}")
        return cached, tag
    dl_url = next((a["browser_download_url"] for a in meta.get("assets", []) if a.get("name") == UPSTREAM_ANI_ASSET), None)
    if not dl_url:
        raise SystemExit(f"Asset {UPSTREAM_ANI_ASSET} not found in {UPSTREAM_ANI_REPO} ({tag})")
    print(f"[ani] Downloading {UPSTREAM_ANI_ASSET} ({tag})...")
    cached.write_bytes(gh_request(dl_url))
    return cached, tag


def should_include_from_ani(arc: str, archs: set[str]) -> bool:
    if arc.startswith("META-INF/com/google/android/bin/aroma_installer-"):
        return arc.rsplit("-", 1)[-1] in archs
    if arc.startswith("META-INF/com/google/android/aroma/"):
        return not arc.endswith((".edify", "changelog.txt"))
    return False


def normalize_lf(rel: str, data: bytes) -> bytes:
    p = Path(rel)
    if p.name in LF_NAMES or p.suffix in LF_SUFFIXES:
        return data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    return data


def mode_for(rel: str) -> int:
    p = Path(rel)
    if p.name in EXEC_NAMES or p.suffix == ".sh":
        return 0o755
    return 0o644


def package_zip(stage_dir: Path, ani_zip: Path, out_zip: Path, archs: set[str]) -> None:
    entries: dict[str, tuple[bytes, int]] = {}
    with zipfile.ZipFile(ani_zip, "r") as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            arc = info.filename
            if should_include_from_ani(arc, archs):
                entries[arc] = (normalize_lf(arc, zf.read(info)), mode_for(arc))

    for p in sorted(stage_dir.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(stage_dir).as_posix()
        entries[rel] = (normalize_lf(rel, p.read_bytes()), mode_for(rel))

    out_zip.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for arc in sorted(entries.keys()):
            data, mode = entries[arc]
            zi = zipfile.ZipInfo(arc)
            zi.external_attr = mode << 16
            zf.writestr(zi, data, compress_type=zipfile.ZIP_DEFLATED)

    digest = hashlib.sha256(out_zip.read_bytes()).hexdigest()
    (out_zip.parent / "SHA256SUMS.txt").write_text(f"{digest}  {out_zip.name}\n", encoding="utf-8", newline="\n")
    print(f"[build] Packaged {out_zip} ({out_zip.stat().st_size:,} bytes, {len(entries)} entries)")
    print(f"[build] SHA-256: {digest}")


def main() -> None:
    ap = argparse.ArgumentParser(description="Build Universal Root AIO (AROMA-Next + AnyKernel3) ZIP locally.")
    ap.add_argument("-o", "--output", default="dist/ANI-Root-AIO.zip", help="Output ZIP path")
    ap.add_argument("--aroma-version", default="latest", help="AROMA-Next-Installer release tag")
    ap.add_argument("--aroma-zip", default="", help="Optional local AROMA-Next-Installer.zip (offline)")
    ap.add_argument("--architectures", default="arm64,arm32", help="Comma-separated ANI binary archs")
    ap.add_argument("--cache", action="store_true", help="Cache downloaded upstream root assets in .fetch-cache/")
    ap.add_argument("--skip-fetch", action="store_true", help="Skip fetching upstream root assets (Dry-Run ZIP)")
    args = ap.parse_args()

    stage_dir = ROOT / "build" / "ak3"
    if args.skip_fetch:
        fetch_assets.copy_ak3_source(ROOT, stage_dir)
    else:
        cache_dir = (ROOT / ".fetch-cache") if args.cache else None
        fetch_assets.build_staging(
            manifest_path=ROOT / "sources.json",
            repo_root=ROOT,
            stage_dir=stage_dir,
            cache_dir=cache_dir,
            release_notes_path=ROOT / "build" / "release-notes.md",
        )

    if args.aroma_zip:
        ani_zip = Path(args.aroma_zip).resolve()
    else:
        ani_zip, _ = resolve_ani_zip(args.aroma_version, ROOT / ".aroma-cache")

    archs = {a.strip() for a in args.architectures.split(",") if a.strip()}
    package_zip(stage_dir, ani_zip, (ROOT / args.output).resolve(), archs)


if __name__ == "__main__":
    main()
