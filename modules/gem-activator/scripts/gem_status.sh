#!/bin/ksh
# GEM Status — Check if engineering menu is enabled
# Part of MMI-Toolkit: github.com/dspl1236/MMI-Toolkit

SDPATH="${1:-${0%/*}}"
LOG="${SDPATH}/var/gem_status.log"
mkdir -p "${SDPATH}/var" 2>/dev/null

{
echo "============================================"
echo " MMI-Toolkit GEM Status"
echo " $(date 2>/dev/null)"
echo " Train: $(cat /dev/shmem/sw_trainname.txt 2>/dev/null)"
echo "============================================"
echo ""

# Check DBGModeActive, the start-up marker. On the PCM 3.1 it opens the menu;
# on an Audi the menu can also need 5F adaptation channel 6 (issue #55), which
# this script cannot read, so it reports the marker only.
if [ -f /HBpersistence/DBGModeActive ]; then
    echo "[GEM] marker present: /HBpersistence/DBGModeActive"
    ls -la /HBpersistence/DBGModeActive
    echo "      (menu still closed after a restart? set 5F adaptation channel 6 = 1)"
else
    echo "[GEM] marker absent: /HBpersistence/DBGModeActive not found"
fi
echo ""

# Check engdefs
if [ -d /mnt/efs-system/engdefs ]; then
    COUNT=0
    for e in /mnt/efs-system/engdefs/*.esd; do [ -f "$e" ] && COUNT=$((COUNT + 1)); done
    echo "[ESD] engdefs/ exists — ${COUNT} screen files"
else
    echo "[ESD] engdefs/ not found"
fi

# Check AppDevelopment.jar
for j in /mnt/efs-system/lsd/AppDevelopment.jar /mnt/efs-system/lsd/development/AppDevelopment.jar; do
    [ -f "$j" ] && echo "[JAR] $(ls -la $j)"
done

# Check PagSWAct (Porsche activation — informational)
[ -f /HBpersistence/PagSWAct.002 ] && echo "[ACT] PagSWAct.002 present (Porsche activation file)"

echo ""
echo "============================================"
} > "$LOG" 2>&1
cat "$LOG"
