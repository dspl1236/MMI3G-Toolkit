package de.dspl.per3reader;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.util.ArrayList;

/**
 * Background thread that polls a request directory for read requests and
 * writes responses.
 *
 * Request directory: the first of DIRS that exists, checked on every poll (a
 * card can go in after boot). per3_install.sh creates per3req on the install
 * card; per3_read.sh looks in the same places in the same order. /tmp is
 * /dev/shmem on the unit, where making a directory may not work: /tmp/per3req
 * is tried once and used only if it exists. The system property
 * de.dspl.per3reader.triggerdir overrides the list.
 *
 * Request file format (written by a shell script):
 *   Filename: {namespace}.{addr-hex}.{type}.req
 *     e.g. 0.00100015.int.req           -> namespace 0, addr 0x00100015, type int
 *          0.00120004.string.req        -> namespace 0, addr 0x00120004, type string
 *   Content: (ignored; the filename is the whole request)
 *
 * Response file format (written by us):
 *   Filename: {namespace}.{addr-hex}.{type}.resp
 *   Content: single line:
 *     ok <value>               -- success
 *     err <reason>             -- timeout, dsi-error <code>, exception <...>,
 *                                 malformed-filename, bad-number, unknown-type
 *
 * Atomicity: we write to .tmp then rename to .resp so a shell script can
 * safely poll for the final filename without ever seeing a half-written file.
 * If the rename fails, the .resp is written directly. A request whose reply
 * cannot be written (a card stays read-only until a script remounts it) waits
 * for a later poll, without a DSI read.
 *
 * Log: per3-reader.log in the request directory (J9's stderr does not reach
 * slogger). Lines logged before any directory is found (the hook loads early
 * in boot, before the cards are mounted) are kept in memory and written out
 * when one is.
 *
 * Polling: every 500 ms at the lowest thread priority.
 *
 * Java 1.3 source, Foundation 1.0 API only (see build.sh).
 */
public class TriggerLoop extends Thread {

    private static final long POLL_INTERVAL_MS = 500L;
    private static final long READ_TIMEOUT_MS = 5000L;
    /** Same list, same order, as per3_read.sh and per3_install.sh. */
    static final String[] DIRS = {
        "/mnt/sdcard10t12/per3req", "/mnt/sdcard20t12/per3req", "/tmp/per3req" };
    static final String LOG_NAME = "per3-reader.log";

    private static final Object LOG_LOCK = new Object();
    private static final int LOG_KEEP = 64;
    private static final String[] logRing = new String[LOG_KEEP];
    private static int logCount = 0;
    private static File logDir = null;
    private static boolean logSynced = false;
    private static boolean tmpTried = false;

    private final File fixedDir;
    private File requestDir;
    private String lastBlocked = null;
    private final Per3Reader reader;
    private volatile boolean running = true;

    /** The unit's loop: the request directory is looked for on every poll. */
    public TriggerLoop(Per3Reader reader) {
        this(reader, null);
    }

    /** A loop on one directory (offline tests). */
    public TriggerLoop(Per3Reader reader, File dir) {
        super("per3-reader-trigger-loop");
        this.reader = reader;
        this.fixedDir = dir;
        this.setDaemon(true);
        this.setPriority(Thread.MIN_PRIORITY);
    }

    public void shutdown() {
        running = false;
        this.interrupt();
    }

    static File pickDir() {
        String o = System.getProperty("de.dspl.per3reader.triggerdir");
        if (o != null && o.length() > 0) return new File(o);
        for (int i = 0; i < DIRS.length; i++) {
            File f = new File(DIRS[i]);
            if (f.isDirectory()) return f;
        }
        // /tmp = /dev/shmem: try to make the directory once, then only look.
        File t = new File(DIRS[DIRS.length - 1]);
        if (!tmpTried) {
            tmpTried = true;
            try {
                if (t.mkdirs()) log("made " + t.getPath());
            } catch (Throwable e) {
                // e.g. a SecurityException or an unsupported operation
            }
        }
        return t.isDirectory() ? t : null;
    }

