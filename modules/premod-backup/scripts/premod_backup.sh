#!/bin/ksh
# ============================================================
# Pre-mod backup: copies the unit files that mods such as wifi-sta change
# to the card, with checksums, before anything is installed.
#
# Read only on the unit: it writes only to var/premod-backup/<date>/ on the
# card. Each copy is checked against its source; a mismatch fails the run.
# ============================================================

SDPATH="${1:-${0%/*}/..}"

LSD_SCRIPT=/mnt/efs-system/lsd/lsd.sh
ENGDEFS_DIR=/mnt/efs-system/engdefs
PERSISTENCE_DIR=/HBpersistence
TRAIN_FILE=/dev/shmem/sw_trainname.txt

: "${MMI_COPY_BUDGET:=120}"

FAILURES=0

# run_bounded <seconds> <command...>: the command, stopped if it hangs.
run_bounded() {
    _rb_budget="$1"; shift
    "$@" &
    _rb_pid=$!
    ( sleep "${_rb_budget}"; kill -15 "${_rb_pid}" 2>/dev/null
      sleep 2; kill -9 "${_rb_pid}" 2>/dev/null ) >/dev/null 2>&1 &
    _rb_wd=$!
    wait "${_rb_pid}" 2>/dev/null
    _rb_rc=$?
    kill -9 "${_rb_wd}" 2>/dev/null
    wait "${_rb_wd}" 2>/dev/null
    return ${_rb_rc}
}

# The card's status screen line (run.sh sets FORGE_PROGRESS).
progress() {
    [ -n "${FORGE_PROGRESS:-}" ] || return 0
    echo "${FORGE_MOD_RANGE:+${FORGE_MOD_RANGE} }Pre-mod backup: $*" > "${FORGE_PROGRESS}" 2>/dev/null
    return 0
}

# checksum_tree <dir>: "<cksum> <bytes> <path>" for every file below it.
checksum_tree() {
    for entry in "$1"/* "$1"/.[!.]*; do
        if [ -d "${entry}" ]; then
            checksum_tree "${entry}"
        elif [ -f "${entry}" ]; then
            cksum "${entry}"
        fi
    done
}

# fingerprint <file or dir>: checksums with paths relative to it, so a
# source and its copy compare equal.
fingerprint() {
    if [ -d "$1" ]; then
        ( cd "$1" && checksum_tree . )
    else
        cksum < "$1"
    fi
}

# back_up <source> <name in backup>: copy, verify, and log one line.
back_up() {
    if [ ! -f "$1" ] && [ ! -d "$1" ]; then
        echo "absent: $1"
        return 0
    fi
    progress "$2"
    if run_bounded "${MMI_COPY_BUDGET}" cp -R "$1" "${BACKUP_DIR}/$2" &&
       [ "$(fingerprint "$1")" = "$(fingerprint "${BACKUP_DIR}/$2")" ]; then
        echo "ok: $1 -> $2"
        fingerprint "$1" | sed -e "s|^|$2 |" >> "${BACKUP_DIR}/checksums.txt"
    else
        echo "FAILED: $1 -> $2 (copy incomplete or differs from the unit)"
        FAILURES=$(( FAILURES + 1 ))
    fi
}

make_backup_dir() {
    STAMP=$(date +%Y%m%d-%H%M%S 2>/dev/null)
    [ -n "${STAMP}" ] || STAMP=now
    mkdir "${SDPATH}/var" 2>/dev/null
    mkdir "${SDPATH}/var/premod-backup" 2>/dev/null
    BACKUP_DIR="${SDPATH}/var/premod-backup/${STAMP}"
    mkdir "${BACKUP_DIR}" 2>/dev/null
    [ -d "${BACKUP_DIR}" ]
}

write_report() {
    echo "# MMI3G-Toolkit pre-mod backup"
    echo "unit clock: $(date 2>/dev/null)"
    echo "train: $(cat "${TRAIN_FILE}" 2>/dev/null || echo unknown)"
    back_up "${LSD_SCRIPT}" lsd.sh
    back_up "${ENGDEFS_DIR}" engdefs
    back_up "${PERSISTENCE_DIR}" HBpersistence
    if [ "${FAILURES}" -eq 0 ]; then
        echo "RESULT: OK"
    else
        echo "RESULT: FAILED (${FAILURES})"
    fi
}

if ! make_backup_dir; then
    echo "[premod-backup] RESULT: FAILED (cannot create ${BACKUP_DIR} on the card)"
    exit 1
fi
REPORT="${BACKUP_DIR}/backup.log"
write_report > "${REPORT}" 2>&1
sed -e 's/^/[premod-backup] /' "${REPORT}" 2>/dev/null
echo "[premod-backup] backup: ${BACKUP_DIR}"
grep -q '^RESULT: OK$' "${REPORT}"
