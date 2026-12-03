#!/bin/ksh
# ============================================================
# MMI3G-Toolkit — Component Protection PROBE (read-only)
# Part of MMI3G-Toolkit: github.com/dspl1236/MMI3G-Toolkit
# ============================================================
#
# Reads and reports the unit's Component-Protection state. This module is
# READ-ONLY: it mounts nothing read-write, writes NOTHING to the unit, and
# never touches the gateway or any CP credential. Its only output is a
# "send-back" bundle written to the SD card (var/cp-probe-*.log).
#
# What it reports:
#   * LOCK VERDICT  — from the latest "CM Report" in the security log:
#                     Vin St 0 = VIN/pairing mismatch (LOCKED), 1 = matched (OK).
#   * exception-list status + the current /mnt/efs-extended/ExceptionList.txt
#   * FSC / VIN-binding presence and log hints
#   * any FAZIT the unit has logged about itself
#   * a best-effort read-only TCP-1501 cross-check (manual eng-menu fallback)
#
# No guard files, no modes — insert, wait, remove, read the card. Safe anywhere.
# ============================================================

SDPATH="${1:-.}"
export SDPATH

for _p in "${SDPATH}/scripts/common/platform.sh" /scripts/common/platform.sh; do
    if [ -f "$_p" ]; then
        . "$_p"
        break
    fi
done

EFSX="/mnt/efs-extended"
LIST="${EFSX}/ExceptionList.txt"
SECLOG="/HBpersistence/FSC/Logs/Security_Exceptions.log"

mkdir -p "${SDPATH}/var" 2>/dev/null
if command -v mmi_logstamp >/dev/null 2>&1; then
    STAMP="$(mmi_logstamp)"
else
    STAMP="$(date +%Y%m%d-%H%M%S 2>/dev/null)"
fi
[ -n "${STAMP}" ] || STAMP="run"
LOG="${SDPATH}/var/cp-probe-${STAMP}.log"

if command -v mmi_show_screen >/dev/null 2>&1; then
    mmi_show_screen running.png
fi
if command -v mmi_arm_completion >/dev/null 2>&1; then
    mmi_arm_completion done.png
fi

read_log_lines() {
    grep -a "$1" "${SECLOG}" 2>/dev/null \
        || grep "$1" "${SECLOG}" 2>/dev/null \
        || sed -n "/$1/p" "${SECLOG}" 2>/dev/null
}

CM_EL=""; CM_VIN=""; CM_STATE=""
parse_cm() {
    CM_EL="$(echo "$1"    | sed -n 's/.*EL St\. *\([0-9][0-9]*\).*/\1/p')"
    CM_VIN="$(echo "$1"   | sed -n 's/.*Vin St\. *\([0-9][0-9]*\).*/\1/p')"
    CM_STATE="$(echo "$1" | sed -n 's/.*State *\([0-9][0-9]*\).*/\1/p')"
}
cm_verdict() {
    case "${CM_VIN}" in
        0)  echo "LOCKED  (Vin St 0 = VIN/pairing mismatch)" ;;
        1)  echo "PAIRED/OK  (Vin St 1 = VIN matched)" ;;
        "") echo "UNKNOWN  (no CM Report in the log yet)" ;;
        *)  echo "Vin St ${CM_VIN} (nonstandard)" ;;
    esac
}
probe_fsc_vin() {
    echo "=== FSC / VIN binding ==="
    if [ -d /HBpersistence/FSC ]; then
        echo "FSC dir:"; ls /HBpersistence/FSC 2>/dev/null
    else
        echo "(no /HBpersistence/FSC)"
    fi
    for _f in /HBpersistence/FSC/FSC_public_signiert.bin \
              /mnt/efs-persist/Keys/FSCKey/FSC_public_signiert.bin \
              /HBpersistence/FSC/AudiFSC.txt; do
        [ -f "$_f" ] && echo "present: $_f"
    done
    if [ -f "${SECLOG}" ]; then
        echo "VIN-propagation log hints:"
        read_log_lines 'VIN' | tail -3
    fi
}
probe_1501() {
    echo "=== TCP-1501 live diagnostics (read-only, best-effort) ==="
    _out=""
    if command -v mmi_run_bounded >/dev/null 2>&1; then
        _out="$(mmi_run_bounded 8 ksh -c '
            exec 3<>/dev/tcp/127.0.0.1/1501 2>/dev/null || exit 1
            print -u3 "getvalue,13,infoSW"
            IFS= read -r _r <&3 2>/dev/null; echo "infoSW: $_r"
            print -u3 "loadfile,/HBpersistence/FSC/AudiFSC.txt"
            IFS= read -r _r <&3 2>/dev/null; echo "AudiFSC: $_r"
            exec 3<&- 2>/dev/null
        ' 2>/dev/null)"
    fi
    if [ -n "${_out}" ]; then
        echo "${_out}"
    else
        echo "(not reachable from the card shell — no raw-socket support)."
        echo "Manual cross-check: engineering-menu DSI recorder, or port 1501:"
        echo "    getvalue,13,infoSW     (DSI checksum / VIN-binding state)"
        echo "    loadfile,/HBpersistence/FSC/AudiFSC.txt"
    fi
}

{
echo "============================================"
echo " MMI3G-Toolkit — CP probe (read-only)"
echo " ${STAMP}"
echo " Variant: ${MMI_VARIANT:-?}  ID: ${MMI_VARIANT_ID:-?}  Train: ${MMI_TRAIN:-?}"
echo "============================================"
echo ""
echo "This module is READ-ONLY: it mounts nothing read-write, writes nothing to"
echo "the unit, and never touches the gateway or any CP credential."
echo ""
echo "######## SEND THIS BACK — cp-probe bundle ########"
echo ""

echo "=== LOCK STATE (the key question) ==="
CM_NOW=""
if [ -f "${SECLOG}" ]; then
    CM_NOW="$(read_log_lines 'CM Report' | tail -1)"
fi
if [ -n "${CM_NOW}" ]; then
    echo "latest CM Report: ${CM_NOW}"
    parse_cm "${CM_NOW}"
    echo "  EL St.  = ${CM_EL:-?}   (exception-list status)"
    echo "  Vin St. = ${CM_VIN:-?}   (1 = VIN matched, 0 = mismatch/LOCKED)"
    echo "  State   = ${CM_STATE:-?}   (20 / 0x14 = fully operational)"
    echo "VERDICT: $(cm_verdict)"
else
    echo "(no CM Report in the security log yet — it is written when the CP eval"
    echo " runs with an exception list active)"
fi
echo ""

probe_fsc_vin
echo ""

echo "=== current ${LIST} (read-only) ==="
if [ -f "${LIST}" ]; then
    cat "${LIST}"
else
    echo "(absent — no exception list on this unit)"
fi
echo ""

LOG_FAZIT=""
if [ -f "${SECLOG}" ]; then
    LOG_FAZIT="$(read_log_lines 'Fazit String' | sed -n 's/.*Fazit String \([^ ,]*\).*/\1/p' | tail -1)"
fi
if [ -n "${LOG_FAZIT}" ]; then
    echo "=== unit FAZIT (from security log) ==="
    echo "${LOG_FAZIT}"
    echo ""
fi

probe_1501
echo ""
echo "############################################################"
echo "RESULT=probe"
echo "Read-only — nothing on the unit was changed."
echo ""
echo "Full log: ${LOG}"
echo "============================================"
} > "${LOG}" 2>&1

echo "cp-probe: read-only — see var/${LOG##*/}"
echo "cp-probe done" >> "${SDPATH}/mmi_ran.txt" 2>/dev/null
exit 0
