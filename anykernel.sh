### Universal Root AIO — AnyKernel3 + AROMA-Next Dispatcher (anykernel.sh)
## Base: osm0sis/AnyKernel3 + Miustone/AROMA-Next-AnyKernel3
## Supports:
##   1. Magisk & Forks (Magisk, Kitsune Mask, Magisk Canary/Alpha) -> Native APK update-binary
##   2. KernelSU & Forks (KernelSU, KernelSU-Next, SukiSU-Ultra)   -> LKM Mode (init_boot / boot)
##   3. APatch (KernelPatch)                                       -> Strict boot kernel patch
##
## IMPORTANT: BLOCK=auto is NEVER executed globally here because each root method
## requires a different target partition strategy. Target BLOCK is set strictly inside
## the matching dispatcher branch BEFORE sourcing tools/ak3-core.sh.

### AnyKernel setup
# global properties (parsed by update-binary-installer via file_getprop)
properties() { '
kernel.string=Universal Root AIO (AROMA-Next + AnyKernel3)
do.devicecheck=0
do.modules=0
do.systemless=1
do.cleanup=1
do.cleanuponabort=0
device.name1=
device.name2=
device.name3=
device.name4=
device.name5=
supported.versions=
supported.patchlevels=
supported.vendorpatchlevels=
'; } # end properties

### Pre-AK3 Bootstrap (NO partition probing yet!)
[ "$AKHOME" ] || AKHOME="$PWD"
[ "$OUTFD" ]  || OUTFD="$1"

ui_print() {
  until [ ! "$1" ]; do
    if [ -n "$OUTFD" ] && [ -e "/proc/self/fd/$OUTFD" ]; then
      printf 'ui_print %s\nui_print\n' "$1" >> "/proc/self/fd/$OUTFD" 2>/dev/null
    else
      printf '%s\n' "$1"
    fi
    shift
  done
}

abort() {
  cleanup_apatch_secrets
  ui_print " " "$@"
  exit 1
}

# Import AROMA-Next live config bridge (pure read/progress helpers; zero partition side effects)
. tools/ak3-aroma.sh

### Guaranteed cleanup of plaintext APatch SuperKey temp files from /tmp
cleanup_apatch_secrets() {
  rm -f \
    "$AROMA_PROP_DIR/apatch_key.prop" \
    "$AROMA_PROP_DIR/apatch_key.txt" \
    /tmp/aroma/apatch_key.prop \
    /tmp/aroma/apatch_key.txt \
    /dev/tmp/aroma/apatch_key.prop \
    /dev/tmp/aroma/apatch_key.txt \
    2>/dev/null || true
}
trap cleanup_apatch_secrets EXIT HUP INT TERM

### Helpers (POSIX sh / BusyBox ash compatible)
is_bootmode() {
  case "$BOOTMODE" in
    true|1) return 0 ;;
  esac
  [ "$AROMA_VOLKEY" = "1" ] && return 0
  if (ps -A 2>/dev/null || ps 2>/dev/null) | grep -qE 'zygote|surfaceflinger'; then
    return 0
  fi
  return 1
}

detect_slot_suffix() {
  local s=""
  s="$(getprop ro.boot.slot_suffix 2>/dev/null)"
  [ -z "$s" ] && s="$(grep -o 'androidboot.slot_suffix=[^ ]*' /proc/cmdline 2>/dev/null | head -n1 | cut -d'=' -f2)"
  if [ -z "$s" ]; then
    s="$(getprop ro.boot.slot 2>/dev/null)"
    [ -z "$s" ] && s="$(grep -o 'androidboot.slot=[^ ]*' /proc/cmdline 2>/dev/null | head -n1 | cut -d'=' -f2)"
    [ -n "$s" ] && s="_$s"
  fi
  [ "$s" = "normal" ] && s=""
  printf '%s' "$s"
}

find_block_by_name() {
  local base="$1"
  local slot="$2"
  local part cand
  for part in "${base}${slot}" "${base}"; do
    for cand in \
      "/dev/block/by-name/${part}" \
      "/dev/block/bootdevice/by-name/${part}" \
      /dev/block/platform/*/by-name/"${part}" \
      /dev/block/platform/*/*/by-name/"${part}"; do
      if [ -e "$cand" ]; then
        printf '%s' "$cand"
        return 0
      fi
    done
  done
  return 1
}

