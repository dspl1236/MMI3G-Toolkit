#!/bin/ksh
# ============================================================
# Wi-Fi binaries: copies the factory files that wifi-sta checks (the uAP
# driver, dhcp.client and dhcp-up) to the card, with cksum and QNX build
# info, so an unknown firmware's builds can be compared with reviewed ones.
#
# Read only on the unit: it writes only to var/wifi-binaries/<date>/ on the
# card. Each copy is checked against its source; a mismatch fails the run.
# ============================================================

SDPATH="${1:-${0%/*}/..}"

UNIT_FILES="/lib/dll/devnp-mv8688uap.so /usr/sbin/dhcp.client /etc/dhcp/dhcp-up"
TRAIN_FILE=/dev/shmem/sw_trainname.txt

: "${MMI_COMMAND_BUDGET:=20}"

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
    echo "${FORGE_MOD_RANGE:+${FORGE_MOD_RANGE} }Wi-Fi binaries: $*" > "${FORGE_PROGRESS}" 2>/dev/null
    return 0
}

# "<cksum> <bytes>" of a file, as wifi-sta prints it.
sum_of() {
    cksum < "$1" 2>/dev/null | { read -r _sum _size _rest && echo "${_sum} ${_size}"; }
}

# grab <unit file>: copy it, verify it, and record its sum and build info.
grab() {
    _name="${1##*/}"
    if [ ! -f "$1" ]; then
        echo "absent: $1"
        return 0
    fi
    progress "${_name}"
    _unit_sum=$(sum_of "$1")
    if run_bounded "${MMI_COMMAND_BUDGET}" cp "$1" "${GRAB_DIR}/${_name}" &&
       [ "$(sum_of "${GRAB_DIR}/${_name}")" = "${_unit_sum}" ]; then
        echo "ok: $1 ${_unit_sum}"
        echo "${_unit_sum} $1" >> "${GRAB_DIR}/checksums.txt"
        run_bounded "${MMI_COMMAND_BUDGET}" use -i "$1" > "${GRAB_DIR}/${_name}.use.txt" 2>&1
    else
        echo "FAILED: $1 (copy incomplete or differs from the unit)"
        FAILURES=$(( FAILURES + 1 ))
    fi
}

make_grab_dir() {
    STAMP=$(date +%Y%m%d-%H%M%S 2>/dev/null)
    [ -n "${STAMP}" ] || STAMP=now
    mkdir "${SDPATH}/var" 2>/dev/null
    mkdir "${SDPATH}/var/wifi-binaries" 2>/dev/null
    GRAB_DIR="${SDPATH}/var/wifi-binaries/${STAMP}"
    mkdir "${GRAB_DIR}" 2>/dev/null
    [ -d "${GRAB_DIR}" ]
}

write_report() {
    echo "# MMI3G-Toolkit Wi-Fi binaries"
    echo "unit clock: $(date 2>/dev/null)"
    echo "train: $(cat "${TRAIN_FILE}" 2>/dev/null || echo unknown)"
    for unit_file in ${UNIT_FILES}; do
        grab "${unit_file}"
    done
    if [ "${FAILURES}" -eq 0 ]; then
        echo "RESULT: OK"
    else
        echo "RESULT: FAILED (${FAILURES})"
    fi
}

if ! make_grab_dir; then
    echo "[wifi-binaries] RESULT: FAILED (cannot create ${GRAB_DIR} on the card)"
    exit 1
fi
REPORT="${GRAB_DIR}/report.log"
write_report > "${REPORT}" 2>&1
sed -e 's/^/[wifi-binaries] /' "${REPORT}" 2>/dev/null
echo "[wifi-binaries] copies: ${GRAB_DIR}"
grep -q '^RESULT: OK$' "${REPORT}"
