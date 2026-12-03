# cp-probe — read-only Component Protection probe

Reports the unit's Component-Protection state and **changes nothing**. It never
mounts anything read-write, writes nothing to the unit, and never touches the
gateway or any CP credential — the only output is a send-back bundle on the SD
card.

## Use

Build a card with this module, insert it into the running unit, wait ~30 s,
remove it, and read **`var/cp-probe-*.log`** (also shown on the Check card tab).
There are no guard files and no modes.

## What it reports

- **LOCK VERDICT** — from the latest `CM Report` in the security log:
  `Vin St 0` = VIN/pairing mismatch (**locked**), `1` = matched (**paired/OK**).
- Exception-list status and the current `/mnt/efs-extended/ExceptionList.txt`.
- FSC / VIN-binding presence and log hints.
- Any FAZIT the unit has logged about itself.
- A best-effort read-only TCP-1501 cross-check; if the card shell cannot open a
  socket it prints the manual engineering-menu / port-1501 steps instead.

## CM Report fields

```
CM Report: Pr.Md 0, EL St. 1, Vin St. 1, State 20
```
- `Vin St.` — VIN/pairing status (`1` = matched, `0` = mismatch/locked).
- `EL St.`  — exception-list status.
- `State`   — `20` (0x14) is fully operational.

## Why read-only

This is the diagnostic half of the CLI-only `cp-exception` module. Use it to see
whether a unit is actually CP-locked (`Vin St 0`) before deciding anything. It
cannot change protection state and cannot brick the unit — it only reads.
