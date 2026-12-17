#!/bin/ksh
# ============================================================
# GEM Activator — Enable Engineering Menu from SD card
# Works on MMI3G+, MMI3G High, and RNS-850
#
# Creates /HBpersistence/DBGModeActive — the same file marker
# checked by both Audi MMI3GApplication and Porsche PCM3Root.
# Confirmed working on Cayenne 958 PCM 3.1 (dspl1236). On an Audi the
# marker is not always enough (A4 B8.5, issue #55): if the menu stays
# closed, set address 5F, adaptation channel 6 to 1 with VCDS or ODIS.
#
# After reboot, open GEM with:
#   MMI 3G+:  CAR + BACK (hold ~5s) on the A6/A7/A8;
#             CAR + MENU on the A4/A5/Q5 (B8.5)
#   MMI 3G:   CAR + SETUP (hold ~5s)
#   RNS-850:  CAR + SETUP (hold ~5s)
#
# Part of MMI-Toolkit: github.com/dspl1236/MMI-Toolkit
# ============================================================

SDPATH="${1:-${0%/*}}"

# Source platform.sh for QNX compatibility shims
if [ -f "${SDPATH}/scripts/common/platform.sh" ]; then
    . "${SDPATH}/scripts/common/platform.sh"
elif [ -f "/mnt/efs-system/scripts/common/platform.sh" ]; then
    . "/mnt/efs-system/scripts/common/platform.sh"
fi

LOG="${SDPATH}/var/gem_enable.log"
mkdir -p "${SDPATH}/var" 2>/dev/null

{
echo "============================================"
echo " MMI-Toolkit GEM Activator"
echo " $(date 2>/dev/null)"
echo " Train: $(cat /dev/shmem/sw_trainname.txt 2>/dev/null)"
echo "============================================"
echo ""

# Ensure /HBpersistence is writable
if [ ! -d /HBpersistence ]; then
    echo "[ERROR] /HBpersistence not found"
    exit 1
fi
mount -uw /HBpersistence 2>/dev/null

# === THE KEY: Create DBGModeActive ===
if [ -f /HBpersistence/DBGModeActive ]; then
    echo "[OK] /HBpersistence/DBGModeActive already exists"
    echo "     GEM is already enabled"
else
    touch /HBpersistence/DBGModeActive
    if [ -f /HBpersistence/DBGModeActive ]; then
        echo "[OK] Created /HBpersistence/DBGModeActive"
        echo "     GEM ENABLED — reboot MMI to activate"
    else
        echo "[ERROR] Failed to create DBGModeActive"
        exit 1
    fi
fi

# Also ensure engdefs directory exists for custom screens
EFSDIR="/mnt/efs-system"
if [ -d "$EFSDIR" ]; then
    mount -uw "$EFSDIR" 2>/dev/null
    mkdir -p "${EFSDIR}/engdefs" 2>/dev/null
    echo "[OK] engdefs/ directory ready"
    
    # Copy any ESD screens from SD card
    if [ -d "${SDPATH}/engdefs" ]; then
        for esd in ${SDPATH}/engdefs/*.esd; do
            [ -f "$esd" ] || continue
            cp "$esd" "${EFSDIR}/engdefs/" 2>/dev/null
            echo "[INST] $(basename $esd)"
        done
    fi
    sync
    mount -ur "$EFSDIR" 2>/dev/null
fi

# Backup activation state to SD
echo ""
echo "--- Activation State ---"
ls -la /HBpersistence/DBGModeActive 2>/dev/null
ls -la /HBpersistence/PagSWAct* 2>/dev/null

echo ""
echo "============================================"
echo " GEM marker set. REBOOT the MMI:"
echo " hold MENU + rotary knob + top-right softkey"
echo " Then open GEM (hold 5 sec): CAR + BACK"
echo " (A6/A7/A8), CAR + MENU (A4/A5/Q5 3G+)"
echo " or CAR + SETUP (3G, RNS-850)."
echo " Menu still closed (some Audis): set 5F"
echo " adaptation channel 6 = 1 with VCDS/ODIS."
echo "============================================"
} > "$LOG" 2>&1

# Also output to console
cat "$LOG"

# Tell the user what to do next. Under the card's status screen (run.sh sets
# FORGE_PROGRESS and FORGE_NOTE) the note goes on its DONE screen; on its own,
# showScreen shows the GEM enabled picture (lib/basic/'s half-size copy on a
# 3G Basic, whose screen shows only the top-left 400x240: issue #59).
GEM_PNG="${SDPATH}/lib/gem_enabled.png"
if [ "${MMI_VARIANT:-}" = MMI3G_BASIC ] && [ -f "${SDPATH}/lib/basic/gem_enabled.png" ]; then
    GEM_PNG="${SDPATH}/lib/basic/gem_enabled.png"
fi
if [ -n "${FORGE_PROGRESS:-}" ]; then
    echo "GEM: restart, then CAR+BACK/MENU/SETUP" > "${FORGE_NOTE:-/dev/null}" 2>/dev/null
elif [ -x "${SDPATH}/bin/showScreen" ] && [ -f "${GEM_PNG}" ]; then
    "${SDPATH}/bin/showScreen" "${GEM_PNG}" 2>/dev/null &
fi
