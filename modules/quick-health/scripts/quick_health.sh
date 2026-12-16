#!/bin/ksh
# ============================================================
# Quick health: a short look at the unit, for when System info's full
# report is more than you need. About 20 seconds: the firmware, GEM, free
# space, the network (route, internet, name lookups) and the Wi-Fi client.
#
# Read only: it writes nothing but its report to the card
# (var/health/health-<date>.txt), and the same summary to the card's log.
# Uses only the tools the unit has (no awk, head, wc ...), and no sed
# either: a 3G Basic 9302 has none (issue #59). Every command that can
# hang runs under a time limit.
# ============================================================

SDPATH="${1:-${0%/*}/..}"

: "${MMI_CMD_BUDGET:=8}"

# platform.sh (on every card) knows the train on a 3G Basic or High too,
# which have no sw_trainname.txt. Sourced after the budget above, which it
# would otherwise set to its own default.
[ -f "${SDPATH}/scripts/common/platform.sh" ] && . "${SDPATH}/scripts/common/platform.sh"

# say <line>: the line as it is (ksh's print -r; printf in bash and dash)
if [ "$(command -v print 2>/dev/null)" = print ]; then
    say() { print -r -- "$1"; }
else
    say() { printf '%s\n' "$1"; }
fi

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

# is_num <word>: digits only
is_num() {
    case "$1" in ''|*[!0-9]*) return 1 ;; esac
    return 0
}

# first_after <prefix>: the rest of the first input line that starts with
# the prefix, or nothing.
first_after() {
    while IFS= read -r _l || [ -n "${_l}" ]; do
        case "${_l}" in
            "$1"*) _l=${_l#"$1"}; say "${_l}"; return 0 ;;
        esac
    done
    return 0
}

START=${SECONDS:-0}
STAMP=$(date +%Y%m%d-%H%M%S 2>/dev/null)
[ -n "${STAMP}" ] || STAMP=now
mkdir "${SDPATH}/var" 2>/dev/null
mkdir "${SDPATH}/var/health" 2>/dev/null
REPORT="${SDPATH}/var/health/health-${STAMP}.txt"
[ -d "${SDPATH}/var/health" ] || REPORT="${SDPATH}/var/health-${STAMP}.txt"

progress "firmware"
TRAIN=
[ "${MMI_TRAIN:-n/a}" = n/a ] || TRAIN="${MMI_TRAIN}"
[ -n "${TRAIN}" ] || TRAIN=$(cat /dev/shmem/sw_trainname.txt 2>/dev/null)
VARIANT="${MMI_VARIANT_ID:-}"
if [ -z "${VARIANT}" ]; then
    for f in /etc/pci-3g_*.cfg; do
        [ -f "$f" ] || continue
        f="${f##*/pci-3g_}"; f="${f%.cfg}"
        is_num "$f" && VARIANT="$f"
    done
fi
# The marker file only: on an Audi the menu can also need 5F adaptation
# channel 6 (issue #55), which the unit's shell cannot read.
if [ -f /HBpersistence/DBGModeActive ]; then GEM="marker present"; else GEM="marker absent"; fi

progress "free space"
DF=$(run_bounded "${MMI_CMD_BUDGET}" df -k 2>/dev/null)
# free_of <mount point as df prints it>: "<KB> KB free, <n>% used" (the
# first match: /mnt/efs-persist is listed twice, the second is an ISO).
free_of() {
    say "${DF}" | while read -r _dev _size _used _free _pct _on _rest; do
        [ "${_on}" = "$1" ] && [ -z "${_rest}" ] || continue
        is_num "${_size}" && is_num "${_used}" && is_num "${_free}" || continue
        case "${_pct}" in *%) is_num "${_pct%?}" || continue ;; *) continue ;; esac
        say "${_free} KB free, ${_pct} used"
        break
    done
}

progress "network"
ROUTES=$(run_bounded "${MMI_CMD_BUDGET}" netstat -rn 2>/dev/null)
# default_route: GW (the gateway, first word) and GW_IF (the interface, last
# word) of the first default route netstat lists
default_route() {
    set -f
    set -- $(say "${ROUTES}" | first_after 'default ')
    set +f
    GW="$1"
    GW_IF=
    [ $# -ge 2 ] && eval "GW_IF=\${$#}"
    return 0
}
default_route
# iface_lines: "interface <name>: <flags>" and "  address <IPv4>" lines from
# ifconfig -a, and nothing else (no MAC addresses)
iface_lines() {
    while IFS= read -r _l || [ -n "${_l}" ]; do
        case "${_l}" in
            [a-z]*': flags='*'<'*'>'*)
                _n=${_l%%: flags=*}
                case "${_n}" in *[!a-z0-9]*) continue ;; esac
                _f=${_l#*<}
                say "interface ${_n}: ${_f%%>*}" ;;
            *'inet '*)
                set -f; set -- ${_l%%inet *}; set +f
                [ $# -eq 0 ] || continue          # only blanks before "inet"
                _a=${_l#*inet }
                case "${_a}" in *' '*) _a=${_a%% *} ;; *) continue ;; esac
                case "${_a}" in *[!0-9.]*) continue ;; esac
                say "  address ${_a}" ;;
        esac
    done
    return 0
}
IFACES=$(run_bounded "${MMI_CMD_BUDGET}" ifconfig -a 2>/dev/null | iface_lines)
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
    STA_STATUS=$(say "${STA_OUT}" | first_after 'sta: status ')
    STA_LEASE=$(say "${STA_OUT}" | first_after 'sta: lease: ')
    STA_ENGINE=$(say "${STA_OUT}" | first_after 'sta:   engine=')
    STA_ENGINE=${STA_ENGINE%% *}
    [ -f /mnt/efs-persist/wifi-sta/gem/client-at-start-up ] && STA_BOOT="joins at start-up" || STA_BOOT="car access point at start-up"
fi

CARD=
[ -f "${SDPATH}/toolkit-card.txt" ] && CARD=$(first_after 'built: ' < "${SDPATH}/toolkit-card.txt")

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
[ -f "${REPORT}" ] && while IFS= read -r _l || [ -n "${_l}" ]; do
    say "[quick-health] ${_l}"
done < "${REPORT}"
echo "[quick-health] report: ${REPORT}"
exit 0
