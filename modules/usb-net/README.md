# usb-net — Universal ASIX USB-Ethernet (MMI3G+ / RNS-850)

Gets a **USB-to-Ethernet adapter working** on Audi MMI3G+ and VW RNS-850 (Harman HN+) so you
can reach the unit over the network (telnet/qconn) and restore data connectivity — **without
modifying the read-only firmware**.

## What's new
The built-in `devn-asix.so` only recognizes **AX88772 / 772A**. Modern cheap adapters are
**AX88772B / 772C**, which attach but **fail to transmit** on the old driver (RX works, ping
doesn't). This module ships **`devn-asix-universal.so`** — taken from later HN+ firmware
(**MU9498**) that contains Harman's own **`ax_enable_88772B`** init, with its dormant 772B
match **activated**. One driver now covers:

| Chip | USB ID | Status |
|------|--------|--------|
| AX88772 / 772A | `0b95:7720` / `772a` | ✅ |
| **AX88772B / 772C** | `0b95:772b` | ✅ (the fix — proper TX/medium-mode init) |
| AX88178 + Linksys/NetGear rebadges | various | ✅ |
| AX88172 (USB 1.1) | `0b95:1720` | ❌ dropped (its slot was reused for 772B) |

## Modes
- **dhcp** — address from your router/switch (default).
- **static** — your own IP address, netmask and an optional gateway (default `172.16.42.1/24` with no
  gateway, for a direct cable to a PC). With a gateway the unit also gets a default route and uses the
  gateway for DNS (`8.8.8.8` as the fallback).
- **lte** — DHCP **+** sets `DLinkReplacesPPP` so the unit uses the USB adapter for **online
  services** (replacing the dead internal 3G modem — the DrGER2 LTE use case, on a driver that
  also handles 772B/C). Reboot after for it to take effect.
- **iris** — a fixed static profile for the Iris Wi-Fi dongle: `10.42.0.2/24`, gateway `10.42.0.1`,
  DNS `1.1.1.1` (see [Wi-Fi bridges](#wi-fi-bridges)).

Pick the mode under **Settings** in the web builder, or with `--usb-net-mode` in
`builder/build_sd.py` (static: `--usb-net-ip`, `--usb-net-mask`, `--usb-net-gateway`). Either writes
`usb-net/options` (`mode=static`, `ip=...`) to the card; with no file the stick uses **dhcp**. A value
that isn't a valid address falls back to the default, and the log says so.

## Brick-safe
Loaded from the USB stick into the running io-net (`mount -T io-net /tmp/...`) — the read-only
flash/IFS is never touched, so a bad run just needs a reboot.

## Use
Build a stick with the toolkit web app (or copy `copie_scr.sh` + `usb_net_run.sh`→`run.sh` +
`devn-asix-universal.so` to a FAT32 root). Boot the unit fully, **then** insert the stick.
Read `mmi_usbnet_<timestamp>.txt`; if it shows an `inet`, `telnet <IP>` (port 23 `root`, or
2323 raw shell). `/etc` is read-only — re-insert after each reboot.

## Internet check and tools
The unit has `ping` but no way to test a name lookup and a connection, and no `wget`. The card
carries two small SH4/QNX programs (about 67 KB each, the same ones PCM-Forge ships;
[source](https://github.com/dspl1236/PCM-Forge/tree/main/tools/sh4-toolchain)):
- the log ends with an **internet check**: `nettest www.google.com 80` (exit 0 connected,
  2 no DNS answer, 3 timeout, 4 refused), when there is a default route. In `lte` mode the
  route comes with the reboot, so the check says so instead;
- both stay in RAM for the session, for use over telnet: `/tmp/nettest <host> [port]` and
  `/tmp/fetch <url> [file]` (HTTP GET, no HTTPS; with a file it saves there, without one it is a
  download speed test in kbit/s). The log lists where they are (`/tmp` or `/fs/tmpfs`).

Not yet run on an MMI: the binaries are the PCM 3.1 builds, tested there (2026-12-01). The
MMI 3G+ has the same QNX 6.3 SH4 libraries, and the PCM's status-screen binary already runs on it
unchanged.

## Wi-Fi bridges
A device that presents itself as a plain **AX88772** (`0b95:7720`), such as a Wi-Fi-to-USB bridge, is driven like
any adapter: the unit's own driver already knows that ID. Use **lte** mode so online services go through it
(**dhcp** for network access only). The bridge has to serve DHCP with a router and a DNS server, on a subnet that
differs from the network it joins. No Wi-Fi bridge has been tested in a car yet.

One such bridge is **Iris-AirASIX**, an ESP32-S3 dongle (car side `10.42.0.1/24`, so the unit gets `10.42.0.2`): [web installer](https://pages.hausofdub.com/dspl1236/Iris-AirASIX/) (Chrome or Edge on a computer), [user guide](https://pages.hausofdub.com/dspl1236/Iris-AirASIX/guide.html) and [source](https://github.com/dspl1236/Iris-AirASIX). It works as a USB network adapter on a PC.

The **iris** mode sets that fixed address: `10.42.0.2/24` with Iris as the gateway (`10.42.0.1`) and
`1.1.1.1` for DNS, as Iris has no DNS server of its own (`8.8.8.8` is the fallback). The fixed `.2` also
keeps Iris's remote telnet forward working. For Audi connect through Iris, use **lte** instead: Iris's
DHCP hands out the same address and DNS. Iris has run online in a Porsche PCM 3.1; it is not tested in
an MMI 3G+ yet.

## Status
**Beta.** Validated on a Porsche PCM 3.1 (PCM-Forge issue #7). MMI3G+/RNS-850 use the same
QNX 6.3 io-net SH4 driver ABI — and the driver is itself from MMI3G+ MU9498 firmware — so it's
expected to work, pending an Audi/VW bench confirmation. Rebuild from your own firmware with
`tools/asix_universal_patch.py` (in PCM-Forge).

Supersedes the **lte-setup** module (now deprecated): its old AX88772B/D overrides never worked
on io-net (`did=` is io-pkt-only).
