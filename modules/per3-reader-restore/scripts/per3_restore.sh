#!/bin/ksh
# ============================================================
# per3-reader restore
# ============================================================
# Takes per3-reader out of the DSITracer.jar slot and puts Harman's tracer
# back, from (first that exists):
#   1. /mnt/efs-system/lsd/DSITracer.jar.bak   (per3_install.sh renamed it)
#   2. a card copy var/backup/DSITracer.jar, on this card or on the card in
#      either SD slot (per3_install.sh made one on the card it ran from);
#      Harman's K0942_3 tracer is preferred over any other copy
#   3. none: the slot is emptied (lsd.sh then leaves DSITracer.jar off the
#      bootclasspath)
# and checks the result with cksum. Runs from an autorun card (the
# per3-reader-restore module): it needs neither the HMI nor a shell.
# Log: <card>/var/per3-restore-<time>.log. Exit 0 only if it worked.
# ============================================================

SDPATH="${1:-${0%/*}}"
if [ -f "${SDPATH}/scripts/common/platform.sh" ]; then
    . "${SDPATH}/scripts/common/platform.sh"
fi
EFSDIR="/mnt/efs-system"
LSDDIR="${EFSDIR}/lsd"
TARGET="${LSDDIR}/DSITracer.jar"
# Harman's DSITracer.jar of K0942_3 (md5 588adf1b390057106898d7014dc61cff)
HARMAN_CKSUM="3265465785 598809"

STAMP="$(date +%Y%m%d-%H%M%S 2>/dev/null)"
command -v mmi_logstamp >/dev/null 2>&1 && STAMP="$(mmi_logstamp)"
mkdir -p "${SDPATH}/var" 2>/dev/null
LOGFILE="${SDPATH}/var/per3-restore-${STAMP}.log"
echo "per3_restore.sh: log in ${LOGFILE}"
exec > "${LOGFILE}" 2>&1

echo "============================================"
echo " per3-reader restore"
echo " $(date)"
echo "============================================"
echo ""

# sum_of FILE: "<cksum> <bytes>" of FILE, empty if it cannot be read
sum_of() {
    set -- $(cksum "$1" 2>/dev/null)
    [ -n "$2" ] && echo "$1 $2"
}

# --- A card copy, in case the .bak is gone: Harman's first, else any ---
SD_BACKUP=""
for _c in "${SDPATH}/var/backup/DSITracer.jar" \
          /mnt/sdcard10t12/var/backup/DSITracer.jar \
          /mnt/sdcard20t12/var/backup/DSITracer.jar; do
    [ -f "$_c" ] || continue
    if [ "$(sum_of "$_c")" = "${HARMAN_CKSUM}" ]; then
        SD_BACKUP="$_c"
        break
    fi
    [ -z "${SD_BACKUP}" ] && SD_BACKUP="$_c"
done

# --- Reclaim interlock (see research/F3S_FORMAT.md) ---
touch /tmp/disableReclaim
trap '_rc=$?; rm -f /tmp/disableReclaim 2>/dev/null; mount -ur '"${EFSDIR}"' 2>/dev/null; exit $_rc' EXIT INT TERM

mount -uw ${EFSDIR}
if [ $? -ne 0 ]; then
    echo "[ERROR] Failed to remount ${EFSDIR} rw"
    exit 1
fi
echo "[OK]    ${EFSDIR} remounted rw"

RESULT=0
if [ -f "${TARGET}.bak" ]; then
    echo "[ACTI]  Restoring the original DSITracer.jar from ${TARGET}.bak"
    if mv "${TARGET}.bak" "${TARGET}"; then
        chmod 0644 "${TARGET}"
        echo "[OK]    Renamed back"
    else
        echo "[ERROR] mv ${TARGET}.bak ${TARGET} failed"
        RESULT=1
    fi
elif [ -n "${SD_BACKUP}" ]; then
    WANT="$(sum_of "${SD_BACKUP}")"
    echo "[ACTI]  No .bak on flash: restoring from ${SD_BACKUP} (cksum ${WANT})"
    rm -f "${TARGET}"
    if cp "${SD_BACKUP}" "${TARGET}" && [ "$(sum_of "${TARGET}")" = "${WANT}" ]; then
        chmod 0644 "${TARGET}"
        echo "[OK]    Copied from the card"
    else
        # A broken jar first on the bootclasspath is worse than none.
        echo "[ERROR] copy from the card failed or differs: slot left empty"
        rm -f "${TARGET}"
        RESULT=1
    fi
elif [ -f "${TARGET}" ]; then
    echo "[WARN]  No backup on flash or on a card: removing per3-reader from the slot"
    echo "[WARN]  (DSITracer.jar will be absent; Harman's copy is in the K0942_3 update set)"
    rm -f "${TARGET}"
else
    echo "[INFO]  Nothing to remove: the DSITracer slot is already empty"
fi

# --- Check the result ---
if [ -f "${TARGET}" ]; then
    GOT="$(sum_of "${TARGET}")"
    if [ "${GOT}" = "${HARMAN_CKSUM}" ]; then
        echo "[OK]    Harman's DSITracer.jar is back in place (cksum ${GOT})"
    else
        echo "[WARN]  ${TARGET} cksum ${GOT} is not Harman's K0942_3 tracer"
    fi
else
    echo "[INFO]  ${TARGET} is absent"
fi

sync
mount -ur ${EFSDIR} 2>/dev/null
rm -f /tmp/disableReclaim

echo ""
if [ ${RESULT} -eq 0 ]; then
    echo "per3-reader removed. Reboot the MMI to take effect:"
    echo "   Hold MENU + rotary knob + upper-right soft key"
else
    echo "per3-reader restore FAILED: see the lines above"
fi
exit ${RESULT}
