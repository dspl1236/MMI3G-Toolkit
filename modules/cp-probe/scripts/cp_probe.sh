#!/bin/ksh
# ============================================================
# MMI3G-Toolkit — Component Protection PROBE (read-only)
# Part of MMI3G-Toolkit: github.com/dspl1236/MMI3G-Toolkit
# ============================================================
#
# Reports the unit's Component-Protection (Komponentenschutz) state. This
# module is strictly READ-ONLY: it mounts nothing read-write, writes NOTHING
# to the unit, and never touches the gateway or any CP credential. Its only
# output is a "send-back" bundle written to the SD card (var/cp-probe-*.log).
#
# WHY THIS IS AN EVIDENCE BUNDLE, NOT A ONE-LINE VERDICT
# ------------------------------------------------------
# The "CM Report" line (Pr.Md / EL St. / Vin St. / State) records the unit's
# LAST Component-Protection evaluation. On a healthy, paired unit it reads
# "EL St. 1, Vin St. 1, State 20" (0x14 = operational) -- that is the normal
# baseline, NOT a sign that an exception list is present. The catch: a unit
# that no longer boots cleanly keeps that last-good line from a PRIOR pairing
# (often with a frozen clock), so "Vin St. 1" there does NOT prove the unit
# is paired now. A CP-locked replacement can show the exact same line as a
# working unit -- so the line alone cannot tell locked from paired.
#
# This probe therefore does not trust that line alone. It also collects the
# LIVE lock evidence -- FSC validation markers, CP/SVM diagnostic history,
# and the raw security log -- and gives a cautious verdict. The ultimate
# ground truth is the operator: if the unit is not fully working (no display,
# missing functions) while the CM Report looks "paired", that line is stale
# and the unit is CP-locked.
#
# No guard files, no modes -- insert, wait, remove, read the card. Safe anywhere.
# ============================================================

SDPATH="${1:-.}"
export SDPATH

for _p in "${SDPATH}/scripts/common/platform.sh" /scripts/common/platform.sh; do
    if [ -f "$_p" ]; then
        . "$_p"
        break
    fi
done

FSCDIR="/HBpersistence/FSC"
SECLOG="${FSCDIR}/Logs/Security_Exceptions.log"
ILLEGAL="${FSCDIR}/illegal"
EFSX="/mnt/efs-extended"
LIST="${EFSX}/ExceptionList.txt"
DTCDIR="/HBpersistence/SWDL/history/DTCs"
INVALIDAPP="/HBpersistence/SWDL/history/InvalidApp"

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

# ---- helpers (all read-only) -------------------------------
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
cm_date() {
    echo "$1" | sed -n 's/.*\([0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]_[0-9][0-9]:[0-9][0-9]\).*/\1/p'
}

# ls detail with graceful fallback if the unit's ls lacks -l
ls_detail() { ls -l "$1" 2>/dev/null || ls "$1" 2>/dev/null; }

