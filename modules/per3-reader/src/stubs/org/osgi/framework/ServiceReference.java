package org.osgi.framework;

/**
 * Compile-time stub. The firmware interface also has getBundle() and
 * getUsingBundles(); per3-reader uses none of these methods. NEVER package it.
 */
public interface ServiceReference {
    Object getProperty(String key);

    String[] getPropertyKeys();
}
