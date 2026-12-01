#!/sbin/sh
# Universal Root AIO (AROMA-Next Edition) — APatch SuperKey Helper
# Handles strict validation, ANF keyboard file seeding, VolKey auto-generation,
# AROMA_PRESET lookup, and secure temp cleanup.
# POSIX sh / BusyBox ash compatible (zero bashisms).
#
# Usage:
#   apatch-key.sh validate-prop   # Validate superkey= in /tmp/aroma/apatch_key.prop (from native inputbox())
#   apatch-key.sh validate-arg K  # Validate argument K (exit 0 if valid, 1 if invalid; prints reason)
#   apatch-key.sh generate        # Generate random 12-char alnum key (letters + digits) -> apatch_key.prop
#   apatch-key.sh volkey-prepare  # Check AROMA_PRESET or auto-generate 12-char key -> apatch_key.prop
#   apatch-key.sh cleanup         # Wipe plaintext SuperKey files from $AROMA_TMP

AROMA_DIR="${AROMA_TMP:-/tmp/aroma}"
[ ! -d "$AROMA_DIR" ] && [ -d /dev/tmp/aroma ] && AROMA_DIR="/dev/tmp/aroma"
mkdir -p "$AROMA_DIR" 2>/dev/null || true

KEY_TXT="$AROMA_DIR/apatch_key.txt"
KEY_PROP="$AROMA_DIR/apatch_key.prop"
PLACEHOLDER="TypeSuperKeyHere123"

# Strict APatch SuperKey validator:
#   - Length: 8..63 characters
#   - Characters: alphanumeric ONLY (A-Z, a-z, 0-9), NO special chars / spaces
#   - Composition: MUST contain at least one letter AND at least one digit
validate_superkey() {
  local key="$1"
  local len="${#key}"

  if [ -z "$key" ] || [ "$key" = "$PLACEHOLDER" ]; then
    VAL_ERR="SuperKey is empty or still set to the placeholder."
    return 1
  fi
  if [ "$len" -lt 8 ] || [ "$len" -gt 63 ]; then
    VAL_ERR="SuperKey must be 8-63 characters long (got ${len})."
    return 1
  fi
  # Reject any character outside A-Za-z0-9
  case "$key" in
    *[!A-Za-z0-9]*)
      VAL_ERR="SuperKey must be alphanumeric only (A-Z, a-z, 0-9) with no spaces or symbols."
      return 1
      ;;
  esac
  # Must contain at least one letter
  case "$key" in
    *[A-Za-z]*) ;;
    *)
      VAL_ERR="SuperKey must contain at least one letter (A-Z or a-z) AND at least one digit (0-9)."
      return 1
      ;;
  esac
  # Must contain at least one digit
  case "$key" in
    *[0-9]*) ;;
    *)
      VAL_ERR="SuperKey must contain at least one digit (0-9) AND at least one letter (A-Z or a-z)."
      return 1
      ;;
  esac

  VAL_ERR=""
  return 0
}

mask_key() {
  local k="$1"
  local n="${#k}"
  if [ "$n" -le 4 ]; then
    printf '****'
  else
    local first2 last2
    first2="$(printf '%s' "$k" | cut -c1-2)"
    last2="$(printf '%s' "$k" | cut -c$((n - 1))-${n})"
    printf '%s****%s' "$first2" "$last2"
  fi
}

write_key_prop() {
  local valid="$1"
  local key="$2"
  local source="$3"
  local err="$4"
  local masked=""
  local klen="${#key}"
  [ "$valid" = "1" ] && masked="$(mask_key "$key")"
  umask 077
  cat > "$KEY_PROP" <<EOF
valid=${valid}
superkey=${key}
key_source=${source}
key_len=${klen}
key_masked=${masked}
err=${err}
EOF
  chmod 0600 "$KEY_PROP" 2>/dev/null || true
}

