#!/usr/bin/env python3
"""
Upstream Update Checker for Scheduled GitHub Actions.
Zero external dependencies (Python 3 stdlib only).

Checks current upstream tags/assets for every entry in sources.json plus
Miustone/AROMA-Next-Installer, computes a deterministic version-lock hash,
and compares it against the latest GitHub Release body of this repository.
Emits changed=true|false, upstream_lock, and ani_tag into GITHUB_OUTPUT.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import urllib.error
from pathlib import Path

from fetch_assets import (
    GitHubReleaseClient,
    http_get_json,
    match_ksu_lkms,
    match_single_asset,
)


def get_latest_published_lock(repo: str) -> str:
    if not repo:
        return ""
    try:
        rels = http_get_json(f"https://api.github.com/repos/{repo}/releases?per_page=5")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return ""
        raise
    for rel in rels:
        body = rel.get("body") or ""
        m = re.search(r"<!--\s*upstream-lock:\s*([0-9a-f]+)\s*-->", body)
        if m:
            return m.group(1)
    return ""


def probe_entry_version(entry: dict, client: GitHubReleaseClient) -> str:
    mid = entry["id"]
    kind = entry["kind"]

    env_var = entry.get("env_url_override", "")
    if env_var and os.environ.get(env_var, "").strip():
        return f"override:{hashlib.sha256(os.environ[env_var].encode()).hexdigest()[:12]}"

    if kind == "magisk_apk" and entry.get("channel_json_url"):
        try:
            ch = http_get_json(entry["channel_json_url"])
            mag = ch.get("magisk") or {}
            if mag.get("version"):
                return f"channel:{mag.get('version')}:{mag.get('versionCode', '')}"
        except Exception:
            pass

    repo = entry["repo"]
    include_pre = bool(entry.get("include_prereleases", False))
    for rel in client.iter_candidate_releases(repo, include_pre):
        assets = rel.get("assets", [])
        tag = rel.get("tag_name", "unknown")
        if kind == "magisk_apk":
            a = match_single_asset(assets, entry["asset_regexes"], entry.get("pick_strategy", "first"))
            if a:
                return f"{repo}:{tag}:{a['name']}"
        elif kind == "ksu_lkm":
            k = match_single_asset(assets, entry["ksud_regexes"])
            l = match_ksu_lkms(assets, entry["lkm_regexes"])
            if k and l:
                return f"{repo}:{tag}:{k['name']}:lkms={len(l)}"
        elif kind == "apatch_kp":
            t = match_single_asset(assets, entry["kptools_regexes"])
            i = match_single_asset(assets, entry["kpimg_regexes"])
            if t and i:
                return f"{repo}:{tag}:{t['name']}:{i['name']}"
    raise RuntimeError(f"no matching release asset in {repo}")


def main() -> None:
    ap = argparse.ArgumentParser(description="Check if upstream root methods or ANI updated.")
    ap.add_argument("--manifest", default="sources.json")
    ap.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", ""))
    ap.add_argument("--force", default="false")
    args = ap.parse_args()

    config = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    ani_repo = config.get("ani_repo", "Miustone/AROMA-Next-Installer")

    client = GitHubReleaseClient()
    h = hashlib.sha256()

    ani_rel = client.get_latest(ani_repo) or {}
    ani_tag = str(ani_rel.get("tag_name", "unknown"))
    h.update(f"ANI|{ani_repo}|{ani_tag}\n".encode("utf-8"))
    print(f"[check] {'AROMA-Next-Installer':<22} {ani_tag}")

    for entry in config["methods"]:
        mid = entry["id"]
        required = bool(entry.get("required", False))
        try:
            sig = probe_entry_version(entry, client)
            h.update(f"{mid}|{sig}\n".encode("utf-8"))
            print(f"[check] {mid:<22} {sig}")
        except Exception as exc:
            if required:
                raise RuntimeError(f"Required upstream check failed for '{mid}': {exc}") from exc
            print(f"[warn]  {mid:<22} skipped ({exc})", file=sys.stderr)
            h.update(f"{mid}|skipped\n".encode("utf-8"))

    upstream_lock = h.hexdigest()[:16]
    published_lock = get_latest_published_lock(args.repo)
    force = args.force.strip().lower() in ("1", "true", "yes")
    changed = force or (upstream_lock != published_lock)

    print(f"\n[check] upstream_lock={upstream_lock} published_lock={published_lock or 'none'} changed={changed}")

    gh_out = os.environ.get("GITHUB_OUTPUT")
    if gh_out:
        with open(gh_out, "a", encoding="utf-8") as f:
            f.write(f"upstream_lock={upstream_lock}\n")
            f.write(f"ani_tag={ani_tag}\n")
            f.write(f"changed={'true' if changed else 'false'}\n")


if __name__ == "__main__":
    main()