    public void run() {
        log("trigger loop started");
        while (running) {
            try {
                File dir = (fixedDir != null) ? fixedDir : pickDir();
                if (dir != null && (requestDir == null || !dir.getPath().equals(requestDir.getPath()))) {
                    setLogDir(dir);
                    log("request directory " + dir.getPath());
                }
                requestDir = dir;
                File[] reqs = (requestDir == null) ? null : listRequests();
                if (reqs != null) {
                    for (int i = 0; i < reqs.length; i++) {
                        handleRequest(reqs[i]);
                    }
                }
                Thread.sleep(POLL_INTERVAL_MS);
            } catch (InterruptedException ie) {
                break;
            } catch (Throwable t) {
                // Swallow — never let one bad request file kill the loop
                log("trigger loop error: " + t);
                try { Thread.sleep(POLL_INTERVAL_MS); } catch (InterruptedException ie2) { break; }
            }
        }
    }

    private File[] listRequests() {
        if (!requestDir.isDirectory()) return null;
        String[] names = requestDir.list();
        if (names == null) return null;
        ArrayList matches = new ArrayList();
        for (int i = 0; i < names.length; i++) {
            if (names[i].endsWith(".req")) {
                matches.add(new File(requestDir, names[i]));
            }
        }
        File[] out = new File[matches.size()];
        for (int i = 0; i < out.length; i++) out[i] = (File) matches.get(i);
        return out;
    }

    private void handleRequest(File req) {
        String name = req.getName();
        // Strip .req
        String stem = name.substring(0, name.length() - 4);
        // Expect: {ns}.{addr-hex}.{type}
        String[] parts = split(stem, '.');
        File resp = new File(requestDir, stem + ".resp");
        File tmp = new File(requestDir, stem + ".tmp");

        // No reply can be written (a card is read-only until something remounts
        // it): leave the request for a later poll, without a DSI read.
        if (!canCreate(tmp)) {
            if (!name.equals(lastBlocked)) {
                lastBlocked = name;
                log("cannot write in " + requestDir.getPath() + " (read-only?): " + name + " waits");
            }
            return;
        }
        lastBlocked = null;

        String result;
        if (parts.length != 3) {
            result = "err malformed-filename";
        } else {
            int ns;
            long addr;
            try {
                ns = Integer.parseInt(parts[0]);
                addr = Long.parseLong(parts[1], 16);
            } catch (NumberFormatException nfe) {
                result = "err bad-number " + nfe.getMessage();
                finish(req, resp, tmp, stem, result);
                return;
            }

            String type = parts[2];
            if ("int".equals(type)) {
                Integer v = reader.readInt(ns, addr, READ_TIMEOUT_MS);
                result = (v == null) ? failure() : ("ok " + v.intValue());
            } else if ("string".equals(type)) {
                String v = reader.readString(ns, addr, READ_TIMEOUT_MS);
                result = (v == null) ? failure() : ("ok " + v);
            } else if ("buffer".equals(type)) {
                byte[] v = reader.readBuffer(ns, addr, READ_TIMEOUT_MS);
                result = (v == null) ? failure() : ("ok " + hex(v));
            } else if ("array".equals(type)) {
                int[] v = reader.readArray(ns, addr, READ_TIMEOUT_MS);
                result = (v == null) ? failure() : ("ok " + intArrayStr(v));
            } else {
                result = "err unknown-type " + type;
            }
        }
        finish(req, resp, tmp, stem, result);
    }

    private String failure() {
        String why = reader.lastError();
        return "err " + ((why == null) ? "no-value" : why);
    }

    private static boolean canCreate(File f) {
        try {
            new FileOutputStream(f).close();
            return true;
        } catch (Throwable t) {
            return false;
        }
    }

    private void finish(File req, File resp, File tmp, String stem, String result) {
        writeResp(resp, tmp, result);
        req.delete();
        log("request " + stem + " -> " + result);
    }

