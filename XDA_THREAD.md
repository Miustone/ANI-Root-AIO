[CENTER]
[SIZE=6][B]Universal Root AIO (ANI-Root-AIO)[/B][/SIZE]
[SIZE=4][I]One Single Auto-Updated Flashable ZIP for Magisk, KernelSU (LKM) & APatch[/I][/SIZE]

[B]Magisk • Kitsune Mask • Magisk Canary/Alpha • KernelSU • KernelSU-Next • SukiSU-Ultra • APatch[/B]
[B]Powered by [URL='https://github.com/Miustone/AROMA-Next-AnyKernel3']AROMA-Next-AnyKernel3[/URL], [URL='https://github.com/Miustone/AROMA-Next-Installer']AROMA-Next-Installer (ANI)[/URL] & [URL='https://github.com/Miustone/aroma-next-action']aroma-next-action[/URL][/B]
[/CENTER]

[HR][/HR]

[CENTER][SIZE=4][B][COLOR=#E67E22]🚀 FULL TOUCH GUI EVERYWHERE — Bye-bye Volume-Key menus! (ANI V26.12-RC4)[/COLOR][/B][/SIZE][/CENTER]
Flash [B]ANY[/B] ANI ZIP (Modules, AnyKernel3 Kernels, [ICODE]ANI-Root-AIO.zip[/ICODE], Demo, ANF Filemanager, DFE+RO2RW) directly inside [B]Magisk, KernelSU & APatch Manager[/B], Kernel Flasher Apps, or [B]Custom Recovery[/B] — opens the [B]exact same 60–120Hz Material 3 Touch GUI + Stereo Speaker Audio[/B] (including the live Touch QWERTY Keyboard for APatch SuperKeys!), with [B]1-Tap Recovery Handover[/B] ([ICODE]openrecoveryscript[/ICODE] + preset replay) for live partition writes and zero leftover stub modules! [I](Automatic Volume-Key fallback on Android <10 / headless.)[/I]

[HR][/HR]

[SIZE=5][B]Introduction[/B][/SIZE]

Flashing or switching root solutions on modern Android 10–16+ devices usually means hunting across half a dozen repositories, checking whether your device uses [ICODE]init_boot[/ICODE] or [ICODE]boot[/ICODE], matching your exact GKI 2.0 KMI version for KernelSU LKM modules, or manually unpacking and running [ICODE]kptools[/ICODE] for APatch.

[B]Universal Root AIO ([ICODE]ANI-Root-AIO[/ICODE])[/B] unifies all major modern Android root solutions into [B]one single interactive, automatically updated flashable ZIP[/B] built on [B]AnyKernel3[/B] and [B]AROMA-Next-Installer (ANI)[/B].

[B]Zero Forks & Zero Repository Bloat:[/B]
There are [B]zero[/B] forks of upstream root repositories and [B]zero[/B] root APKs, [ICODE].ko[/ICODE] modules, or ANI binaries committed to Git. A weekly GitHub Actions workflow checks all upstream repositories + [ICODE]AROMA-Next-Installer[/ICODE], downloads official upstream release assets directly from their original developers, validates APK [ICODE]update-binary[/ICODE] & AArch64 ELF integrity, packages the ZIP via [ICODE]Miustone/aroma-next-action@v1[/ICODE], verifies every SHA-256 checksum, and publishes a fresh release with a dynamic version changelog!

[HR][/HR]

[SIZE=5][B]Key Features[/B][/SIZE]

[LIST]
[*][B]Single Universal ZIP — Full Touch GUI Everywhere ([ICODE]BOOTMODE=0[/ICODE] & [ICODE]BOOTMODE=1[/ICODE]):[/B]
  [LIST]
  [*][B]Custom Recovery (TWRP / OrangeFox / PitchBlack / AERA):[/B] Full 60–120Hz Material 3 You Touch GUI ([ICODE]AMOLED Modern[/ICODE]), live device/partition probe, built-in [B]AROMA-Next-Filemanager (ANF)[/B], and ANI's native [ICODE]inputbox()[/ICODE] Touch Keyboard for entering APatch SuperKeys directly inside the wizard.
  [*][B]Magisk / KernelSU / APatch & Kernel Flasher Apps ([ICODE]BOOTMODE=1[/ICODE] — Android 10–17+):[/B] Launches the [B]exact same 60–120Hz Material 3 Touch GUI + Stereo Speaker Audio[/B] right over Android via [B]ANI V26.12-RC4[/B] (bye-bye mandatory Volume Keys — with automatic native C Volume Key Selector fallback on Android <10 / headless)!
  [/LIST]
[*][B]Strict Per-Method Partition Dispatcher ([ICODE]anykernel.sh[/ICODE]):[/B]
  Never runs [ICODE]BLOCK=auto[/ICODE] blindly! Each root family initializes AnyKernel3 with the exact partition strategy it requires:
  [LIST]
  [*][B]1. Magisk & Forks (Magisk Official, Kitsune Mask, Magisk Canary/Alpha):[/B]
    Pulls official upstream APKs, stages safely outside [ICODE]/dev/tmp[/ICODE] (protecting [ICODE]BOOTMODE=1[/ICODE]), extracts [ICODE]META-INF/com/google/android/update-binary[/ICODE] directly from the chosen APK, and runs Magisk's native installer in an isolated subshell.
  [*][B]2. KernelSU & Forks (KernelSU Official, KernelSU-Next, SukiSU-Ultra) — LKM Mode:[/B]
    Bundles [B]only[/B] [ICODE]ksud[/ICODE] (arm64) and GKI 2.0 [ICODE].ko[/ICODE] modules ([ICODE]android12-5.10[/ICODE] through [ICODE]android17-6.18[/ICODE] — no bloated full kernel images). Targets [ICODE]init_boot[/ICODE] on GKI 2.0 (Android 13+) with Legacy [ICODE]boot[/ICODE] fallback. Reads your authoritative KMI from the dumped [ICODE]boot[/ICODE] kernel image and [B]aborts cleanly before modifying any partition[/B] on Non-GKI devices or missing [ICODE].ko[/ICODE] modules. Patches via [ICODE]ksud boot-patch[/ICODE] and flashes via AnyKernel3.
  [*][B]3. APatch (KernelPatch):[/B]
    Bundles [ICODE]kptools-android[/ICODE] (arm64) + [ICODE]kpimg-android[/ICODE]. Strictly enforces [B][ICODE]boot[/ICODE] ONLY[/B] (never [ICODE]init_boot[/ICODE], even on GKI 2.0 devices!).
    [LIST]
    [*][B]Touch Mode ([ICODE]BOOTMODE=0[/ICODE]):[/B] Direct native [ICODE]inputbox()[/ICODE] QWERTY Touch Keyboard prompt (or 1-tap random 12-char generator) with strict validation: [I]8–63 characters, alphanumeric only ([ICODE]A-Z[/ICODE], [ICODE]a-z[/ICODE], [ICODE]0-9[/ICODE]), must include BOTH letters and digits[/I].
    [*][B]VolKey Mode ([ICODE]BOOTMODE=1[/ICODE]):[/B] Never forces manual typing — checks [ICODE]AROMA_PRESET[/ICODE] or auto-generates a random 12-char alphanumeric SuperKey, prints it prominently in the flash log, and optionally saves it to [ICODE]/sdcard/apatch_superkey.txt[/ICODE].
    [*][B]Safety First:[/B] Unpacks [ICODE]boot[/ICODE] via AK3, backs up [ICODE]kernel[/ICODE] as [ICODE]kernel-b[/ICODE], checks [ICODE]kptools[/ICODE] exit code directly (catching missing [ICODE]CONFIG_KALLSYMS[/ICODE]) [B]before[/B] repacking or flashing, and immediately wipes all temporary plaintext SuperKey files from [ICODE]/tmp[/ICODE].
    [/LIST]
  [/LIST]
[*][B]Resilient Auto-Updating GitHub Actions CI:[/B]
  Regex asset matching with fallback repos ensures an upstream asset rename in one optional fork never breaks the entire release build.
[/LIST]

[HR][/HR]

[SIZE=5][B]Supported Root Methods & Upstream Sources[/B][/SIZE]

[SPOILER="Click to view all 7 dynamically bundled upstream root sources"]
[B]Magisk & Forks (Native APK Installer)[/B]
[LIST]
[*][B]Magisk (Official)[/B] — [URL='https://github.com/topjohnwu/Magisk']topjohnwu/Magisk[/URL]
[*][B]Kitsune Mask (Magisk Delta)[/B] — [URL='https://github.com/Jordan231111/KitsuneMagisk']Jordan231111/KitsuneMagisk[/URL] [I](fallback: AndnixSH/KitsuneMagisk)[/I]
[*][B]Magisk Canary / Alpha[/B] — [URL='https://github.com/topjohnwu/Magisk']topjohnwu/Magisk[/URL] / [ICODE]topjohnwu/magisk-files[/ICODE] [I](supports custom [ICODE]MAGISK_ALPHA_URL[/ICODE] override)[/I]
[/LIST]

[B]KernelSU & Forks (LKM Mode — arm64 ksud + GKI 2.0 .ko Modules)[/B]
[LIST]
[*][B]KernelSU (Official)[/B] — [URL='https://github.com/tiann/KernelSU']tiann/KernelSU[/URL]
[*][B]KernelSU-Next[/B] — [URL='https://github.com/KernelSU-Next/KernelSU-Next']KernelSU-Next/KernelSU-Next[/URL]
[*][B]SukiSU-Ultra[/B] — [URL='https://github.com/SukiSU-Ultra/SukiSU-Ultra']SukiSU-Ultra/SukiSU-Ultra[/URL]
[/LIST]

[B]APatch (Kernel-Level Patching — Strict boot Partition)[/B]
[LIST]
[*][B]APatch / KernelPatch[/B] — [URL='https://github.com/bmax121/KernelPatch']bmax121/KernelPatch[/URL] & [URL='https://github.com/bmax121/APatch']bmax121/APatch[/URL]
[/LIST]
[/SPOILER]

[HR][/HR]

[SIZE=5][B]Installation Instructions[/B][/SIZE]

[LIST=1]
[*]Download the latest [ICODE]ANI-Root-AIO.zip[/ICODE] and verify against [ICODE]SHA256SUMS.txt[/ICODE] from the GitHub Releases page below.
[*]Flash the ZIP directly inside [B]Magisk, KernelSU, APatch Manager[/B], a [B]Kernel Flasher App[/B], [B]OR Custom Recovery[/B] — full 60–120Hz Material 3 Touch GUI + Stereo Audio opens everywhere!
[*]Review the live detected device info (Architecture, Active Slot, GKI 2.0 [ICODE]init_boot[/ICODE] vs Legacy [ICODE]boot[/ICODE]).
[*]Choose your desired Root Method and confirm flashing.
[*]If using [B]APatch[/B], enter your custom SuperKey directly via the native Touch Keyboard or let the installer generate a secure 12-char alphanumeric key.
[*]Reboot into Android and install the matching companion Manager APK (for KernelSU / APatch).
[/LIST]

[HR][/HR]

[SIZE=5][B]Downloads & Source Code[/B][/SIZE]

[LIST]
[*][B]GitHub Repository (Pure Source + CI):[/B] [URL='https://github.com/Miustone/ANI-Root-AIO']github.com/Miustone/ANI-Root-AIO[/URL]
[*][B]Latest Automated Build + SHA-256 + Version Matrix:[/B] [URL='https://github.com/Miustone/ANI-Root-AIO/releases/latest']GitHub Releases (Latest)[/URL]
[*][B]AROMA-Next-Installer Engine & Wiki:[/B] [URL='https://github.com/Miustone/AROMA-Next-Installer']Miustone/AROMA-Next-Installer[/URL]
[*][B]AROMA-Next-AnyKernel3 Base Template:[/B] [URL='https://github.com/Miustone/AROMA-Next-AnyKernel3']Miustone/AROMA-Next-AnyKernel3[/URL]
[/LIST]

[HR][/HR]

[SIZE=5][B]Credits & Licenses[/B][/SIZE]

[QUOTE]
[B]Installer, Kernel & CI Ecosystem[/B]
[LIST]
[*][B]osm0sis[/B] — [URL='https://github.com/osm0sis/AnyKernel3']AnyKernel3[/URL] (GPLv3)
[*][B]Miustone[/B] — [URL='https://github.com/Miustone/AROMA-Next-Installer']AROMA-Next-Installer (ANI)[/URL], [URL='https://github.com/Miustone/AROMA-Next-AnyKernel3']AROMA-Next-AnyKernel3[/URL] & [URL='https://github.com/Miustone/aroma-next-action']aroma-next-action[/URL] (Apache 2.0)
[*][B]Ahmad Amarullah (amarullz)[/B] — Original AROMA Installer
[/LIST]

[B]Upstream Root Developers[/B]
[LIST]
[*][B]topjohnwu[/B] — Magisk
[*][B]HuskyDG & Kitsune Mask Contributors[/B] — Kitsune Mask (Magisk Delta)
[*][B]weishu (tiann) & KernelSU Contributors[/B] — KernelSU
[*][B]KernelSU-Next & SukiSU-Ultra Teams[/B] — KernelSU-Next & SukiSU-Ultra
[*][B]bmax121[/B] — APatch & KernelPatch
[/LIST]
[/QUOTE]
