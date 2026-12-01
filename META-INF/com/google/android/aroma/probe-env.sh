#!/sbin/sh
# Universal Root AIO (AROMA-Next Edition) — Live Environment & Payload Probe
# Executed from aroma-config via ziptotmp + exec (works in Recovery & BOOTMODE=1).
# POSIX sh / BusyBox ash compatible.

AROMA_DIR="${AROMA_TMP:-/tmp/aroma}"
[ ! -d "$AROMA_DIR" ] && [ -d /dev/tmp/aroma ] && AROMA_DIR="/dev/tmp/aroma"
mkdir -p "$AROMA_DIR" 2>/dev/null || true

ENV_OUT="$AROMA_DIR/env.prop"
MANIFEST="$AROMA_DIR/manifest.prop"

read_mprop() {
  local key="$1"
  local def="${2:-}"
  local val=""
  if [ -f "$MANIFEST" ]; then
    val="$(grep -E "^${key}=" "$MANIFEST" 2>/dev/null | tail -n1 | cut -d'=' -f2- | tr -d '\r')"
  fi
  if [ -n "$val" ]; then
    printf '%s' "$val"
  else
    printf '%s' "$def"
  fi
}

# 1. Architecture
RAW_ARCH="$(uname -m 2>/dev/null || echo unknown)"
case "$RAW_ARCH" in
  aarch64|arm64*) ARCH_LABEL="arm64-v8a (aarch64)"; IS_ARM64=1 ;;
  armv7*|armv8*|arm*) ARCH_LABEL="armeabi-v7a (32-bit)"; IS_ARM64=0 ;;
  x86_64|amd64) ARCH_LABEL="x86_64"; IS_ARM64=0 ;;
  *) ARCH_LABEL="$RAW_ARCH"; IS_ARM64=0 ;;
esac

# 2. Active A/B Slot
SLOT="$(getprop ro.boot.slot_suffix 2>/dev/null)"
[ -z "$SLOT" ] && SLOT="$(grep -o 'androidboot.slot_suffix=[^ ]*' /proc/cmdline 2>/dev/null | head -n1 | cut -d'=' -f2)"
if [ -z "$SLOT" ]; then
  SLOT="$(getprop ro.boot.slot 2>/dev/null)"
  [ -z "$SLOT" ] && SLOT="$(grep -o 'androidboot.slot=[^ ]*' /proc/cmdline 2>/dev/null | head -n1 | cut -d'=' -f2)"
  [ -n "$SLOT" ] && SLOT="_$SLOT"
fi
[ "$SLOT" = "normal" ] && SLOT=""
SLOT_LABEL="${SLOT:-A-Only}"

# 3. GKI 2.0 (init_boot) vs Legacy (boot) Detection
HAS_INIT_BOOT=0
for cand in \
  "/dev/block/by-name/init_boot${SLOT}" \
  "/dev/block/bootdevice/by-name/init_boot${SLOT}" \
  "/dev/block/by-name/init_boot" \
  "/dev/block/bootdevice/by-name/init_boot"; do
  if [ -e "$cand" ]; then
    HAS_INIT_BOOT=1
    break
  fi
done
if [ "$HAS_INIT_BOOT" = "1" ]; then
  KSU_TARGET="init_boot${SLOT} (GKI 2.0)"
else
  KSU_TARGET="boot${SLOT} (Legacy)"
fi

# 4. Best-effort running kernel / KMI preview (authoritative KMI check runs in anykernel.sh!)
UNAME_R="$(uname -r 2>/dev/null || echo unknown)"
DETECTED_KMI=""
KVER_XY="$(printf '%s' "$UNAME_R" | sed -nE 's/^([0-9]+\.[0-9]+)\.[0-9]+.*/\1/p')"
AND_VER="$(printf '%s' "$UNAME_R" | grep -oE 'android[0-9]+' | head -n1)"
if [ -n "$KVER_XY" ] && [ -n "$AND_VER" ]; then
  DETECTED_KMI="${AND_VER}-${KVER_XY}"
fi
KMI_LABEL="${DETECTED_KMI:-Probed from boot.img during flash}"

# 5. Bundled upstream payload metadata (from payload/manifest.prop)
BUILD_DATE="$(read_mprop build_date "Dev / Dry-Run")"
BUNDLED_COUNT="$(read_mprop bundled_count "0")"
TOTAL_SIZE="$(read_mprop total_size_human "0 B")"

