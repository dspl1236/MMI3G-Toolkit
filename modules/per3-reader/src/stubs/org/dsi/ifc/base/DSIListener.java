package org.dsi.ifc.base;

/**
 * Compile-time stub of org.dsi.ifc.base.DSIListener (K0942_3). JDSI's
 * JDSIActivator tracks services registered under exactly this class name and
 * takes a listener only if it has the DEVICE_NAME (String) and DEVICE_INSTANCE
 * (Integer) properties. NEVER package it.
 */
public interface DSIListener {
    // (ILjava/lang/String;I)V; the meaning of the two ints is not established.
    void asyncException(int code1, String message, int code2);
}
