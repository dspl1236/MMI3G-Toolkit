#!/bin/ksh
# ============================================================
# Coding Context Dump
# Writes a context report to the SD card: MMI identification,
# installed coding screens, and instructions for reading actual
# adaptation values.
# ============================================================
#
# WHY THIS DOES NOT DUMP ADAPTATION VALUES:
#
# The per3 / keyValue namespace where adaptation values live
# (car-device list 0x00100000-0x0010003F, CAN-assignment
# 0x00140000-0x001400FF, etc.) is only readable through the
# DSI persistence API. That API is Java-only and IPC-based —
# a shell script on the MMI cannot call it.
#
# The long-coding module's GEM SCREENS (CodingMain.esd,
# CodingCarConfig.esd, CodingBusRouting.esd) do work, because
# they render inside the J9 Java VM which speaks DSI natively.
# Open them from the GEM after activating this module.
#
# This script instead captures the context around a coding
# session: identifier info, what screens are installed, and
# whether the vehicle has been modified (unblocker patch,
# engineering menu status).
#
# ============================================================

# --- platform.sh (shared variant detection + getTime helper) ---
# Defines MMI_VARIANT / MMI_VARIANT_ID / MMI_TRAIN and mmi_logstamp().
# Must be sourced before any code that calls mmi_logstamp.
_SDPATH_GUESS="${SDPATH:-${0%/*}}"
if [ -f "${_SDPATH_GUESS}/scripts/common/platform.sh" ]; then
    . "${_SDPATH_GUESS}/scripts/common/platform.sh"
elif [ -f "/mnt/efs-system/scripts/common/platform.sh" ]; then
    . "/mnt/efs-system/scripts/common/platform.sh"
else
    # Inline minimal fallback (DrGER2 review corrections applied)
    MMI_VARIANT="UNKNOWN"; MMI_VARIANT_ID=""
    for _f in /etc/pci-3g_*.cfg; do
        [ -f "$_f" ] || continue
        MMI_VARIANT_ID="${_f#/etc/pci-3g_}"; MMI_VARIANT_ID="${MMI_VARIANT_ID%.cfg}"
        case "$MMI_VARIANT_ID" in
            9302|9304) MMI_VARIANT="MMI3G_BASIC" ;;
            9308) MMI_VARIANT="MMI3G_HIGH" ;;
            9411|9436|9478) MMI_VARIANT="MMI3GP" ;;
        esac
        break
    done
    MMI_TRAIN="$(cat /dev/shmem/sw_trainname.txt 2>/dev/null)"
    [ -z "$MMI_TRAIN" ] && MMI_TRAIN="$(sloginfo -m 10000 -s 5 2>/dev/null | while IFS= read -r _l; do
        case "$_l" in (*'+++ Train '*) echo "${_l##*'+++ Train '}"; break ;; esac; done)"
    [ -z "$MMI_TRAIN" ] && MMI_TRAIN="n/a"
    if [ "$MMI_VARIANT" = "MMI3GP" ] && echo "$MMI_TRAIN" | grep -q "_VW_"; then
        MMI_VARIANT="RNS850"
    fi
    mmi_logstamp() {
        if command -v getTime >/dev/null 2>&1; then
            _T="$(getTime 2>/dev/null)"
            [ -n "$_T" ] && { date -r "$_T" +%Y%m%d-%H%M%S 2>/dev/null || echo "epoch-$_T"; return 0; }
        fi
        date +%Y%m%d-%H%M%S 2>/dev/null
    }
    mmi_getTime() {
        if command -v getTime >/dev/null 2>&1; then getTime 2>/dev/null; else date +%s 2>/dev/null; fi
    }
    # The card to save to: see mmi_report_card in platform.sh
    mmi_report_card() {
        for _c in "$@"; do [ -f "$_c/toolkit-card.txt" ] && { echo "$_c"; return 0; }; done
        [ "$MMI_VARIANT" = MMI3G_BASIC ] && return 1
        for _c in "$@"; do [ -d "$_c" ] && { echo "$_c"; return 0; }; done
        return 1
    }
fi
# --- end platform.sh source ---

# The card passed in, else the Toolkit card (mmi_report_card: never a 3G
# Basic's navigation card)
SDPATH="$1"
[ -n "$SDPATH" ] || SDPATH="$(mmi_report_card /fs/sda1 /fs/sda0 /fs/sd1 /fs/sd0)"
if [ -z "$SDPATH" ]; then
    echo "No Toolkit card found: insert the card you built and try again"
    exit 1
fi

TIMESTAMP=$(mmi_logstamp)
OUTDIR="${SDPATH}/var/coding"
OUTFILE="${OUTDIR}/coding-context-${TIMESTAMP}.txt"
mkdir -p ${OUTDIR} 2>/dev/null

