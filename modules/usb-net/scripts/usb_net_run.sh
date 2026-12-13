#!/bin/ksh
# ============================================================
# MMI3G-Toolkit  usb-net  —  Universal ASIX USB-Ethernet
# ------------------------------------------------------------
# Loads a universal devn-asix driver (AX88772 / 772A / 772B / 772C
# + 88178/Linksys/NetGear rebadges) into the running io-net, brings up
# the link, and enables telnet. The driver is harvested from later HN+
# firmware (MU9498) which contains Harman's own AX88772B init, with its
# dormant 772B match activated — so modern cheap adapters work, not just
# the old 772/772A.  Loads from USB only; never modifies the read-only
# firmware (a bad run just needs a reboot).
#
# Modes:
#   dhcp    — DHCP from your router/switch (default)
#   static  — your address, netmask and optional gateway (default
#             172.16.42.1/24, no gateway: direct cable to a PC); with a
#             gateway it also sets the default route and DNS
#   lte     — DHCP + DNS + DLinkReplacesPPP (use the USB adapter for
#             Audi/VW online services instead of the dead 3G modem)
#   iris    — static for the Iris Wi-Fi dongle: 10.42.0.2/24, gateway
#             10.42.0.1, DNS 1.1.1.1 (Iris has no DNS server of its own)
# The mode is the 2nd argument, else "mode=" in usb-net/options on the card
# (the web builder writes it), else dhcp. Static takes IP / MASK / GATEWAY
# from arguments 3-5, else ip= / mask= / gateway= in the same file.
#   github.com/dspl1236/MMI3G-Toolkit
# ============================================================
DRV="devn-asix-universal.so"
USBROOT="$1"; [ -z "$USBROOT" ] && USBROOT="/fs/usb0"
MODE="$2"
OPTS="${USBROOT}/usb-net/options"
if [ -z "$MODE" ] && [ -f "$OPTS" ]; then
    MODE=$(sed -n 's/^mode=\([a-z]*\).*/\1/p' "$OPTS" | sed 1q)
fi
case "$MODE" in
    dhcp|static|lte|iris) ;;
    *) MODE=dhcp ;;
esac

