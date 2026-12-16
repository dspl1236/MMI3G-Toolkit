# wifi-sta: Wi-Fi client (station mode) for the MMI 3G+

The MMI 3G+'s Marvell 88W8688 normally runs as the car's 2.4 GHz access
point (`uap0`, 192.168.1.1). This module makes it a Wi-Fi **client** that
joins a phone hotspot with WPA2-PSK. The factory "LAN replaces PPP" mode
then routes the unit's online services through the hotspot, with no USB
adapter and no router. Google Earth uses it, for example.

It needs a new driver. Swapping the firmware under the factory driver
cannot work, because `devnp-mv8688uap.so` is Marvell's uAP (micro access
point) driver. It sends uAP-only commands at start-up and frames packets
in the uAP TxPD layout. The station firmware expects the libertas command
set and `txpd` layout. See
[research/WIFI_STATION_MODE.md](../../research/WIFI_STATION_MODE.md).

The original work, with its source, build and evidence, is in
**[chundla/mmi3g-wifi-sta](https://github.com/chundla/mmi3g-wifi-sta)** and
**[chundla/qnx632-openssh](https://github.com/chundla/qnx632-openssh)**.
This module packages their binaries and on-unit scripts. The station
driver, control tool and probe come from a fork that adds the packet
engine (see "Packet engine" below); its complete source is bundled in
[source/](source/README.md). Every binary rebuilds byte for byte from its
source; [payload/SOURCES.md](payload/SOURCES.md) lists each file's source,
checksum and licence.

## Status: alpha, three cars

First tested on **one unit: 9411, HN+R_US_AU_K0942_3, MU 1038** (2012 Audi
A6, North America). On that unit, from 2026-10-23 to 2026-10-31, the
following passed:
- WPA2-PSK/CCMP with rekeys and reconnects;
- an iPhone hotspot at about 1.6 Mbit/s;
- the LAN-mode default route and DNS;
- the GEM screen's start button;
- the automatic join at start-up from the `lsd.sh` block, about
  3 minutes 20 s after power-on;
- back to the car's access point after a restart;
- this SD card: a first install over an earlier hand install, and an
  in-place upgrade.

**Without the OpenSSH installation** it ran on a second unit (an A6,
`HN+R_US_AU_K0942_3`) on 2026-11-26, with the module's own `jitter-egd`
and DrGER's LTE `dhcp-up`: joined in 16 s, leased 17 s later, internet and
Google Earth over the phone; then, with two networks configured, it
joined the home network at start-up (wired adapter out) and admitted
telnet from it. **Not yet run on a unit:** the switch from one network to
the other, and the `inbound` list beyond telnet (both below).

**On another firmware build** it ran on 2026-12-14 in an A4 B8.5
(`HN+_EU_AU3G_K0942_3`, MU9498, hardware 61; issue #73), a car without Audi
connect. Once the car's access point was switched on (see "Cars without
Audi connect" below), the first start joined an iPhone hotspot, leased an
address and set the default route, with no link losses or errors.

### Which firmware it installs on

The installer does not look at the firmware version. It checks the factory
files it has to stop and restore: the access-point driver
`devnp-mv8688uap.so`, `dhcp.client`, and `dhcp-up` (the factory one or
DrGER's LTE one). Compared offline (2026-11-28), those files and the network
stack the driver plugs into are **byte for byte the same** in:
- HN+R **K0942_3** (US, MU9411), the tested firmware;
- HN+R **K0942_4** (EU, MU9411);
- HN+R **K0942_6** (MU9498).

The radio's power register (`WlanEnable`) is the same in all three, for
hardware indexes 41, 51 and 61. So the module installs on those as it
stands, though only K0942_3 has been run in a car.

Other firmware carries the same driver and `dhcp.client`, differing only in
the load addresses the firmware build stamps into each file (the ELF
`p_paddr`). The installer accepts those builds' checksums too; only the last
of these has run the station so far:
- the **RNS-850** (v711, MU9478), compared offline;
- **HN+_US_AU3G_P0925** (A4 allroad B8.5, 9411): with `p_paddr` zeroed, the
  unit's files checksum the same as K0942_3's (issue #67);
- **HN+R_US_AU_K1500_R** (S8 D4, 9411): exactly one page-aligned load address
  turns the K0942_3 files into the unit's checksums, in each file (issue #68);
- **HN+_EU_AU3G_K0942_3** (A4 B8.5, MU9498, hardware 61): the driver is the
  validated one; `dhcp.client` checksums the same as K0942_3's with `p_paddr`
  zeroed (checked by the reporter in the update package), and one page-aligned
  load address turns the K0942_3 file into it (issue #73). Run in a car on
  2026-12-14 (see Status).

The 3G High (MU9308) has no Wi-Fi driver and is not supported.

**Not sure about your car?** Build a card with **Check only** (on the web
builder's Wi-Fi settings, or an empty `wifi-sta/CHECK` file on the card).
It reports each of these checks, including the radio module through the
probe's read-only guard and whether the car's access point (`uap0`) is up,
and changes nothing. Send the
`var/install-*.log` it writes if anything says `check NO`. A **System info**
card helps most: its section 22 lists these files' checksums and copies the
driver and `dhcp.client` to `var/backup/wifi/`, so a firmware the module does
not know yet can be compared byte for byte.

In the car, the owner reported these working on 2026-10-31, but nothing
was logged from them:
- a cold start away from home;
- a start-up with the hotspot off;
- a long drive.

Broadcast frames are lost (about 40 % at times) while the car's Bluetooth
streams audio; unicast is unaffected.

The installer checks that this unit's factory `devnp-mv8688uap.so`,
`dhcp.client` and `dhcp-up` match the tested unit's checksums. On any other
firmware it stops and changes nothing.

**DrGER's LTE set-up is accepted too.** Many 3G+ units run DrGER's LTE
`dhcp-up` (dated 20230218, `cksum` `1601281849 792`) instead of the factory
one; he keeps the factory script next to it as `dhcp-up-GSM`. The station
needs two things from `dhcp-up`: `resolv.conf` naming the lease's name
servers, and `_CS_RESOLVE` cleared. DrGER's script does both, and
`dhcp.client` sets the default route itself, so the installer,
`sta-mode.sh` and `lan-mode.sh` accept either script (and no other). His
script leaves out the factory script's fallback name server for a lease
that names none, its `/16` route to Harman's network and its DNS redirects
for `mam0`/`uap0` clients; phone hotspots always name a server, and the
access point is off while the station runs. This is a review of the
scripts, not yet a run on a unit with DrGER's script.

## What it changes

| Where | What | Undo |
| --- | --- | --- |
| HDD `/mnt/persistence/wifi-sta` (about 1.2 MB) | Driver, `wpa_supplicant`, `jitter-egd`, firmware, scripts, `nettest` and `fetch`, your hotspot configuration (root, mode 600), `boot.log` | `wifi-sta/REMOVE` card |
| `/mnt/efs-system/lsd/lsd.sh` | A five-line block marked `# BEGIN/END MMI WIFI-STA` that starts a background launcher; copy kept at `/mnt/efs-persist/wifi-sta-lsd.sh.pre` | `/mnt/efs-persist/wifi-sta-rollback.sh` (takes only the block out) |
| `/mnt/efs-system/engdefs/WifiClient.esd`, `/mnt/efs-persist/wifi-sta/gem/` | The GEM screen and its button script | `wifi-sta/REMOVE` card |
| `/HBpersistence/DLinkReplacesPPP` | The factory LAN-mode flag (empty file), if it is not already set | `wifi-sta/lan-mode.sh disable` |

With the LAN-mode flag set, the unit treats the LAN as its data link, so
the status bar can show a 3G signal icon with no phone connected (seen on
an A4 B8.5, issue #73). It is harmless; `wifi-sta/lan-mode.sh disable`
removes the flag, and online services over the LAN with it.

The builder writes nothing to flash for this module (`installs_to_flash`
is false). The station never starts by itself until you choose it on the
GEM.

**Station mode removes the car's access point** until the next restart,
because the chip holds one firmware at a time. Phones that use the car's
Wi-Fi lose it while the station runs. To get the access point back, press
"Start-up: car access point" on the GEM, then restart.

## Use

1. **Enable the GEM** (see gem-activator) if it is not already enabled.
2. **Make `hotspot.conf`.** The web builder makes it: pick wifi-sta and
   enter your hotspot's name and passphrase (up to 4 networks). It writes
   `wifi-sta/hotspot.conf` onto the card with only the derived keys.
   Building the card by hand or with the command line? Download
   [tools/hotspot-conf.html](tools/hotspot-conf.html) and open it in a
   browser on your computer: it makes the file offline for one network,
   in English or Slovak. Or copy `wifi-sta/hotspot.conf.example` on the
   built card to `wifi-sta/hotspot.conf`, put in your hotspot's name, and
   for the key run `wpa_passphrase "Hotspot name" "passphrase"` and copy
   its `psk=<64 hex digits>` line. The file holds 1 to 4 networks, each
   with `ssid=`, `psk=` and `key_mgmt=WPA-PSK` (see "More than one
   network").
3. **Run the card.** Boot the unit fully, insert the card, and wait for
   the done screen. Read `var/install-*.log` on the card: it must end with
   `[wifi-sta] RESULT: OK, installed.` The installer deletes
   `hotspot.conf` from the card after storing it on the unit. The deleted
   file's bytes can stay in the card's free space until they are
   overwritten.
4. **Restart the unit.** In the GEM, open **WifiClient**:
   - **Station status**: the mode, the last start-up and the station's
     state;
   - **Start station now (access point off until restart)**: joins the
     hotspot now;
   - **Start-up: join the hotspot**: joins it at every start-up, unless
     a USB Ethernet adapter (`en5`) is plugged in. On the test unit the
     switch came about 2.5 minutes after power-on, and the join about a
     minute later;
   - **Start-up: car access point (restart to apply)**: back to the
     factory behaviour;
   - **Runner check**: checks the GEM's script runner.

Running the card again upgrades in place. The hotspot configuration and
the start-up choice stay, unless a new `hotspot.conf` is on the card.

**Remove:** put an empty file `wifi-sta/REMOVE` on the card and run it.
This removes the start-up block, the station files, the configuration and
the GEM screen. The LAN-mode flag stays. Delete `REMOVE` from the card
afterwards.

## Cars without Audi connect

The station takes over the car's access point. At each start the factory
networking service mounts `uap0`, which powers the radio and gives it its
factory MAC, and the station takes both. On a car without Audi connect the
access point can be switched off, so `uap0` never appears and "Start
station now" refuses with `uap0 is absent`. On an A4 B8.5 (issue #73) the
cause was a setting in the WLAN dataset, not the long coding:

1. In the GEM, open **diagnose > settings > wlan_settings** and switch
   **WLAN activation** on (`per 3 0x00140032`).
2. Restart the unit. *Station status* should now say `uap0 is present`,
   even if no phone can see the car's Wi-Fi.
3. Start the station.

On that car "wlan running" on the GEM's WLAN screen still unticked itself;
the station does not need it. **Check only** finds this before an install:
it fails with `uap0 is absent` and names the setting. It waits up to a
minute for `uap0`, which comes up about 2 minutes after the unit starts.

## With qnx632-openssh (optional)

The unit has no `/dev/urandom`, so `wpa_supplicant` gets its random
numbers from `jitter-egd` on `127.0.0.1:708`. This module ships
`jitter-egd` and starts it when none is running.

If [qnx632-openssh](https://github.com/chundla/qnx632-openssh) is
installed, the station uses that installation's `jitter-egd` instead. It
also starts an `sshd` on the hotspot address (port 2222, public-key only,
reachable only from the hotspot's own subnet). At start-up it waits for
OpenSSH to come up before switching. Without OpenSSH there is no SSH
over the hotspot.

## Ping, telnet and other ports from the network (optional)

By default the station admits nothing from its network but the DHCP
server's replies: the unit does not even answer ping there. Everything the
unit starts itself (Google Earth, online services, DNS) goes out and gets
its replies either way.

To admit more, list it in `/mnt/efs-persist/wifi-sta/gem/inbound`, one
entry per line (`#` starts a comment):

    icmp        # ping
    tcp 23      # telnet
    tcp 2021    # another TCP port; udp <port> for UDP

or put a `wifi-sta/options` file on the card (below), which writes it.
From the next station start each entry is admitted from the lease's own
subnet only, to the lease's address, and moves with each new lease;
`sta-mode.sh status` shows the list. Lines it cannot use are skipped and
reported; at most 16 entries.

The unit's factory telnet is a root login with no password, so admitting
`tcp 23` gives a root shell to everyone on that network: list it only for
networks that are yours alone, such as your own phone's hotspot. The
older marker `/mnt/efs-persist/wifi-sta/gem/telnet-on-hotspot` still
works and means `tcp 23`.

## Options on the card (optional)

A `wifi-sta/options` file on the card (the web builder writes one) sets
the start-up choice and the inbound list when the card runs:

    start-up=client     # join the networks at every start-up (or: ap)
    allow=icmp
    allow=tcp 23
    allow=none          # admit nothing; overrides the allow= lines

Any `allow=` line replaces the unit's inbound list (and the
`telnet-on-hotspot` marker); without one the list stays as it is. An
unknown line stops the card before it changes anything.

## More than one network

`hotspot.conf` may list up to 4 `network={...}` blocks, for example the
phone's hotspot and the home network; `wpa_supplicant` joins whichever it
finds (add `priority=` lines to prefer one). A lease belongs to the
network it came from: when the supplicant joins a different network, the
station gives up the old address and its default route and asks for a new
lease, and the SSH and inbound rules follow it. At start-up the station
still stays off while the wired adapter (en5) is present.

## Packet engine (faster, lighter Wi-Fi)

The driver moves frames through the FPGA's packet engine (DMA), as the
factory access-point driver does, instead of reading every word by hand.
On the test A6 (2026-11-28) that gave 12 Mbit/s from a LAN host with
`io-pkt` at about 28 % CPU, against about 7 Mbit/s at about 50 % for the
word-by-word path; WPA2, DHCP and a reconnect all ran through it. With a
weak signal both paths slow down alike: the car's antenna is built for the
cabin, so park within good range of the access point.

- It is on by default. If the engine does not start, the driver falls
  back to the word-by-word path by itself.
- To keep the word-by-word path, create the empty file
  `/mnt/efs-persist/wifi-sta/gem/engine-off` and restart.
- `sta-mode.sh status` shows the engine's state and error count; the
  start-up log (`sloginfo`) shows the radio's transmit power and antenna.

## Internet check and tools
After the station starts at start-up, `sta-boot.sh` runs `nettest www.google.com 80` (a name
lookup and a TCP connection: the unit has `ping` but no such check) and writes the result to
`boot.log`, which the GEM's *Station status* shows: `internet check exit 0` means online
(2 no DNS answer, 3 timeout, 4 refused). Over telnet:
- `/mnt/persistence/wifi-sta/nettest <host> [port]`: the same check by hand;
- `/mnt/persistence/wifi-sta/fetch <url> [file]`: HTTP GET (no HTTPS). With a file it saves there;
  without one it is a download speed test in kbit/s.

Both are the PCM-Forge SH4/QNX builds ([source](https://github.com/dspl1236/PCM-Forge/tree/main/tools/sh4-toolchain)),
tested on a PCM 3.1 (2026-12-01) but not yet run on an MMI.

## If something goes wrong

- Each step logs to `var/install-*.log` on the card and stops at the first
  refusal. Steps that already ran stay done; each has its own `status`
  and rollback.
- A start that fails before the switch keeps the access point.
- A failure after the switch leaves no Wi-Fi until the restart. If the
  start-up choice is "join the hotspot", the next start-up tries again:
  press "Start-up: car access point", then restart. Plugging in a USB
  Ethernet adapter at start-up also stops the automatic start.
- `/mnt/efs-persist/wifi-sta-rollback.sh` takes the start-up block out of
  `lsd.sh` without the HDD or the card.

## Credits

The station driver, `wpa_supplicant` port and scripts are from
[chundla/mmi3g-wifi-sta](https://github.com/chundla/mmi3g-wifi-sta);
`jitter-egd` is from [chundla/qnx632-openssh](https://github.com/chundla/qnx632-openssh).
They build on:
- the Linux libertas driver, as the reference for the station protocol;
- [wpa_supplicant](https://w1.fi/wpa_supplicant/) 2.11;
- [Jitterentropy](https://github.com/smuellerDD/jitterentropy-library);
- Marvell's station firmware from
  [linux-firmware](https://gitlab.com/kernel-firmware/linux-firmware);
- [DrGER2/MMI3G-Info](https://github.com/DrGER2/MMI3G-Info);
- this toolkit's research.

Licences are in `payload/LICENSES/`.
