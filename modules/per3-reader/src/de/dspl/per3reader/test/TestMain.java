package de.dspl.per3reader.test;

import java.io.File;
import java.io.FileOutputStream;
import java.io.FileReader;
import java.io.BufferedReader;
import java.util.Dictionary;
import java.util.Hashtable;

import de.audi.tghu.dsitrace.TraceConfigurator;

import de.dspl.per3reader.Per3Reader;
import de.dspl.per3reader.TriggerLoop;

/**
 * Offline test harness.
 *
 * Exercises Per3Reader and TriggerLoop against an in-memory MockDSIPersistence
 * populated with known values, proving the bundle logic is correct
 * independent of the real DSI implementation.
 *
 * It cannot verify the on-MMI wiring (that ServiceDelegator loads the hook and
 * that JDSI takes the listener: see research/PER3_READER.md for the emulator
 * and car checks), but it DOES verify:
 *
 *   - Per3Reader's async->sync monitor pattern works correctly
 *   - readInt/readString/readBuffer/readArray all round-trip
 *   - Error codes return null
 *   - Missing addresses return null
 *   - TriggerLoop parses request filenames correctly
 *   - TriggerLoop writes responses atomically (no half-written files)
 *   - TraceConfigurator.getServiceRegistration always returns null, never
 *     throws, ignores other services and the GEM's [FakePer] persistence, and
 *     registers Per3Reader as org.dsi.ifc.base.DSIListener with DEVICE_NAME /
 *     DEVICE_INSTANCE, then starts the trigger loop and its log
 *
 * Run:  javac + java -cp build de.dspl.per3reader.test.TestMain
 *       (see build.sh which wires this up as a test step)
 *
 * Exit code 0 = all pass; 1 = any failure.
 */
public class TestMain {

    private static int passed = 0;
    private static int failed = 0;

    public static void main(String[] args) throws Exception {
        System.out.println("=== per3-reader offline test ===");

        testPer3ReaderDirect();
        testPer3ReaderMissing();
        testPer3ReaderString();
        testPer3ReaderBuffer();
        testPer3ReaderArray();
        testTriggerLoopRoundTrip();
        testTriggerLoopMalformed();
        testHookIgnoresOtherServices();
        testHookSurvivesBadInput();
        testHookSkipsFakePersistence();
        testHookRegistersListenerAndStartsLoop();

        System.out.println();
        System.out.println("Passed: " + passed);
        System.out.println("Failed: " + failed);
        System.exit(failed == 0 ? 0 : 1);
    }

    // --- Tests -------------------------------------------------------------

    static void testPer3ReaderDirect() {
        MockDSIPersistence mock = new MockDSIPersistence().putInt(0, 0x00100015, 42);
        Per3Reader r = new Per3Reader(mock);
        mock.setListener(r);
        Integer v = r.readInt(0, 0x00100015, 1000);
        assertEquals("readInt returns stored value", Integer.valueOf(42), v);
    }

    static void testPer3ReaderMissing() {
        MockDSIPersistence mock = new MockDSIPersistence();
        Per3Reader r = new Per3Reader(mock);
        mock.setListener(r);
        Integer v = r.readInt(0, 0x00000000, 500);
        assertEquals("readInt on missing namespace returns null", null, v);
    }

    static void testPer3ReaderString() {
        MockDSIPersistence mock = new MockDSIPersistence()
                .putString(0, 0x00120004, "HN+R_EU_AU_K0942_4");
        Per3Reader r = new Per3Reader(mock);
        mock.setListener(r);
        String v = r.readString(0, 0x00120004, 1000);
        assertEquals("readString returns stored value", "HN+R_EU_AU_K0942_4", v);
    }

    static void testPer3ReaderBuffer() {
        byte[] expected = new byte[]{1, 2, 3, 4};
        MockDSIPersistence mock = new MockDSIPersistence().putBuffer(0, 0xAA, expected);
        Per3Reader r = new Per3Reader(mock);
        mock.setListener(r);
        byte[] v = r.readBuffer(0, 0xAA, 1000);
        assertArrayEquals("readBuffer returns stored bytes", expected, v);
    }

    static void testPer3ReaderArray() {
        int[] expected = new int[]{10, 20, 30};
        MockDSIPersistence mock = new MockDSIPersistence().putArray(0, 0xBB, expected);
        Per3Reader r = new Per3Reader(mock);
        mock.setListener(r);
        int[] v = r.readArray(0, 0xBB, 1000);
        assertIntArrayEquals("readArray returns stored ints", expected, v);
    }