# is_ipv4 A: four dot-separated numbers 0-255
is_ipv4() {
    case "$1" in ""|*[!0-9.]*|.*|*.|*..*) return 1 ;; esac
    o_ifs=$IFS; IFS=.; set -- $1; IFS=$o_ifs
    [ $# -eq 4 ] || return 1
    for o in "$@"; do
        [ ${#o} -le 3 ] && [ "$o" -le 255 ] || return 1
    done
    return 0
}
opt() {    # opt NAME: the value of NAME= in the options file
    [ -f "$OPTS" ] && sed -n "s/^$1=\([0-9.]*\).*/\1/p" "$OPTS" | sed 1q
}
STATIC_IP="$3";   [ -z "$STATIC_IP" ] && STATIC_IP=$(opt ip)
STATIC_MASK="$4"; [ -z "$STATIC_MASK" ] && STATIC_MASK=$(opt mask)
STATIC_GW="$5";   [ -z "$STATIC_GW" ] && STATIC_GW=$(opt gateway)
OPT_NOTE=""
is_ipv4 "$STATIC_IP" || { [ -n "$STATIC_IP" ] && OPT_NOTE="$OPT_NOTE ip '$STATIC_IP' not valid;"; STATIC_IP=172.16.42.1; }
is_ipv4 "$STATIC_MASK" || { [ -n "$STATIC_MASK" ] && OPT_NOTE="$OPT_NOTE mask '$STATIC_MASK' not valid;"; STATIC_MASK=255.255.255.0; }
[ -z "$STATIC_GW" ] || is_ipv4 "$STATIC_GW" || { OPT_NOTE="$OPT_NOTE gateway '$STATIC_GW' not valid;"; STATIC_GW=""; }
DNS=""    # empty: the gateway, then 8.8.8.8
if [ "$MODE" = "iris" ]; then
    # Iris (a Wi-Fi-to-USB dongle, an AX88772 to the unit): its car side is
    # fixed at 10.42.0.1/24 and its remote telnet forward goes to .2. It has
    # no DNS server of its own, so DNS must not point at 10.42.0.1.
    STATIC_IP=10.42.0.2; STATIC_MASK=255.255.255.0; STATIC_GW=10.42.0.1; DNS=1.1.1.1
fi

DRVPATH=""
for c in "${USBROOT}/${DRV}" "${USBROOT}/scripts/USBNet/${DRV}" "${USBROOT}/bin/${DRV}"; do
    [ -f "$c" ] && DRVPATH="$c" && break
done
[ -z "$DRVPATH" ] && DRVPATH=$(ls "${USBROOT}"/*/"${DRV}" "${USBROOT}"/*/*/"${DRV}" 2>/dev/null | sed 1q)
DTSTAMP=$(date +%Y%m%d_%H%M%S 2>/dev/null || echo nodate)
LOG="${USBROOT}/mmi_usbnet_${DTSTAMP}.txt"
TMPD=/tmp; [ -d /fs/tmpfs ] && TMPD=/fs/tmpfs

echo "MMI3G-Toolkit usb-net (universal) — $(date 2>/dev/null)" > "$LOG"
echo "driver=$DRVPATH  mode=$MODE" >> "$LOG"
[ -n "$OPT_NOTE" ] && echo "[WARN] options:$OPT_NOTE the default is used instead" >> "$LOG"
if [ -z "$DRVPATH" ]; then echo "[ERR] ${DRV} not found on USB" >> "$LOG"; exit 1; fi

# --- load the driver from a writable path (RO firmware untouched) ---
cp "$DRVPATH" "${TMPD}/${DRV}" 2>>"$LOG"
if [ -e /dev/io-net ]; then
    echo "[OK] io-net — mounting universal ASIX driver" >> "$LOG"
    mount -T io-net -o "verbose" "${TMPD}/${DRV}" >> "$LOG" 2>&1
elif [ -x /sbin/io-pkt-v4-hc ] || [ -x /usr/sbin/io-pkt-v4-hc ]; then
    echo "[OK] io-pkt — mounting universal ASIX driver via stack" >> "$LOG"
    mount -T io-pkt -o "verbose" "${TMPD}/${DRV}" >> "$LOG" 2>&1
else
    echo "[ERR] no io-net / io-pkt stack" >> "$LOG"
fi
sleep 5

# --- find the interface (MMI3G+ USB ethernet is usually en5) ---
IFACE=""
for ifc in en5 en0 en1 en2; do
    ifconfig "$ifc" >/dev/null 2>&1 && IFACE="$ifc" && break
done
echo "[..] interface=${IFACE:-NONE}" >> "$LOG"
[ -n "$IFACE" ] && echo "[..] MAC: $(ifconfig "$IFACE" 2>/dev/null | sed -n 's/.*address: *//p')" >> "$LOG"

# --- address ---
if [ -n "$IFACE" ]; then
    if [ "$MODE" = "static" ] || [ "$MODE" = "iris" ]; then
        ifconfig "$IFACE" "$STATIC_IP" netmask "$STATIC_MASK" up
        echo "[..] $MODE: static $STATIC_IP/$STATIC_MASK" >> "$LOG"
        if [ -n "$STATIC_GW" ]; then
            N="${DNS:-$STATIC_GW}"
            route -n show 2>/dev/null | grep -q "^default" || route add default "$STATIC_GW" >> "$LOG" 2>&1
            { echo "nameserver $N"; echo "nameserver 8.8.8.8"; } > /dev/shmem/mmi_resolv.conf
            grep -q nameserver /etc/resolv.conf 2>/dev/null || ln -sP /dev/shmem/mmi_resolv.conf /etc/resolv.conf >> "$LOG" 2>&1
            echo "[..] internet: via $STATIC_GW (DNS $N, 8.8.8.8)" >> "$LOG"
        else
            echo "[..] no gateway: local network only" >> "$LOG"
        fi
    else
        dhcp.client -i "$IFACE" >> "$LOG" 2>&1 &
        sleep 6
        ifconfig "$IFACE" 2>/dev/null | grep -q "inet " || \
            { ifconfig "$IFACE" 172.16.42.1 netmask 255.255.255.0 up; echo "[..] no lease -> static 172.16.42.1" >> "$LOG"; }
    fi
fi

# --- lte mode: make the unit use the USB adapter for online services ---
if [ "$MODE" = "lte" ]; then
    mount -uw /mnt/efs-system  2>/dev/null
    mount -uw /mnt/efs-persist 2>/dev/null
    mount -uw /HBpersistence   2>/dev/null
    [ -d /HBpersistence ] && touch /HBpersistence/DLinkReplacesPPP 2>/dev/null
    touch /mnt/efs-persist/usedhcp 2>/dev/null
    DHCPUP=/mnt/efs-system/etc/dhcp-up
    cat > "$DHCPUP" 2>/dev/null <<'DUP'
#!/bin/ksh
if [ -n "$new_domain_name_servers" ]; then
    echo "# dhcp-up" > /etc/resolv.conf
    for ns in $new_domain_name_servers; do echo "nameserver $ns" >> /etc/resolv.conf; done
elif [ -n "$new_routers" ]; then
    echo "nameserver $new_routers" > /etc/resolv.conf
fi
DUP
    chmod +x "$DHCPUP" 2>/dev/null
    echo "nameserver 8.8.8.8" > /etc/resolv.conf 2>/dev/null
    echo "[..] lte: DLinkReplacesPPP + usedhcp set, dhcp-up installed, DNS 8.8.8.8" >> "$LOG"
fi

# --- network tools for this session: nettest (name lookup + a TCP connection)
#     and fetch (HTTP GET: a download or a speed test), copied to RAM. The unit
#     has ping but neither. Source: PCM-Forge tools/sh4-toolchain ---
TOOLS=""
for t in nettest fetch; do
    for c in "${USBROOT}/bin/$t" "${USBROOT}/scripts/USBNet/$t"; do
        [ -f "$c" ] && cp "$c" "${TMPD}/$t" 2>/dev/null && chmod +x "${TMPD}/$t" && { TOOLS="$TOOLS ${TMPD}/$t"; break; }
    done
done

# --- telnet: inetd (port 23) + raw root shell on 2323 (session only) ---
slay -f inetd 2>/dev/null; sleep 1
/usr/sbin/inetd 2>/dev/null &
echo "2323 stream tcp nowait root /bin/ksh ksh -i" > /dev/shmem/inetd_2323.conf
/usr/sbin/inetd /dev/shmem/inetd_2323.conf 2>/dev/null &

{
    echo ""; echo "--- ifconfig ---"; ifconfig 2>&1
    echo ""; echo "--- driver log ---"; sloginfo 2>/dev/null | grep -iE 'asix|devn-ax|mii|media|baset|duplex|transceiver|8877' | sed -e ':a' -e '$q' -e 'N' -e '26,$D' -e 'ba'
    echo ""; echo "--- internet check ---"
    route -n show 2>&1
    if [ ! -x "${TMPD}/nettest" ]; then
        echo "(nettest not on the card)"
    elif route -n show 2>/dev/null | grep -q "^default"; then
        "${TMPD}/nettest" www.google.com 80 < /dev/null
        echo "nettest exit $? (0 connected, 2 no DNS answer, 3 timeout, 4 refused)"
    else
        echo "no default route: local network only (lte: the route comes with the reboot)"
    fi
    [ -n "$TOOLS" ] && echo "tools for this session (telnet):$TOOLS"
    echo ""; echo "telnet: port 23 (login root) or 2323 (raw shell) once you have an inet address."
    [ "$MODE" = "lte" ] && echo "lte: reboot the unit for DLinkReplacesPPP to take effect for online services."
} >> "$LOG" 2>&1
echo "usb-net done (mode=$MODE)" > "${USBROOT}/mmi_ran.txt"
sync
