#!/bin/ksh
# ============================================================
# Pre-mod backup: copies the unit files that mods such as wifi-sta change
# to the card, with checksums, before anything is installed.
#
# Read only on the unit: it writes only to var/premod-backup/<date>/ on the
# card. Each copy is checked against its source; a mismatch fails the run.
# Plain shell, no sed: a 3G Basic 9302 has none (issue #59).
# ============================================================

SDPATH="${1:-${0%/*}/..}"

# platform.sh (on every card) knows the train on a 3G Basic or High too,
# which have no sw_trainname.txt.
[ -f "${SDPATH}/scripts/common/platform.sh" ] && . "${SDPATH}/scripts/common/platform.sh"

# say <line>: the line as it is. ksh's print -r keeps a backslash in a file
# name, where its echo would turn it into an escape (printf in bash and dash).
if [ "$(command -v print 2>/dev/null)" = print ]; then
    say() { print -r -- "$1"; }
else
    say() { printf '%s\n' "$1"; }
fi

LSD_SCRIPT=/mnt/efs-system/lsd/lsd.sh
ENGDEFS_DIR=/mnt/efs-system/engdefs
PERSISTENCE_DIR=/HBpersistence
TRAIN_FILE=/dev/shmem/sw_trainname.txt
SKIPPED_DIRS="boardbook"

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

# is_skipped <entry>: a top-level folder left out, such as /HBpersistence's
# boardbook (the owner's manual, a read-only image mounted from the nav disk).
is_skipped() {
    for _skip in ${SKIPPED_DIRS}; do
        [ "$1" = "./${_skip}" ] && return 0
    done
    return 1
}

# checksum_tree <dir>: "<cksum> <bytes> <path>" for every file below it,
# leaving out links and skipped folders as copy_tree does.
checksum_tree() {
    for entry in "$1"/* "$1"/.[!.]*; do
        if [ -L "${entry}" ] || is_skipped "${entry}"; then
            continue
        elif [ -d "${entry}" ]; then
            checksum_tree "${entry}"
        elif [ -f "${entry}" ]; then
            cksum "${entry}"
        fi
    done
}

# copy_tree <dir> <destination> <name>: the files and folders below dir.
# FAT cannot hold links, so each one goes to links.txt with its target.
copy_tree() {
    for entry in "$1"/* "$1"/.[!.]*; do
        if [ -L "${entry}" ]; then
            echo "$3 $(ls -ld "${entry}")" >> "${BACKUP_DIR}/links.txt"
        elif is_skipped "${entry}"; then
            echo "skipped: $3/${entry#./}"
        elif [ -d "${entry}" ]; then
            mkdir -p "$2/${entry}" && copy_tree "${entry}" "$2" "$3" || return 1
        elif [ -f "${entry}" ]; then
            cp "${entry}" "$2/${entry}" || return 1
        fi
    done
}

# copy_source <source> <name in backup>: a folder is walked from inside, so
# a source that is itself a link is copied as the folder it points to.
copy_source() {
    if [ -d "$1" ]; then
        mkdir -p "${BACKUP_DIR}/$2" && ( cd "$1" && copy_tree . "${BACKUP_DIR}/$2" "$2" )
    else
        cp "$1" "${BACKUP_DIR}/$2"
    fi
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
    if run_bounded "${MMI_COPY_BUDGET}" copy_source "$1" "$2" &&
       [ "$(fingerprint "$1")" = "$(fingerprint "${BACKUP_DIR}/$2")" ]; then
        echo "ok: $1 -> $2"
        fingerprint "$1" | while IFS= read -r _l || [ -n "${_l}" ]; do
            say "$2 ${_l}"
        done >> "${BACKUP_DIR}/checksums.txt"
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

# train_name: platform.sh's train, else sw_trainname.txt (3G+ only)
train_name() {
    if [ -n "${MMI_TRAIN:-}" ] && [ "${MMI_TRAIN}" != n/a ]; then
        say "${MMI_TRAIN}"
    else
        cat "${TRAIN_FILE}" 2>/dev/null || echo unknown
    fi
}

write_report() {
    echo "# MMI3G-Toolkit pre-mod backup"
    echo "unit clock: $(date 2>/dev/null)"
    echo "train: $(train_name)"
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
while IFS= read -r _l || [ -n "${_l}" ]; do
    say "[premod-backup] ${_l}"
done < "${REPORT}"
echo "[premod-backup] backup: ${BACKUP_DIR}"
grep -q '^RESULT: OK$' "${REPORT}"
