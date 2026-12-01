### AnyKernel3 + AROMA-Next Helper Library (tools/ak3-aroma.sh)
### Provides clean POSIX helpers so anykernel.sh can read live user choices
### from AROMA-Next Touch GUI (BOOTMODE=0) and Volume Key Selector (BOOTMODE=1).

AROMA_PROP_DIR="${AROMA_TMP:-/tmp/aroma}"
[ ! -d "$AROMA_PROP_DIR" ] && [ -d /dev/tmp/aroma ] && AROMA_PROP_DIR="/dev/tmp/aroma"

# ak3_aroma_prop <propfile> <key> [default]
# Reads a selected value from AROMA-Next .prop output (or returns default if absent).
ak3_aroma_prop() {
  local pfile="$AROMA_PROP_DIR/$1"
  local key="$2"
  local def="${3:-}"
  local val=""
  if [ -f "$pfile" ]; then
    val="$(grep -E "^${key}=" "$pfile" 2>/dev/null | tail -n1 | cut -d'=' -f2- | tr -d '\r')"
  fi
  if [ -n "$val" ]; then
    printf '%s' "$val"
  else
    printf '%s' "$def"
  fi
}

# ak3_aroma_progress <0.0..1.0> <header_text>
# Drives AROMA-Next's animated progress bar and accent section header in Recovery.
ak3_aroma_progress() {
  local frac="$1"
  local msg="$2"
  if [ -n "$OUTFD" ] && [ -e "/proc/self/fd/$OUTFD" ]; then
    [ -n "$frac" ] && printf 'set_progress %s\n' "$frac" > "/proc/self/fd/$OUTFD" 2>/dev/null
    [ -n "$msg" ]  && printf 'ui_print @%s\nui_print\n' "$msg" > "/proc/self/fd/$OUTFD" 2>/dev/null
  fi
}

# ak3_aroma_cmdline_add <token>
# Appends a kernel cmdline parameter to $SPLITIMG/cmdline.txt if not already present.
ak3_aroma_cmdline_add() {
  local token="$1"
  local cmdfile="$SPLITIMG/cmdline.txt"
  [ -f "$cmdfile" ] || return 1
  if ! grep -qw "$token" "$cmdfile" 2>/dev/null; then
    sed -i "s|\$| ${token}|" "$cmdfile"
    ui_print "  + cmdline: $token"
  fi
}

# ak3_aroma_cmdline_remove <token>
# Removes a kernel cmdline parameter from $SPLITIMG/cmdline.txt.
ak3_aroma_cmdline_remove() {
  local token="$1"
  local cmdfile="$SPLITIMG/cmdline.txt"
  [ -f "$cmdfile" ] || return 1
  sed -i "s|[[:space:]]*${token}||g" "$cmdfile"
}

# ak3_aroma_select_variant <variant_subdir>
# Copies kernel artifacts (Image*, dtb*, dtbo.img) from variants/<variant_subdir>/
# into $AKHOME/ so standard AnyKernel3 write_boot/flash_boot flashes that variant.
ak3_aroma_select_variant() {
  local vdir="$AKHOME/variants/$1"
  if [ -d "$vdir" ]; then
    ui_print "  + Using kernel variant: $1"
    cp -af "$vdir"/* "$AKHOME/" 2>/dev/null
    return 0
  fi
  return 1
}

# ak3_aroma_install_boot_tweak <script_name> <shell_body>
# Installs a post-boot tuning script cleanly for BOTH GKI 2.0 and Non-GKI devices:
#   1. If Magisk / KernelSU / APatch /data/adb/service.d exists (modern GKI 2.0 standard),
#      installs an executable late_start service script there.
#   2. Also installs an overlay.d/sbin/ script inside the unpacked ramdisk when $RAMDISK exists.
ak3_aroma_install_boot_tweak() {
  local name="$1"
  local body="$2"
  local installed=0

  if [ -d /data/adb/service.d ] || mkdir -p /data/adb/service.d 2>/dev/null; then
    cat > "/data/adb/service.d/${name}.sh" <<EOF
#!/system/bin/sh
# Generated live by AROMA-Next-AnyKernel3
while [ "\$(getprop sys.boot_completed)" != "1" ]; do sleep 2; done
${body}
EOF
    chmod 0755 "/data/adb/service.d/${name}.sh"
    ui_print "  + Installed boot-time tweak: /data/adb/service.d/${name}.sh"
    installed=1
  fi

  if [ -d "$RAMDISK" ] && [ -f "$RAMDISK/init.rc" -o -d "$RAMDISK/overlay.d" ]; then
    mkdir -p "$RAMDISK/overlay.d/sbin"
    cat > "$RAMDISK/overlay.d/sbin/${name}.sh" <<EOF
#!/system/bin/sh
${body}
EOF
    chmod 0755 "$RAMDISK/overlay.d/sbin/${name}.sh"
    cat > "$RAMDISK/overlay.d/init.${name}.rc" <<EOF
on property:sys.boot_completed=1
    exec u:r:magisk:s0 -- /sbin/${name}.sh
EOF
    chmod 0644 "$RAMDISK/overlay.d/init.${name}.rc"
    ui_print "  + Embedded ramdisk overlay.d tweak: init.${name}.rc"
    installed=1
  fi

  [ "$installed" -eq 1 ]
}
