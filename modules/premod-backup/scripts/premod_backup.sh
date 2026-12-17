#!/bin/ksh
# ============================================================
# Pre-mod backup: copies the unit files that mods such as wifi-sta change
# to the card, with checksums, before anything is installed.
#
# Read only on the unit: it writes only to var/premod-backup/<date>/ on the
# card. Each copy is checked against its source; a mismatch fails the run.
# Plain shell, no sed: a 3G Basic 9302 has none (issue #59).
#
# Each file is copied on its own, with a time budget per file
# (MMI_COPY_BUDGET seconds). The budget stops the cp itself, so no copy goes
# on writing to the card after a failure. Issue #59: a budget for a whole
# folder stopped a slow 3G Basic's /HBpersistence halfway, and the copy kept
# writing into the next module.
#
# Each file is checked as it is copied: its checksum before the copy against
# the copy's. A file the unit changes while it is copied (DataPST.db, a log)
# is copied again, up to MMI_COPY_TRIES times (issue #59: a live database
# failed the whole-folder check made after the copy).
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

# Seconds one file may take to copy before it counts as stuck.
: "${MMI_COPY_BUDGET:=120}"
# Copies of one file at most, when the unit changes it while it is copied.
: "${MMI_COPY_TRIES:=3}"

FAILURES=0

# RAM for the list of verified files, as run.sh picks it, so a slow card
# is not written once more per file.
TMPD=/tmp; [ -d /fs/tmpfs ] && TMPD=/fs/tmpfs