    private void writeResp(File resp, File tmp, String payload) {
        FileOutputStream out = null;
        try {
            out = new FileOutputStream(tmp);
            out.write(payload.getBytes("UTF-8"));
            out.write('\n');
            out.close();
            out = null;
            if (resp.exists()) resp.delete();
            if (!tmp.renameTo(resp)) {
                // rename may be unsupported (e.g. on /dev/shmem): write it directly
                out = new FileOutputStream(resp);
                out.write(payload.getBytes("UTF-8"));
                out.write('\n');
                out.close();
                out = null;
                tmp.delete();
            }
        } catch (IOException ioe) {
            log("writeResp failed: " + ioe.getMessage());
            if (out != null) try { out.close(); } catch (IOException ignore) { }
        }
    }

    // --- Log ------------------------------------------------------------------

    /** Log a line: to stderr, to memory, and to per3-reader.log once a directory is known. */
    public static void log(String msg) {
        String line = "[" + System.currentTimeMillis() + "] " + msg;
        try {
            System.err.println("[per3-reader] " + msg);
        } catch (Throwable t) {
            // ignore
        }
        synchronized (LOG_LOCK) {
            logRing[logCount % LOG_KEEP] = line;
            logCount++;
            if (logDir == null) return;
            if (logSynced) {
                logSynced = append(logDir, line + "\n");
            } else {
                replay();
            }
        }
    }

    /** A new log directory: it gets the lines kept in memory first. */
    static void setLogDir(File dir) {
        synchronized (LOG_LOCK) {
            logDir = dir;
            replay();
        }
    }

    /**
     * Write the lines kept in memory to the log directory. Until that works (a
     * card is mounted read-only until a script remounts it), every new line
     * tries again, so the start-up lines are not lost.
     */
    private static void replay() {
        int first = (logCount > LOG_KEEP) ? logCount - LOG_KEEP : 0;
        StringBuffer sb = new StringBuffer();
        sb.append("--- per3-reader log in ").append(logDir.getPath())
          .append(" (lines from memory, at most ").append(LOG_KEEP).append(")\n");
        for (int i = first; i < logCount; i++) {
            sb.append(logRing[i % LOG_KEEP]).append('\n');
        }
        logSynced = append(logDir, sb.toString());
    }

    private static boolean append(File dir, String text) {
        FileOutputStream o = null;
        try {
            o = new FileOutputStream(new File(dir, LOG_NAME).getPath(), true);
            o.write(text.getBytes("UTF-8"));
            o.close();
            o = null;
            return true;
        } catch (Throwable t) {
            // e.g. a read-only card: the lines stay in memory only
            return false;
        } finally {
            if (o != null) try { o.close(); } catch (Throwable ignore) { }
        }
    }

    // --- Tiny helpers (avoid pulling in large utility classes) --------------

    private static String[] split(String s, char delim) {
        ArrayList list = new ArrayList();
        int start = 0;
        for (int i = 0; i < s.length(); i++) {
            if (s.charAt(i) == delim) {
                list.add(s.substring(start, i));
                start = i + 1;
            }
        }
        list.add(s.substring(start));
        String[] out = new String[list.size()];
        for (int i = 0; i < out.length; i++) out[i] = (String) list.get(i);
        return out;
    }

    private static final char[] HEX = "0123456789abcdef".toCharArray();

    private static String hex(byte[] b) {
        StringBuffer sb = new StringBuffer(b.length * 2);
        for (int i = 0; i < b.length; i++) {
            sb.append(HEX[(b[i] >> 4) & 0xF]);
            sb.append(HEX[b[i] & 0xF]);
        }
        return sb.toString();
    }

    private static String intArrayStr(int[] a) {
        StringBuffer sb = new StringBuffer();
        for (int i = 0; i < a.length; i++) {
            if (i > 0) sb.append(',');
            sb.append(a[i]);
        }
        return sb.toString();
    }
}
