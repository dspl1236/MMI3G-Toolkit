#!/bin/ksh
# ============================================================
# Quick health: a short look at the unit, for when System info's full
# report is more than you need. About 20 seconds: the firmware, GEM, free
# space, the network (route, internet, name lookups) and the Wi-Fi client.
#
# Read only: it writes nothing but its report to the card
# (var/health/health-<date>.txt), and the same summary to the card's log.
# Uses only the tools the unit has (no awk, head, wc ...), and every
# command that can hang runs under a time limit.
# ============================================================

SDPATH="${1:-${0%/*}/..}"

: "${MMI_CMD_BUDGET:=8}"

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
    echo "${FORGE_MOD_RANGE:+${FORGE_MOD_RANGE} }Quick health: $*" > "${FORGE_PROGRESS}" 2>/dev/null
    return 0
}

# ok_or_no <command...>: "ok" if it succeeds in time, else "no answer".
ok_or_no() {
    if run_bounded "${MMI_CMD_BUDGET}" "$@" >/dev/null 2>&1; then echo ok; else echo "no answer"; fi
}

START=${SECONDS:-0}
STAMP=$(date +%Y%m%d-%H%M%S 2>/dev/null)
[ -n "${STAMP}" ] || STAMP=now
mkdir "${SDPATH}/var" 2>/dev/null
mkdir "${SDPATH}/var/health" 2>/dev/null
REPORT="${SDPATH}/var/health/health-${STAMP}.txt"
[ -d "${SDPATH}/var/health" ] || REPORT="${SDPATH}/var/health-${STAMP}.txt"

progress "firmware"
TRAIN=$(cat /dev/shmem/sw_trainname.txt 2>/dev/null)
VARIANT=
for f in /etc/pci-3g_*.cfg; do
    [ -f "$f" ] && VARIANT=$(echo "$f" | sed -n 's|.*/pci-3g_\([0-9]*\)\.cfg|\1|p')
done
# The marker file only: on an Audi the menu can also need 5F adaptation
# channel 6 (issue #55), which the unit's shell cannot read.
if [ -f /HBpersistence/DBGModeActive ]; then GEM="marker present"; else GEM="marker absent"; fi

progress "free space"
DF=$(run_bounded "${MMI_CMD_BUDGET}" df -k 2>/dev/null)
# free_of <mount point as df prints it>: "<KB> KB free, <n>% used" (the
# first match: /mnt/efs-persist is listed twice, the second is an ISO).
free_of() {
    echo "${DF}" | sed -n "s|^[^ ]*  *[0-9][0-9]*  *[0-9][0-9]*  *\([0-9][0-9]*\)  *\([0-9]*%\)  *$1 *\$|\1 KB free, \2 used|p" | sed -n 1p
}

progress "network"
ROUTES=$(run_bounded "${MMI_CMD_BUDGET}" netstat -rn 2>/dev/null)
GW=$(echo "${ROUTES}" | sed -n 's/^default  *\([^ ]*\) .*/\1/p' | sed -n 1p)
GW_IF=$(echo "${ROUTES}" | sed -n 's/^default  *[^ ]*  *.* \([^ ]*\) *$/\1/p' | sed -n 1p)
IFACES=$(run_bounded "${MMI_CMD_BUDGET}" ifconfig -a 2>/dev/null | sed -n \
    -e 's/^\([a-z][a-z0-9]*\): flags=[0-9a-f]*<\([^>]*\)>.*/interface \1: \2/p' \
    -e 's/^[[:space:]]*inet \([0-9.]*\) .*/  address \1/p')
if [ -n "${GW}" ]; then
    GW_PING=$(ok_or_no ping -c 1 -w 3 "${GW}")
    NET_PING=$(ok_or_no ping -c 1 -w 3 1.1.1.1)
    DNS_PING=$(ok_or_no ping -c 1 -w 3 kh.google.com)
else
    GW_PING="no default route"; NET_PING="no default route"; DNS_PING="no default route"
fi

progress "Wi-Fi client"
STA=/mnt/persistence/wifi-sta/sta-mode.sh
if [ -f "${STA}" ]; then
    STA_OUT=$(run_bounded 20 /bin/ksh "${STA}" status 2>&1)
    STA_STATUS=$(echo "${STA_OUT}" | sed -n 's/^sta: status \(.*\)$/\1/p' | sed -n 1p)
    STA_LEASE=$(echo "${STA_OUT}" | sed -n 's/^sta: lease: \(.*\)$/\1/p' | sed -n 1p)
    STA_ENGINE=$(echo "${STA_OUT}" | sed -n 's/^sta:   engine=\([^ ]*\).*/\1/p' | sed -n 1p)
    [ -f /mnt/efs-persist/wifi-sta/gem/client-at-start-up ] && STA_BOOT="joins at start-up" || STA_BOOT="car access point at start-up"
fi

CARD=$(sed -n 's/^built: //p' "${SDPATH}/toolkit-card.txt" 2>/dev/null)

{
    echo "# MMI3G-Toolkit quick health"
    echo "unit clock: $(date 2>/dev/null)"
    echo "card built: ${CARD:-unknown}"
    echo "train: ${TRAIN:-unknown}"
    echo "variant: ${VARIANT:-unknown}"
    echo "qnx: $(uname -r 2>/dev/null)"
    echo "gem: ${GEM}"
    echo "hdd (/mnt/persistence): $(free_of /mnt/persistence)"
    echo "efs-system: $(free_of /mnt/efs-system)"
    echo "efs-persist: $(free_of /mnt/efs-persist)"
    echo "navigation (/mnt/nav): $(free_of /mnt/nav/)"
    echo "default route: ${GW:-none}${GW_IF:+ via ${GW_IF}}"
    echo "gateway ping: ${GW_PING}"
    echo "internet ping (1.1.1.1): ${NET_PING}"
    echo "name lookup (kh.google.com): ${DNS_PING}"
    if [ -f "${STA}" ]; then
        echo "wifi client: installed, ${STA_BOOT}"
        echo "wifi client status: ${STA_STATUS:-no answer}"
        [ -n "${STA_LEASE}" ] && echo "wifi client lease: ${STA_LEASE}"
        [ -n "${STA_ENGINE}" ] && echo "wifi client engine: ${STA_ENGINE}"
    else
        echo "wifi client: not installed"
    fi
    echo "${IFACES}"
    echo "took: $(( ${SECONDS:-0} - START )) s"
    echo "RESULT: done"
} > "${REPORT}" 2>&1

# The same summary in the card's log, so the Check card tab and a quick
# look at var/ both show it.
sed -e 's/^/[quick-health] /' "${REPORT}" 2>/dev/null
echo "[quick-health] report: ${REPORT}"
exit 0
