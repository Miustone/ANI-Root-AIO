# Universal Root AIO (`ANI-Root-AIO`)

> [!IMPORTANT]
> **🚀 FULL TOUCH GUI EVERYWHERE — Bye-bye Volume-Key menus! (`ANI V26.12-RC4`)**
> Flash **ANY** ANI ZIP (Modules, AnyKernel3 Kernels, `ANI-Root-AIO.zip`, Demo, ANF Filemanager, DFE+RO2RW) directly inside **Magisk, KernelSU & APatch Manager**, Kernel Flasher Apps, or **Custom Recovery** — opens the **exact same 60–120Hz Material 3 Touch GUI + Stereo Speaker Audio** (including the native Touch QWERTY Keyboard for APatch SuperKeys!), with **1-Tap Recovery Handover** (`openrecoveryscript` + preset replay) for live partition writes and zero leftover stub modules! *(Automatic Volume-Key fallback on Android <10 / headless)*

> **One Single Auto-Updated Flashable ZIP** for **Magisk & Forks**, **KernelSU & Forks (LKM Mode)**, and **APatch (KernelPatch)** — powered by **[AROMA-Next-AnyKernel3](https://github.com/Miustone/AROMA-Next-AnyKernel3)**, **[AROMA-Next-Installer (`ANI`)](https://github.com/Miustone/AROMA-Next-Installer)**, and **[`Miustone/aroma-next-action@v1`](https://github.com/Miustone/aroma-next-action)**.
>
> **[Download Latest Release (`ANI-Root-AIO.zip`)](https://github.com/Miustone/ANI-Root-AIO/releases/latest)**
>
> **Zero forks of upstream root repositories. Zero root APKs, zero `.ko` modules, and zero ANI binaries committed to Git.**
> GitHub Actions automatically tracks all upstream root repositories + `AROMA-Next-Installer`, fetches fresh official releases directly from their authors, verifies every APK/ELF archive & SHA-256 digest, packages one universal flashable ZIP via `Miustone/aroma-next-action@v1`, and publishes updated Releases with a dynamic version changelog.

---

## Key Features

- **Single Universal Flashable ZIP — Full Touch GUI Everywhere (`BOOTMODE=0` & `BOOTMODE=1`):**
  - **Custom Recovery (TWRP / OrangeFox / PitchBlack / AERA):** 60–120Hz Material 3 You Touch GUI (`AMOLED Modern`), live device & partition probe, built-in **AROMA-Next-Filemanager (`ANF`)**, and ANI's native **`inputbox(...)` Touch Keyboard** for entering APatch SuperKeys directly inside the wizard.
  - **Magisk / KernelSU / APatch & Kernel Flasher Apps (`BOOTMODE=1` — Android 10–17+):** Launches the **exact same 60–120Hz Material 3 Touch GUI + Stereo Speaker Audio** right on top of Android via **`ANI V26.12-RC4`** (`SurfaceControl` + `AudioTrack` + exclusive `EVIOCGRAB` touch capture — including live Touch Keyboard APatch SuperKey entry & Universal Root-App Bridge!), with zero-failure automatic fallback to the native C **Volume Key Selector** on Android <10 / headless!
- **Strict Per-Method Partition Dispatcher (`anykernel.sh`):**
  - `anykernel.sh` **never** runs `BLOCK=auto` globally — `tools/ak3-core.sh` is sourced strictly inside the selected root branch with the exact partition that method requires:
  1. **Magisk & Forks (Magisk Official, Kitsune Mask, Magisk Canary/Alpha):**
     - Pulls official upstream release APKs.
     - Stages safely outside `/dev/tmp` (protecting `BOOTMODE=1` against Magisk's `rm -rf /dev/tmp`), extracts `META-INF/com/google/android/update-binary` directly from the chosen APK, and executes it natively in an isolated subshell.
  2. **KernelSU & Forks (KernelSU Official, KernelSU-Next, SukiSU-Ultra) — LKM Mode:**
     - Pulls **only** `arm64` `ksud` and `aarch64` GKI 2.0 `.ko` modules (no bloated full kernel images).
     - Targets **`init_boot`** on GKI 2.0 (Android 13+) with automatic fallback to **`boot`** on Legacy devices.
     - Authoritatively reads the device's KMI (`androidXX-Y.Z`) from the dumped `boot` kernel image. Cleanly aborts **before modifying any partition** if the device is Non-GKI or lacks a matching `.ko` module.
     - Patches cleanly via `ksud boot-patch` (bridging AK3's `magiskboot` when supported) and flashes back via AnyKernel3.
  3. **APatch (`KernelPatch`):**
     - Pulls `kptools-android` (`arm64`) and `kpimg-android` from `bmax121/KernelPatch`.
     - Targets **strictly `boot`** (NEVER `init_boot`, enforced by an explicit runtime safety assertion!).
     - **Touch Mode (`BOOTMODE=0`):** Native **`inputbox(...)`** QWERTY Touch Keyboard prompt (or 1-tap random 12-char generation) with strict validation: **8–63 characters, alphanumeric only (`A-Z`, `a-z`, `0-9`), must contain BOTH letters and digits**.
     - **VolKey Mode (`BOOTMODE=1`):** Never forces manual typing — checks `AROMA_PRESET` or generates a cryptographically random 12-char alphanumeric SuperKey, prints it prominently in the flash log, and optionally saves it to `/sdcard/apatch_superkey.txt`.
     - Unpacks `boot` via AK3 (`split_boot`), backs up `kernel` outside `$SPLITIMG` as `kernel-b`, patches via `kptools -p --image kernel-b --skey "$SUPERKEY" --kpimg kpimg-android --out kernel`, verifies the direct exit code (catching missing `CONFIG_KALLSYMS`) **before** repacking/flashing via `flash_boot`.
     - **Instant Secret Cleanup:** Wipes all temporary plaintext SuperKey files from `/tmp` immediately via `EXIT` trap and post-install cleanup.

---

## Bundled Root Solutions & Upstream Credits

All root payloads are fetched unmodified from their official upstream GitHub Releases during CI and remain the work of their respective authors:

| Family | Method | Target Partition | Bundled Upstream Assets | Upstream Repository |
| :--- | :--- | :---: | :--- | :--- |
| **Magisk** | **Magisk (Official)** | Native APK (`boot` / `init_boot`) | Official Release APK | [`topjohnwu/Magisk`](https://github.com/topjohnwu/Magisk) |
| **Magisk Fork** | **Kitsune Mask (Delta)** | Native APK (`boot` / `init_boot`) | Release APK *(with fallback mirror)* | [`Jordan231111/KitsuneMagisk`](https://github.com/Jordan231111/KitsuneMagisk) |
| **Magisk Channel** | **Magisk Canary / Alpha** | Native APK (`boot` / `init_boot`) | Canary APK *(or `MAGISK_ALPHA_URL`)* | [`topjohnwu/Magisk`](https://github.com/topjohnwu/Magisk) |
| **KernelSU (LKM)** | **KernelSU (Official)** | `init_boot` (GKI 2.0) / `boot` | `ksud` (`arm64`) + GKI `.ko` (`android12-5.10`..`android17-6.18`) | [`tiann/KernelSU`](https://github.com/tiann/KernelSU) |
| **KernelSU (LKM)** | **KernelSU-Next** | `init_boot` (GKI 2.0) / `boot` | `ksud` (`arm64`) + GKI `.ko` (`android12-5.10`..`android17-6.18`) | [`KernelSU-Next/KernelSU-Next`](https://github.com/KernelSU-Next/KernelSU-Next) |
| **KernelSU (LKM)** | **SukiSU-Ultra** | `init_boot` (GKI 2.0) / `boot` | `ksud` (`arm64`) + GKI `.ko` (`android12-5.10`..`android17-6.18`) | [`SukiSU-Ultra/SukiSU-Ultra`](https://github.com/SukiSU-Ultra/SukiSU-Ultra) |
| **APatch** | **APatch (`KernelPatch`)** | **`boot` ONLY (Strict)** | `kptools-android` (`arm64`) + `kpimg-android` | [`bmax121/KernelPatch`](https://github.com/bmax121/KernelPatch) / [`bmax121/APatch`](https://github.com/bmax121/APatch) |

### Core Framework & Installer Credits
- **[osm0sis](https://github.com/osm0sis/AnyKernel3)** — **AnyKernel3** (`ak3-core.sh`, `update-binary-installer`, `magiskboot` & partition flashing toolkit).
- **[Miustone](https://github.com/Miustone)** — **[AROMA-Next-Installer (`ANI`)](https://github.com/Miustone/AROMA-Next-Installer)**, **[AROMA-Next-AnyKernel3](https://github.com/Miustone/AROMA-Next-AnyKernel3)**, and **[`aroma-next-action`](https://github.com/Miustone/aroma-next-action)**.
- **Ahmad Amarullah (`amarullz`)** — Original AROMA Installer.

---

## How the Zero-Bloat CI Pipeline Works

```text
  Tiny Git Repo (AK3 + Dispatcher + Manifest)    Official Upstream Releases (Zero Forks!)
  ├─ sources.json                                ├─ topjohnwu/Magisk, KitsuneMagisk
  ├─ META-INF/.../aroma-config + probe/key .sh   ├─ tiann/KernelSU, KSU-Next, SukiSU-Ultra
  ├─ anykernel.sh (Per-Method Partition Dispatch)├─ bmax121/KernelPatch (kptools + kpimg)
  └─ scripts/fetch_assets.py + check_updates.py  └─ + Miustone/AROMA-Next-Installer (ANI)
                   │                                         │
                   └────────────► GitHub Actions ◄───────────┘
                                   1. Weekly cron (Mon 04:00 UTC) + workflow_dispatch
                                   2. check_updates.py (skip cron if nothing changed)
                                   3. fetch_assets.py (regex + fallback/skip + ELF/APK verify)
                                   4. Miustone/aroma-next-action@v1 (template: anykernel3)
                                   5. tests/test_suite.py (POSIX + SuperKey + ZIP SHA-256 audit)
                                   6. Publish dist/ANI-Root-AIO.zip + SHA256SUMS.txt + Changelog
```

---

## Flashing Guide

1. Download **`ANI-Root-AIO.zip`** from **[GitHub Releases](https://github.com/Miustone/ANI-Root-AIO/releases/latest)** and verify its checksum against `SHA256SUMS.txt`.
2. Flash directly inside **Magisk / KernelSU / APatch Manager**, a **Kernel Flasher App**, **or Custom Recovery** — the **exact same 60–120Hz Material 3 Touch GUI + Stereo Speaker Audio** opens everywhere! *(Automatic Volume-Key fallback on Android <10 / headless.)*
3. Select your desired Root Method (**Magisk / Kitsune / Canary**, **KernelSU / KernelSU-Next / SukiSU-Ultra LKM**, or **APatch**).
4. If installing **APatch**:
   - In **Touch GUI (`BOOTMODE=0` & `BOOTMODE=1` Android 10–17+):** Tap *Enter Custom SuperKey* to type directly on ANI's native Touch Keyboard (`inputbox()`), or tap *Generate Random 12-Char SuperKey*.
   - In **VolKey Fallback (Android <10 / headless):** Automatically uses `AROMA_PRESET` or generates a secure 12-char alphanumeric key, prints it in the flash log, and optionally saves it to `/sdcard/apatch_superkey.txt`.
5. Reboot to Android and install the matching companion Manager APK (for KernelSU / APatch; Magisk installs its stub/manager directly via its APK).

---

## Building Locally

Requires **Python 3.10+** (standard library only — zero `pip` dependencies):

```bash
# Full local build (fetches latest upstream root assets + latest ANI release):
python3 build.py --cache

# Dry-Run template build (packages AK3 + ANI without downloading upstream root payloads):
python3 build.py --skip-fetch

# Run the full automated verification & ZIP SHA-256 audit suite:
python3 tests/test_suite.py --zip dist/ANI-Root-AIO.zip
```

*(Set `GITHUB_TOKEN` in your environment to avoid GitHub's 60 req/hr unauthenticated API rate limit.)*

---

## Documentation & Templates

- **[`CHANGELOG.md`](CHANGELOG.md)** — Release history and architectural changes.
- **[`XDA_THREAD.md`](XDA_THREAD.md)** — Ready-to-post XDA Forums BBCode thread template.
- **[`sources.json`](sources.json)** — Declarative upstream manifest with regex patterns & fallback repos.

## License

- **AnyKernel3 Core (`tools/ak3-core.sh`, `update-binary-installer`):** GPLv3 (Copyright © osm0sis).
- **ANI-Root-AIO Dispatcher, Scripts & AROMA-Next Integration:** Apache License 2.0 (Copyright © 2026 Miustone).
