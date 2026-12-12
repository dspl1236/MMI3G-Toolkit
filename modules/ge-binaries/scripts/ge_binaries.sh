#!/bin/ksh
# ============================================================
# Google Earth binaries: copies the unit's GEMMI files (libembeddedearth.so,
# gemmi_final, drivers.ini...) to the card with cksum, so the google-earth
# patch offsets can be checked against this firmware's build on a PC.
# Then runs ge_probe.sh if it was put beside this script.
#
# Read only on the unit: it writes only to var/ on the card. Each copy is
# checked against its source; a mismatch fails the run.
# ============================================================

SDPATH="${1:-${0%/*}/..}"

GEMMI_DIRS="/mnt/nav/gemmi /mnt/efs-system/gemmi"
GEMMI_FILES="libembeddedearth.so libembeddedearth.so.orig gemmi_final libmessaging.so drivers.ini run_gemmi.sh"
TRAIN_FILE=/dev/shmem/sw_trainname.txt
PROBE_SCRIPT="${0%/*}/ge_probe.sh"

: "${MMI_COMMAND_BUDGET:=20}"
: "${LARGE_COPY_BUDGET:=180}"
: "${PROBE_BUDGET:=300}"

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
    echo "${FORGE_MOD_RANGE:+${FORGE_MOD_RANGE} }GE binaries: $*" > "${FORGE_PROGRESS}" 2>/dev/null
    return 0
}

# "<cksum> <bytes>" of a file.
sum_of() {
    cksum < "$1" 2>/dev/null | { read -r _sum _size _rest && echo "${_sum} ${_size}"; }
}

# grab <unit file> <card folder>: copy the file into the folder and verify it.
grab() {
    _copy="$2/${1##*/}"
    progress "${1##*/}"
    _unit_sum=$(sum_of "$1")
    if run_bounded "${LARGE_COPY_BUDGET}" cp "$1" "${_copy}" &&
       [ "$(sum_of "${_copy}")" = "${_unit_sum}" ]; then
        echo "ok: $1 ${_unit_sum}"
        echo "${_unit_sum} $1" >> "${GRAB_DIR}/checksums.txt"
    else
        echo "FAILED: $1 (copy incomplete or differs from the unit)"
        FAILURES=$(( FAILURES + 1 ))
    fi
}

grab_gemmi_dir() {
    if [ ! -d "$1" ]; then
        echo "absent: $1"
        return 0
    fi
    echo "--- $1"
    ls -la "$1" 2>&1
    _volume="${1%/gemmi}"
    _card_dir="${GRAB_DIR}/${_volume##*/}"
    mkdir "${_card_dir}" 2>/dev/null
    for gemmi_file in ${GEMMI_FILES}; do
        [ -f "$1/${gemmi_file}" ] && grab "$1/${gemmi_file}" "${_card_dir}"
    done
    return 0
}

record_network() {
    echo "--- network"
    run_bounded "${MMI_COMMAND_BUDGET}" ifconfig -a 2>&1
    run_bounded "${MMI_COMMAND_BUDGET}" route -n show 2>&1 | grep default
    cat /etc/resolv.conf 2>&1
}

make_grab_dir() {
    STAMP=$(date +%Y%m%d-%H%M%S 2>/dev/null)
    [ -n "${STAMP}" ] || STAMP=now
    mkdir "${SDPATH}/var" 2>/dev/null
    mkdir "${SDPATH}/var/ge-binaries" 2>/dev/null
    GRAB_DIR="${SDPATH}/var/ge-binaries/${STAMP}"
    mkdir "${GRAB_DIR}" 2>/dev/null
    [ -d "${GRAB_DIR}" ]
}

write_report() {
    echo "# MMI3G-Toolkit Google Earth binaries"
    echo "unit clock: $(date 2>/dev/null)"
    echo "train: $(cat "${TRAIN_FILE}" 2>/dev/null || echo unknown)"
    for gemmi_dir in ${GEMMI_DIRS}; do
        grab_gemmi_dir "${gemmi_dir}"
    done
    record_network
    if [ "${FAILURES}" -eq 0 ]; then
        echo "RESULT: OK"
    else
        echo "RESULT: FAILED (${FAILURES})"
    fi
}

run_probe() {
    [ -f "${PROBE_SCRIPT}" ] || return 0
    progress "probe"
    export SDPATH
    run_bounded "${PROBE_BUDGET}" ksh "${PROBE_SCRIPT}" >/dev/null 2>&1
    echo "[ge-binaries] ge_probe.sh exit $?; report in var/google-earth/"
}

if ! make_grab_dir; then
    echo "[ge-binaries] RESULT: FAILED (cannot create ${GRAB_DIR} on the card)"
    exit 1
fi
REPORT="${GRAB_DIR}/report.log"
write_report > "${REPORT}" 2>&1
sed -e 's/^/[ge-binaries] /' "${REPORT}" 2>/dev/null
echo "[ge-binaries] copies: ${GRAB_DIR}"
run_probe
grep -q '^RESULT: OK$' "${REPORT}"
