#!/usr/bin/env python3
"""
Automated Verification Suite for Universal Root AIO (AROMA-Next Edition).
Zero external dependencies (Python 3 stdlib only).

Verifies:
  1. sources.json schema & regex validity
  2. POSIX sh syntax (sh -n) & LF line endings across all shell scripts
  3. anykernel.sh architectural invariants (no global BLOCK=auto, strict APatch boot guard, no piped exit codes)
  4. aroma-config Edify function whitelist, balanced if/endif & parens
  5. Live unit tests of META-INF/com/google/android/aroma/apatch-key.sh (validation, generation, preset, cleanup)
  6. Packaged flashable ZIP verification (structure, 0755 perms, LF endings, payload SHA-256 integrity)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

REGISTERED_ANI_FUNCS = {
    "setcolor", "ini_set", "ini_get", "calibrate", "calibrate_matrix", "calibtool",
    "theme", "accent", "is_volkey", "fontload", "fontresload", "loadlang", "lang",
    "getvar", "setvar", "appendvar", "prependvar", "file_getprop", "prop", "zipprop",
    "resprop", "sysprop", "property_get", "writetmpfile", "write", "readtmpfile", "read",
    "ziptotmp", "restotmp", "readfile", "readfile_aroma", "zipread", "resread",
    "zipexec", "resexec", "run_program", "exec", "anisplash", "splash", "checkbox",
    "form", "selectbox", "textbox", "viewbox", "checkviewbox", "agreebox", "menubox",
    "slider", "inputbox", "live_appearance", "install", "filemanager", "alert", "textdialog",
    "confirm", "getdisksize", "getdiskfree", "getdiskusedpercent", "cmp", "cal", "iif",
    "exit", "pleasewait", "reboot", "back", "goto", "gotolabel", "include", "eval",
}


def find_posix_sh() -> str | None:
    for cand in ("sh", "bash", r"C:\Program Files\Git\bin\sh.exe", r"C:\Program Files\Git\usr\bin\sh.exe"):
        found = shutil.which(cand) or (cand if Path(cand).is_file() else None)
        if found:
            return found
    return None


def check_sources_json() -> None:
    cfg = json.loads((ROOT / "sources.json").read_text(encoding="utf-8"))
    methods = cfg.get("methods", [])
    assert len(methods) >= 5, "sources.json must declare at least 5 root methods"
    ids = [m["id"] for m in methods]
    assert len(ids) == len(set(ids)), f"Duplicate method IDs in sources.json: {ids}"
    for m in methods:
        for key in ("asset_regexes", "ksud_regexes", "lkm_regexes", "kptools_regexes", "kpimg_regexes"):
            for pat in m.get(key, []):
                re.compile(pat)
    print(f"[PASS] sources.json valid ({len(methods)} root methods, all regexes compile)")


def check_shell_scripts() -> None:
    sh_bin = find_posix_sh()
    scripts = [
        ROOT / "anykernel.sh",
        ROOT / "tools" / "ak3-aroma.sh",
        ROOT / "META-INF" / "com" / "google" / "android" / "update-binary",
        ROOT / "META-INF" / "com" / "google" / "android" / "aroma" / "probe-env.sh",
        ROOT / "META-INF" / "com" / "google" / "android" / "aroma" / "apatch-key.sh",
    ]
    for sc in scripts:
        raw = sc.read_bytes()
        assert b"\r" not in raw, f"CR byte found in {sc}"
        if sh_bin:
            res = subprocess.run([sh_bin, "-n", str(sc)], capture_output=True, text=True)
            assert res.returncode == 0, f"sh -n failed on {sc}:\n{res.stderr}"

    # Verify anykernel.sh architectural safety invariants
    ak = (ROOT / "anykernel.sh").read_text(encoding="utf-8")
    assert not re.search(r"^\s*BLOCK=auto\b", ak, re.MULTILINE), "anykernel.sh must NOT run global BLOCK=auto!"
    assert "BLOCK=boot" in ak, "APatch branch must explicitly set BLOCK=boot"
    assert "*init_boot*" in ak, "APatch branch must assert target is never init_boot"
    assert "cleanup_apatch_secrets" in ak and "trap cleanup_apatch_secrets" in ak, "Must trap & clean SuperKey temp files"
    assert "--image \"$apatch_work/kernel-b\" --skey \"$superkey\" --kpimg \"$kpimg\" --out \"$SPLITIMG/kernel\"" in ak
    print(f"[PASS] Shell scripts LF-clean, sh -n OK ({'checked with ' + sh_bin if sh_bin else 'sh unavailable'}), invariants verified")


def check_aroma_config() -> None:
    ac_path = ROOT / "META-INF" / "com" / "google" / "android" / "aroma-config"
    raw = ac_path.read_bytes()
    assert b"\r" not in raw, "CR byte found in aroma-config"
    text = raw.decode("utf-8")

    # Strip comments and string literals to check balanced syntax & function calls
    no_comments = re.sub(r"(?m)^\s*#.*$", "", text)
    no_strings = re.sub(r'"(?:\\.|[^"\\])*"', '""', no_comments)

    depth = 0
    for ch in no_strings:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            assert depth >= 0, "Unbalanced ')' in aroma-config"
    assert depth == 0, f"Unbalanced '(' in aroma-config (remaining depth={depth})"

    ifs = len(re.findall(r"\bif\b", no_strings))
    endifs = len(re.findall(r"\bendif\b", no_strings))
    assert ifs == endifs, f"Unbalanced if/endif in aroma-config (if={ifs}, endif={endifs})"

    used_funcs = set(re.findall(r"\b([a-zA-Z_][a-zA-Z0-9_]*)\s*\(", no_strings))
    used_funcs -= {"if"}
    unknown = used_funcs - REGISTERED_ANI_FUNCS
    assert not unknown, f"Unknown Edify functions in aroma-config (not registered in ANI): {unknown}"

    assert "<code>" not in text, "Unsupported <code> tag found in aroma-config"
    print(f"[PASS] aroma-config valid ({len(used_funcs)} registered ANI functions, {ifs} balanced if/endif blocks)")


def check_apatch_key_script() -> None:
    sh_bin = find_posix_sh()
    if not sh_bin:
        print("[SKIP] apatch-key.sh live unit tests (POSIX sh not found)")
        return

    script = str(ROOT / "META-INF" / "com" / "google" / "android" / "aroma" / "apatch-key.sh")

    def run_cmd(args: list[str], env_extra: dict[str, str]) -> subprocess.CompletedProcess[str]:
        env = os.environ.copy()
        env.update(env_extra)
        return subprocess.run([sh_bin, script, *args], capture_output=True, text=True, env=env)

    with tempfile.TemporaryDirectory() as td:
        env = {"AROMA_TMP": td}

        invalid_keys = [
            "",
            "Ab12345",          # 7 chars (too short)
            "A1" * 32,          # 64 chars (too long)
            "abcdefghij",       # letters only
            "1234567890",       # digits only
            "Abcd1234!",        # special char
            "Abcd 1234",        # space
            "Abcd_1234",        # underscore
            "TypeSuperKeyHere123",  # placeholder
        ]
        for k in invalid_keys:
            r = run_cmd(["validate-arg", k], env)
            assert r.returncode != 0, f"Expected invalid SuperKey to be rejected: {k!r}"

        valid_keys = [
            "Abcd1234",
            "MySuperKey2026",
            "A" * 62 + "9",     # 63 chars max
        ]
        for k in valid_keys:
            r = run_cmd(["validate-arg", k], env)
            assert r.returncode == 0, f"Expected valid SuperKey to pass: {k!r} (err={r.stdout})"

        # Test native inputbox() -> validate-prop flow
        key_prop = Path(td) / "apatch_key.prop"
        key_prop.write_text("superkey=NativeKey2026\n", encoding="utf-8")
        assert run_cmd(["validate-prop"], env).returncode == 0
        prop = key_prop.read_text(encoding="utf-8")
        assert "valid=1\n" in prop and "superkey=NativeKey2026\n" in prop and "key_source=custom\n" in prop

        key_prop.write_text("superkey=bad_key!\n", encoding="utf-8")
        assert run_cmd(["validate-prop"], env).returncode == 0
        prop = key_prop.read_text(encoding="utf-8")
        assert "valid=0\n" in prop and "superkey=\n" in prop

        # Test init-touch -> edit -> validate fallback flow
        assert run_cmd(["init-touch"], env).returncode == 0
        key_txt = Path(td) / "apatch_key.txt"
        assert key_txt.is_file()
        key_txt.write_text("CustomKey2026\n", encoding="utf-8")
        assert run_cmd(["validate"], env).returncode == 0
        prop = (Path(td) / "apatch_key.prop").read_text(encoding="utf-8")
        assert "valid=1\n" in prop and "superkey=CustomKey2026\n" in prop
        assert not key_txt.exists(), "apatch_key.txt should be removed after validation"

        # Test random 12-char key generation
        assert run_cmd(["generate"], env).returncode == 0
        prop = (Path(td) / "apatch_key.prop").read_text(encoding="utf-8")
        m = re.search(r"^superkey=(.+)$", prop, re.MULTILINE)
        assert m, "generate did not write superkey="
        gen_key = m.group(1).strip()
        assert len(gen_key) == 12, f"Expected 12-char key, got {len(gen_key)}: {gen_key}"
        assert run_cmd(["validate-arg", gen_key], env).returncode == 0

        # Test volkey-prepare with AROMA_PRESET
        preset = Path(td) / "preset.prop"
        preset.write_text("apatch_key.prop:superkey=PresetKey99\n", encoding="utf-8")
        (Path(td) / "apatch_key.prop").unlink()
        assert run_cmd(["volkey-prepare"], {**env, "AROMA_PRESET": str(preset)}).returncode == 0
        prop = (Path(td) / "apatch_key.prop").read_text(encoding="utf-8")
        assert "superkey=PresetKey99\n" in prop and "key_source=preset\n" in prop

        # Test volkey-prepare without preset -> auto 12-char key
        (Path(td) / "apatch_key.prop").unlink()
        assert run_cmd(["volkey-prepare"], {**env, "AROMA_PRESET": ""}).returncode == 0
        prop = (Path(td) / "apatch_key.prop").read_text(encoding="utf-8")
        assert "key_source=volkey_auto\n" in prop

        # Test cleanup wipes plaintext key prop
        assert run_cmd(["cleanup"], env).returncode == 0
        assert not (Path(td) / "apatch_key.prop").exists()
        assert not (Path(td) / "apatch_key.txt").exists()

    print("[PASS] apatch-key.sh unit tests (validation rules, 12-char gen, AROMA_PRESET, cleanup)")


def check_zip(zip_path: Path) -> None:
    assert zip_path.is_file(), f"ZIP not found: {zip_path}"
    with zipfile.ZipFile(zip_path, "r") as zf:
        bad = zf.testzip()
        assert bad is None, f"Corrupt ZIP entry: {bad}"
        names = set(zf.namelist())

        required = {
            "anykernel.sh",
            "tools/ak3-core.sh",
            "tools/ak3-aroma.sh",
            "tools/busybox",
            "tools/magiskboot",
            "META-INF/com/google/android/update-binary",
            "META-INF/com/google/android/update-binary-installer",
            "META-INF/com/google/android/updater-script",
            "META-INF/com/google/android/aroma-config",
            "META-INF/com/google/android/aroma/probe-env.sh",
            "META-INF/com/google/android/aroma/apatch-key.sh",
            "META-INF/com/google/android/bin/aroma_installer-arm64",
            "META-INF/com/google/android/bin/aroma_installer-arm32",
            "META-INF/com/google/android/aroma/themes/amoled/theme.prop",
            "META-INF/com/google/android/aroma/ttf/GoogleSans-Regular.ttf",
        }
        missing = required - names
        assert not missing, f"Missing required ZIP entries: {sorted(missing)}"

        for forbidden in ("build.py", "README.md", "CHANGELOG.md", "XDA_THREAD.md", "sources.json"):
            assert forbidden not in names, f"Dev file leaked into ZIP: {forbidden}"

        for info in zf.infolist():
            p = Path(info.filename)
            mode = (info.external_attr >> 16) & 0o777
            if p.name in (
                "update-binary", "update-binary-installer",
                "aroma_installer-arm64", "aroma_installer-arm32",
                "busybox", "magiskboot",
            ) or p.suffix == ".sh":
                assert mode == 0o755, f"{info.filename} mode={oct(mode)}, expected 0o755"
            if p.suffix in (".sh", ".prop", ".edify") or p.name in (
                "aroma-config", "update-binary", "update-binary-installer",
            ):
                data = zf.read(info.filename)
                assert b"\r" not in data, f"CR byte inside ZIP entry {info.filename}"

        # If payload/manifest.json is bundled, verify every active asset's SHA-256!
        verified_assets = 0
        if "payload/manifest.json" in names:
            manifest = json.loads(zf.read("payload/manifest.json").decode("utf-8"))
            for m in manifest.get("methods", []):
                if m.get("status") != "ok":
                    continue
                for a in m.get("assets", []):
                    rel = a["relpath"]
                    assert rel in names, f"Manifest asset missing from ZIP: {rel}"
                    digest = hashlib.sha256(zf.read(rel)).hexdigest()
                    assert digest == a["sha256"], f"SHA-256 mismatch for {rel}"
                    verified_assets += 1
            assert manifest.get("bundled_methods", 0) >= 3, "Expected at least 3 bundled root methods"

    print(
        f"[PASS] ZIP verified: {zip_path.name} ({zip_path.stat().st_size:,} bytes, "
        f"{len(names)} entries, {verified_assets} payload SHA-256 checked)"
    )


def main() -> None:
    ap = argparse.ArgumentParser(description="Verify Universal Root AIO repository & flashable ZIP.")
    ap.add_argument("--zip", default="", help="Optional path to packaged Universal-Root-AIO-ANI.zip")
    args = ap.parse_args()

    check_sources_json()
    check_shell_scripts()
    check_aroma_config()
    check_apatch_key_script()
    if args.zip:
        check_zip(Path(args.zip).resolve())
    print("\nALL CHECKS PASSED!")


if __name__ == "__main__":
    main()
