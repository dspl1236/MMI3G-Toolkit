# MMI DTC Checker Module

A GEM screen for the **MMI's own fault memory**: the faults the head unit
has logged about itself (its own tests passed or failed), in one 20-row
view, with clear.

It does **not** read other control units. Engine, gearbox, ABS, airbag and
cluster faults need a scan tool (VCDS, ODIS, OBDeleven) on the OBD port.

## How it works

The GEM's `per 2` namespace is the HMI's DTC scope (`SCOPE_PPC_DTC`): the
head unit's own error memory, kept by the main CPU. The screens read and
clear it through the same keys as the three factory DTC screens (by M. Wolf
at Harman Becker), which show 10 rows each across separate screens.

```
GEM screen → per 2 (SCOPE_PPC_DTC) → the MMI's error memory
```

These are most likely the same faults a scan tool lists for address `5F`
(Information Electronics).

An earlier version of this README said the screens reach every ECU through
the V850 IOC over TP2.0 and CAN. That was wrong: firmware analysis found the
IOC has no diagnostic tester, and on the MMI 3G+ it does not use CAN at all
(it reaches the car over MOST).

## Screens

### DTC_Overview (main)
All qualified (active) faults in one table:
- **Code**: the fault code as the MMI reports it
- **Status**: its current status
- **Name**: the description
- **Clear All DTCs** button

### DTC_Detail
Pick a fault by number to see its status flags:
- **!T**: test not completed
- **S**: stored in memory
- **A**: currently active
- **L**: last cleared

### DTC_Control
Engineering controls for one fault: send "test passed", send "test failed",
or clear the error memory. **"Test failed" logs a fault in the MMI on
purpose**; it is there for testing, not for normal use.

## Installation

Add `mmi-dtc-checker` to a card in the web app or with the builder. The builder
copies `engdefs/ToolkitDTC.esd` to `/mnt/efs-system/engdefs/`; there are no
scripts. The GEM must be enabled (see `gem-activator`).

This module was called `dtc-checker` until 2026-11-30; the name changed to
make clear which fault memory it reads. The GEM screen file is the same.

## Access

1. Open the GEM: hold **CAR + BACK** (3G+ in the A6/A7/A8), **CAR + MENU**
   (3G+ in the A4/A5/Q5) or **CAR + SETUP** (3G High, RNS-850) for about
   5 seconds.
2. Go to **Toolkit → DTC_Overview**.

## GEM keys

| Key | Widget | Function |
|-----|--------|----------|
| per 2 0x00010001 | slider | Select a fault by index |
| per 2 0x00010002 | table | One fault's detail |
| per 2 0x00010003 | table | All qualified faults |
| per 2 0x00010006 | button | Send test passed |
| per 2 0x00010007 | button | Send test failed |
| per 2 0x00010008 | button | Clear the error memory |
