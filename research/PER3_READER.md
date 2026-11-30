# Reading per3 / DSI persistence values from outside Java

## The short version

The MMI3G per3 / keyValue namespace — where the car-device list, CAN
assignments, feature enable bits, version strings, and adaptation values
all live — is **DSI-only**. It is reachable from inside the J9 Java VM via
`org.dsi.ifc.persistence.DSIPersistence`, and not reachable from a shell
script.

There is no `per3_read` CLI binary. Early drafts of this toolkit's
`variant-dump` and `long-coding` shell scripts referenced one as if it
existed; that was incorrect and has since been removed. Anyone who checked
the scripts out before audit pass 2 (commit `f488ab7`) would have seen
them dutifully return `n/a` for every address — the fallback branch of a
path that never resolved.

This document captures what's actually required, which path we chose, and
what remains to validate on real hardware.

## What per3 / DSI actually is

From the decompiled `de.audi.tghu.development.eis.PersistenceAccessor`
class (see `research/decompiled/`):

```java
public class PersistenceAccessor {
    protected DSIPersistence persistence;
    protected DSIPersistence fakePersistence;

    protected void _poll_fp(int n, int n2, long[] lArray)
            throws DSINonFatalException, DSIFatalException {
        for (int i = 0; i < lArray.length; ++i) {
            switch (n) {
                case 0: this.fakePersistence.readInt(n2, lArray[i], false);    continue;
                case 3: this.fakePersistence.readString(n2, lArray[i], false); continue;
                // ...
            }
        }
    }
}
```

The interface comes from `org.dsi.ifc.persistence.DSIPersistence`, backed
by a native QNX IPC channel served by Harman-Becker's persistence daemon.
The Java client resolves a service reference, issues typed reads
(`readInt`, `readString`, `readBuffer`, `readArray`), and gets back the value stored at
a given `(namespace, address)` pair.