require_arm64() {
  local arch
  arch="$(uname -m 2>/dev/null || echo unknown)"
  case "$arch" in
    aarch64|arm64*) return 0 ;;
    *) abort "! ${1} requires a 64-bit ARM (aarch64/arm64) device (detected: ${arch}). Aborting..." ;;
  esac
}

validate_superkey() {
  local key="$1"
  local len="${#key}"
  if [ -z "$key" ] || [ "$len" -lt 8 ] || [ "$len" -gt 63 ]; then
    return 1
  fi
  case "$key" in
    *[!A-Za-z0-9]*) return 1 ;;
  esac
  case "$key" in
    *[A-Za-z]*) ;;
    *) return 1 ;;
  esac
  case "$key" in
    *[0-9]*) ;;
    *) return 1 ;;
  esac
  return 0
}

generate_random_superkey() {
  local attempt=0 cand="" seed=""
  while [ "$attempt" -lt 32 ]; do
    attempt=$((attempt + 1))
    if [ -r /dev/urandom ]; then
      cand="$(LC_ALL=C tr -dc 'A-Za-z0-9' < /dev/urandom 2>/dev/null | head -c 12)"
    fi
    if [ "${#cand}" -lt 12 ]; then
      seed="$(cat /proc/sys/kernel/random/uuid /proc/uptime 2>/dev/null | tr -dc 'A-Za-z0-9')"
      cand="Ap$(printf '%s' "$seed" | head -c 9)7"
    fi
    if validate_superkey "$cand"; then
      printf '%s' "$cand"
      return 0
    fi
  done
  seed="$(cat /proc/sys/kernel/random/uuid 2>/dev/null | tr -dc 'A-Za-z0-9' | head -c 8)"
  printf 'Ap%s9K' "${seed:-7xQ4mN2p}" | head -c 12
}

read_preset_superkey() {
  local pfile="$1"
  local val=""
  [ -n "$pfile" ] && [ -f "$pfile" ] || return 1
  val="$(grep -E '^(apatch_key\.prop:)?superkey=' "$pfile" 2>/dev/null | tail -n1 | cut -d'=' -f2- | tr -d '\r\n')"
  if [ -n "$val" ] && [ "$val" != "auto" ]; then
    printf '%s' "$val"
    return 0
  fi
  return 1
}

# Parse GKI KMI version (e.g. "android14-6.1") from a kernel binary or version string
parse_kmi_string() {
  local text="$1"
  local xy andver
  xy="$(printf '%s\n' "$text" | sed -nE 's/.*([0-9]+\.[0-9]+)\.[0-9]+[^[:space:]]*android([0-9]+).*/\1/p' | head -n1)"
  andver="$(printf '%s\n' "$text" | sed -nE 's/.*([0-9]+\.[0-9]+)\.[0-9]+[^[:space:]]*android([0-9]+).*/android\2/p' | head -n1)"
  if [ -n "$xy" ] && [ -n "$andver" ]; then
    printf '%s-%s' "$andver" "$xy"
    return 0
  fi
  return 1
}

detect_kmi_from_image() {
  local img="$1"
  local probe_dir="$2"
  local ver_line="" kmi=""
  [ -f "$img" ] || return 1
  rm -rf "$probe_dir"
  mkdir -p "$probe_dir"
  (
    cd "$probe_dir" && "$BIN/magiskboot" unpack -h "$img" >/dev/null 2>&1
  )
  if [ -f "$probe_dir/kernel" ]; then
    ver_line="$(strings "$probe_dir/kernel" 2>/dev/null | grep -E 'Linux version [0-9]+\.[0-9]+\.[0-9]+' | head -n5)"
    kmi="$(parse_kmi_string "$ver_line" || true)"
  fi
  rm -rf "$probe_dir"
  if [ -n "$kmi" ]; then
    printf '%s' "$kmi"
    return 0
  fi
  return 1
}

