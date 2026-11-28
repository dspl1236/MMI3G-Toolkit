# Source for the packet-engine station driver

`mmi3g-wifi-sta-c242251.tar.gz` is the complete source of the fork of
[chundla/mmi3g-wifi-sta](https://github.com/chundla/mmi3g-wifi-sta) that
builds this module's `devn-mv8688sta.so`, `mv8688-ctl` and `mv8688-probe`
(GPL-2.0-only; see `LICENSE` and `LICENSES/` inside the archive). It is
`git archive` of commit `c242251` on branch `dspl/dma`, which adds to
upstream `0e27791`:

- the FPGA packet-engine (DMA) path for the station driver, mount option `pb`
  (`wifi-sta/pb.c`, `wifi-sta/pblink.c`), with its host tests;
- the probe's engine experiments (`mv8688-probe -B`);
- a read-only report of the radio's TX power and antennas at start;
- the design notes and car results in `docs/dma/factory-dma-path.md`.

| File | POSIX `cksum` | SHA-256 |
| --- | --- | --- |
| `mmi3g-wifi-sta-c242251.tar.gz` | `3191683562 491575` | `2a10576ec5cddb0ae989d1fb0806c71359fdcaa56ce643158629737dfa74a764` |

This directory stays in the repository; the card builders copy only
`payload/` and `scripts/` to the SD card.

## Rebuilding

The archive's `README.md` and `docs/operations.md` describe the build. It
needs, besides the archive:

- the QNX Momentics 6.3.2 SDK (not redistributable);
- [chundla/qnx632-openssh](https://github.com/chundla/qnx632-openssh) at
  commit `602b297` checked out as `openssh/` (the archive's submodule, used for
  its ELF checker);
- the unit's own `libc.so.2` and `libsocket.so.2` in `work/unit-files/`, as
  `build-driver.sh` describes (copied from a unit; not included).

Then `sh wifi-sta/build-driver.sh` and `sh wifi-sta/build-probe.sh`. Built
this way from the archive on 2026-11-28, all three files matched the
module's payload byte for byte:

| File | POSIX `cksum` |
| --- | --- |
| `devn-mv8688sta.so` | `1369796450 94787` |
| `mv8688-ctl` | `2934755610 12583` |
| `mv8688-probe` | `2163836261 98925` |
