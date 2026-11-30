#!/bin/ksh
# ============================================================
# per3_read.sh — shell client for the per3-reader bundle
# ============================================================
# Usage:
#   per3_read.sh <type> <address-hex> [namespace]
#
#   <type>         int | string | buffer | array
#   <address-hex>  e.g. 0x00100015 or 00100015
#   [namespace]    default 3: a GEM screen's "int per 3 0x00100015" is
#                  namespace 3, address 0x00100015 (de.audi.parser's
#                  KeyvalueParser reads the number after "per" as the namespace)
#
# Examples (GEM addresses, namespace 3):
#   per3_read.sh int 0x00100015           -> e.g. "ok 0"
#   per3_read.sh string 0x00120004        -> train name (GEM ScannerStrings)
#   per3_read.sh int 0x00000023           -> battery voltage x 100 mV (GEM)
#   per3_read.sh int 0x00000023 0         -> namespace 0 instead
#
# The read goes through the per3-reader bundle running inside the MMI's
# J9 VM (installed by per3_install.sh, started after a reboot). This script
# writes a request file into the bundle's trigger directory and waits for the
# response file.
#
# Output on stdout: the bundle's reply line,
#   ok <value>     the value (int, string; buffer as hex; array comma-separated)
#   err <reason>   e.g. err timeout, err dsi-error 2 (2: no data at that
#                  address; the code is the DSI listener's error code)
# Exit code: 0 success, 1 error. The bundle's log is per3-reader.log in the
# trigger directory.
# ============================================================

# Each DSI read may take up to 5 s in the bundle, which polls every 0.5 s.
TIMEOUT_S=8

if [ $# -lt 2 ]; then
    echo "Usage: $0 <int|string|buffer|array> <address-hex> [namespace]" >&2
    exit 1
fi

TYPE="$1"
ADDR_IN="$2"
NS="${3:-3}"

# Strip 0x prefix, lowercase, ensure hex
ADDR="$(echo "$ADDR_IN" | sed -e 's/^0[xX]//' -e 'y/ABCDEF/abcdef/')"

# Same list, same order, as the bundle (TriggerLoop.DIRS). per3_install.sh
# makes per3req on the card it ran from.
TRIGDIR=""
for _d in /mnt/sdcard10t12/per3req /mnt/sdcard20t12/per3req /tmp/per3req; do
    if [ -d "$_d" ]; then
        TRIGDIR="$_d"
        break
    fi
done
if [ -z "$TRIGDIR" ]; then
    echo "err no-trigger-directory (insert the card per3_install.sh ran from: it has per3req)" >&2
    exit 1
fi

REQ="${TRIGDIR}/${NS}.${ADDR}.${TYPE}.req"
RESP="${TRIGDIR}/${NS}.${ADDR}.${TYPE}.resp"

# Clean any stale response from a previous read
rm -f "$RESP" 2>/dev/null

# Write the request (content ignored; filename is the whole request).
# A card is mounted read-only until something remounts it (copie_scr.sh does).
if ! ( echo "" > "$REQ" ) 2>/dev/null; then
    case "$TRIGDIR" in
        /mnt/sdcard*) mount -uw "${TRIGDIR%/per3req}" 2>/dev/null ;;
    esac
    if ! ( echo "" > "$REQ" ) 2>/dev/null; then
        echo "err cannot-write-request $REQ (card read-only?)" >&2
        exit 1
    fi
fi

# Poll for response
WAITED=0
while [ $WAITED -lt $TIMEOUT_S ]; do
    sleep 1          # whole seconds: a zero sleep returns at once (the old loop timed out in ms)
    WAITED=$((WAITED + 1))
    if [ -f "$RESP" ]; then
        cat "$RESP"
        # The first line decides the exit code: read it before the reply goes.
        FIRSTLINE="$(sed 1q "$RESP" 2>/dev/null)"
        rm -f "$RESP" 2>/dev/null
        case "$FIRSTLINE" in
            ok*)  exit 0 ;;
            *)    exit 1 ;;
        esac
    fi
done

# Timeout — clean up the orphaned request
rm -f "$REQ" 2>/dev/null
echo "err client-timeout after ${TIMEOUT_S} s (see ${TRIGDIR}/per3-reader.log)" >&2
exit 1