# run_bounded <seconds> <command...>: the command, stopped if it runs longer.
# Returns the command's status: 128 or more when the budget stopped it. The
# watchdog sleeps a second at a time, so cancelling it leaves no sleep
# behind for longer than a second (this runs once per file).
run_bounded() {
    _rb_budget="$1"; shift
    "$@" &
    _rb_pid=$!
    ( _rb_left="${_rb_budget}"
      while [ "${_rb_left}" -gt 0 ]; do
          sleep 1
          _rb_left=$(( _rb_left - 1 ))
      done
      kill -15 "${_rb_pid}" 2>/dev/null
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

# sum_of <file>: CK = "<cksum> <bytes>" of its content, single spaces. The
# fields are split by the shell, so the padding QNX's cksum puts in front of
# the size never gets into a log line or checksums.txt.
sum_of() {
    CK=""
    _so=$(cksum < "$1" 2>/dev/null) || return 1
    set -- ${_so}
    [ $# -ge 2 ] || return 1
    CK="$1 $2"
}

# failed_because <reason>: logs it; the first one is the source's reason.
failed_because() {
    say "  $1"
    [ -n "${SRC_REASON}" ] || SRC_REASON="$1"
}

# gone <name in the log> <copy>: a file the unit removed after the walk listed
# it. Not a failure; any part copied is removed again.
gone() {
    say "  gone: $1 (removed while backing up)"
    rm -f "$2" 2>/dev/null
}

# copy_file <file> <copy> <name in the log> <path in checksums.txt>: one file,
# checked as it is copied. Its checksum is taken, the cp runs under the
# budget, and the copy must have the same checksum. If not, the source is
# read again: changed means the unit wrote to it during the copy (copied
# again, up to MMI_COPY_TRIES copies in all); unchanged means a bad copy
# (copied once more). A verified file adds "<cksum> <bytes>[ <path>]" to
# SRC_VERIFIED. After a copy error the walk goes on with the next file; a
# file that does not finish in time stops this source, as a card that slow
# or stuck would hold up every file after it.
copy_file() {
    _cf_try=0; _cf_bad=0
    while :; do
        _cf_try=$(( _cf_try + 1 ))
        if [ ! -f "$1" ] || ! sum_of "$1"; then
            if [ ! -e "$1" ]; then
                gone "$3" "$2"
                return 0
            fi
            failed_because "copy error: $3 (cannot read it)"
            return 0
        fi
        _cf_before="${CK}"
        run_bounded "${MMI_COPY_BUDGET}" cp "$1" "$2"
        _cf_rc=$?
        if [ "${_cf_rc}" -ge 128 ]; then
            failed_because "timeout: $3 did not copy within ${MMI_COPY_BUDGET} s"
            return 1
        fi
        if [ "${_cf_rc}" -ne 0 ]; then
            if [ ! -e "$1" ]; then
                gone "$3" "$2"
                return 0
            fi
            failed_because "copy error: $3 (cp exit ${_cf_rc})"
            return 0
        fi
        sum_of "$2" || CK="unreadable"
        _cf_copy="${CK}"
        if [ "${_cf_copy}" = "${_cf_before}" ]; then
            say "${_cf_before}${4:+ $4}" >> "${SRC_VERIFIED}"
            SRC_COPIED=$(( SRC_COPIED + 1 ))
            [ $(( SRC_COPIED % 25 )) -ne 0 ] || progress "${SRC_NAME} (${SRC_COPIED} files)"
            return 0
        fi
        sum_of "$1" || CK=""
        if [ "${CK}" != "${_cf_before}" ]; then
            _cf_why="changed while copying"
            _cf_end="source kept changing: $3 (${_cf_try} tries)"
        else
            _cf_bad=$(( _cf_bad + 1 ))
            _cf_why="the copy differs from the source"
            _cf_end="copy differs: $3 (source ${_cf_before}, copy ${_cf_copy})"
            if [ "${_cf_bad}" -ge 2 ]; then
                failed_because "${_cf_end}"
                return 0
            fi
        fi
        if [ "${_cf_try}" -ge "${MMI_COPY_TRIES}" ]; then
            failed_because "${_cf_end}"
            return 0
        fi
        say "  retry: $3 (${_cf_why})"
    done
}

# copy_tree <dir> <destination> <name>: the files and folders below dir.
# FAT cannot hold links, so each one goes to links.txt with its target. A
# file the unit adds after the walk listed its folder is left out.
copy_tree() {
    for entry in "$1"/* "$1"/.[!.]*; do
        if [ -L "${entry}" ]; then
            echo "$3 $(ls -ld "${entry}")" >> "${BACKUP_DIR}/links.txt"
        elif is_skipped "${entry}"; then
            echo "skipped: $3/${entry#./}"
        elif [ -d "${entry}" ]; then
            if mkdir -p "$2/${entry}"; then
                copy_tree "${entry}" "$2" "$3" || return 1
            else
                failed_because "copy error: $3/${entry#./} (cannot make the folder on the card)"
            fi
        elif [ -f "${entry}" ]; then
            copy_file "${entry}" "$2/${entry}" "$3/${entry#./}" "${entry}" || return 1
        elif [ ! -e "${entry}" ] && [ "${entry}" != "$1/*" ] && [ "${entry}" != "$1/.[!.]*" ]; then
            # listed, then removed by the unit before its turn (an empty
            # folder's unmatched patterns are not files)
            gone "$3/${entry#./}" "$2/${entry}"
        fi
    done
    return 0
}

# copy_source <source> <name in backup>: a folder is walked from inside, so
# a source that is itself a link is copied as the folder it points to. The
# walk runs in this shell, not a subshell, so nothing it starts outlives it.
copy_source() {
    if [ -d "$1" ]; then
        mkdir -p "${BACKUP_DIR}/$2" || {
            failed_because "copy error: cannot make $2 on the card"
            return 0
        }
        _cs_here=$(pwd)
        if cd "$1"; then
            copy_tree . "${BACKUP_DIR}/$2" "$2"
            cd "${_cs_here}"
        else
            failed_because "copy error: cannot read $1"
        fi
    else
        copy_file "$1" "${BACKUP_DIR}/$2" "$2" ""
    fi
}

# tally <checksum list>: TALLY_FILES and TALLY_BYTES of its lines.
tally() {
    TALLY_FILES=0; TALLY_BYTES=0
    while read -r _t_sum _t_bytes _t_rest; do
        case "${_t_bytes}" in
            ''|*[!0-9]*) continue ;;
        esac
        TALLY_FILES=$(( TALLY_FILES + 1 ))
        TALLY_BYTES=$(( TALLY_BYTES + _t_bytes ))
    done < "$1"
}

# back_up <source> <name in backup>: copy and verify every file, then log one
# line: ok with the files, bytes and seconds, or FAILED with the reason
# (timeout, copy error, copy differs, or source kept changing). The files
# that were verified go to checksums.txt either way.
back_up() {
    if [ ! -f "$1" ] && [ ! -d "$1" ]; then
        echo "absent: $1"
        return 0
    fi
    progress "$2"
    SRC_NAME="$2"; SRC_REASON=""; SRC_COPIED=0
    # true, not ':': a failed redirection on a special builtin ends the shell
    SRC_VERIFIED="${TMPD}/premod-verified.$$"
    if ! true > "${SRC_VERIFIED}" 2>/dev/null; then
        SRC_VERIFIED="${BACKUP_DIR}/.verified.txt"
        true > "${SRC_VERIFIED}"
    fi
    _bu_t0=${SECONDS:-0}
    copy_source "$1" "$2"
    _bu_secs=$(( ${SECONDS:-0} - _bu_t0 ))
    if [ -z "${SRC_REASON}" ]; then
        tally "${SRC_VERIFIED}"
        _bu_files="${TALLY_FILES} files"
        [ "${TALLY_FILES}" = 1 ] && _bu_files="1 file"
        echo "ok: $1 -> $2 (${_bu_files}, ${TALLY_BYTES} bytes, ${_bu_secs} s)"
    else
        echo "FAILED: $1 -> $2 (${SRC_REASON}; ${SRC_COPIED} copied, ${_bu_secs} s)"
        FAILURES=$(( FAILURES + 1 ))
    fi
    while IFS= read -r _l || [ -n "${_l}" ]; do
        say "$2 ${_l}"
    done < "${SRC_VERIFIED}" >> "${BACKUP_DIR}/checksums.txt"
    rm -f "${SRC_VERIFIED}"
}

make_backup_dir() {
    STAMP=$(date +%Y%m%d-%H%M%S 2>/dev/null)
    [ -n "${STAMP}" ] || STAMP=now
    mkdir "${SDPATH}/var" 2>/dev/null
    mkdir "${SDPATH}/var/premod-backup" 2>/dev/null
    BACKUP_DIR="${SDPATH}/var/premod-backup/${STAMP}"
    # the walk changes folder, so the backup's path must not be relative
    case "${BACKUP_DIR}" in
        /*) ;;
        *) BACKUP_DIR="$(pwd)/${BACKUP_DIR}" ;;
    esac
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
    echo "copy budget: ${MMI_COPY_BUDGET} s per file, up to ${MMI_COPY_TRIES} copies of a file the unit changes"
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