{
echo "################################################################"
echo "#  MMI3G Long-Coding Context Report"
echo "#  Generated: $(date)"
echo "################################################################"
echo ""
echo "This report captures the context around a coding session."
echo "It does NOT contain the actual per3 adaptation values —"
echo "those are only readable through the GEM screens installed"
echo "by this module (they run in Java and can hit the DSI"
echo "persistence namespace directly)."
echo ""

# ---------- Identification ----------
echo "================================================================"
echo "  VEHICLE / MMI IDENTIFICATION"
echo "================================================================"

# platform.sh's identity, read without sed: a 3G Basic 9302 has none, and no
# sw_trainname.txt either, so platform.sh takes the train from sloginfo (#59).
printf "  %-32s %s\n" "Train name:" "${MMI_TRAIN:-n/a}"
printf "  %-32s %s\n" "MU software version:" "${MMI_SW_VERSION:-n/a}"

# The srv-starter variant tag, where the file has one (the 9302's has none).
MU_VARIANT=""
if [ -f /etc/mmi3g-srv-starter.cfg ]; then
    while IFS= read -r _l || [ -n "$_l" ]; do
        case "$_l" in
            *'<VariantName>'*) _l="${_l#*'<VariantName>'}"; MU_VARIANT="${_l%%'</VariantName>'*}"; break ;;
        esac
    done < /etc/mmi3g-srv-starter.cfg
fi
printf "  %-32s %s\n" "MU variant:" "${MU_VARIANT:-not set}"

HW_SAMPLE="$([ -f /etc/hwSample ] && cat /etc/hwSample 2>/dev/null)"
printf "  %-32s %s\n" "MU hwSample:" "${HW_SAMPLE:-n/a}"

echo ""

# ---------- Installed coding screens ----------
echo "================================================================"
echo "  INSTALLED LONG-CODING GEM SCREENS"
echo "================================================================"
COUNT=0
for f in /mnt/efs-system/engdefs/Coding*.esd; do
    if [ -f "$f" ]; then
        SIZE=$(ls -la "$f" | awk '{print $5}')
        printf "  %-50s %s bytes\n" "$(basename $f)" "$SIZE"
        COUNT=$((COUNT + 1))
    fi
done
if [ $COUNT -eq 0 ]; then
    echo "  No Coding*.esd screens found."
    echo "  Run coding_install.sh first to install them."
fi
echo ""

# ---------- Engineering menu state ----------
echo "================================================================"
echo "  GEM / ENGINEERING MENU STATE"
echo "================================================================"
if [ -d /mnt/efs-system/engdefs ]; then
    ESDCOUNT=$(ls /mnt/efs-system/engdefs/*.esd 2>/dev/null | wc -l)
    printf "  %-32s %s files\n" "engdefs/ screens total:" "$ESDCOUNT"
else
    echo "  engdefs/ not present — GEM infrastructure missing"
fi

if [ -f /mnt/efs-system/lsd/AppDevelopment.jar ]; then
    JARSIZE=$(ls -la /mnt/efs-system/lsd/AppDevelopment.jar | awk '{print $5}')
    printf "  %-32s %s bytes\n" "AppDevelopment.jar:" "$JARSIZE"
else
    echo "  AppDevelopment.jar NOT FOUND — GEM cannot render"
fi
echo ""

# ---------- Nav unblocker state ----------
echo "================================================================"
echo "  NAV UNBLOCKER STATE (affects what coding changes stick)"
echo "================================================================"
if grep -q 'acios_db.ini' /usr/bin/manage_cd.sh 2>/dev/null; then
    echo "  LVM unblocker patch:  PRESENT (manage_cd.sh method)"
elif [ -f /etc/mmelauncher.cfg ] && grep -q 'mme-becker.sh' /etc/mmelauncher.cfg 2>/dev/null; then
    echo "  LVM unblocker patch:  PRESENT (legacy Keldo/Vlasoff method)"
else
    echo "  LVM unblocker patch:  not present"
fi
echo ""

# ---------- Instructions ----------
echo "================================================================"
echo "  HOW TO READ AND CHANGE ADAPTATION VALUES"
echo "================================================================"
echo ""
echo "  1. READ current values:"
echo "       Open the GEM: CAR + BACK (3G+ in A6/A7/A8), CAR + MENU"
echo "       (3G+ in A4/A5/Q5) or CAR + SETUP (3G High, RNS-850)."
echo "       Navigate to /coding (the screens this module installs)."
echo "       Screens use DSI keyValue bindings so values are live."
echo ""
echo "  2. CHANGE values (safely):"
echo "       Use VCDS or ODIS — address 5F (Information Electr.),"
echo "       Adaptation (10). The channel number maps to the per3"
echo "       address: channel N is at 0x001000<N> for car-device"
echo "       or 0x0014<addr> for CAN-assignment (see"
echo "       research/PER3_ADDRESS_MAP.md)."
echo ""
echo "  3. CONFIRM changes:"
echo "       Re-run this script and re-open the coding GEM screens"
echo "       after rebooting the MMI."
echo ""

echo "################################################################"
echo "# Report written to: ${OUTFILE}"
echo "################################################################"

} > ${OUTFILE} 2>&1

echo "Coding context report written."
echo "Output: ${OUTFILE}"
echo ""
echo "For actual per3 adaptation values, open the coding screens"
echo "in the GEM (under /coding)."
sync
