package de.dreisoft.lsd;

import java.util.Dictionary;

import org.osgi.framework.ServiceRegistration;

/**
 * Compile-time stub (K0942_3 signatures). The framework's implementation,
 * de.dreisoft.lsd.ServiceDelegator, builds a ServiceInfo for the bundle that is
 * registering a service; the ServiceInfo constructor registers it at once.
 * NEVER package this stub.
 */
public interface IServiceDelegator {
    ServiceRegistration createServiceRegistration(String clazz, Object service, Dictionary properties);

    ServiceRegistration createServiceRegistration(String[] clazzes, Object service, Dictionary properties);
}