# lock-evidence accumulator
EV_LIST=""
add_ev() { EV_LIST="${EV_LIST}  - $1
"; }

# classify a path; echo a human line; set EV when a non-empty marker is found
report_marker() {   # $1 = path, $2 = 1 to count non-empty as lock evidence
    if [ -d "$1" ]; then
        echo "present (dir): $1"
        ls "$1" 2>/dev/null | sed 's/^/     /'
    elif [ -e "$1" ]; then
        if [ -s "$1" ]; then
            echo "present, NON-EMPTY: $1"
            [ "$2" = "1" ] && add_ev "${1} present and non-empty"
        else
            echo "present, empty: $1"
        fi
    else
        echo "(absent): $1"
    fi
}

{
echo "============================================"
echo " MMI3G-Toolkit -- CP probe (read-only evidence bundle)"
echo " ${STAMP}"
echo " Variant: ${MMI_VARIANT:-?}  ID: ${MMI_VARIANT_ID:-?}  Train: ${MMI_TRAIN:-?}"
echo "============================================"
echo ""
echo "READ-ONLY: mounts nothing read-write, writes nothing to the unit, and"
echo "never touches the gateway or any CP credential."
echo ""
echo "CP enforcement on this train: SPHComponentProtection / DSIComponent-"
echo "Protection (Komponentenschutz) is built into every MMI 3G+/RNS-850"
echo "firmware. The questions are (1) is it tripped, and if the log looks"
echo "clean, (2) is that log current or stale."
echo ""
echo "######## SEND THIS BACK -- cp-probe bundle ########"
echo ""

# ---- 1. CM Report (last CP evaluation -- CAN BE STALE) -----
echo "=== 1. CM Report  (last CP evaluation -- CAN BE STALE) ==="
CM_FIRST=""; CM_NOW=""
if [ -f "${SECLOG}" ]; then
    CM_FIRST="$(read_log_lines 'CM Report' | head -1)"
    CM_NOW="$(read_log_lines 'CM Report' | tail -1)"
fi
if [ -n "${CM_NOW}" ]; then
    parse_cm "${CM_NOW}"
    echo "last logged  : ${CM_NOW}"
    echo "first logged : ${CM_FIRST}"
    echo "  EL St.  = ${CM_EL:-?}   (1 = normal baseline, NOT 'exception list active')"
    echo "  Vin St. = ${CM_VIN:-?}   (1 = VIN matched at that eval, 0 = mismatch)"
    echo "  State   = ${CM_STATE:-?}   (20 / 0x14 = operational)"
    echo "  stamp   = $(cm_date "${CM_NOW}")   (years-old / frozen => the line is stale)"
    echo ""
    echo "recent CM Report trail (newest last):"
    read_log_lines 'CM Report' | tail -8
else
    echo "(no CM Report in the security log -- the unit may never have completed"
    echo " a CP evaluation on this install, which is itself consistent with a lock)"
fi
echo ""

# ---- 2. LIVE lock evidence (the parts that don't go stale) -
echo "=== 2. LIVE lock evidence  (does not go stale) ==="
echo ""
echo "-- FSC validation markers (${ILLEGAL}/) --"
echo "   a NON-EMPTY content/signature/format/size marker = FSC/CP validation FAILED"
for _m in content signature format size; do
    report_marker "${ILLEGAL}/${_m}" 1
done
echo ""
echo "-- CP / SVM diagnostic history --"
for _d in "${DTCDIR}/DigitalRights" "${DTCDIR}/SVM" "${INVALIDAPP}"; do
    report_marker "${_d}" 1
done
echo ""
echo "-- enforcement / mismatch lines in the security log --"
_locklines=""
for _w in lockDisplay FacilityLock lockTEF; do
    _l="$(read_log_lines "${_w}")"
    if [ -n "${_l}" ]; then
        echo "[${_w}]"; echo "${_l}" | tail -4
        add_ev "security log contains '${_w}' lines"
        _locklines="y"
    fi
done
_vin0="$(read_log_lines 'Vin St. 0')"
if [ -n "${_vin0}" ]; then
    echo "[Vin St. 0 -- recorded VIN mismatch]"; echo "${_vin0}" | tail -4
    add_ev "security log has a 'Vin St. 0' (recorded VIN mismatch)"
    _locklines="y"
fi
[ -n "${_locklines}" ] || echo "(no explicit lockDisplay / FacilityLock / Vin St. 0 lines found)"
# newest CM Report anomalies also count as evidence
case "${CM_VIN}" in 0) add_ev "newest CM Report shows Vin St. 0" ;; esac
case "${CM_STATE}" in ""|20) : ;; *) add_ev "newest CM Report State ${CM_STATE} (not 20 / operational)" ;; esac
echo ""

# ---- 3. FSC / VIN binding ----------------------------------
echo "=== 3. FSC / VIN binding ==="
if [ -d "${FSCDIR}" ]; then
    echo "FSC dir:"; ls "${FSCDIR}" 2>/dev/null | sed 's/^/     /'
else
    echo "(no ${FSCDIR})"
fi
for _f in "${FSCDIR}/FSC_public_signiert.bin" \
          /mnt/efs-persist/Keys/FSCKey/FSC_public_signiert.bin \
          "${FSCDIR}/AudiFSC.txt"; do
    [ -f "$_f" ] && echo "present: $_f"