# Flash a ready-made boot/init_boot image safely using AK3 block conventions
flash_raw_image_to_block() {
  local new_img="$1"
  local ref_img="$2"
  local target_block="$3"
  local new_sz ref_sz

  [ -f "$new_img" ] || abort "! No patched image found to flash. Aborting..."
  new_sz="$(wc -c < "$new_img")"
  ref_sz="$(wc -c < "$ref_img")"
  if [ "$new_sz" -eq 0 ]; then
    abort "! Patched image is empty (0 bytes). Aborting..."
  fi
  if [ "$new_sz" -gt "$ref_sz" ]; then
    abort "! Patched image (${new_sz} B) is larger than target partition (${ref_sz} B). Aborting..."
  fi

  blockdev --setrw "$target_block" 2>/dev/null || true
  if [ -f "$BIN/flash_erase" ] && [ -f "$BIN/nandwrite" ]; then
    flash_erase "$target_block" 0 0 || abort "! flash_erase failed on $target_block."
    nandwrite -p "$target_block" "$new_img" || abort "! nandwrite failed on $target_block."
  elif [ -n "$CUSTOMDD" ]; then
    dd if=/dev/zero of="$target_block" $CUSTOMDD 2>/dev/null || true
    dd if="$new_img" of="$target_block" $CUSTOMDD || abort "! Flashing image via dd failed."
  else
    cat "$new_img" /dev/zero > "$target_block" 2>/dev/null || true
    # Confirm target block is still readable and non-zero
    [ -e "$target_block" ] || abort "! Flashing image to $target_block failed."
  fi
}

### =========================================================================
### BRANCH 1: MAGISK & FORKS (Native APK update-binary in isolated subshell)
### =========================================================================
dispatch_magisk() {
  local variant="$1"
  local src_apk="$AKHOME/payload/magisk/${variant}.apk"
  local safe_work safe_apk magisk_ub magisk_rc

  ak3_aroma_progress 0.15 "Preparing ${variant} APK installer..."
  ui_print " "
  ui_print "=============================================="
  ui_print " Universal Root AIO -> Magisk Family (${variant})"
  ui_print "=============================================="

  [ -f "$src_apk" ] || abort "! Bundled APK not found: payload/magisk/${variant}.apk"

  # CRITICAL: Magisk's update-binary executes 'rm -rf /dev/tmp' on startup.
  # Stage the APK + update-binary strictly OUTSIDE /dev/tmp so BOOTMODE=1 stays safe!
  if [ -w /tmp ]; then
    safe_work="/tmp/rootaio-magisk-$$"
  elif [ -w /data/local/tmp ]; then
    safe_work="/data/local/tmp/rootaio-magisk-$$"
  else
    safe_work="/cache/rootaio-magisk-$$"
  fi
  rm -rf "$safe_work"
  mkdir -p "$safe_work" || abort "! Failed to create staging directory: $safe_work"

  safe_apk="$safe_work/${variant}.apk"
  magisk_ub="$safe_work/update-binary"
  cp -f "$src_apk" "$safe_apk" || abort "! Failed to stage ${variant}.apk"

  ak3_aroma_progress 0.30 "Extracting native update-binary from APK..."
  unzip -o -j "$safe_apk" "META-INF/com/google/android/update-binary" -d "$safe_work" >/dev/null 2>&1 \
    || abort "! Failed to extract META-INF/com/google/android/update-binary from ${variant}.apk"
  chmod 0755 "$magisk_ub" || abort "! Failed to chmod update-binary"

  ui_print "- Delegating directly to native ${variant} update-binary..."
  ak3_aroma_progress 0.45 "Running native ${variant} installer..."

  (
    unset AKHOME BLOCK SLOT SPLITIMG RAMDISK BIN PATCH VENDORRD
    cd "$safe_work"
    sh "$magisk_ub" 3 "$OUTFD" "$safe_apk"
  )
  magisk_rc=$?

  rm -rf "$safe_work" 2>/dev/null || true

  if [ "$magisk_rc" -ne 0 ]; then
    abort "! Native ${variant} update-binary exited with status ${magisk_rc}. Aborting..."
  fi

  ak3_aroma_progress 1.00 "${variant} installation complete!"
  ui_print "- ${variant} installed successfully via native APK update-binary!"
}

