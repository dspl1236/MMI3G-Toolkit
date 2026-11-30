package de.dspl.per3reader;

import java.util.HashMap;

import org.dsi.ifc.persistence.DSIPersistence;
import org.dsi.ifc.persistence.DSIPersistenceListener;

/**
 * Synchronous read wrapper around the async DSIPersistence API.
 *
 * DSIPersistence's read methods are fire-and-forget; results arrive later
 * via DSIPersistenceListener callbacks. This class registers itself AS a
 * listener (TraceConfigurator registers it with JDSI as an
 * org.dsi.ifc.base.DSIListener) and blocks the calling thread
 * on a per-(ns, address) monitor until the callback fires.
 *
 * Usage:
 *   Per3Reader r = new Per3Reader(dsiPersistence);
 *   Integer v = r.readInt(0, 0x00100015, 5000);   // 5 s timeout
 *   String s = r.readString(0, 0x00120004, 5000);
 *
 * Callback error codes (observed in FakePersistence):
 *     0  OK
 *     1  no namespace
 *     2  no data found at address
 *     5  unexpected type
 *   any non-zero errcode causes the waiting caller to receive null;
 *   lastError() then says why ("dsi-error N", "timeout", "exception ...").
 *
 * Thread-safety: concurrent reads of different addresses run in parallel.
 * Two concurrent reads of the same address do not share a result: the second
 * issue() replaces the first caller's Pending, so the first one times out.
 * The file-trigger loop handles one request at a time, so this does not arise
 * (and lastError() is meant for that one-at-a-time use).
 *
 * Every listener of the persistence service gets every reply (the HMI's own
 * storage provider and the GEM's listener get ours, and we get theirs);
 * replies nobody here is waiting for are ignored.
 */
public class Per3Reader implements DSIPersistenceListener {

    public static final long DEFAULT_TIMEOUT_MS = 5000L;

    private final DSIPersistence dsi;
    private final HashMap pending = new HashMap();
    private volatile String lastError = null;

    public Per3Reader(DSIPersistence dsi) {
        this.dsi = dsi;
    }

    /** Why the last read returned null: "timeout", "dsi-error N" or "exception ...". */
    public String lastError() {
        return lastError;
    }

    // --- Public synchronous read API ---------------------------------------

    public Integer readInt(int ns, long address, long timeoutMs) {
        Pending p = issue(ns, address);
        try {
            dsi.readInt(ns, address, false);
        } catch (Throwable t) {
            complete(ns, address, null, "exception " + t);
            return null;
        }
        return (Integer) await(p, timeoutMs);
    }

    public String readString(int ns, long address, long timeoutMs) {
        Pending p = issue(ns, address);
        try {
            dsi.readString(ns, address, false);
        } catch (Throwable t) {
            complete(ns, address, null, "exception " + t);
            return null;
        }
        return (String) await(p, timeoutMs);
    }

    public byte[] readBuffer(int ns, long address, long timeoutMs) {
        Pending p = issue(ns, address);
        try {
            dsi.readBuffer(ns, address, false);
        } catch (Throwable t) {
            complete(ns, address, null, "exception " + t);
            return null;
        }
        return (byte[]) await(p, timeoutMs);
    }

    public int[] readArray(int ns, long address, long timeoutMs) {
        Pending p = issue(ns, address);
        try {
            dsi.readArray(ns, address, false);
        } catch (Throwable t) {
            complete(ns, address, null, "exception " + t);
            return null;
        }
        return (int[]) await(p, timeoutMs);
    }

    // --- DSIPersistenceListener callbacks ----------------------------------

    public void readInt(int ns, long address, int value, int errorCode) {
        if (errorCode == 0) complete(ns, address, new Integer(value), null);
        else complete(ns, address, null, "dsi-error " + errorCode);
    }

    public void readString(int ns, long address, String value, int errorCode) {
        if (errorCode == 0) complete(ns, address, value, null);
        else complete(ns, address, null, "dsi-error " + errorCode);
    }

    public void readArray(int ns, long address, int[] value, int errorCode) {
        if (errorCode == 0) complete(ns, address, value, null);
        else complete(ns, address, null, "dsi-error " + errorCode);
    }

    public void readBuffer(int ns, long address, byte[] value, int errorCode) {
        if (errorCode == 0) complete(ns, address, value, null);
        else complete(ns, address, null, "dsi-error " + errorCode);
    }

    // Write acks — we don't issue writes from the reader, but the listener
    // interface requires these methods. No-op is safe.
    public void writeInt(int ns, long address, int errorCode)    { /* no-op */ }
    public void writeString(int ns, long address, int errorCode) { /* no-op */ }
    public void writeArray(int ns, long address, int errorCode)  { /* no-op */ }
    public void writeBuffer(int ns, long address, int errorCode) { /* no-op */ }

    // Not in the K0942_3 interface (13 methods), but seen on the GEM's
    // PersistenceListener in other trains: kept so the class still satisfies
    // a listener interface that has them. Harmless where they do not exist.
    public void readIntSet(int ns, long address, int[] values, int errorCode) { /* no-op */ }
    public void readStringSet(int ns, long address, String[] values, int errorCode) { /* no-op */ }
    public void writeIntSet(int ns, long address, int errorCode) { /* no-op */ }
    public void writeStringSet(int ns, long address, int errorCode) { /* no-op */ }

    // Error + system-state callbacks. asyncException is logged to the trigger
    // directory's per3-reader.log (J9's stderr does not reach slogger).
    public void asyncException(int ns, String message, int errorCode) {
        TriggerLoop.log("asyncException " + ns + " " + errorCode + " msg=" + message);
    }
    public void updateDTCErrorMemoryStatus(int status, int errorCode) { /* no-op */ }
    public void flushSQLDatabase(int errorCode) { /* no-op */ }
    public void getVisibleSystemLanguages(String languages) { /* no-op */ }
    public void updateActiveSQLDatabaseMedium(int medium, int errorCode) { /* no-op */ }
    public void updateGlobalPersistenceAvailabilityStatus(int status, int errorCode) { /* no-op */ }

    // --- Internals ---------------------------------------------------------

    private Long keyOf(int ns, long address) {
        return new Long((((long) ns) << 32) | (address & 0xFFFFFFFFL));
    }

    private Pending issue(int ns, long address) {
        lastError = null;
        Pending p = new Pending();
        synchronized (pending) {
            pending.put(keyOf(ns, address), p);
        }
        return p;
    }

    private void complete(int ns, long address, Object value, String error) {
        Pending p;
        synchronized (pending) {
            p = (Pending) pending.remove(keyOf(ns, address));
        }
        if (p != null) {
            if (error != null) lastError = error;
            synchronized (p) {
                p.value = value;
                p.done = true;
                p.notifyAll();
            }
        }
    }

    private Object await(Pending p, long timeoutMs) {
        long deadline = System.currentTimeMillis() + timeoutMs;
        synchronized (p) {
            while (!p.done) {
                long left = deadline - System.currentTimeMillis();
                if (left <= 0) {
                    lastError = "timeout";
                    return null;
                }
                try {
                    p.wait(left);
                } catch (InterruptedException ie) {
                    lastError = "interrupted";
                    return null;
                }
            }
            return p.value;
        }
    }

    private static class Pending {
        volatile boolean done = false;
        volatile Object value = null;
    }
}
