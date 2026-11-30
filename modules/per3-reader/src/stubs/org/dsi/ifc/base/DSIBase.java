package org.dsi.ifc.base;

/**
 * Compile-time stub of org.dsi.ifc.base.DSIBase, the root of every DSI service
 * interface. Methods as in the K0942_3 firmware (lsd.jxe). NEVER package it.
 */
public interface DSIBase {
    String getServiceAdapterVersion();

    String getName();

    void setNotification(short[] attributes, DSIListener listener) throws DSIFatalException, DSINonFatalException;

    void setNotification(short attribute, DSIListener listener) throws DSIFatalException, DSINonFatalException;

    void setNotification(DSIListener listener) throws DSIFatalException, DSINonFatalException;

    void clearNotification(short[] attributes, DSIListener listener) throws DSIFatalException, DSINonFatalException;

    void clearNotification(short attribute, DSIListener listener) throws DSIFatalException, DSINonFatalException;

    void clearNotification(DSIListener listener) throws DSIFatalException, DSINonFatalException;
}
