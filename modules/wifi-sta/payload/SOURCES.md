# Where these files come from

Original work: **[chundla/mmi3g-wifi-sta](https://github.com/chundla/mmi3g-wifi-sta)**
(commit `0e27791`) and **[chundla/qnx632-openssh](https://github.com/chundla/qnx632-openssh)**
(commit `602b297`, the `openssh` submodule of the former). Both repositories
reproduce every binary below byte for byte with the QNX 6.3.2 SDK; see their
READMEs. The research, evidence and validation limits are in
`docs/wifi-client/wifi-client-mode.md` there.

| File | POSIX `cksum` | Source | Licence |
| --- | --- | --- | --- |
| `devn-mv8688sta.so` | `1369796450 94787` | mmi3g-wifi-sta fork, branch `dspl/dma` (`c242251`), `wifi-sta/build-driver.sh` | GPL-2.0-only (`LICENSES/GPL-2.0.txt`) |
| `mv8688-ctl` | `2934755610 12583` | mmi3g-wifi-sta fork, branch `dspl/dma` (`c242251`), `wifi-sta/build-driver.sh` | GPL-2.0-only |
| `mv8688-probe` | `2163836261 98925` | mmi3g-wifi-sta fork, branch `dspl/dma` (`c242251`), `wifi-sta/build-probe.sh` | GPL-2.0-only |
| `wpa_supplicant` | `2366746706 491332` | wpa_supplicant 2.11 with mmi3g-wifi-sta `wifi-sta/wpa/` (`build-wpa.sh`) | BSD-3-Clause (`LICENSES/wpa_supplicant-COPYING.txt`, `LICENSES/mmi3g-wifi-sta-BSD-3-Clause.txt`) |
| `jitter-egd` | `2336099037 35856` | qnx632-openssh `build-jitter.sh`, Jitterentropy 3.7.0 | BSD-2-Clause (`LICENSES/qnx632-openssh-BSD-2-Clause.txt`), Jitterentropy BSD-3-Clause (`LICENSES/jitterentropy-LICENSE.bsd.txt`) |
| `sd8688.bin` | `251454034 259172` | [linux-firmware](https://gitlab.com/kernel-firmware/linux-firmware) `mrvl/sd8688.bin` (checked against commit `08624cd0`) | `LICENSES/LICENCE.Marvell` |
| `sd8688_helper.bin` | `1538620194 2616` | linux-firmware `mrvl/sd8688_helper.bin` | `LICENSES/LICENCE.Marvell` |
| `sta-mode.sh`, `sta-boot.sh`, `boot-launch.sh`, `sta-install.sh`, `gem-install.sh`, `lan-mode.sh`, `WifiClient.esd`, `gem.sh` | see `CKSUMS` | mmi3g-wifi-sta `wifi-sta/` | GPL-2.0-only |

**Packet-engine driver (2026-11-28).** `devn-mv8688sta.so`, `mv8688-ctl` and
`mv8688-probe` are built from a fork of mmi3g-wifi-sta (branch `dspl/dma`,
commit `c242251`, on top of `0e27791`) with the same QNX 6.3.2 SDK and build
scripts; at `0e27791` that set-up reproduces the earlier binaries byte for
byte. The fork adds the FPGA packet-engine (DMA) path, mount option `pb`, and
a read-only radio report at start. Its complete source is in this module's
`source/mmi3g-wifi-sta-c242251.tar.gz` (in the repository, not on the card),
which rebuilds all three byte for byte; see `source/README.md`. `sta-install.sh` lists the `0e27791`
binaries as an earlier build, so an installed copy upgrades. See the README,
"Packet engine".

**Changed here from `0e27791`:** `sta-mode.sh`, `lan-mode.sh` and
`sta-install.sh` (and this module's `scripts/wifi_sta_run.sh`) also accept
DrGER's LTE `dhcp-up` (`1601281849 792`) where they checked for the factory
one; `sta-install.sh` pins the new `sta-mode.sh` and lists the upstream one
(`2285213847 47091`) as an earlier build, so an installed copy upgrades. See
the README, "DrGER's LTE set-up is accepted too".
`sta-mode.sh` and `sta-install.sh` also accept 1 to 4 networks in the
hotspot configuration, and `sta-mode.sh` asks for a new lease when the
supplicant joins a different network than the lease came from; it
admits from the lease's subnet what `/mnt/efs-persist/wifi-sta/gem/inbound`
lists (ping, TCP and UDP ports), and telnet while
`/mnt/efs-persist/wifi-sta/gem/telnet-on-hotspot` exists.
`hotspot.conf.example` says so. See the README, "More than one network"
and "Ping, telnet and other ports from the network".
`sta-mode.sh` (and `scripts/wifi_sta_run.sh`) also accept the P0925 and
K1500 builds of the factory driver and `dhcp.client` (same code, other load
addresses; issues #67 and #68); `sta-install.sh` pins the new `sta-mode.sh`
and lists the previous one (`3556864105 56384`) as an earlier build.
They also accept HN+_EU_AU3G_K0942_3's build of `dhcp.client` (issue #73;
its driver is the validated one); `sta-install.sh` again pins the new
`sta-mode.sh` and lists `3734199396 56708` as an earlier build.

The Marvell firmware is redistributed under `LICENCE.Marvell`. It may be
used only with Marvell silicon (the head unit's 88W8688), and must not be
reverse engineered.

The station driver was written using the Linux libertas driver as the
reference for the station protocol. No libertas code is copied, but the
driver is under libertas' licence, GPL-2.0, to be safe. Its source is the
repository above.

## nettest, fetch

Network checks the unit lacks: `nettest HOST [PORT]` (name lookup + a TCP
connection; `sta-boot.sh` logs it after the station starts) and `fetch URL
[FILE]` (HTTP/1.0 GET: saves a file, or measures download speed). Freestanding
SH4/QNX 6.3 programs, the same binaries PCM-Forge ships in its USB Ethernet
module (car-tested on a PCM 3.1, 2026-12-01). Source and build:
https://github.com/dspl1236/PCM-Forge/tree/main/tools/sh4-toolchain
(`nettest.c`, `fetch.c`, `build.sh`; MIT).