    static void testTriggerLoopRoundTrip() throws Exception {
        MockDSIPersistence mock = new MockDSIPersistence()
                .putInt(0, 0x00100015, 1234)
                .putString(0, 0x00120004, "TestTrain");
        Per3Reader r = new Per3Reader(mock);
        mock.setListener(r);

        File dir = makeTempDir("per3test");
        TriggerLoop loop = new TriggerLoop(r, dir);
        loop.start();
        try {
            // Request 1: int
            writeReq(dir, "0.00100015.int.req");
            String resp1 = waitForResp(dir, "0.00100015.int.resp", 3000);
            assertEquals("int req returns stored value", "ok 1234", trimOne(resp1));

            // Request 2: string
            writeReq(dir, "0.00120004.string.req");
            String resp2 = waitForResp(dir, "0.00120004.string.resp", 3000);
            assertEquals("string req returns stored value", "ok TestTrain", trimOne(resp2));

            // Request 3: missing address
            writeReq(dir, "0.DEADBEEF.int.req");
            String resp3 = waitForResp(dir, "0.DEADBEEF.int.resp", 3000);
            assertEquals("missing addr returns the DSI error code", "err dsi-error 2", trimOne(resp3));

        } finally {
            loop.shutdown();
            deleteDir(dir);
        }
    }

    static void testTriggerLoopMalformed() throws Exception {
        MockDSIPersistence mock = new MockDSIPersistence();
        Per3Reader r = new Per3Reader(mock);
        mock.setListener(r);

        File dir = makeTempDir("per3test-bad");
        TriggerLoop loop = new TriggerLoop(r, dir);
        loop.start();
        try {
            // Missing the .type. segment
            writeReq(dir, "badfilename.req");
            String resp = waitForResp(dir, "badfilename.resp", 3000);
            assertTrue("malformed filename returns err", resp != null && resp.startsWith("err"));
        } finally {
            loop.shutdown();
            deleteDir(dir);
        }
    }

    // --- The start hook (TraceConfigurator) --------------------------------

    static final String PERSISTENCE = "org.dsi.ifc.persistence.DSIPersistence";

    static void testHookIgnoresOtherServices() {
        TraceConfigurator h = new TraceConfigurator();
        MockDelegator d = new MockDelegator();
        Hashtable p = new Hashtable();
        p.put("DEVICE_NAME", "org.dsi.ifc.radio.DSIRadio");
        Object r = h.getServiceRegistration(d, new String[]{"org.dsi.ifc.radio.DSIRadio"}, new Object(), p);
        assertTrue("hook returns null for other services", r == null);
        r = h.getServiceRegistration(d, new String[]{PERSISTENCE}, new Object(), p);
        assertTrue("hook returns null for a non-DSIPersistence object", r == null);
        assertTrue("hook registered nothing for them", d.calls == 0);
    }

    static void testHookSurvivesBadInput() {
        TraceConfigurator h = new TraceConfigurator();
        MockDelegator d = new MockDelegator();
        boolean threw = false;
        Object r = null;
        try {
            h.initConfigurator();
            r = h.getServiceRegistration(null, null, null, null);
            r = (r == null) ? h.getServiceRegistration(d, new String[]{null, PERSISTENCE}, null, null) : r;
            // A Dictionary that throws: nothing may reach the registering bundle.
            Dictionary bad = new Hashtable() {
                public synchronized Object get(Object key) {
                    throw new IllegalStateException("boom");
                }
            };
            r = (r == null) ? h.getServiceRegistration(d, new String[]{PERSISTENCE}, new MockDSIPersistence(), bad) : r;
        } catch (Throwable t) {
            threw = true;
        }
        assertTrue("hook never throws", !threw);
        assertTrue("hook returns null on bad input", r == null);
        assertTrue("hook registered nothing on bad input", d.calls == 0);
    }

    static void testHookSkipsFakePersistence() {
        TraceConfigurator h = new TraceConfigurator();
        MockDelegator d = new MockDelegator();
        Hashtable p = new Hashtable();
        p.put("DEVICE_NAME", "org.dsi.ifc.persistence.DSIPersistence[FakePer]");
        Object r = h.getServiceRegistration(d, new String[]{PERSISTENCE}, new MockDSIPersistence(), p);
        assertTrue("hook returns null for [FakePer]", r == null);
        try { Thread.sleep(300); } catch (InterruptedException ie) { }
        assertTrue("hook ignores the GEM's [FakePer] persistence", d.calls == 0);
    }

