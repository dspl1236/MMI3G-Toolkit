<p align="center">
  <img src="docs/app/brand/banner.png" alt="MMI3G-Toolkit" width="640">
</p>

<p align="center"><b>Modular SD card toolkit for Audi/VW MMI 3G, MMI 3G+ and RNS-850 infotainment systems.</b></p>

<p align="center">
  <a href="https://pages.hausofdub.com/dspl1236/MMI3G-Toolkit/"><img alt="web app" src="https://img.shields.io/badge/web%20app-open-c41e3a"></a>
  <img alt="modules" src="https://img.shields.io/badge/modules-24-e0475f">
  <img alt="units" src="https://img.shields.io/badge/units-MMI%203G%20%7C%203G%2B%20%7C%20RNS--850-9b1530">
  <img alt="license" src="https://img.shields.io/badge/license-MIT-7c8aa0">
</p>

Pick the tools you want, build an SD card, insert it, done.

**[Launch the web app →](https://pages.hausofdub.com/dspl1236/MMI3G-Toolkit/)**: pick modules, format a splash screen, build the card, and check what a card did afterwards, all in your browser.

---

## What is this?

MMI3G-Toolkit is a collection of 24 modules that run on your head unit through its built-in SD card script mechanism. A Python builder and the web app assemble the modules you pick into a ready-to-use SD card, including the encoded `copie_scr.sh` launcher.

**No VCDS needed for most modules. No soldering. Everything the modules install can be removed again.**

The toolkit runs on the unit's own QNX system. Modules add screens to the Green Engineering Menu (GEM), helper scripts to the unit's flash storage, or write reports back to the card.

## Supported vehicles

Any Audi or VW with a Harman Becker MMI 3G family head unit:

| Platform | Years | Vehicles |
|----------|-------|----------|
| **MMI 3G High** | 2008–2012 | A4/A5/A6/A8/Q5/Q7 (B8, C6, D3) |
| **MMI 3G+** | 2012–2018 | A4/A5/A6/A7/A8/Q5/Q7 (B8.5, C7, D4) |
| **MMI 3G+ (A1)** | 2012–2018 | A1 8X (variant 9436: a smaller unit, same 3G+ class) |
| **RNS-850** | 2011–2018 | VW Touareg (7P) |

See [docs/SUPPORTED_VEHICLES.md](docs/SUPPORTED_VEHICLES.md) for details.

## Quick start

### Requirements

- An SD card of up to 32 GB (SDHC, not SDXC), formatted FAT32
- An Audi/VW with MMI 3G, 3G+ or RNS-850
- For modules with GEM screens: the GEM enabled (see [below](#opening-the-green-engineering-menu))
- For the command-line builder only: Python 3.10 or newer. The [web app](https://pages.hausofdub.com/dspl1236/MMI3G-Toolkit/) needs nothing installed.

### Build a card

```bash
git clone https://github.com/dspl1236/MMI3G-Toolkit.git
cd MMI3G-Toolkit

# List the modules
python builder/build_sd.py --list

# Build a card with chosen modules
python builder/build_sd.py -m system-info -m gauges-dashboard -o ./sdcard

# Build straight to the card (Windows)
python builder/build_sd.py -m system-info -o F:\
```

### Run it in the car

1. Copy the contents of `./sdcard/` to the root of the FAT32 card.
2. Start the car and let the MMI boot fully (about 3 minutes: navigation, media and phone all working).
3. Insert the card into slot 1 or 2. The card runs when it goes into a running unit; a card that was already in at start-up does not run, so take it out and put it back.
4. Wait for the card to finish. On most MMI 3G+ units a status screen shows each step and then **DONE** or **FAILED**; other units show simpler picture screens.
5. Remove the card.
6. Open the GEM: hold **CAR + BACK** on the 3G+ in the A6/A7/A8, **CAR + MENU** on the 3G+ in the A4/A5/Q5 (B8.5), **CAR + SETUP** on 3G High and RNS-850. New screens appear in the menu.

### Check what a card did

Back at the computer, open the web app's **Check card** tab and pick the card. It reads the card in the browser (nothing is uploaded) and shows each run: which modules finished, which failed or did not finish and their last lines, how far a System info report got, and the Quick health results. It flags private files still on the card (Wi-Fi keys, the password-file copies) and can delete them, or clear the old card while keeping `var/` and `toolkit-card.txt`, in Chrome or Edge. **Copy a report to share for help** leaves out keys, passwords, the VIN, SIM numbers and MAC addresses.

### Uninstall

```bash
python builder/build_sd.py --uninstall -o ./sdcard
```

The uninstall card removes every module's GEM screens and flash scripts. It prints what it leaves alone (boot images, network files, the GEM itself and a few others), and `wifi-sta` has its own Remove card.

## Opening the Green Engineering Menu

Modules with GEM screens need the GEM enabled. There are two ways:

- **From the card:** add `gem-activator`. It creates `/HBpersistence/DBGModeActive`, the marker the unit checks at start-up, then reboot. This is confirmed on the Porsche PCM 3.1 (same Harman platform); on Audi the check sits in the HMI's Java layer, and the marker alone is not always enough: an A4 B8.5 kept the menu closed with it ([#55](https://github.com/dspl1236/MMI3G-Toolkit/issues/55)). Quick health and System info report whether the marker is present, not whether the menu opens. `gem_disable.sh` removes the marker.
- **With a diagnostic tool:** VCDS/VCP: address `5F` (Information Electr.) → Adaptation → channel `6` → value `1` → Save. ODIS: the same channel. Use this if the menu does not open after the card.

To reboot the MMI, hold **MENU + the rotary knob + the upper-right soft key** for about 3 seconds.

## Modules

Status comes from each module's `module.json`: **Tested** = run in cars, **Ready** = complete but less tested, **Alpha** = works on the units it was tried on, **Design** / **Planned** = not usable yet. ⚠️ = needs extra hardware or a diagnostic tool.

### Everyday

| Module | Status | What it does |
|--------|--------|--------------|
| **system-info** | Ready | One report of the whole unit, written to the card: identity and variant, credentials, persistence and shared memory, navigation database and maps, HDD, network and reachability, processes and logs |
| **quick-health** | Alpha | A 20-second read-only check: firmware, GEM, free space, network (route, internet, name lookups) and the Wi-Fi client. The report goes to `var/health/`, and the **Check card** tab reads it |
| **premod-backup** | Alpha | Copies `lsd.sh`, the GEM `engdefs` screens and `/HBpersistence` to `var/premod-backup/` on the card, each verified by `cksum`, before you install mods. Read only on the unit |
| **gem-activator** | Ready | Enables the GEM from the card (see above) and adds the toolkit's own GEM menu |
| **gauges-dashboard** | Ready | GEM screens with battery voltage, GPS satellites and altitude, firmware and USB details, and logging to the card. No engine values: those do not reach the MMI |
| **mmi-dtc-checker** | Tested | The MMI's own fault memory in one 20-row GEM screen, with clear. It does not read other control units |
| **long-coding** | Alpha | Shows the current adaptation values in the GEM, read-only (change them with VCDS or ODIS) |
| **nav-unblocker** | Ready | Navigation database activation bypass (the Keldo/DrGER2 method) |
| **splash-screen** | Ready | Your own start-up picture; the web app formats the image |

### Network

| Module | Status | What it does |
|--------|--------|--------------|
| **usb-net** ⚠️ | Ready | USB-Ethernet with a universal ASIX driver (AX88772/772A/772B/772C), for telnet access or an LTE router. MMI 3G+ and RNS-850 only. See [Hardware](#hardware-for-usb-net) |
| **wifi-sta** | Alpha | Wi-Fi client: the MMI 3G+ joins a phone hotspot or home Wi-Fi instead of running its own access point, and online services use it. Our 88W8688 station driver with its packet engine (DMA), plus `wpa_supplicant`. Firmware K0942_3/4/6 and RNS-850; a **Check only** card tests a unit without installing. The driver source is in the module. Started from [chundla/mmi3g-wifi-sta](https://github.com/chundla/mmi3g-wifi-sta); see [modules/wifi-sta/README.md](modules/wifi-sta/README.md) |
| **lte-setup** | Deprecated | Replaced by `usb-net` in `lte` mode |

### Google Earth

| Module | Status | What it does |
|--------|--------|--------------|
| **google-earth** | Tested | Google Earth restoration: probe, enable, deploy, restore. The [GEMMI binaries](https://github.com/dspl1236/MMI3G-Toolkit/releases/tag/v1.0-gemmi) come from a GitHub release |
| **google-earth-gemmi-wrappers** | Alpha | Installs the legacy `/scripts/GEMMI/*.sh` controls the factory Google Earth screen expects |
| **google-earth-p0824-deploy** | Alpha | Deploys the bundled EU VW `P0824` GEMMI payload to `/mnt/nav/gemmi`, with a backup |
| **google-earth-p0824-restore** | Alpha | Restores `/mnt/nav/gemmi` from the P0824 deploy card's backup |
| **gemmi-dump** | Ready | Copies the GEMMI binaries to the card for analysis |

### Developer and experimental

| Module | Status | What it does |
|--------|--------|--------------|
| **jvm-extract** | Ready | Copies the J9 JVM and the UI framework to the card for reverse engineering |
| **game-loader** | Ready | Runs Java games on the MMI's J9 JVM |
| **diag-tool** ⚠️ | Alpha | UDS diagnostic scanner with a simulated transport; live mode needs an external VAG-COM interface |
| **can-scanner** | Ready | GEM screens that sweep `per 3` address ranges and dump shared memory to the card. `per 3` holds the IOC's own values, not CAN traffic, so do not expect RPM, boost or coolant |
| **per3-reader** | Alpha | Serves `per 3` reads to shell scripts: a small Java hook in the `DSITracer.jar` slot (replacing Harman's tracer, which it backs up) that the HMI's framework loads at start-up. Not yet tested on a car; undo with the **per3-reader-restore** card. See [research/PER3_READER.md](research/PER3_READER.md) |
| **per3-writer** | Design | Persistence writes from scripts (not built) |
| **can-diag** | Alpha | An experiment to reach other control units through the navigation process. Its premise did not hold (neither that process nor the IOC has a diagnostic tester): **do not run it** |
| **region-audit** | Planned | Read-only region and VZE/TSR audit (not built) |

## Hardware for usb-net

After the 3G network shutdown (US 2022, EU ongoing) the MMI 3G+'s built-in modem is dead. `usb-net` brings up a USB-Ethernet adapter on the MMI; in **`lte` mode** it also sets `DLinkReplacesPPP`, so online services go through the adapter to an external LTE router instead of the modem.

| Part | Models | Notes |
|------|--------|-------|
| **USB-Ethernet adapter** | Any **ASIX AX88772 / 772A / 772B / 772C** (D-Link DUB-E100, Gembird NIC-U1, most cheap current adapters) | The original AX88172 (USB 1.1) is **not** supported |
| **AMI-to-USB-A cable** | Generic AMI/MDI adapter | The MMI has an AMI connector, not a USB port |
| **LTE router** (for `lte` mode) | TP-Link TL-MR3020, Digi WR11 XT or similar | Any router that serves DHCP |
| **LTE SIM** | Any data-only plan | 1–2 GB a month is usually plenty |
| **DC-DC power** | 12 V → 5 V converter | Powers the router from the fuse panel |

**Wi-Fi instead of a router:** a Wi-Fi-to-USB bridge that presents itself as a plain AX88772 (`0b95:7720`) and hands out addresses by DHCP takes the place of the adapter, router and SIM: it joins a phone hotspot or home Wi-Fi. Use `lte` mode (`dhcp` for network access only); its car-side subnet must differ from the network it joins. One such bridge is **Iris-AirASIX**, an ESP32-S3 dongle (car side `10.42.0.1/24`, so the unit gets `10.42.0.2`): [web installer](https://pages.hausofdub.com/dspl1236/Iris-AirASIX/) (Chrome or Edge on a computer), [user guide](https://pages.hausofdub.com/dspl1236/Iris-AirASIX/guide.html) and [source](https://github.com/dspl1236/Iris-AirASIX). It works as a USB network adapter on a PC; it has not been tested in a car yet.

**Setup:** build a card with the module in `lte` mode, boot the unit fully, insert the card, then reboot once so `DLinkReplacesPPP` takes effect. The driver loads from the card (the read-only firmware is never changed), so insert it again after each reboot. The other modes are `dhcp` (the default) and `static` (`172.16.42.1`, for a direct cable to a PC); both give a root telnet shell without an LTE router. See [modules/usb-net/README.md](modules/usb-net/README.md).

**Compatibility:** MMI 3G+ and RNS-850 only. **MMI 3G High has no ASIX driver**, so don't buy hardware for a 3G High unit. `usb-net` is validated on a Porsche PCM 3.1 (the same QNX driver interface); a confirmation run on an Audi or VW unit is still wanted.

The LTE approach is based on [DrGER2/MMI3GP-LAN-Setup](https://github.com/DrGER2/MMI3GP-LAN-Setup); parts usually cost $100–150. On an MMI 3G+ with a working Wi-Fi radio, `wifi-sta` and a phone hotspot do the same job with no extra hardware.

## Google Earth restoration

Google's tile server (`kh.google.com`) still answers, but the authentication endpoint (`/geauth`) is gone (HTTP 404). The `google-earth` module works around that with a small proxy that runs on the MMI itself: it serves `dbRoot` and the authentication locally and forwards tile requests to Google. No PC needed.

1. **`ge_probe.sh`**: a safe check of the GEMMI state, the patches and the connection
2. **`ge_deploy.sh`**: installs the on-car proxy and the patched binaries
3. **`ge_restore.sh`**: reverts all of it, original binary included

`google-earth` takes its GEMMI payload from the [GitHub release](https://github.com/dspl1236/MMI3G-Toolkit/releases/tag/v1.0-gemmi); `google-earth-p0824-deploy` bundles the EU VW P0824 payload so you don't need to find those files. Google Earth also needs a network path (`usb-net` or `wifi-sta`). See [research/EOL_FLAGS_AND_GOOGLE_EARTH.md](research/EOL_FLAGS_AND_GOOGLE_EARTH.md) for the protocol, the per-variant flags and the server endpoints.

## For developers

### Your own apps

The `tools/` folder extracts the complete MMI 3G+ firmware: the `efs-system` flash filesystem, the QNX `ifs-root` boot image (LZO-compressed) and the QNX-deflate-wrapped binaries, so every SH4 program on the unit, `MMI3GApplication` included, is available for analysis.

[docs/CUSTOM_APPS.md](docs/CUSTOM_APPS.md) covers the five ways to run your own code: SD scripts, flash-persistent scripts, GEM screens, a Java hook inside the HMI and native SH4 binaries. [research/HMI_ARCHITECTURE.md](research/HMI_ARCHITECTURE.md) has the 101-process boot graph and the hook points.

### Firmware changes

```
inflate_ifs.py  →  patch_ifs.py / build_ifs.py  →  repack_ifs.py  →  verify_ifs.py  →  mu_crc_patcher.py
  decompress          modify files                   recompress        check            fix CRCs
```

The modify step keeps the original image's layout (the IFS executables run in place from their exact positions), and an unchanged image rebuilds byte for byte. Run `verify_ifs.py` on the result before flashing, and read [docs/FLASH_RUNBOOK.md](docs/FLASH_RUNBOOK.md) first.

The one-command wrapper:

```bash
python3 tools/mu_repack.py --mu-dir ./MU9411 --variant 41 \
    --replace mnt/ifs-root/usr/bin/start_network.sh=./modified.sh \
    --output ./patched/
```

All integrity checks are CRC32 (bypassable with `skipCrc = true`). The LZO recompression is **byte-identical** to Harman's own `lzo1x_999` compressor. [research/FIRMWARE_UPDATE_FORMAT.md](research/FIRMWARE_UPDATE_FORMAT.md) specifies `metainfo2.txt`.

- **Drivers without a reflash:** QNX loads `.so` drivers at run time, so custom drivers can load from writable storage or the SD card (this is how `usb-net` and `wifi-sta` work). See [research/CUSTOM_DRIVER_INJECTION.md](research/CUSTOM_DRIVER_INJECTION.md).
- **FSC signature bypass:** a 2-byte patch in `MMI3GApplication` (`0x0B40` → `0x00E0` at file offset `0x1B11F6`) replaces the call to `EscRsa_DecryptSignature`. See [research/FSC_SIGNATURE_BYPASS.md](research/FSC_SIGNATURE_BYPASS.md).
- **Feature flags:** `tools/eol_modifier.py` changes the EOL flags in `lsd.jxe` to enable hidden features such as Google Earth, online services, offroad navigation and cluster tabs.
- **Shell access:** `usb-net` gives a root telnet shell over a USB-Ethernet adapter with no firmware change. See [research/ENGINEERING_ACCESS.md](research/ENGINEERING_ACCESS.md) for the other routes.

### How a card works

Every MMI 3G family unit runs `proc_scriptlauncher`, which watches for an SD card and runs an XOR-encoded script called `copie_scr.sh`. The builder:

1. **Encodes** the launcher (no external tools needed)
2. **Generates** one `run.sh` that runs the modules you picked, each with a time limit
3. **Copies** GEM screen definitions (`.esd` files) to the unit's flash
4. **Installs** helper scripts for logging and diagnostics
5. **Logs** every run to the card's `var/` folder, and stamps the card in `toolkit-card.txt`

GEM screens use the MMI's Java VM to show values by key-value polling. Scripts run as root on QNX with full filesystem access.

## Project structure

```
MMI3G-Toolkit/
├── builder/          # build_sd.py (card builder), encoder.py, manifest and uninstaller generators
├── core/             # launcher template, platform.sh (QNX shims, variant detection, time limits), uninstall.sh, mmi_splash
├── modules/          # the 24 modules, one folder each (module.json, scripts, engdefs)
├── tools/            # firmware tools, not shipped to the card (IFS, EFS, SWDL CRC, EOL flags)
├── research/         # reverse-engineering notes (GEM screens, HMI, IFS/EFS formats, Google Earth, per3 ...)
├── tests/            # python3 -m unittest discover -s tests
└── docs/
    ├── app/                  # the web app
    ├── SUPPORTED_VEHICLES.md
    ├── CUSTOM_APPS.md        # five ways to run your own code
    ├── MODULE_HARDENING.md   # time limits and completion rules for modules
    ├── CAR_TEST_CHECKLIST.md
    ├── FLASH_RUNBOOK.md
    └── CONTRIBUTING.md
```

## Contributing

Want to add a module? See [docs/CONTRIBUTING.md](docs/CONTRIBUTING.md) for the module format, the ESD screen reference and the guidelines. Module ideas are welcome: open an issue to discuss before building.

Community pull requests are merged: thanks to **daredoole** for the web app builder fixes.

## Credits

This project builds on years of community research:

- **[DrGER2](https://github.com/DrGER2)**: MMI 3G+ research pioneer. His repositories (MMI3G-Info, MMI3G-Navdb-Unblocker, MMI3GP-LAN-Setup, copie_src.sh, MMI3G-HDD-Prep-Tool, MMI3G-CRC32Sum, GEMMI-Monitor) are the foundation this toolkit extends
- **[chundla](https://github.com/chundla)**: the original MMI 3G+ Wi-Fi station driver and scripts that `wifi-sta` grew from
- **[jilleb](https://github.com/jilleb)**: author of the MIB1/MIB2 toolboxes, whose screen layouts inspired the `system-info` report sections and the `long-coding` module
- **[megusta1337](https://github.com/megusta1337)**: `copie_scr.sh` decryption research
- **[cmbsolutions](https://github.com/cmbsolutions)**: `copie_scr.sh` encoding tools
- **[romangarms](https://github.com/romangarms)**: Java-on-Audi-MMI-3G JVM research
- **daredoole**: web app builder fixes, RNS-850 testing
- **Congo / audi-mib.bg**: Google Earth restoration research and server infrastructure
- **Audizine, A5OC, VWVortex and ClubTouareg** communities: thousands of posts of collective knowledge

## Related projects

- **[PCM-Forge](https://github.com/dspl1236/PCM-Forge)**: the sister project for the Porsche PCM 3.1 (same Harman Becker platform). Web tool at [pages.hausofdub.com/dspl1236/PCM-Forge](https://pages.hausofdub.com/dspl1236/PCM-Forge/)
- **[jilleb/mib2-toolbox](https://github.com/jilleb/mib2-toolbox)**: the MIB2-HIGH toolbox for newer VAG units (Tegra ARM + QNX 6.5). Different hardware, same GEM-screen approach
- **[jilleb/mib1-toolbox](https://github.com/jilleb/mib1-toolbox)**: the MIB1-HIGH predecessor, closer in platform to the MMI 3G+

## Support

The tools are free and stay free. If one saved you a trip to the dealer, you can [leave a tip](https://hausofdub.com/products/buy-us-a-coffee/).

## Disclaimer

The modules write only to the unit's writable storage (the `efs-system` and `efs-persist` flash areas, `/HBpersistence` and the hard disk), never to the boot image, and every change can be undone. The firmware tools in `tools/` do build modified firmware images; flashing one is at your own risk. **Use this toolkit at your own risk.** No warranty is expressed or implied. This project is not affiliated with Audi, Volkswagen or Harman Becker.

## License

MIT