AVAIL_MAGISK="$(read_mprop avail_magisk "0")"
AVAIL_KITSUNE="$(read_mprop avail_kitsune "0")"
AVAIL_MAGISK_ALPHA="$(read_mprop avail_magisk_alpha "0")"
AVAIL_KSU="$(read_mprop avail_ksu "0")"
AVAIL_KSU_NEXT="$(read_mprop avail_ksu_next "0")"
AVAIL_SUKISU="$(read_mprop avail_sukisu "0")"
AVAIL_APATCH="$(read_mprop avail_apatch "0")"

VER_MAGISK="$(read_mprop ver_magisk "not bundled")"
VER_KITSUNE="$(read_mprop ver_kitsune "not bundled")"
VER_MAGISK_ALPHA="$(read_mprop ver_magisk_alpha "not bundled")"
VER_KSU="$(read_mprop ver_ksu "not bundled")"
VER_KSU_NEXT="$(read_mprop ver_ksu_next "not bundled")"
VER_SUKISU="$(read_mprop ver_sukisu "not bundled")"
VER_APATCH="$(read_mprop ver_apatch "not bundled")"

KMI_CNT_KSU="$(read_mprop kmi_count_ksu "0")"
KMI_CNT_KSU_NEXT="$(read_mprop kmi_count_ksu_next "0")"
KMI_CNT_SUKISU="$(read_mprop kmi_count_sukisu "0")"

# In bare template / dev mode (0 bundled methods), show core options so UI can still be tested in Dry-Run
if [ "$BUNDLED_COUNT" = "0" ]; then
  SHOW_KITSUNE="select"
  SHOW_MAGISK_ALPHA="select"
  SHOW_KSU_NEXT="select"
  SHOW_SUKISU="select"
else
  [ "$AVAIL_KITSUNE" = "1" ] && SHOW_KITSUNE="select" || SHOW_KITSUNE="hide"
  [ "$AVAIL_MAGISK_ALPHA" = "1" ] && SHOW_MAGISK_ALPHA="select" || SHOW_MAGISK_ALPHA="hide"
  [ "$AVAIL_KSU_NEXT" = "1" ] && SHOW_KSU_NEXT="select" || SHOW_KSU_NEXT="hide"
  [ "$AVAIL_SUKISU" = "1" ] && SHOW_SUKISU="select" || SHOW_SUKISU="hide"
fi

cat > "$ENV_OUT" <<EOF
arch_label=${ARCH_LABEL}
is_arm64=${IS_ARM64}
slot=${SLOT}
slot_label=${SLOT_LABEL}
has_init_boot=${HAS_INIT_BOOT}
ksu_target=${KSU_TARGET}
boot_target=boot${SLOT}
uname_r=${UNAME_R}
kmi_label=${KMI_LABEL}
build_date=${BUILD_DATE}
bundled_count=${BUNDLED_COUNT}
total_size=${TOTAL_SIZE}
avail_magisk=${AVAIL_MAGISK}
avail_kitsune=${AVAIL_KITSUNE}
avail_magisk_alpha=${AVAIL_MAGISK_ALPHA}
avail_ksu=${AVAIL_KSU}
avail_ksu_next=${AVAIL_KSU_NEXT}
avail_sukisu=${AVAIL_SUKISU}
avail_apatch=${AVAIL_APATCH}
ver_magisk=${VER_MAGISK}
ver_kitsune=${VER_KITSUNE}
ver_magisk_alpha=${VER_MAGISK_ALPHA}
ver_ksu=${VER_KSU}
ver_ksu_next=${VER_KSU_NEXT}
ver_sukisu=${VER_SUKISU}
ver_apatch=${VER_APATCH}
kmi_cnt_ksu=${KMI_CNT_KSU}
kmi_cnt_ksu_next=${KMI_CNT_KSU_NEXT}
kmi_cnt_sukisu=${KMI_CNT_SUKISU}
show_kitsune=${SHOW_KITSUNE}
show_magisk_alpha=${SHOW_MAGISK_ALPHA}
show_ksu_next=${SHOW_KSU_NEXT}
show_sukisu=${SHOW_SUKISU}
EOF
chmod 0644 "$ENV_OUT" 2>/dev/null || true
exit 0
