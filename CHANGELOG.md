# Changelog

All notable changes to **Universal Root AIO (`ANI-Root-AIO`)** are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Individual bundled upstream root versions (Magisk, Kitsune Mask, KernelSU, KernelSU-Next, SukiSU-Ultra, KernelPatch/APatch, and AROMA-Next-Installer) are generated dynamically on every automated GitHub Release inside `manifest.json` and the Release Notes version matrix.

---

## [1.1.0] - 2026-12-02

### Upgraded to AROMA-Next-Installer (`ANI`) `V26.12-RC3`
- **Full Native Touch GUI + Stereo Speaker Audio in Booted Android (`BOOTMODE=1`, Android 10–17+):** Flashing `ANI-Root-AIO.zip` in Kernel Flasher / Root Apps now opens the full 60–120Hz Material 3 Touch GUI (including the touch QWERTY keyboard for APatch SuperKeys & 5 Live UI Sound Packs over Android stereo speakers), with automatic Volume-Key fallback on Android <10 / headless.
- Includes Full-Screen Landscape Rotation (`0°/90°/180°/270°` keeping the Appearance menu open), accurate local status-bar clock, refined haptics, and exclusive touch capture (`EVIOCGRAB`).

---

## [1.0.0] - 2026-12-01

### Added
- **Universal Zero-Fork Root AIO Architecture (Based on `Miustone/AROMA-Next-AnyKernel3`):**
  - Declarative [`sources.json`](sources.json) manifest tracking all 7 upstream root sources directly from their official GitHub Releases (Magisk Official, Kitsune Mask, Magisk Canary/Alpha, KernelSU Official LKM, KernelSU-Next LKM, SukiSU-Ultra LKM, and APatch / KernelPatch) without forking upstream repos.
  - Zero-dependency resilient fetcher ([`scripts/fetch_assets.py`](scripts/fetch_assets.py)) with ordered regex matching, fallback repositories, graceful skipping of optional broken upstreams, APK `update-binary` verification, AArch64 ELF header validation (`ksud`, `kptools`, `.ko`), and automatic generation of `payload/manifest.prop`, `payload/manifest.json`, and dynamic Release Notes.
  - Upstream version-lock checker ([`scripts/check_updates.py`](scripts/check_updates.py)) tracking all configured root repos + `Miustone/AROMA-Next-Installer` so weekly scheduled CI runs only publish a new release when at least one upstream component has changed.
  - Automated GitHub Actions release pipeline ([`.github/workflows/release.yml`](.github/workflows/release.yml)) running weekly (`cron: '0 4 * * 1'`) + `workflow_dispatch`, packaging cleanly via **`Miustone/aroma-next-action@v1`** (`template: anykernel3`, `arm64,arm32`) and publishing `ANI-Root-AIO.zip`, `SHA256SUMS.txt`, and `manifest.json`.
- **Single-Source Dual-Mode Wizard (`BOOTMODE=0` & `BOOTMODE=1`):**
  - [`META-INF/com/google/android/aroma-config`](META-INF/com/google/android/aroma-config) supporting both Custom Recovery Touch GUI (`AMOLED Modern`) and Kernel Flasher App Volume Key Mode (`--volkey`) from one config file.
  - Live device & payload probe ([`probe-env.sh`](META-INF/com/google/android/aroma/probe-env.sh)) inspecting architecture, active A/B slot, GKI 2.0 `init_boot` presence, KMI preview, and live bundled versions.
  - Native **`inputbox(...)` Touch Keyboard** prompt (powered by `AROMA-Next-Installer V26.11-RC6+`) for APatch SuperKey entry in Touch Mode (`BOOTMODE=0`), paired with strict validation ([`apatch-key.sh`](META-INF/com/google/android/aroma/apatch-key.sh): 8–63 chars, alphanumeric `A-Z`/`a-z`/`0-9` only, requiring BOTH letters and digits) and 1-tap random 12-char key generation.
  - Zero-touch VolKey APatch SuperKey workflow (`BOOTMODE=1`) supporting `AROMA_PRESET` or cryptographically random 12-char alphanumeric generation, prominent flash-log display, and optional `/sdcard/apatch_superkey.txt` export.
- **Strict Per-Method Partition Dispatcher ([`anykernel.sh`](anykernel.sh)):**
  - Eliminates global `BLOCK=auto`; sources `tools/ak3-core.sh` strictly inside the selected branch with the exact target partition required.
  - **Magisk Family:** Stages the selected APK outside `/dev/tmp` (preventing `BOOTMODE=1` collision with Magisk's `rm -rf /dev/tmp`), unpacks `META-INF/com/google/android/update-binary` directly from the APK, and executes it natively in a clean subshell.
  - **KernelSU Family (LKM Mode):** Targets `init_boot` (GKI 2.0 / Android 13+) with fallback to `boot` (Legacy), probes the authoritative KMI from the dumped `boot` kernel image, cleanly aborts before flashing on Non-GKI or missing `.ko`, patches via `ksud boot-patch` (bridging AK3's `magiskboot` when supported), and flashes back via AK3.
  - **APatch (KernelPatch):** Strictly enforces `BLOCK=boot` (with explicit safety abort against `*init_boot*`), backs up `kernel` outside `$SPLITIMG` as `kernel-b`, runs `kptools -p --image ... --skey ... --kpimg kpimg-android --out kernel`, validates the direct exit code (catching missing `CONFIG_KALLSYMS`) before repacking/flashing via `flash_boot`, and wipes all temporary plaintext SuperKey files from `/tmp` immediately via `EXIT` trap + post-install cleanup.
- **Automated Verification & Documentation:**
  - Full test & ZIP audit suite ([`tests/test_suite.py`](tests/test_suite.py)) verifying `sources.json`, LF endings, POSIX `sh -n`, `anykernel.sh` safety invariants, `aroma-config` ANI function whitelist, live `apatch-key.sh` unit tests, and packaged ZIP `0755` permissions + 32 payload SHA-256 digests.
  - Complete [`README.md`](README.md), [`CHANGELOG.md`](CHANGELOG.md), [`XDA_THREAD.md`](XDA_THREAD.md), and local builder ([`build.py`](build.py)).