generate_random_key() {
  local attempt=0
  local candidate=""
  while [ "$attempt" -lt 32 ]; do
    attempt=$((attempt + 1))
    if [ -r /dev/urandom ]; then
      candidate="$(LC_ALL=C tr -dc 'A-Za-z0-9' < /dev/urandom 2>/dev/null | head -c 12)"
    fi
    # Fallback entropy if tr/urandom behaved unexpectedly in minimal recovery
    if [ "${#candidate}" -lt 12 ]; then
      local seed=""
      seed="$(cat /proc/sys/kernel/random/uuid /proc/uptime 2>/dev/null | tr -dc 'A-Za-z0-9')"
      candidate="Ap$(printf '%s' "$seed" | head -c 9)7"
    fi
    if validate_superkey "$candidate"; then
      printf '%s' "$candidate"
      return 0
    fi
  done
  # Deterministic-length last-resort fallback combining pid + uptime + uuid
  local fseed
  fseed="$(cat /proc/sys/kernel/random/uuid 2>/dev/null | tr -dc 'A-Za-z0-9' | head -c 8)"
  printf 'Ap%s9K' "${fseed:-7xQ4mN2p}" | head -c 12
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

CMD="${1:-}"
case "$CMD" in
  init-touch)
    umask 077
    printf '%s\n' "$PLACEHOLDER" > "$KEY_TXT"
    chmod 0600 "$KEY_TXT" 2>/dev/null || true
    exit 0
    ;;

  validate)
    RAW=""
    if [ -f "$KEY_TXT" ]; then
      # Take first non-empty, non-comment line; strip CR and leading/trailing spaces
      RAW="$(grep -v '^[[:space:]]*#' "$KEY_TXT" 2>/dev/null | grep -v '^[[:space:]]*$' | head -n1 | tr -d '\r' | sed 's/^[[:space:]]*//;s/[[:space:]]*$//')"
    fi
    if validate_superkey "$RAW"; then
      write_key_prop "1" "$RAW" "custom" ""
      rm -f "$KEY_TXT" 2>/dev/null || true
      exit 0
    else
      write_key_prop "0" "" "custom" "$VAL_ERR"
      exit 0
    fi
    ;;

  validate-prop)
    RAW=""
    if [ -f "$KEY_PROP" ]; then
      RAW="$(grep -E '^superkey=' "$KEY_PROP" 2>/dev/null | tail -n1 | cut -d'=' -f2- | tr -d '\r\n')"
    fi
    if validate_superkey "$RAW"; then
      write_key_prop "1" "$RAW" "custom" ""
      exit 0
    else
      write_key_prop "0" "" "custom" "$VAL_ERR"
      exit 0
    fi
    ;;

  validate-arg)
    if validate_superkey "${2:-}"; then
      exit 0
    else
      printf '%s\n' "$VAL_ERR"
      exit 1
    fi
    ;;

  generate)
    GEN="$(generate_random_key)"
    write_key_prop "1" "$GEN" "generated" ""
    rm -f "$KEY_TXT" 2>/dev/null || true
    exit 0
    ;;

  volkey-prepare)
    PRESET_KEY=""
    # 1. Check existing apatch_key.prop (populated by ANI --preset)
    if [ -f "$KEY_PROP" ]; then
      PRESET_KEY="$(grep -E '^superkey=' "$KEY_PROP" 2>/dev/null | tail -n1 | cut -d'=' -f2- | tr -d '\r\n')"
      [ "$PRESET_KEY" = "auto" ] && PRESET_KEY=""
    fi
    # 2. Check $AROMA_PRESET file directly
    if [ -z "$PRESET_KEY" ] && [ -n "$AROMA_PRESET" ]; then
      PRESET_KEY="$(read_preset_superkey "$AROMA_PRESET" 2>/dev/null || true)"
    fi
    if [ -n "$PRESET_KEY" ] && validate_superkey "$PRESET_KEY"; then
      write_key_prop "1" "$PRESET_KEY" "preset" ""
    else
      GEN="$(generate_random_key)"
      write_key_prop "1" "$GEN" "volkey_auto" ""
    fi
    rm -f "$KEY_TXT" 2>/dev/null || true
    exit 0
    ;;

  cleanup)
    rm -f "$KEY_TXT" "$KEY_PROP" /tmp/aroma/apatch_key.txt /tmp/aroma/apatch_key.prop /dev/tmp/aroma/apatch_key.txt /dev/tmp/aroma/apatch_key.prop 2>/dev/null || true
    exit 0
    ;;

  *)
    printf 'Usage: %s {init-touch|validate|validate-arg <key>|generate|volkey-prepare|cleanup}\n' "$0" >&2
    exit 2
    ;;
esac