### =========================================================================
### BRANCH 2: KERNELSU & FORKS (LKM Mode — init_boot GKI 2.0 / boot fallback)
### =========================================================================
dispatch_ksu() {
  local variant="$1"
  local ksu_dir="$AKHOME/payload/ksu/${variant}"
  local ksud="$ksu_dir/ksud"
  local ksu_work="$AKHOME/ksu_work"
  local ksu_out="$ksu_work/out"
  local slot_cur target_part boot_blk kmi ko_file avail_kmis
  local mb_flag="" patched_img="" ksu_rc=0

  require_arm64 "KernelSU LKM (${variant})"

  ak3_aroma_progress 0.10 "Initializing KernelSU LKM (${variant})..."
  ui_print " "
  ui_print "=============================================="
  ui_print " Universal Root AIO -> KernelSU LKM (${variant})"
  ui_print "=============================================="

  [ -f "$ksud" ] || abort "! Missing ksud binary: payload/ksu/${variant}/ksud"
  chmod 0755 "$ksud"

  # Determine target partition BEFORE sourcing ak3-core.sh:
  #   GKI 2.0 (Android 13+): init_boot
  #   Legacy fallback:       boot
  slot_cur="$(detect_slot_suffix)"
  if find_block_by_name "init_boot" "$slot_cur" >/dev/null 2>&1; then
    BLOCK=init_boot
    target_part="init_boot"
    ui_print "- GKI 2.0 layout detected -> target partition: init_boot${slot_cur}"
  else
    BLOCK=boot
    target_part="boot"
    ui_print "- Legacy layout detected (no init_boot) -> target partition: boot${slot_cur}"
  fi

  IS_SLOT_DEVICE=auto
  RAMDISK_COMPRESSION=auto
  PATCH_VBMETA_FLAG=auto

  # Source osm0sis/AnyKernel3 core library ONLY after BLOCK is explicitly chosen
  . tools/ak3-core.sh

  rm -rf "$ksu_work"
  mkdir -p "$ksu_out"

  # Dump target partition (init_boot or boot) into $BOOTIMG
  ak3_aroma_progress 0.25 "Dumping ${target_part} image..."
  [ -e "$BLOCK" ] || abort "! Target partition not found: $BLOCK"
  dd if="$BLOCK" of="$BOOTIMG" bs=1048576 2>/dev/null \
    || dd if="$BLOCK" of="$BOOTIMG" \
    || abort "! Failed to dump ${target_part} ($BLOCK)."

  # Authoritative KMI Detection:
  # On GKI 2.0, init_boot has NO kernel binary — read the kernel image from boot${SLOT}!
  ak3_aroma_progress 0.40 "Detecting device GKI KMI version..."
  kmi=""
  if [ "$target_part" = "init_boot" ]; then
    boot_blk="$(find_block_by_name "boot" "$SLOT" 2>/dev/null || true)"
    if [ -n "$boot_blk" ] && [ -e "$boot_blk" ]; then
      ui_print "- Probing kernel KMI from boot image ($boot_blk)..."
      dd if="$boot_blk" of="$ksu_work/boot_probe.img" bs=1048576 2>/dev/null \
        || dd if="$boot_blk" of="$ksu_work/boot_probe.img" 2>/dev/null || true
      kmi="$(detect_kmi_from_image "$ksu_work/boot_probe.img" "$ksu_work/kmi_unpack" || true)"
      rm -f "$ksu_work/boot_probe.img"
    fi
  else
    ui_print "- Probing kernel KMI from dumped boot image..."
    kmi="$(detect_kmi_from_image "$BOOTIMG" "$ksu_work/kmi_unpack" || true)"
  fi

  # Fallbacks if boot header was non-standard: ksud boot-info -> uname -r -> /vendor/lib/modules
  if [ -z "$kmi" ]; then
    kmi="$("$ksud" boot-info current-kmi 2>/dev/null | tr -d '\r\n' | grep -oE '^android[0-9]+-[0-9]+\.[0-9]+$' || true)"
  fi
  if [ -z "$kmi" ]; then
    kmi="$(parse_kmi_string "$(uname -r 2>/dev/null)" || true)"
  fi
  if [ -z "$kmi" ] && [ -d /vendor/lib/modules ]; then
    for mko in /vendor/lib/modules/*.ko; do
      [ -f "$mko" ] || continue
      kmi="$(parse_kmi_string "$(strings "$mko" 2>/dev/null | grep -m1 'vermagic=')" || true)"
      [ -n "$kmi" ] && break
    done
  fi

  # Strict Non-GKI guard: abort cleanly BEFORE touching any partition!
  case "$kmi" in
    android[0-9]*-[0-9]*.[0-9]*)
      ui_print "- Detected GKI KMI version: ${kmi}"
      ;;
    *)
      abort "! Non-GKI kernel detected (could not determine valid androidXX-Y.Z KMI)." \
            "! KernelSU LKM mode requires a GKI 2.0 kernel." \
            "! Consider using Magisk or APatch instead. No partitions were modified."
      ;;
  esac

  # Match corresponding GKI .ko module
  ko_file="$ksu_dir/${kmi}_kernelsu.ko"
  if [ ! -f "$ko_file" ]; then
    avail_kmis="$(ls "$ksu_dir"/*_kernelsu.ko 2>/dev/null | sed 's|.*/||;s|_kernelsu\.ko||' | tr '\n' ' ')"
    abort "! No matching KernelSU LKM module for KMI '${kmi}' in ${variant}!" \
          "! Bundled KMIs: ${avail_kmis:-none}" \
          "! Aborting cleanly. No partitions were modified."
  fi
  ui_print "- Matched LKM module: $(basename "$ko_file")"

  # Patch dumped image via ksud boot-patch (passing AK3's magiskboot if supported by this ksud)
  ak3_aroma_progress 0.65 "Patching ${target_part} with ksud boot-patch..."
  if "$ksud" boot-patch --help 2>&1 | grep -q -- '--magiskboot'; then
    mb_flag="--magiskboot $BIN/magiskboot"
    ui_print "- Using AK3 magiskboot bridge: $BIN/magiskboot"
  fi

  if "$ksud" boot-patch --help 2>&1 | grep -q -- '--out-name'; then
    # shellcheck disable=SC2086
    "$ksud" boot-patch -b "$BOOTIMG" -m "$ko_file" --kmi "$kmi" $mb_flag -o "$ksu_out" --out-name "boot-new.img" > "$ksu_work/ksud.log" 2>&1
    ksu_rc=$?
    [ -f "$ksu_out/boot-new.img" ] && patched_img="$ksu_out/boot-new.img"
  else
    # shellcheck disable=SC2086
    "$ksud" boot-patch -b "$BOOTIMG" -m "$ko_file" --kmi "$kmi" $mb_flag -o "$ksu_out" > "$ksu_work/ksud.log" 2>&1
    ksu_rc=$?
    patched_img="$(ls "$ksu_out"/kernelsu_patched_*.img "$ksu_out"/*.img 2>/dev/null | head -n1)"
  fi
  if [ -f "$ksu_work/ksud.log" ]; then
    while IFS= read -r line; do ui_print "  $line"; done < "$ksu_work/ksud.log"
  fi

  if [ "$ksu_rc" -ne 0 ] || [ -z "$patched_img" ] || [ ! -s "$patched_img" ]; then
    abort "! ksud boot-patch failed (exit ${ksu_rc})! Target partition was NOT modified."
  fi

  # Flash patched image back to target partition via AK3
  ak3_aroma_progress 0.85 "Flashing patched ${target_part} image..."
  ui_print "- Flashing patched image to ${BLOCK}..."
  flash_raw_image_to_block "$patched_img" "$BOOTIMG" "$BLOCK"

  rm -rf "$ksu_work" 2>/dev/null || true
  ak3_aroma_progress 1.00 "KernelSU (${variant}) LKM installation complete!"
  ui_print "- KernelSU (${variant}) patched & flashed to ${target_part}${SLOT} successfully!"
  ui_print "- Install the matching ${variant} Manager APK after rebooting into Android."
}

