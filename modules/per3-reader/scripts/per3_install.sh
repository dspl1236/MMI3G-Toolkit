#!/bin/ksh
# ============================================================
# per3-reader installer
# ============================================================
# Installs per3-reader.jar as /mnt/efs-system/lsd/DSITracer.jar.
#
# lsd.sh puts /lsd/DSITracer.jar first on J9's -Xbootclasspath. On the next
# boot, the LSD framework's ServiceDelegator loads the class
# de.audi.tghu.dsitrace.TraceConfigurator by name: ours, from this jar. When
# JDSI registers DSIPersistence, it registers Per3Reader as a DSI listener and
# starts a loop that answers read requests in <card>/per3req (per3_read.sh).
#
# The slot holds Harman's real tracer (K0942_3: 598,809 bytes, inert in
# production). It is kept twice before we touch it:
#   - on flash, renamed to DSITracer.jar.bak (a rename needs no free space;
#     efs-system has little), and
#   - on this card, as var/backup/DSITracer.jar.
# Both copies and the installed jar are checked with cksum; on a mismatch the
# install stops or rolls back.
#
# Undo: the per3-reader-restore card (per3_restore.sh). Build it and keep it
# ready BEFORE installing: it works without the HMI.
# Status: alpha, not yet tested on a car (emulator only).
# ============================================================

# --- platform.sh (shared variant detection + getTime helper) ---
_SDPATH_GUESS="${SDPATH:-${0%/*}}"
if [ -f "${_SDPATH_GUESS}/scripts/common/platform.sh" ]; then
    . "${_SDPATH_GUESS}/scripts/common/platform.sh"
elif [ -f "/mnt/efs-system/scripts/common/platform.sh" ]; then
    . "/mnt/efs-system/scripts/common/platform.sh"
else
    MMI_VARIANT="UNKNOWN"; MMI_VARIANT_ID=""
    for _f in /etc/pci-3g_*.cfg; do
        [ -f "$_f" ] || continue
        MMI_VARIANT_ID="$(echo "$_f" | sed -n 's,^/etc/pci-3g_\([0-9]*\)\.cfg$,\1,p')"
        case "$MMI_VARIANT_ID" in
            9304) MMI_VARIANT="MMI3G_BASIC" ;;
            9308) MMI_VARIANT="MMI3G_HIGH" ;;
            9411|9436|9478) MMI_VARIANT="MMI3GP" ;;
        esac
        break
    done
    MMI_TRAIN="$(cat /dev/shmem/sw_trainname.txt 2>/dev/null)"
    [ -z "$MMI_TRAIN" ] && MMI_TRAIN="$(sloginfo -m 10000 -s 5 2>/dev/null | sed -n 's/^.* +++ Train //p' | sed -n 1p)"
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
fi
# --- end platform.sh source ---

SDPATH="${1:-${0%/*}}"
EFSDIR="/mnt/efs-system"
LSDDIR="${EFSDIR}/lsd"
TARGET="${LSDDIR}/DSITracer.jar"
SOURCE_JAR=""
# Harman's DSITracer.jar of K0942_3 (md5 588adf1b390057106898d7014dc61cff)
HARMAN_CKSUM="3265465785 598809"
BACKUP_DIR="${SDPATH}/var/backup"
SD_BACKUP="${BACKUP_DIR}/DSITracer.jar"
STAMP="$(mmi_logstamp)"

LOGFILE="${SDPATH}/var/per3-install-${STAMP}.log"
mkdir -p "${LOGFILE%/*}" 2>/dev/null
exec > ${LOGFILE} 2>&1

echo "============================================"
echo " per3-reader Installer"
echo " $(date) [QNX date]"
echo " Variant: ${MMI_VARIANT}"
echo " Train:   ${MMI_TRAIN:-n/a}"
echo "============================================"
echo ""

# sum_of FILE: "<cksum> <bytes>" of FILE, empty if it cannot be read
sum_of() {
    set -- $(cksum "$1" 2>/dev/null)
    [ -n "$2" ] && echo "$1 $2"
}

