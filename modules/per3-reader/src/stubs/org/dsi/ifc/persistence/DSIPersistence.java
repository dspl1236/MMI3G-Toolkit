package org.dsi.ifc.persistence;

import org.dsi.ifc.base.DSIFatalException;
import org.dsi.ifc.base.DSINonFatalException;
import org.dsi.ifc.global.DSIGlobal;

/**
 * Compile-time stub of org.dsi.ifc.persistence.DSIPersistence, modelled on the
 * K0942_3 firmware interface (javap of lsd.jxe converted by jxe2jar): these 13
 * methods plus DSIBase's 8. The device build does not use this stub: build.sh
 * compiles against the firmware's own classes (LSD_JAR). It is here for the
 * offline tests and tools/verify_stubs_vs_dsi.py. NEVER package it.
 *
 * All reads are fire-and-forget: the value arrives later through
 * DSIPersistenceListener.read*(ns, address, value, errorCode). The GEM's
 * PersistenceAccessor passes false for the boolean, and so does per3-reader.
 */
public interface DSIPersistence extends DSIGlobal {
    void writeInt(int namespace, long address, int value, boolean b) throws DSINonFatalException, DSIFatalException;

    void readInt(int namespace, long address, boolean b) throws DSINonFatalException, DSIFatalException;

    void writeBuffer(int namespace, long address, byte[] value, boolean b) throws DSINonFatalException, DSIFatalException;

    void readBuffer(int namespace, long address, boolean b) throws DSINonFatalException, DSIFatalException;

    void writeString(int namespace, long address, String value, boolean b) throws DSINonFatalException, DSIFatalException;

    void readString(int namespace, long address, boolean b) throws DSINonFatalException, DSIFatalException;

    void writeArray(int namespace, long address, int[] value, boolean b) throws DSINonFatalException, DSIFatalException;

    void readArray(int namespace, long address, boolean b) throws DSINonFatalException, DSIFatalException;

    void enterEngineeringSession(int session) throws DSINonFatalException, DSIFatalException;

    void exitEngineeringSession(int session) throws DSINonFatalException, DSIFatalException;

    void getVisibleSystemLanguages() throws DSINonFatalException, DSIFatalException;

    void flushSQLDatabase(boolean b) throws DSINonFatalException, DSIFatalException;

    void setSQLDatabaseMedium(int medium) throws DSINonFatalException, DSIFatalException;
}