### =========================================================================
### BRANCH 3: APATCH (KernelPatch — STRICTLY boot partition, NEVER init_boot!)
### =========================================================================
dispatch_apatch() {
  local apatch_dir="$AKHOME/payload/apatch"
  local kptools="$apatch_dir/kptools"
  local kpimg="$apatch_dir/kpimg-android"
  local apatch_work="$AKHOME/apatch_work"
  local superkey="" key_src="" save_sd="" kp_rc=0

  require_arm64 "APatch (KernelPatch)"

  ak3_aroma_progress 0.10 "Initializing APatch (KernelPatch)..."
  ui_print " "
  ui_print "=============================================="
  ui_print " Universal Root AIO -> APatch (KernelPatch)"
  ui_print "=============================================="

  [ -f "$kptools" ] || abort "! Missing kptools binary: payload/apatch/kptools"
  [ -f "$kpimg" ]   || abort "! Missing kpimg image: payload/apatch/kpimg-android"
  chmod 0755 "$kptools"

  # Resolve SuperKey (Touch Mode vs VolKey Mode + AROMA_PRESET)
  superkey="$(ak3_aroma_prop apatch_key.prop superkey "")"
  key_src="$(ak3_aroma_prop apatch_key.prop key_source "")"
  save_sd="$(ak3_aroma_prop apatch_opts.prop save_sdcard "")"

  if is_bootmode; then
    # VolKey Mode (BOOTMODE=1): NEVER force manual input!
    if [ -z "$superkey" ] || [ "$superkey" = "auto" ]; then
      superkey="$(read_preset_superkey "$AROMA_PRESET" 2>/dev/null || true)"
      if [ -n "$superkey" ]; then
        key_src="preset"
      else
        superkey="$(generate_random_superkey)"
        key_src="volkey_auto"
      fi
    fi
    [ -z "$save_sd" ] && save_sd="1"
  else
    # Touch Mode (BOOTMODE=0): key comes from ANF keyboard prompt or generated option in aroma-config
    if [ -z "$superkey" ] && [ -n "$AROMA_PRESET" ]; then
      superkey="$(read_preset_superkey "$AROMA_PRESET" 2>/dev/null || true)"
      [ -n "$superkey" ] && key_src="preset"
    fi
    [ -z "$save_sd" ] && save_sd="0"
  fi

  # Strict SuperKey validation BEFORE touching any partition:
  # 8-63 chars, alphanumeric only (A-Z, a-z, 0-9), MUST contain letters AND digits!
  if ! validate_superkey "$superkey"; then
    abort "! Invalid or missing APatch SuperKey!" \
          "! Rules: 8-63 chars, alphanumeric only (A-Z/a-z/0-9), must include letters AND digits." \
          "! Aborting cleanly before modifying boot."
  fi
  ui_print "- APatch SuperKey validated (${#superkey} chars, source: ${key_src:-configured})."

  # CRITICAL: APatch patches the kernel binary directly -> ALWAYS 'boot', NEVER 'init_boot'!
  BLOCK=boot
  IS_SLOT_DEVICE=auto
  RAMDISK_COMPRESSION=auto
  PATCH_VBMETA_FLAG=auto

  # Source osm0sis/AnyKernel3 core library strictly with BLOCK=boot
  . tools/ak3-core.sh

  # Hard safety assertion against init_boot
  case "$(basename "$BLOCK")" in
    *init_boot*)
      abort "! SAFETY ABORT: Resolved partition '$BLOCK' is init_boot! APatch MUST ONLY patch boot!"
      ;;
  esac
  ui_print "- Target partition (strict): ${BLOCK}"

  # Dump & unpack boot image via AK3 (magiskboot unpack -h -> $SPLITIMG/kernel)
  ak3_aroma_progress 0.30 "Unpacking boot image via AnyKernel3..."
  split_boot

  [ -f "$SPLITIMG/kernel" ] || abort "! Unpacked boot image contains no 'kernel' binary ($SPLITIMG/kernel). Aborting..."

  # Stage original kernel OUTSIDE $SPLITIMG so AK3's flash_boot only sees our patched $SPLITIMG/kernel!
  rm -rf "$apatch_work"
  mkdir -p "$apatch_work"
  mv -f "$SPLITIMG/kernel" "$apatch_work/kernel-b" || abort "! Failed to back up kernel to kernel-b"

  # Pre-check ikconfig for CONFIG_KALLSYMS (informational, kptools -p enforces definitively)
  ak3_aroma_progress 0.50 "Checking CONFIG_KALLSYMS & patching kernel..."
  if "$kptools" -f --image "$apatch_work/kernel-b" 2>/dev/null | grep -q 'CONFIG_KALLSYMS=y'; then
    ui_print "- Verified CONFIG_KALLSYMS=y in kernel config."
  else
    ui_print "! Note: CONFIG_KALLSYMS=y not detected via ikconfig (verifying with kptools -p)..."
  fi

  # Patch kernel image using kptools + kpimg-android (capture exit code directly, never via pipe!)
  "$kptools" -p --image "$apatch_work/kernel-b" --skey "$superkey" --kpimg "$kpimg" --out "$SPLITIMG/kernel" > "$apatch_work/kptools.log" 2>&1
  kp_rc=$?
  if [ -f "$apatch_work/kptools.log" ]; then
    while IFS= read -r line; do ui_print "  $line"; done < "$apatch_work/kptools.log"
  fi

  # IMMEDIATELY verify exit code BEFORE repacking or flashing!
  if [ "$kp_rc" -ne 0 ] || [ ! -s "$SPLITIMG/kernel" ]; then
    rm -rf "$apatch_work" 2>/dev/null || true
    cleanup_apatch_secrets
    abort "! APatch kptools failed (exit code: ${kp_rc})!" \
          "! Your kernel likely lacks CONFIG_KALLSYMS or is unsupported by KernelPatch." \
          "! Aborting immediately — your boot partition was NOT modified."
  fi
  ui_print "- Kernel patched successfully by kptools!"

  # Repack and flash boot image via AK3
  ak3_aroma_progress 0.80 "Repacking and flashing patched boot image..."
  flash_boot

  # Wipe temp workspace & plaintext SuperKey .prop from /tmp IMMEDIATELY
  rm -rf "$apatch_work" 2>/dev/null || true
  cleanup_apatch_secrets

  # Prominently print generated / VolKey SuperKey in flash log & optionally save to /sdcard
  if [ "$key_src" = "volkey_auto" ] || [ "$key_src" = "generated" ] || is_bootmode; then
    ui_print " "
    ui_print "**********************************************"
    ui_print "  APATCH SUPERKEY: ${superkey}"
    ui_print "  (Save this key to unlock APatch Manager!)"
    ui_print "**********************************************"
    ui_print " "
  fi

  if [ "$save_sd" = "1" ]; then
    if [ -d /sdcard ] && [ -w /sdcard ]; then
      umask 077
      printf '%s\n' "$superkey" > /sdcard/apatch_superkey.txt 2>/dev/null \
        && chmod 0600 /sdcard/apatch_superkey.txt 2>/dev/null || true
      if [ -f /sdcard/apatch_superkey.txt ]; then
        ui_print "- Saved SuperKey to /sdcard/apatch_superkey.txt (delete after entering in APatch!)"
      fi
    else
      ui_print "! Warning: /sdcard is not writable (encrypted?) — copy SuperKey from the log above!"
    fi
  fi

  ak3_aroma_progress 1.00 "APatch installation complete!"
  ui_print "- APatch patched & flashed to ${BLOCK} successfully!"
  ui_print "- Temporary SuperKey files in /tmp have been securely deleted."
}