# --- Locate source JAR ---
for candidate in \
    "${SDPATH}/modules/per3-reader/per3-reader.jar" \
    "${SDPATH}/per3-reader.jar" \
    "${SDPATH}/scripts/per3-reader.jar"; do
    if [ -f "$candidate" ]; then
        SOURCE_JAR="$candidate"
        break
    fi
done

if [ -z "$SOURCE_JAR" ]; then
    echo "[ERROR] per3-reader.jar not found on SD card"
    echo "[ERROR] Looked in:"
    echo "[ERROR]   ${SDPATH}/modules/per3-reader/"
    echo "[ERROR]   ${SDPATH}/"
    echo "[ERROR]   ${SDPATH}/scripts/"
    exit 1
fi

SRC_SUM="$(sum_of "$SOURCE_JAR")"
if [ -z "$SRC_SUM" ]; then
    echo "[ERROR] cksum of ${SOURCE_JAR} failed"
    exit 1
fi
echo "[INFO]  Source: ${SOURCE_JAR} (cksum ${SRC_SUM})"

# The bundle watches per3req on the cards in the two SD slots.
case "$SDPATH" in
    /mnt/sdcard10t12*|/mnt/sdcard20t12*|/fs/sd0*|/fs/sd1*) ;;
    *) echo "[WARN]  ${SDPATH} is not an SD slot: the bundle looks for per3req only on" \
            "/mnt/sdcard10t12 and /mnt/sdcard20t12 (and /tmp)" ;;
esac
echo ""

mkdir -p "${BACKUP_DIR}" 2>/dev/null
if [ ! -d "${BACKUP_DIR}" ]; then
    echo "[ERROR] cannot create ${BACKUP_DIR} on the card (read-only?)"
    exit 1
fi

# --- Reclaim interlock ---
# mmi3g-flashctl runs F3S garbage collection every 5 min; an erase cycle
# landing mid-write could corrupt the partition. Set the interlock flag BEFORE
# remounting rw, and trap so the flag is always removed on exit.
# See research/F3S_FORMAT.md for the full mechanism.
touch /tmp/disableReclaim
trap '_rc=$?; rm -f /tmp/disableReclaim 2>/dev/null; mount -ur '"${EFSDIR}"' 2>/dev/null; exit $_rc' EXIT INT TERM
echo "[OK]    /tmp/disableReclaim set (blocks mmi3g-flashctl reclaim)"

# --- Remount efs-system rw ---
mount -uw ${EFSDIR}
if [ $? -ne 0 ]; then
    echo "[ERROR] Failed to remount ${EFSDIR} rw"
    exit 1
fi
echo "[OK]    ${EFSDIR} remounted rw"
echo ""

# --- Backup: card copy first, then rename on flash ---
# sd_copy FILE SUM: copy FILE to the card (var/backup/DSITracer.jar, or a
# stamped name if that is taken) and check the copy against SUM.
sd_copy() {
    _dst="${SD_BACKUP}"
    [ -f "${_dst}" ] && _dst="${BACKUP_DIR}/DSITracer.jar.${STAMP}"
    if ! cp "$1" "${_dst}"; then
        echo "[ERROR] copy to ${_dst} failed"
        return 1
    fi
    if [ "$(sum_of "${_dst}")" != "$2" ]; then
        echo "[ERROR] ${_dst} differs from $1"
        return 1
    fi
    echo "[OK]    Card copy: ${_dst} (cksum $2)"
}

if [ -f "${TARGET}.bak" ]; then
    BAK_SUM="$(sum_of "${TARGET}.bak")"
    if [ "${BAK_SUM}" = "${HARMAN_CKSUM}" ]; then
        echo "[INFO]  ${TARGET}.bak is Harman's tracer: kept"
    else
        echo "[WARN]  ${TARGET}.bak (cksum ${BAK_SUM}) is not Harman's K0942_3 tracer: kept as it is"
    fi
    if [ ! -f "${SD_BACKUP}" ]; then
        sd_copy "${TARGET}.bak" "${BAK_SUM}" || echo "[WARN]  no card copy of ${TARGET}.bak"
    fi
