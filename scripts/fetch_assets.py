#!/usr/bin/env python3
"""
Universal Root AIO (AROMA-Next Edition) — Resilient Upstream Asset Fetcher.
Zero external dependencies (Python 3 stdlib only).

Reads sources.json and fetches the latest upstream release assets directly from
their official GitHub Releases (no forks required):
  - Magisk & Forks: official release APKs (verified for update-binary & AndroidManifest)
  - KernelSU & Forks (LKM Mode): ONLY arm64 ksud + GKI aarch64 *_kernelsu.ko modules
  - APatch (KernelPatch): kptools-android (arm64) + kpimg-android

Resilience guarantees:
  - Regex-based asset matching with ordered fallback patterns and fallback repos.
  - Optional entries (`required: false`) are gracefully skipped if upstream changes
    asset names or fails transiently, so one repo never breaks the entire release build.
  - Verifies APK zip integrity, AArch64 ELF headers for ksud/kptools/.ko, and SHA-256.
  - Emits payload/manifest.prop, payload/manifest.json, and dynamic build/release-notes.md.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

USER_AGENT = "RootAIO-ANI-Fetcher/1.0"
ELF_MAGIC = b"\x7fELF"
EM_AARCH64 = 183  # 0xB7

STAGE_EXCLUDE_TOPLEVEL = {
    ".git",
    ".github",
    ".aroma-cache",
    ".fetch-cache",
    "build",
    "dist",
    "scripts",
    "tests",
    "__pycache__",
    ".gitignore",
    ".gitattributes",
    "README.md",
    "CHANGELOG.md",
    "XDA_THREAD.md",
    "build.py",
    "sources.json",
}


def gh_headers(accept_json: bool = True) -> dict[str, str]:
    headers = {"User-Agent": USER_AGENT}
    if accept_json:
        headers["Accept"] = "application/vnd.github+json"
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def http_get_json(url: str) -> Any:
    req = urllib.request.Request(url, headers=gh_headers(accept_json=True))
    with urllib.request.urlopen(req, timeout=45) as resp:
        return json.loads(resp.read().decode("utf-8"))


def http_download(url: str, dest: Path) -> int:
    req = urllib.request.Request(url, headers=gh_headers(accept_json=False))
    dest.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(req, timeout=180) as resp, dest.open("wb") as out:
        shutil.copyfileobj(resp, out)
    return dest.stat().st_size


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def human_size(num_bytes: int) -> str:
    if num_bytes >= 1024 * 1024:
        return f"{num_bytes / (1024 * 1024):.2f} MB"
    if num_bytes >= 1024:
        return f"{num_bytes / 1024:.1f} KB"
    return f"{num_bytes} B"


def sanitize_prop(val: str) -> str:
    return val.replace("\r", " ").replace("\n", " ").replace("|", "/").strip()


def verify_magisk_apk(path: Path) -> None:
    if path.stat().st_size < 100_000:
        raise RuntimeError(f"APK suspiciously small ({path.stat().st_size} bytes): {path.name}")
    try:
        with zipfile.ZipFile(path, "r") as zf:
            bad = zf.testzip()
            if bad is not None:
                raise RuntimeError(f"Corrupt ZIP member '{bad}' in {path.name}")
            names = set(zf.namelist())
            if "AndroidManifest.xml" not in names:
                raise RuntimeError(f"Missing AndroidManifest.xml in {path.name}")
            if "META-INF/com/google/android/update-binary" not in names:
                raise RuntimeError(f"Missing META-INF/com/google/android/update-binary in {path.name}")
    except zipfile.BadZipFile as exc:
        raise RuntimeError(f"Invalid APK archive {path.name}: {exc}") from exc


def verify_arm64_elf(path: Path, label: str) -> None:
    size = path.stat().st_size
    if size < 4096:
        raise RuntimeError(f"{label} binary too small ({size} bytes): {path.name}")
    with path.open("rb") as f:
        hdr = f.read(20)
    if len(hdr) < 20 or hdr[:4] != ELF_MAGIC:
        raise RuntimeError(f"{label} is not a valid ELF binary: {path.name}")
    e_class = hdr[4]
    e_data = hdr[5]
    if e_class != 2 or e_data != 1:
        raise RuntimeError(f"{label} is not 64-bit little-endian ELF: {path.name}")
    e_machine = struct.unpack("<H", hdr[18:20])[0]
    if e_machine != EM_AARCH64:
        raise RuntimeError(f"{label} is not AArch64 (e_machine={e_machine}): {path.name}")


def verify_kpimg(path: Path) -> None:
    size = path.stat().st_size
    if size < 32_768:
        raise RuntimeError(f"kpimg-android suspiciously small ({size} bytes): {path.name}")


class GitHubReleaseClient:
    def __init__(self) -> None:
        self._latest_cache: dict[str, dict[str, Any] | None] = {}
        self._list_cache: dict[str, list[dict[str, Any]]] = {}

    def get_latest(self, repo: str) -> dict[str, Any] | None:
        if repo not in self._latest_cache:
            try:
                self._latest_cache[repo] = http_get_json(f"https://api.github.com/repos/{repo}/releases/latest")
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    self._latest_cache[repo] = None
                else:
                    raise
        return self._latest_cache[repo]

    def get_releases(self, repo: str) -> list[dict[str, Any]]:
        if repo not in self._list_cache:
            self._list_cache[repo] = http_get_json(f"https://api.github.com/repos/{repo}/releases?per_page=15")
        return self._list_cache[repo]

    def iter_candidate_releases(self, repo: str, include_prereleases: bool):
        seen_ids: set[Any] = set()
        if not include_prereleases:
            latest = self.get_latest(repo)
            if latest and not latest.get("draft"):
                seen_ids.add(latest.get("id"))
                yield latest
        releases = self.get_releases(repo)
        # First pass: honor prerelease flag
        for rel in releases:
            if rel.get("draft") or rel.get("id") in seen_ids:
                continue
            if not include_prereleases and rel.get("prerelease"):
                continue
            seen_ids.add(rel.get("id"))
            yield rel
        # Second pass fallback: allow prereleases if nothing stable matched
        for rel in releases:
            if rel.get("draft") or rel.get("id") in seen_ids:
                continue
            seen_ids.add(rel.get("id"))
            yield rel


def match_single_asset(
    assets: list[dict[str, Any]],
    regexes: list[str],
    pick_strategy: str = "first",
) -> dict[str, Any] | None:
    for pattern in regexes:
        rx = re.compile(pattern)
        matched = [a for a in assets if rx.search(a.get("name", ""))]
        if matched:
            matched.sort(key=lambda a: a.get("name", ""))
            return matched[-1] if pick_strategy == "last" else matched[0]
    return None


def match_ksu_lkms(assets: list[dict[str, Any]], regexes: list[str]) -> dict[str, dict[str, Any]]:
    """Return mapping kmi (e.g. 'android14-6.1') -> asset dict (aarch64 GKI only)."""
    found: dict[str, dict[str, Any]] = {}
    for pattern in regexes:
        rx = re.compile(pattern)
        for asset in assets:
            name = asset.get("name", "")
            # Explicitly ignore non-arm64 and non-kernelsu modules (e.g. susfs_guard_lkm)
            if "x86_64" in name or "riscv64" in name or "susfs_guard" in name:
                continue
            m = rx.search(name)
            if m:
                kmi = m.group(1)
                if kmi not in found:
                    found[kmi] = asset
    return dict(sorted(found.items()))


def download_cached(
    url: str,
    dest: Path,
    cache_dir: Path | None,
    cache_key: str,
) -> tuple[int, str]:
    cached = (cache_dir / cache_key) if cache_dir else None
    if cached and cached.is_file() and cached.stat().st_size > 0:
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(cached, dest)
        return dest.stat().st_size, "cache"
    size = http_download(url, dest)
    if cached:
        cached.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(dest, cached)
    return size, "download"


def fetch_magisk_apk(
    entry: dict[str, Any],
    client: GitHubReleaseClient,
    stage_dir: Path,
    cache_dir: Path | None,
) -> dict[str, Any]:
    mid = entry["id"]
    dest = stage_dir / entry["output_relpath"]

    # 1. Optional direct URL override via environment variable (e.g. MAGISK_ALPHA_URL)
    env_var = entry.get("env_url_override", "")
    override_url = os.environ.get(env_var, "").strip() if env_var else ""
    if override_url:
        cache_key = f"{mid}-override-{hashlib.sha256(override_url.encode()).hexdigest()[:12]}.apk"
        size, src = download_cached(override_url, dest, cache_dir, cache_key)
        verify_magisk_apk(dest)
        digest = sha256_file(dest)
        asset_name = override_url.rstrip("/").split("/")[-1] or f"{mid}.apk"
        print(f"[fetch] {mid:<14} {'custom-url':<18} ({human_size(size):>8}, {src}) <- {asset_name}")
        return {
            "id": mid,
            "name": entry["name"],
            "category": entry["category"],
            "kind": entry["kind"],
            "status": "ok",
            "repo": "custom-url",
            "tag": "custom",
            "release_url": override_url,
            "assets": [
                {
                    "name": asset_name,
                    "relpath": entry["output_relpath"],
                    "size_bytes": size,
                    "sha256": digest,
                }
            ],
            "total_bytes": size,
            "fingerprint_part": f"{mid}|custom|{digest}",
        }

    # 2. Optional JSON channel URL (e.g. topjohnwu/magisk-files canary.json)
    channel_url = entry.get("channel_json_url", "")
    if channel_url:
        try:
            ch = http_get_json(channel_url)
            mag = ch.get("magisk") or {}
            dl_url = mag.get("link", "")
            ver = str(mag.get("version", "")).strip()
            ver_code = str(mag.get("versionCode", "")).strip()
            if dl_url and ver:
                tag = f"v{ver}" if not ver.startswith("v") else ver
                if ver_code and ver_code not in tag:
                    tag = f"{tag} ({ver_code})"
                asset_name = dl_url.rstrip("/").split("/")[-1]
                cache_key = f"{mid}-ch-{re.sub(r'[^A-Za-z0-9._-]', '_', tag)}-{asset_name}"
                size, src = download_cached(dl_url, dest, cache_dir, cache_key)
                verify_magisk_apk(dest)
                digest = sha256_file(dest)
                print(f"[fetch] {mid:<14} {tag:<18} ({human_size(size):>8}, {src}) <- {channel_url}")
                return {
                    "id": mid,
                    "name": entry["name"],
                    "category": entry["category"],
                    "kind": entry["kind"],
                    "status": "ok",
                    "repo": entry.get("repo", "topjohnwu/magisk-files"),
                    "tag": tag,
                    "release_url": mag.get("note", dl_url),
                    "assets": [
                        {
                            "name": asset_name,
                            "relpath": entry["output_relpath"],
                            "size_bytes": size,
                            "sha256": digest,
                        }
                    ],
                    "total_bytes": size,
                    "fingerprint_part": f"{mid}|{tag}|{digest}",
                }
        except Exception as exc:
            print(f"[warn] {mid}: channel_json_url failed ({exc}), falling back to GitHub Releases...")

    # 3. GitHub Releases (primary + fallback_sources)
    sources = [
        {
            "repo": entry["repo"],
            "include_prereleases": bool(entry.get("include_prereleases", False)),
            "asset_regexes": entry["asset_regexes"],
            "pick_strategy": entry.get("pick_strategy", "first"),
        }
    ]
    for fb in entry.get("fallback_sources", []):
        sources.append(
            {
                "repo": fb["repo"],
                "include_prereleases": bool(fb.get("include_prereleases", entry.get("include_prereleases", False))),
                "asset_regexes": fb.get("asset_regexes", entry["asset_regexes"]),
                "pick_strategy": fb.get("pick_strategy", "first"),
            }
        )

    errors: list[str] = []
    for src_cfg in sources:
        repo = src_cfg["repo"]
        try:
            for rel in client.iter_candidate_releases(repo, src_cfg["include_prereleases"]):
                asset = match_single_asset(
                    rel.get("assets", []),
                    src_cfg["asset_regexes"],
                    src_cfg["pick_strategy"],
                )
                if not asset:
                    continue
                tag = rel.get("tag_name", "unknown")
                asset_name = asset["name"]
                asset_id = str(asset.get("id", "0"))
                cache_key = f"{mid}-{asset_id}-{asset_name}"
                size, src = download_cached(asset["browser_download_url"], dest, cache_dir, cache_key)
                verify_magisk_apk(dest)
                digest = sha256_file(dest)
                print(f"[fetch] {mid:<14} {tag[:18]:<18} ({human_size(size):>8}, {src}) <- {repo}/{asset_name}")
                return {
                    "id": mid,
                    "name": entry["name"],
                    "category": entry["category"],
                    "kind": entry["kind"],
                    "status": "ok",
                    "repo": repo,
                    "tag": tag,
                    "release_url": rel.get("html_url", f"https://github.com/{repo}/releases"),
                    "assets": [
                        {
                            "name": asset_name,
                            "relpath": entry["output_relpath"],
                            "size_bytes": size,
                            "sha256": digest,
                        }
                    ],
                    "total_bytes": size,
                    "fingerprint_part": f"{mid}|{repo}|{tag}|{digest}",
                }
            errors.append(f"{repo}: no matching APK asset")
        except Exception as exc:
            errors.append(f"{repo}: {exc}")

    raise RuntimeError("; ".join(errors))


def fetch_ksu_lkm(
    entry: dict[str, Any],
    client: GitHubReleaseClient,
    stage_dir: Path,
    cache_dir: Path | None,
) -> dict[str, Any]:
    mid = entry["id"]
    out_dir = stage_dir / entry["output_dir"]
    ksud_regexes = entry["ksud_regexes"]
    lkm_regexes = entry["lkm_regexes"]

    sources = [
        {
            "repo": entry["repo"],
            "include_prereleases": bool(entry.get("include_prereleases", False)),
        }
    ]
    for fb in entry.get("fallback_sources", []):
        sources.append(
            {
                "repo": fb["repo"],
                "include_prereleases": bool(fb.get("include_prereleases", False)),
            }
        )

    errors: list[str] = []
    for src_cfg in sources:
        repo = src_cfg["repo"]
        try:
            for rel in client.iter_candidate_releases(repo, src_cfg["include_prereleases"]):
                assets = rel.get("assets", [])
                ksud_asset = match_single_asset(assets, ksud_regexes)
                lkm_map = match_ksu_lkms(assets, lkm_regexes)
                if not ksud_asset or not lkm_map:
                    continue

                tag = rel.get("tag_name", "unknown")
                if out_dir.exists():
                    shutil.rmtree(out_dir)
                out_dir.mkdir(parents=True, exist_ok=True)

                recorded: list[dict[str, Any]] = []
                total_bytes = 0
                fp_parts = [f"{mid}|{repo}|{tag}"]

                # 1. ksud (arm64)
                ksud_dest = out_dir / "ksud"
                ksud_key = f"{mid}-{ksud_asset.get('id', '0')}-{ksud_asset['name']}"
                ksud_size, ksud_src = download_cached(
                    ksud_asset["browser_download_url"], ksud_dest, cache_dir, ksud_key
                )
                verify_arm64_elf(ksud_dest, f"{mid}/ksud")
                os.chmod(ksud_dest, 0o755)
                ksud_sha = sha256_file(ksud_dest)
                total_bytes += ksud_size
                fp_parts.append(f"ksud:{ksud_sha}")
                recorded.append(
                    {
                        "name": ksud_asset["name"],
                        "relpath": f"{entry['output_dir']}/ksud",
                        "size_bytes": ksud_size,
                        "sha256": ksud_sha,
                    }
                )

                # 2. GKI arm64 .ko modules (normalized to <kmi>_kernelsu.ko)
                kmis: list[str] = []
                for kmi, ko_asset in lkm_map.items():
                    ko_name = f"{kmi}_kernelsu.ko"
                    ko_dest = out_dir / ko_name
                    ko_key = f"{mid}-{ko_asset.get('id', '0')}-{ko_asset['name']}"
                    ko_size, _ = download_cached(
                        ko_asset["browser_download_url"], ko_dest, cache_dir, ko_key
                    )
                    verify_arm64_elf(ko_dest, f"{mid}/{ko_name}")
                    ko_sha = sha256_file(ko_dest)
                    total_bytes += ko_size
                    kmis.append(kmi)
                    fp_parts.append(f"{kmi}:{ko_sha}")
                    recorded.append(
                        {
                            "name": ko_asset["name"],
                            "relpath": f"{entry['output_dir']}/{ko_name}",
                            "kmi": kmi,
                            "size_bytes": ko_size,
                            "sha256": ko_sha,
                        }
                    )

                print(
                    f"[fetch] {mid:<14} {tag[:18]:<18} ({human_size(total_bytes):>8}, {ksud_src}) "
                    f"<- {repo} [ksud + {len(kmis)} GKI .ko]"
                )
                return {
                    "id": mid,
                    "name": entry["name"],
                    "category": entry["category"],
                    "kind": entry["kind"],
                    "status": "ok",
                    "repo": repo,
                    "tag": tag,
                    "release_url": rel.get("html_url", f"https://github.com/{repo}/releases"),
                    "kmis": kmis,
                    "assets": recorded,
                    "total_bytes": total_bytes,
                    "fingerprint_part": "|".join(fp_parts),
                }
            errors.append(f"{repo}: missing arm64 ksud or GKI .ko assets")
        except Exception as exc:
            errors.append(f"{repo}: {exc}")

    raise RuntimeError("; ".join(errors))


def fetch_apatch_kp(
    entry: dict[str, Any],
    client: GitHubReleaseClient,
    stage_dir: Path,
    cache_dir: Path | None,
) -> dict[str, Any]:
    mid = entry["id"]
    repo = entry["repo"]
    out_dir = stage_dir / entry["output_dir"]

    for rel in client.iter_candidate_releases(repo, bool(entry.get("include_prereleases", False))):
        assets = rel.get("assets", [])
        kptools_asset = match_single_asset(assets, entry["kptools_regexes"])
        kpimg_asset = match_single_asset(assets, entry["kpimg_regexes"])
        if not kptools_asset or not kpimg_asset:
            continue

        tag = rel.get("tag_name", "unknown")
        if out_dir.exists():
            shutil.rmtree(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)

        kpt_dest = out_dir / "kptools"
        kpi_dest = out_dir / "kpimg-android"

        kpt_size, kpt_src = download_cached(
            kptools_asset["browser_download_url"],
            kpt_dest,
            cache_dir,
            f"{mid}-{kptools_asset.get('id', '0')}-{kptools_asset['name']}",
        )
        verify_arm64_elf(kpt_dest, f"{mid}/kptools")
        os.chmod(kpt_dest, 0o755)
        kpt_sha = sha256_file(kpt_dest)

        kpi_size, _ = download_cached(
            kpimg_asset["browser_download_url"],
            kpi_dest,
            cache_dir,
            f"{mid}-{kpimg_asset.get('id', '0')}-{kpimg_asset['name']}",
        )
        verify_kpimg(kpi_dest)
        kpi_sha = sha256_file(kpi_dest)

        # Optional informational APatch Manager release tag (non-fatal)
        apatch_app_tag = ""
        info_repo = entry.get("info_repo", "")
        if info_repo:
            try:
                app_rel = client.get_latest(info_repo)
                if app_rel:
                    apatch_app_tag = str(app_rel.get("tag_name", ""))
            except Exception:
                pass

        total_bytes = kpt_size + kpi_size
        print(
            f"[fetch] {mid:<14} {tag[:18]:<18} ({human_size(total_bytes):>8}, {kpt_src}) "
            f"<- {repo} [kptools + kpimg-android]"
        )
        return {
            "id": mid,
            "name": entry["name"],
            "category": entry["category"],
            "kind": entry["kind"],
            "status": "ok",
            "repo": repo,
            "tag": tag,
            "apatch_manager_tag": apatch_app_tag,
            "release_url": rel.get("html_url", f"https://github.com/{repo}/releases"),
            "assets": [
                {
                    "name": kptools_asset["name"],
                    "relpath": f"{entry['output_dir']}/kptools",
                    "size_bytes": kpt_size,
                    "sha256": kpt_sha,
                },
                {
                    "name": kpimg_asset["name"],
                    "relpath": f"{entry['output_dir']}/kpimg-android",
                    "size_bytes": kpi_size,
                    "sha256": kpi_sha,
                },
            ],
            "total_bytes": total_bytes,
            "fingerprint_part": f"{mid}|{repo}|{tag}|{kpt_sha}|{kpi_sha}",
        }

    raise RuntimeError(f"{repo}: missing kptools-android or kpimg-android assets")


def copy_ak3_source(repo_root: Path, stage_dir: Path) -> None:
    if stage_dir.exists():
        shutil.rmtree(stage_dir)
    stage_dir.mkdir(parents=True, exist_ok=True)
    for item in repo_root.iterdir():
        if item.name in STAGE_EXCLUDE_TOPLEVEL:
            continue
        dest = stage_dir / item.name
        if item.is_dir():
            shutil.copytree(item, dest)
        else:
            shutil.copy2(item, dest)


def build_staging(
    manifest_path: Path,
    repo_root: Path,
    stage_dir: Path,
    cache_dir: Path | None,
    release_notes_path: Path,
) -> dict[str, Any]:
    config = json.loads(manifest_path.read_text(encoding="utf-8"))
    copy_ak3_source(repo_root, stage_dir)

    payload_dir = stage_dir / "payload"
    payload_dir.mkdir(parents=True, exist_ok=True)
    if cache_dir:
        cache_dir.mkdir(parents=True, exist_ok=True)

    client = GitHubReleaseClient()
    results: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    fp_hasher = hashlib.sha256()

    for entry in config["methods"]:
        kind = entry["kind"]
        required = bool(entry.get("required", False))
        try:
            if kind == "magisk_apk":
                item = fetch_magisk_apk(entry, client, stage_dir, cache_dir)
            elif kind == "ksu_lkm":
                item = fetch_ksu_lkm(entry, client, stage_dir, cache_dir)
            elif kind == "apatch_kp":
                item = fetch_apatch_kp(entry, client, stage_dir, cache_dir)
            else:
                raise RuntimeError(f"Unsupported method kind: {kind}")
            results.append(item)
            fp_hasher.update((item["fingerprint_part"] + "\n").encode("utf-8"))
        except Exception as exc:
            if required:
                raise RuntimeError(f"Required root method '{entry['id']}' failed: {exc}") from exc
            print(f"[WARN] Skipping optional method '{entry['id']}': {exc}", file=sys.stderr)
            skipped_item = {
                "id": entry["id"],
                "name": entry["name"],
                "category": entry["category"],
                "kind": kind,
                "status": "skipped",
                "repo": entry.get("repo", ""),
                "tag": "unavailable",
                "reason": str(exc),
                "assets": [],
                "total_bytes": 0,
            }
            results.append(skipped_item)
            skipped.append(skipped_item)

    now = dt.datetime.now(dt.timezone.utc)
    build_date = now.strftime("%Y-%m-%d")
    fingerprint = fp_hasher.hexdigest()[:12]
    ok_items = [x for x in results if x["status"] == "ok"]
    total_bytes = sum(x["total_bytes"] for x in ok_items)

    # 1. payload/manifest.prop (consumed by probe-env.sh, aroma-config & anykernel.sh)
    prop_lines = [
        f"build_date={build_date}",
        f"bundle_fingerprint={fingerprint}",
        f"bundled_count={len(ok_items)}",
        f"skipped_count={len(skipped)}",
        f"total_size_human={human_size(total_bytes)}",
    ]
    for item in results:
        mid = item["id"]
        avail = "1" if item["status"] == "ok" else "0"
        prop_lines.append(f"avail_{mid}={avail}")
        prop_lines.append(f"ver_{mid}={sanitize_prop(item['tag'])}")
        prop_lines.append(f"repo_{mid}={sanitize_prop(item.get('repo', ''))}")
        if item.get("kmis"):
            prop_lines.append(f"kmis_{mid}={','.join(item['kmis'])}")
            prop_lines.append(f"kmi_count_{mid}={len(item['kmis'])}")
        if item.get("apatch_manager_tag"):
            prop_lines.append(f"app_ver_{mid}={sanitize_prop(item['apatch_manager_tag'])}")
    (payload_dir / "manifest.prop").write_text("\n".join(prop_lines) + "\n", encoding="utf-8", newline="\n")

    # 2. payload/manifest.json
    manifest_out = {
        "project_name": config["project_name"],
        "project_id": config["project_id"],
        "build_date_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "bundle_fingerprint": fingerprint,
        "bundled_methods": len(ok_items),
        "skipped_methods": len(skipped),
        "total_payload_bytes": total_bytes,
        "methods": results,
    }
    (payload_dir / "manifest.json").write_text(
        json.dumps(manifest_out, indent=2) + "\n", encoding="utf-8", newline="\n"
    )

    # 3. Dynamic GitHub Release Notes (build/release-notes.md)
    ani_tag = os.environ.get("ANI_RELEASE_TAG", "latest")
    recent_commits: list[str] = []
    try:
        git_out = subprocess.check_output(
            ["git", "log", "-n", "10", "--pretty=format:- %s (`%h`)"],
            cwd=str(repo_root),
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        if git_out:
            recent_commits = [ln for ln in git_out.splitlines() if ln.strip()]
    except Exception:
        pass

    rn_lines = [
        f"## {config['project_name']} — Automated Release (`{build_date}`)",
        "",
        "Single flashable **AnyKernel3 + AROMA-Next-Installer (`ANI`)** All-in-One Root ZIP with automatic weekly upstream updates.",
        "Supports **Custom Recovery Touch GUI (`BOOTMODE=0`)** and **Kernel Flasher App Volume Key Mode (`BOOTMODE=1`)**.",
        "",
        f"- **Build Date (UTC):** `{now.strftime('%Y-%m-%d %H:%M UTC')}`",
        f"- **AROMA-Next-Installer (`ANI`):** `{ani_tag}`",
        f"- **Bundled Root Methods:** `{len(ok_items)}` active" + (f" (`{len(skipped)}` skipped)" if skipped else ""),
        f"- **Total Root Payload:** `{human_size(total_bytes)}`",
        f"- **Bundle Fingerprint:** `{fingerprint}`",
        "",
        "### Bundled Root Methods & Versions",
        "",
        "| Method | Category | Target Partition | Upstream Repo | Version | Details | Payload Size |",
        "| :--- | :---: | :---: | :--- | :---: | :--- | ---: |",
    ]
    part_map = {
        "magisk": "APK Native (`boot`/`init_boot`)",
        "ksu": "`init_boot` (GKI 2.0) / `boot`",
        "apatch": "**`boot` (Strict Kernel Patch)**",
    }
    for item in results:
        cat = item["category"]
        part = part_map.get(cat, "auto")
        repo_str = item.get("repo", "")
        repo_md = f"[`{repo_str}`](https://github.com/{repo_str})" if "/" in repo_str else f"`{repo_str}`"
        if item["status"] != "ok":
            rn_lines.append(
                f"| **{item['name']}** | `{cat}` | {part} | {repo_md} | *Skipped* | {item.get('reason', 'upstream unavailable')[:70]} | — |"
            )
            continue
        ver_md = f"[`{item['tag']}`]({item['release_url']})"
        if item["kind"] == "ksu_lkm":
            detail = f"`ksud` (arm64) + `{len(item.get('kmis', []))}` GKI `.ko` (`{item['kmis'][0]}`..`{item['kmis'][-1]}`)"
        elif item["kind"] == "apatch_kp":
            app_note = f" • Manager `{item['apatch_manager_tag']}`" if item.get("apatch_manager_tag") else ""
            detail = f"`kptools` (arm64) + `kpimg-android`{app_note}"
        else:
            a0 = item["assets"][0]
            detail = f"`{a0['name']}` (`{a0['sha256'][:10]}`)"
        rn_lines.append(
            f"| **{item['name']}** | `{cat}` | {part} | {repo_md} | {ver_md} | {detail} | {human_size(item['total_bytes'])} |"
        )

    if recent_commits:
        rn_lines.extend(["", "### Recent Repository Changes", ""] + recent_commits)

    rn_lines.extend(
        [
            "",
            "### Flashing Instructions",
            "1. Download `ANI-Root-AIO.zip` and verify against `SHA256SUMS.txt`.",
            "2. Flash in **Custom Recovery** (TWRP / OrangeFox / PitchBlack / AERA — full Touch GUI) or a **Kernel Flasher App** (Volume Key UI).",
            "3. Choose your Root Method (**Magisk / Kitsune / Canary**, **KernelSU / KSU-Next / SukiSU-Ultra LKM**, or **APatch**).",
            "4. For **APatch**, type your alphanumeric SuperKey (8–63 chars, letters + digits) directly via ANI's native Touch Keyboard (`inputbox()`) or auto-generate a secure 12-char key.",
            "5. Install the matching companion Manager APK after booting into Android (for KernelSU / APatch).",
            "",
            f"<!-- bundle-fingerprint: {fingerprint} -->",
            f"<!-- ani-release: {ani_tag} -->",
            f"<!-- upstream-lock: {os.environ.get('UPSTREAM_LOCK', fingerprint)} -->",
        ]
    )
    release_notes_path.parent.mkdir(parents=True, exist_ok=True)
    release_notes_path.write_text("\n".join(rn_lines) + "\n", encoding="utf-8", newline="\n")

    print(
        f"\n[fetch] Staged {len(ok_items)} active methods ({len(skipped)} skipped, "
        f"{human_size(total_bytes)}) into {stage_dir} [fingerprint={fingerprint}]"
    )
    return manifest_out


def main() -> None:
    ap = argparse.ArgumentParser(description="Fetch latest upstream root assets and stage AK3+ANI build dir.")
    ap.add_argument("--manifest", default="sources.json", help="Path to sources.json")
    ap.add_argument("--repo-root", default=".", help="Repository root containing AnyKernel3 & META-INF")
    ap.add_argument("--stage-dir", default="build/ak3", help="Staging directory passed to aroma-next-action")
    ap.add_argument("--cache-dir", default="", help="Optional download cache directory")
    ap.add_argument("--release-notes", default="build/release-notes.md", help="Generated Markdown release notes path")
    args = ap.parse_args()

    cache_dir = Path(args.cache_dir).resolve() if args.cache_dir else None
    result = build_staging(
        manifest_path=Path(args.manifest).resolve(),
        repo_root=Path(args.repo_root).resolve(),
        stage_dir=Path(args.stage_dir).resolve(),
        cache_dir=cache_dir,
        release_notes_path=Path(args.release_notes).resolve(),
    )

    gh_out = os.environ.get("GITHUB_OUTPUT")
    if gh_out:
        with open(gh_out, "a", encoding="utf-8") as f:
            f.write(f"fingerprint={result['bundle_fingerprint']}\n")
            f.write(f"build_date={result['build_date_utc'][:10]}\n")
            f.write(f"bundled_methods={result['bundled_methods']}\n")
            f.write(f"skipped_methods={result['skipped_methods']}\n")


if __name__ == "__main__":
    main()