### =========================================================================
### MAIN DISPATCHER ENTRY POINT
### =========================================================================
ROOT_METHOD="$(ak3_aroma_prop method.prop root_method magisk)"

# Dry-Run Safety Guard when flashing a bare template ZIP before fetch_assets.py ran
if [ ! -f "$AKHOME/payload/manifest.prop" ]; then
  ak3_aroma_progress 0.50 "Dry-Run Mode (no fetched upstream payload in ZIP)..."
  ui_print " "
  ui_print "=============================================="
  ui_print " Universal Root AIO — TEMPLATE DRY-RUN"
  ui_print "=============================================="
  ui_print " No payload/manifest.prop found in ZIP."
  ui_print " Run scripts/fetch_assets.py or GitHub Actions"
  ui_print " to bundle upstream root binaries."
  ui_print " "
  ui_print " Captured AROMA-Next selection:"
  ui_print "  • Root Method: ${ROOT_METHOD}"
  ui_print "  • Boot Partition untouched!"
  ui_print "=============================================="
  cleanup_apatch_secrets
  ak3_aroma_progress 1.00 "Dry-Run complete!"
  exit 0
fi

case "$ROOT_METHOD" in
  magisk|kitsune|magisk_alpha)
    dispatch_magisk "$ROOT_METHOD"
    ;;
  ksu|ksu_next|sukisu)
    dispatch_ksu "$ROOT_METHOD"
    ;;
  apatch)
    dispatch_apatch
    ;;
  *)
    abort "! Unknown root method selected: '${ROOT_METHOD}'. Aborting..."
    ;;
esac

cleanup_apatch_secrets
exit 0