done
echo "VIN-propagation log hints:"
read_log_lines 'VIN' | tail -3
echo ""

# ---- 4. exception (exemption) list -------------------------
echo "=== 4. ${LIST}  (exemption list, read-only) ==="
if [ -f "${LIST}" ]; then
    cat "${LIST}"
else
    echo "(absent -- no exception list on this unit)"
fi
echo ""

# ---- 5. unit FAZIT (self-logged) ---------------------------
LOG_FAZIT=""
if [ -f "${SECLOG}" ]; then
    LOG_FAZIT="$(read_log_lines 'Fazit String' | sed -n 's/.*Fazit String \([^ ,]*\).*/\1/p' | tail -1)"
fi
echo "=== 5. unit FAZIT (self-logged) ==="
if [ -n "${LOG_FAZIT}" ]; then
    echo "${LOG_FAZIT}"
else
    echo "(none self-logged)"
fi
echo ""

# ---- 6. persistence inventory (names only, NO contents) ----
echo "=== 6. persistence inventory (names/sizes only -- no values dumped) ==="
echo "-- /HBpersistence/FSC --"
ls_detail "${FSCDIR}" | sed 's/^/     /'
echo "-- /HBpersistence/FSC/Logs --"
ls_detail "${FSCDIR}/Logs" | sed 's/^/     /'
echo "-- ${DTCDIR} --"
ls_detail "${DTCDIR}" | sed 's/^/     /'
echo ""

# ---- 7. TCP-1501 best-effort (read-only) -------------------
echo "=== 7. TCP-1501 live diagnostics (read-only, best-effort) ==="
_out=""
if command -v mmi_run_bounded >/dev/null 2>&1; then
    _out="$(mmi_run_bounded 8 ksh -c '
        exec 3<>/dev/tcp/127.0.0.1/1501 2>/dev/null || exit 1
        print -u3 "getvalue,13,infoSW"
        IFS= read -r _r <&3 2>/dev/null; echo "infoSW: $_r"
        exec 3<&- 2>/dev/null
    ' 2>/dev/null)"
fi
if [ -n "${_out}" ]; then
    echo "${_out}"
else
    echo "(not reachable from the card shell -- no raw-socket support)."
    echo "Manual cross-check from the engineering menu / port 1501:"
    echo "    getvalue,13,infoSW     (DSI checksum / VIN-binding state)"
fi
echo ""

# ---- VERDICT -----------------------------------------------
echo "############################################################"
echo "=== VERDICT ==="
if [ -n "${EV_LIST}" ]; then
    echo "LOCKED / CP TRIPPED -- live lock evidence found:"
    printf "%s" "${EV_LIST}"
elif [ -n "${CM_NOW}" ] && [ "${CM_VIN}" = "1" ] && [ "${CM_STATE}" = "20" ]; then
    echo "CM Report shows the paired baseline (Vin St. 1, State 20) and no live"
    echo "lock marker was found in the files above. BUT that line can be stale."
    echo ""
    echo "  >> GROUND-TRUTH CHECK: is the unit actually working right now"
    echo "     (display on, radio / nav / menus available)?"
    echo "       - YES, fully working      => genuinely PAIRED / OK."
    echo "       - NO, dead / limp screen  => the CM Report line is STALE (left"
    echo "         over from a prior pairing); the unit is CP-LOCKED. Send this"
    echo "         whole bundle -- the inventory above is how we locate the marker."
else
    echo "INDETERMINATE -- no clean paired baseline and no explicit lock marker."
    echo "Send the whole bundle; the inventory above is what we compare."
fi
echo ""
echo "RESULT=probe"
echo "Read-only -- nothing on the unit was changed."
echo "Full log: ${LOG}"
echo "============================================"
} > "${LOG}" 2>&1

echo "cp-probe: read-only evidence bundle -- see var/${LOG##*/}"
echo "cp-probe done" >> "${SDPATH}/mmi_ran.txt" 2>/dev/null
exit 0