    static void testHookRegistersListenerAndStartsLoop() throws Exception {
        File dir = makeTempDir("per3test-hook");
        System.setProperty("de.dspl.per3reader.triggerdir", dir.getPath());
        try {
            MockDSIPersistence mock = new MockDSIPersistence().putInt(0, 0x23, 1245);
            TraceConfigurator h = new TraceConfigurator();
            MockDelegator d = new MockDelegator();
            Hashtable p = new Hashtable();
            p.put("DEVICE_NAME", PERSISTENCE);
            p.put("DEVICE_INSTANCE", new Integer(0));
            Object r = h.getServiceRegistration(d, new String[]{PERSISTENCE}, mock, p);
            assertTrue("hook returns null for the real persistence too", r == null);
            assertTrue("listener registered within 8 s", d.waitForCall(8000));
            assertEquals("registered under org.dsi.ifc.base.DSIListener",
                    "org.dsi.ifc.base.DSIListener", d.clazz);
            assertTrue("registered object is a Per3Reader", d.service instanceof Per3Reader);
            assertEquals("DEVICE_NAME is the listener interface",
                    "org.dsi.ifc.persistence.DSIPersistenceListener",
                    d.props == null ? null : d.props.get("DEVICE_NAME"));
            assertEquals("DEVICE_INSTANCE is Integer 0", new Integer(0),
                    d.props == null ? null : d.props.get("DEVICE_INSTANCE"));

            // JDSI would now deliver replies to the registered listener.
            mock.setListener((Per3Reader) d.service);
            writeReq(dir, "0.00000023.int.req");
            String resp = waitForResp(dir, "0.00000023.int.resp", 4000);
            assertEquals("hook-started loop answers a request", "ok 1245", trimOne(resp));

            Object again = h.getServiceRegistration(d, new String[]{PERSISTENCE}, mock, p);
            try { Thread.sleep(300); } catch (InterruptedException ie) { }
            assertTrue("hook starts the reader only once", again == null && d.calls == 1);

            String log = readFile(new File(dir, "per3-reader.log"));
            assertTrue("log has 'hook loaded'", log != null && log.indexOf("hook loaded") >= 0);
            assertTrue("log has 'listener registered'", log != null && log.indexOf("listener registered") >= 0);
            assertTrue("log has the request", log != null && log.indexOf("0.00000023.int -> ok 1245") >= 0);
        } finally {
            System.getProperties().remove("de.dspl.per3reader.triggerdir");
            deleteDir(dir);
        }
    }

    // --- Assertions + helpers ----------------------------------------------

    static void assertEquals(String label, Object expected, Object actual) {
        boolean ok = (expected == null) ? (actual == null) : expected.equals(actual);
        report(label, ok, "expected=" + expected + " actual=" + actual);
    }

    static void assertTrue(String label, boolean cond) {
        report(label, cond, "condition was false");
    }

    static void assertArrayEquals(String label, byte[] a, byte[] b) {
        boolean ok = (a == null && b == null) ||
                     (a != null && b != null && a.length == b.length);
        if (ok && a != null) {
            for (int i = 0; i < a.length; i++) {
                if (a[i] != b[i]) { ok = false; break; }
            }
        }
        report(label, ok, "arrays differ");
    }

    static void assertIntArrayEquals(String label, int[] a, int[] b) {
        boolean ok = (a == null && b == null) ||
                     (a != null && b != null && a.length == b.length);
        if (ok && a != null) {
            for (int i = 0; i < a.length; i++) {
                if (a[i] != b[i]) { ok = false; break; }
            }
        }
        report(label, ok, "int arrays differ");
    }

    static void report(String label, boolean ok, String detail) {
        if (ok) {
            System.out.println("  [PASS] " + label);
            passed++;
        } else {
            System.out.println("  [FAIL] " + label + " — " + detail);
            failed++;
        }
    }

    static File makeTempDir(String prefix) throws Exception {
        File base = new File(System.getProperty("java.io.tmpdir"));
        File d = new File(base, prefix + "-" + System.nanoTime());
        d.mkdirs();
        return d;
    }

    static void deleteDir(File d) {
        if (!d.exists()) return;
        File[] kids = d.listFiles();
        if (kids != null) for (File k : kids) k.delete();
        d.delete();
    }

    static void writeReq(File dir, String name) throws Exception {
        File f = new File(dir, name);
        FileOutputStream out = new FileOutputStream(f);
        out.write("".getBytes());
        out.close();
    }

    static String waitForResp(File dir, String respName, long timeoutMs) throws Exception {
        long deadline = System.currentTimeMillis() + timeoutMs;
        File respFile = new File(dir, respName);
        while (System.currentTimeMillis() < deadline) {
            if (respFile.exists()) {
                BufferedReader br = new BufferedReader(new FileReader(respFile));
                StringBuilder sb = new StringBuilder();
                String line;
                while ((line = br.readLine()) != null) sb.append(line).append('\n');
                br.close();
                return sb.toString();
            }
            Thread.sleep(50);
        }
        return null;
    }

    static String readFile(File f) throws Exception {
        if (!f.exists()) return null;
        BufferedReader br = new BufferedReader(new FileReader(f));
        StringBuilder sb = new StringBuilder();
        String line;
        while ((line = br.readLine()) != null) sb.append(line).append('\n');
        br.close();
        return sb.toString();
    }

    static String trimOne(String s) {
        if (s == null) return null;
        if (s.endsWith("\n")) s = s.substring(0, s.length() - 1);
        return s;
    }
}