elif [ -f "${TARGET}" ]; then
    ORIG_SUM="$(sum_of "${TARGET}")"
    if [ -z "${ORIG_SUM}" ]; then
        echo "[ERROR] cksum of ${TARGET} failed"
        exit 1
    fi
    if [ "${ORIG_SUM}" = "${SRC_SUM}" ]; then
        echo "[WARN]  ${TARGET} is already this per3-reader.jar and there is no .bak:"
        echo "[WARN]  the original is not on flash (look for a card copy in var/backup)"
    else
        if [ "${ORIG_SUM}" = "${HARMAN_CKSUM}" ]; then
            echo "[INFO]  ${TARGET} is Harman's K0942_3 tracer (cksum ${ORIG_SUM})"
        elif [ -f "${SDPATH}/per3-any-firmware" ]; then
            echo "[WARN]  ${TARGET} (cksum ${ORIG_SUM}) is not Harman's K0942_3 tracer:"
            echo "[WARN]  installing anyway because the card carries per3-any-firmware"
        else
            # The start-up hook was checked against K0942_3 only. On other
            # firmware the framework's hook interface may differ, and a
            # mismatch there is not caught: it could stop the HMI starting.
            echo "[ERROR] ${TARGET} (cksum ${ORIG_SUM}) is not Harman's K0942_3 tracer:"
            echo "[ERROR] this firmware is untested with per3-reader, so nothing was installed."
            echo "[ERROR] To try it anyway (restore card ready), put an empty file named"
            echo "[ERROR] per3-any-firmware on the card."
            exit 1
        fi
        sd_copy "${TARGET}" "${ORIG_SUM}" || exit 1
        if ! mv "${TARGET}" "${TARGET}.bak"; then
            echo "[ERROR] rename to ${TARGET}.bak failed: nothing installed"
            exit 1
        fi
        if [ "$(sum_of "${TARGET}.bak")" != "${ORIG_SUM}" ]; then
            echo "[ERROR] ${TARGET}.bak differs from the original after the rename"
            mv "${TARGET}.bak" "${TARGET}"
            exit 1
        fi
        echo "[OK]    Original saved as ${TARGET}.bak"
    fi
else
    echo "[INFO]  No DSITracer.jar in the slot: nothing to back up"
fi
echo ""

# --- Install the JAR ---
if ! cp "${SOURCE_JAR}" "${TARGET}" || [ "$(sum_of "${TARGET}")" != "${SRC_SUM}" ]; then
    echo "[ERROR] installed jar differs from the source: rolling back"
    rm -f "${TARGET}"
    if [ -f "${TARGET}.bak" ]; then
        mv "${TARGET}.bak" "${TARGET}" && echo "[OK]    ${TARGET} restored from .bak"
    fi
    exit 1
fi
chmod 0644 "${TARGET}"
echo "[OK]    Installed ${TARGET} (cksum ${SRC_SUM})"
echo ""

# --- Trigger directory on this card (the bundle and per3_read.sh look here) ---
mkdir -p "${SDPATH}/per3req" 2>/dev/null
echo "[OK]    Created ${SDPATH}/per3req/ (trigger directory)"
echo ""

sync
mount -ur ${EFSDIR} 2>/dev/null
# The trap will also remove /tmp/disableReclaim on exit, but do it
# here explicitly so the window is as short as possible.
rm -f /tmp/disableReclaim
echo "[OK]    /tmp/disableReclaim cleared (reclaim re-enabled)"

echo "============================================"
echo " per3-reader installed (alpha: not yet tested on a car)"
echo ""
echo " Next steps:"
echo "   1. Reboot the MMI (hold MENU + rotary knob + upper-right soft key)"
echo "   2. With this card in, after the HMI is up (about 2 minutes):"
echo "        cat ${SDPATH}/per3req/per3-reader.log"
echo "      should show 'hook loaded' and 'listener registered'"
echo "   3. Read a value (the card must be mounted read-write; per3_read.sh"
echo "      remounts it if it has to):"
echo "        ksh ${SDPATH}/scripts/per3_read.sh int 0x00000023"
echo ""
echo " To undo: the per3-reader-restore card (per3_restore.sh) puts back"
echo " ${TARGET}.bak, or the card copy in var/backup if the .bak is gone."
echo "============================================"
