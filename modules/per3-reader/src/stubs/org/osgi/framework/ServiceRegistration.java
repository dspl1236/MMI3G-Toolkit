package org.osgi.framework;

import java.util.Dictionary;

/** Compile-time stub (K0942_3 lsd.jxe signatures). NEVER package it. */
public interface ServiceRegistration {
    ServiceReference getReference();

    void setProperties(Dictionary properties);

    void unregister();
}