**Namespaces.** In a GEM screen, `value int per 3 0x00000023` reads
namespace **3**, address `0x00000023`: the GEM's `KeyvalueParser` takes the
number after `per` as the namespace (`Integer.decode`), and
`PersistenceAccessor` passes it to `readInt(namespace, address, false)`.
The value type (int, String, buffer, array) is separate from the
namespace. Most GEM addresses are in namespace 3 ("per 3"; GPS uses
"per 7"), so `per3_read.sh` defaults to 3. (An earlier version of this
note listed 0/3/4 as int/string/table namespaces; those are the
PersistenceAccessor's type codes 0/3/4/5, not namespaces.)

Addresses within per3 are 32-bit. Well-known ranges:

| Range                        | Purpose                                  |
|------------------------------|------------------------------------------|
| `0x00000000` – `0x000FFFFF`  | System / live sensor data                |
| `0x00100000` – `0x0010FFFF`  | Car-device list (installed feature bits) |
| `0x00110000` – `0x001100FF`  | Spare-part / identification strings      |
| `0x00120000` – `0x001200FF`  | Version / counters                       |
| `0x00140000` – `0x001400FF`  | CAN-bus assignment (Komfort vs Dash)     |
| `0x00150000` – `0x001500FF`  | Telephony / feature settings             |

## What you CANNOT do

- **Shell out to a per3 binary.** There isn't one.
- **Read persistence files directly off the filesystem.** The per3
  namespace is mediated by the DSI daemon, which owns the
  representation on disk (it's not plain files; the persistence layer
  handles encoding, locking, and caching).
- **Use sloginfo to fish values out.** sloginfo only has what processes
  chose to log. Adaptation values aren't emitted to syslog.

## What you CAN do — three paths

### Path A: native C binary that speaks DSI IPC

**Status:** not built. Research project.

Requires:

1. DSI header files (`dsi/ifc/persistence.h`, etc.) — **not publicly
   shipped.** Part of the Harman-Becker SDK.
2. Reverse-engineer the IPC protocol from the DSI native library that
   the Java side calls into (`strings` + Ghidra on whatever `.so`
   exports `Java_org_dsi_ifc_persistence_*` symbols).
3. Identify the dispatch channel name the persistence daemon registers
   under (a path like `_PATH_DSI_PERSISTENCE` or similar).
4. Cross-compile against QNX 6.3 SH4. A QNX 6.5 SP1 VM will get you
   close; target libraries can be pulled from the firmware image.

Output would be a ~10 KB binary that runs instantly, callable from any
shell script like:

```bash
per3_read 0x00100015    # returns an integer
per3_read --string 0x00120004    # returns the train name
```

That's the nicest solution. It is also weeks of RE work.

### Path B: Java CLI running on the existing J9 VM

**Status:** not built. Low effort — the pieces are already in
`research/decompiled/`.

The MMI's `lsd.sh` script starts J9 with `dsi.jar` on the classpath. A
small Java main class can use the same APIs our GEM screens use:

```java
public class Per3Read {
    public static void main(String[] args) {
        int ns = Integer.parseInt(args[0], 16);
        int addr = Integer.parseInt(args[1], 16);
        DSIPersistence p = /* resolve via OSGi service registry */;
        long[] out = new long[1];
        p.readInt(ns, addr, out, false);
        System.out.println(out[0]);
    }
}
```

Wrapper shell script:

```bash
#!/bin/ksh
exec /usr/apps/j9/bin/j9 \
    -cp /mnt/efs-system/lsd/dsi.jar:/mnt/efs-system/scripts/common/per3_read.jar \
    com.dspl.Per3Read "$@"
```

Trade-off: JVM startup is ~5 seconds per invocation. Fine for batch
dumps, painful for interactive scripts. The right fix for that is
Path C (keep the JVM warm).

### Path C: a resident hook inside the HMI's Java VM

**Status: IMPLEMENTED (alpha).** Checked offline and in the emulator;
not yet run on a car. See `modules/per3-reader/`.

A small jar installed in Harman-Becker's `DSITracer.jar` slot starts with
the HMI, registers as a DSI persistence listener, and answers reads through
request files on the SD card: a shell script drops a request file into a
known directory, the hook performs the DSI read, and writes a result file
the script reads back. No JVM start-up per query, since the hook is
resident.

## Current toolkit position

- `long-coding` ships GEM screens that render per3 values live; they run
  inside the Java VM and work.
- `variant-dump` captures what a shell CAN see directly. It deliberately
  does not invent a per3 reader.
- `per3-reader` (alpha) ships Path C, below.

## How per3-reader starts (K0942_3, MU9411)

The first version (0.1) shipped an OSGi `Bundle-Activator`. Nothing ever
started it: the LSD framework starts bundles only from the activator list
inside `lsd.jxe` (`resources/bundles.properties`) and never reads a jar's
`MANIFEST.MF`. Even started, JDSI would not have called it back (wrong
service name, no `DEVICE_INSTANCE`), and J9 would have refused its
class-version-51 classes. Version 0.2 starts another way:

1. `lsd.sh` puts `/lsd/DSITracer.jar` first on J9's `-Xbootclasspath`
   (it only tests that the file exists). per3_install.sh installs
   `per3-reader.jar` under that name.
2. The framework's `de.dreisoft.lsd.ServiceDelegator`, in its static
   initialiser, loads the class named by the property
   `de.audi.tghu.serviceDelegateConfigurator`, default
   `de.audi.tghu.dsitrace.TraceConfigurator`. If it implements
   `de.dreisoft.lsd.IServiceDelegateConfigurator`, it is instantiated and
   `initConfigurator()` is called. That whole block is wrapped in
   `catch Throwable`: a class that fails to load or init leaves the HMI
   untraced and otherwise unchanged. Harman's own tracer of that name is
   inert in production (its embedded config has no appender, so its
   `initConfigurator()` throws and is dropped).
3. per3-reader's `TraceConfigurator` then sees every `registerService()`
   in the VM through `getServiceRegistration()`. That call is **not**
   guarded by the framework, so ours catches `Throwable`, never blocks,
   never calls DSI on the caller's thread, and always returns `null`
   (null: the framework registers the service as it would anyway).
4. When JDSI registers `org.dsi.ifc.persistence.DSIPersistence` (not the
   GEM's `[FakePer]` one), the hook starts a thread. After 5 s that
   thread registers `Per3Reader` the way the GEM does:
   `IServiceDelegator.createServiceRegistration("org.dsi.ifc.base.DSIListener",
   reader, {DEVICE_NAME="org.dsi.ifc.persistence.DSIPersistenceListener",
   DEVICE_INSTANCE=new Integer(0)})`. JDSI's tracker on
   `org.dsi.ifc.base.DSIListener` takes it, and persistence replies reach
   it from then on.
5. A trigger loop (lowest priority, every 0.5 s) looks for
   `/mnt/sdcard10t12/per3req`, `/mnt/sdcard20t12/per3req`, then
   `/tmp/per3req` (tried once with `mkdirs`, since `/tmp` is
   `/dev/shmem`), on every poll, so a card can go in after boot.

Build: class version 46.0 (the GEM's), `javac -source 1.3 -target 1.2`
from JDK 8, against the firmware's own class library (`lsd.jxe` converted
by jxe2jar; local only, never committed): see `build.sh`. The unit's J9 2.3
has the Foundation 1.0 library, so no `StringBuilder`,
`Integer.valueOf(int)` or `Long.valueOf(long)`, no generics or other Java 5
syntax. `tests/test_per3_reader.py` checks the committed jar for this.

### Request files

| | |
|---|---|
| Request | `<dir>/{ns}.{addr-hex}.{type}.req` (type `int`, `string`, `buffer`, `array`; content ignored) |
| Reply | `<dir>/{ns}.{addr-hex}.{type}.resp`: `ok <value>` or `err <reason>` (5 s DSI timeout) |
| Log | `<dir>/per3-reader.log`. J9's stderr does not reach slogger, so `sloginfo` shows nothing. Lines from before a directory was found (the hook loads before the cards are mounted) are kept in memory and written when one is. |

A card is mounted read-only until something remounts it (`copie_scr.sh`
does): `per3_read.sh` remounts the card if it cannot write its request,
and the hook leaves a request alone (no DSI read) until it can write the
reply.

## Install, undo, and what it replaces

- `per3_install.sh` (the per3-reader card): checks Harman's jar
  (`cksum` 3265465785 598809 on K0942_3), copies it to the card as
  `var/backup/DSITracer.jar`, renames it to `DSITracer.jar.bak` on flash
  (a rename needs no free space; efs-system has about 1.7 MB free), installs
  `per3-reader.jar`, and checks every copy with `cksum`, rolling back if
  one differs. It makes `<card>/per3req`.
- `per3_restore.sh` (the separate **per3-reader-restore** card): puts the
  `.bak` back, or else the card copy (this card or either SD slot,
  Harman's preferred), or else empties the slot, and checks the result.
  It runs from the SD autorun, which does not need the HMI. Build it
  before installing.
- While per3-reader is installed, DSI tracing through
  `/HBpersistence/dsiTraceSettings.properties` is unavailable (it needs
  Harman's tracer).

## How to verify

Offline (no unit):

1. `JAVA_HOME=<jdk8> LSD_JAR=<lsd.jar from jxe2jar> bash modules/per3-reader/build.sh`:
   compiles against the firmware classes, checks every class is 46.0 and
   only our two packages are packaged, and runs the offline tests
   (`MockDSIPersistence`, and the hook against a mock delegator:
   never throws, returns null, registers with `DEVICE_NAME` /
   `DEVICE_INSTANCE`, starts the loop).
2. A link check of the jar against `lsd.jar` and the unit's other
   bootclasspath jars (every referenced class, method and field resolves,
   every interface method is implemented).

In the emulator (`mmi-emu`, booting the A6's own flash, K0942_3; done
2026-11-30 with 0.2.0):

1. Install: a builder-made per3-reader card inserted after boot ran through
   the unit's own autorun (`proc_scriptlauncher`, `copie_scr.sh`, `run.sh`).
   Its log showed Harman's jar recognised (cksum 3265465785 598809), the card
   copy checked, the `.bak` made and the new jar checked. The card copy is
   byte-identical to the firmware's `DSITracer.jar`.
2. Boot with per3-reader in the slot: J9 loaded the hook and `per3-reader.log`
   read `hook loaded (ServiceDelegator)` at 8.4 s, `DSIPersistence registered`
   at 9.6 s and `listener registered` at 16.3 s (the unit's clock, ms in the
   log). The HMI came up: the screen at 198 s was pixel-identical to a run
   without per3-reader.
3. Reads: a card inserted at 140 s ran `per3_read.sh`. Every request got a
   `.resp` within about a second, so JDSI delivers persistence replies to the
   hook's listener: namespace 3, `0x00100015` gave `ok 0`; namespace 3,
   `0x00000023` gave `err dsi-error 6`; namespace 3, `0x00120004` (string)
   gave `err dsi-error 5`; namespace 0, `0x00000023` gave `err dsi-error 2`.
   Whether 6 and 5 come from what the emulator does not model (live IOC
   values) or would also come on a car is not known.
4. Restore: a per3-reader-restore card put the `.bak` back, and its check
   found Harman's cksum.

The emulator cannot show whether the values match a car's, or how the hook
behaves over a long drive.

On the car (needs the owner's go-ahead; restore card built first):

1. Install with the per3-reader card; check its `var/per3-install-*.log`
   (cksums, `.bak`, card copy).
2. Reboot; check that the HMI comes up normally (radio, nav, GEM).
3. With the install card in a slot, after the HMI is up:
   `per3req/per3-reader.log` should have `hook loaded`,
   `DSIPersistence registered` and `listener registered`.
4. Read a value: `ksh <card>/scripts/per3_read.sh int 0x00000023`
   (battery voltage x 100 mV; namespace 3 by default) should print
   `ok <n>` within a few seconds, matching a GEM screen that shows
   `int per 3 0x00000023` (gauges-dashboard, can-scanner). Note any
   `err dsi-error N` codes.
5. Then run the restore card, reboot, and check its log says Harman's jar
   is back.

## How other modules should call it

per3-reader copies its scripts to `/mnt/efs-system/scripts/Per3Reader/`.
Modules that want per3 values should stay useful when it is not
installed:

```bash
P3=/mnt/efs-system/scripts/Per3Reader/per3_read.sh
if [ -f "$P3" ] && R="$(ksh "$P3" int 0x00100015)"; then
    VAL="${R#ok }"
else
    VAL="n/a (per3-reader not installed or not answering)"
fi
```

## Credits

- `research/decompiled/de/audi/tghu/development/eis/PersistenceAccessor.java`
  and `SystemAccessor.java`: the Java API surface; the GEM's
  `DevelopmentApp` for the listener registration.
- `research/PER3_ADDRESS_MAP.md`: the address map extracted from the
  factory ESD files.
- The start mechanism, JDSI's listener matching and the J9 limits come
  from an offline analysis of the A6's K0942_3 firmware (`lsd.jxe`,
  `lsd.sh`, the J9 libraries).
