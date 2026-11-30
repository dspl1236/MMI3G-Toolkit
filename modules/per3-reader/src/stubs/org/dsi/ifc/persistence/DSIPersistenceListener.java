package org.dsi.ifc.persistence;

import org.dsi.ifc.base.DSIListener;

/**
 * Compile-time stub of org.dsi.ifc.persistence.DSIPersistenceListener, modelled
 * on the K0942_3 firmware interface: these 12 methods plus
 * DSIListener.asyncException = 13 abstract methods. Per3Reader implements all of
 * them (and a few that exist only on other trains; harmless). NEVER package it.
 *
 * Error codes seen in the GEM's FakePersistence: 0 OK, 1 no namespace,
 * 2 no data at address, 5 unexpected type.
 */
public interface DSIPersistenceListener extends DSIListener {
    void updateActiveSQLDatabaseMedium(int medium, int errorCode);

    void updateGlobalPersistenceAvailabilityStatus(int status, int errorCode);

    void writeInt(int namespace, long address, int errorCode);

    void readInt(int namespace, long address, int value, int errorCode);

    void writeBuffer(int namespace, long address, int errorCode);

    void readBuffer(int namespace, long address, byte[] value, int errorCode);

    void writeString(int namespace, long address, int errorCode);

    void readString(int namespace, long address, String value, int errorCode);

    void writeArray(int namespace, long address, int errorCode);

    void readArray(int namespace, long address, int[] value, int errorCode);

    void getVisibleSystemLanguages(String languages);

    void flushSQLDatabase(int errorCode);
}
