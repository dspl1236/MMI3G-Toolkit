# cp-probe — read-only Component Protection probe

Reports the unit's Component-Protection (Komponentenschutz) state and
**changes nothing**. It never mounts anything read-write, writes nothing to the
unit, and never touches the gateway or any CP credential — the only output is a
send-back bundle on the SD card.

## Use

Build a card with this module, insert it into the running unit, wait ~30 s,
remove it, and read **`var/cp-probe-*.log`** (also shown on the Check card tab).
There are no guard files and no modes.

## Why it's an evidence bundle, not a one-line verdict

The `CM Report` line is the obvious thing to read — and the trap. On a healthy,
paired unit it reads:

```
CM Report: Pr.Md 0, EL St. 1, Vin St. 1, State 20
```

That is the **normal baseline** (`EL St. 1` does *not* mean an exception list is
present; `State 20` = 0x14 = operational). The problem: a unit that no longer
boots cleanly keeps that **last-good line from a prior pairing**, often with a
frozen clock. So a CP-locked replacement can show the *exact same line* as a
working unit — `Vin St. 1` there does **not** prove the unit is paired now.

So the probe does not trust that line alone. It also gathers the **live lock
evidence** — the parts that don't go stale — and gives a cautious verdict.

## What it reports

1. **CM Report** — last/first logged lines, parsed fields, and the timestamp
   (flagged as stale if it's years old / frozen).
2. **Live lock evidence**:
   - FSC validation markers `/HBpersistence/FSC/illegal/{content,signature,format,size}`
     — a non-empty marker means FSC/CP validation **failed**.
   - CP / SVM diagnostic history (`…/SWDL/history/DTCs/DigitalRights`, `…/SVM`,
     `…/history/InvalidApp`).
   - Enforcement / mismatch lines in the security log (`lockDisplay`,
     `FacilityLock`, `lockTEF`, `Vin St. 0`).
3. **FSC / VIN binding** — FSC dir, signed-FSC presence, VIN log hints.
4. **Exception list** — the current `/mnt/efs-extended/ExceptionList.txt`.
5. **Unit FAZIT** — any FAZIT the unit has logged about itself.
6. **Persistence inventory** — names/sizes only (no values dumped), so a locked
   unit can be diffed against a known-good one to locate the marker.
7. **TCP-1501** — best-effort read-only cross-check; prints the manual
   engineering-menu steps if the card shell can't open a socket.

## The verdict

- **LOCKED / CP TRIPPED** — a live lock marker was found (non-empty FSC
  `illegal/*`, a CP/SVM DTC, a `Vin St. 0`, or an off-baseline State).
- **Paired baseline + ground-truth check** — the CM Report looks paired and no
  live marker was found, *but that line can be stale*. The deciding question is
  put to the operator: **is the unit actually working right now?** If it is
  dead / limp, the line is stale and the unit is CP-locked — send the bundle.
- **Indeterminate** — no clean baseline and no explicit marker; send the bundle.

## Why read-only

This is the diagnostic half of the CLI-only `cp-exception` module. Use it to see
whether a unit is actually CP-locked before deciding anything. It cannot change
protection state and cannot brick the unit — it only reads.
