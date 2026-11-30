#!/bin/bash
# ============================================================
# per3-reader build script
# ============================================================
# Builds per3-reader.jar, which per3_install.sh installs as
# /mnt/efs-system/lsd/DSITracer.jar (first on lsd.sh's -Xbootclasspath).
# The LSD framework's ServiceDelegator then loads our
# de.audi.tghu.dsitrace.TraceConfigurator by name (research/PER3_READER.md).
#
# The unit's VM is IBM J9 2.3 (2006) with the CDC Foundation 1.0 class
# library (about J2SE 1.3). The firmware's own jars are class version
# 45.3/46.0 and the GEM (46.0) runs on the car, so we build 46.0:
#   javac -source 1.3 -target 1.2
# That needs JDK 8 (JDK 9 and later cannot emit anything below 6/7), and
# -source 1.3 also makes javac use StringBuffer, not StringBuilder (absent on
# the unit), for string concatenation.
#
# javac compiles against the firmware's own classes, so it rejects any API the
# unit lacks (Integer.valueOf(int), String.format, java.util.concurrent ...):
#
#   JAVA_HOME  a JDK 8 (javac 1.8)
#   LSD_JAR    /lsd/lsd.jxe of the target firmware converted to a jar by
#              jxe2jar: java.*, org.osgi.*, org.dsi.*, de.dreisoft.lsd.*.
#              It is firmware: keep it local, NEVER commit it.
#
#   JAVA_HOME=/path/to/jdk8 LSD_JAR=/path/to/lsd.jar bash build.sh
#
# The stubs under src/stubs/ are for the offline tests only (built against
# the host JDK). They are never packaged: our jar comes first on the unit's
# bootclasspath and would shadow the framework's own interfaces.
# Works under Linux bash and Git Bash on Windows (javac.exe).
# ============================================================
set -e

HERE="$(cd "$(dirname "$0")" && pwd)"
cd "$HERE"

if [ -z "${JAVA_HOME:-}" ]; then
    echo "[build] ERROR: set JAVA_HOME to a JDK 8 (javac 1.8): JDK 9+ cannot emit class version 46.0" >&2
    exit 1
fi
if [ -z "${LSD_JAR:-}" ]; then
    echo "[build] ERROR: set LSD_JAR to the target firmware's /lsd/lsd.jxe converted by jxe2jar" >&2
    echo "[build]        (firmware code: keep it outside the repository, never commit it)" >&2
    exit 1
fi
if [ ! -f "$LSD_JAR" ]; then
    echo "[build] ERROR: LSD_JAR=$LSD_JAR: no such file" >&2
    exit 1
fi

JAVAC="$JAVA_HOME/bin/javac"
JAVA="$JAVA_HOME/bin/java"
JARTOOL="$JAVA_HOME/bin/jar"
JV="$("$JAVAC" -version 2>&1)"
case "$JV" in
    "javac 1.8"*) ;;
    *) echo "[build] ERROR: JAVA_HOME must be a JDK 8; $JAVAC says: $JV" >&2; exit 1 ;;
esac

OUT=build
DEV="$OUT/device"
TST="$OUT/test"
PKG="$OUT/jar"
JAR=per3-reader.jar

echo "[build] clean"
rm -rf "$OUT" "$JAR"
mkdir -p "$DEV" "$TST" "$PKG"

# --- device classes: firmware JCL + framework only, no stubs -------------
DEVICE_SOURCES="$(ls src/de/dspl/per3reader/*.java src/de/audi/tghu/dsitrace/*.java)"
echo "[build] javac (device, class version 46.0, against $LSD_JAR)"
# -bootclasspath: the firmware's java.* replaces the JDK's; -extdirs "": no
# JDK extensions; -classpath / -sourcepath: nothing but our own sources.
"$JAVAC" -source 1.3 -target 1.2 -encoding UTF-8 -Xlint:-options -nowarn \
    -bootclasspath "$LSD_JAR" -extdirs "" -classpath "$DEV" -sourcepath src \
    -implicit:none -d "$DEV" $DEVICE_SOURCES

for CLASS in de/audi/tghu/dsitrace/TraceConfigurator.class \
             de/dspl/per3reader/Per3Reader.class \
             de/dspl/per3reader/TriggerLoop.class; do
    [ -f "$DEV/$CLASS" ] || { echo "[build] FAIL: $CLASS not produced"; exit 1; }
done

# -sourcepath src would let javac compile a stub implicitly; -implicit:none
# stops that, and this makes sure: only our two packages may be in the output.
STRAY="$(cd "$DEV" && find . -name '*.class' | grep -v -e '^\./de/dspl/per3reader/' -e '^\./de/audi/tghu/dsitrace/' || true)"
if [ -n "$STRAY" ]; then
    echo "[build] FAIL: classes outside our packages: $STRAY"
    exit 1
fi

echo "[build] class versions"
for C in $(cd "$DEV" && find . -name '*.class' | sort); do
    V="$(od -An -tu1 -j4 -N4 "$DEV/$C" | tr -s ' ')"   # minor(2) major(2), big endian
    if [ "$V" != " 0 0 0 46" ]; then
        echo "[build] FAIL: $C has version bytes [$V], want 0 0 0 46 (46.0)"
        exit 1
    fi
    echo "       46.0 ${C#./}"
done

echo "[build] jar (de/dspl/per3reader + de/audi/tghu/dsitrace only)"
mkdir -p "$PKG/de/dspl/per3reader" "$PKG/de/audi/tghu/dsitrace"
cp "$DEV"/de/dspl/per3reader/*.class "$PKG/de/dspl/per3reader/"
cp "$DEV"/de/audi/tghu/dsitrace/TraceConfigurator*.class "$PKG/de/audi/tghu/dsitrace/"
"$JARTOOL" cfm "$JAR" MANIFEST.MF -C "$PKG" de

echo "[build] jar contents"
"$JARTOOL" tf "$JAR" | sort
if "$JARTOOL" tf "$JAR" | grep -q -e '^org/' -e '^java/' -e '^de/dreisoft/' -e '/test/'; then
    echo "[build] FAIL: firmware-named or test classes in the jar"
    exit 1
fi
echo "[build] done: $JAR ($(wc -c < "$JAR" | tr -d ' ') bytes)"

# --- offline tests: host JDK + stubs --------------------------------------
echo ""
echo "[test] javac (host JDK, stubs, test harness)"
"$JAVAC" -encoding UTF-8 -nowarn -d "$TST" \
    $(find src/de src/stubs -name '*.java')
echo "[test] running offline tests"
if "$JAVA" -cp "$TST" de.dspl.per3reader.test.TestMain; then
    echo "[test] PASS"
else
    echo "[test] FAIL (class files kept in $OUT/)"
    exit 1
fi

# builder/generate_manifest.py lists every file in the module folder, so the
# class files must not stay behind (KEEP_BUILD=1 keeps them for inspection).
[ -n "${KEEP_BUILD:-}" ] || rm -rf "$OUT"
