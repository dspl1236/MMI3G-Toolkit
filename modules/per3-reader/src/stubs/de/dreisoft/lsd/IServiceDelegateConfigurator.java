package de.dreisoft.lsd;

import java.util.Dictionary;

import org.osgi.framework.ServiceRegistration;

/**
 * Compile-time stub of the LSD framework's service-delegate hook (in lsd.jxe).
 * Signatures from javap of the K0942_3 firmware class (public interface).
 *
 * de.dreisoft.lsd.ServiceDelegator loads the class named by the system property
 * de.audi.tghu.serviceDelegateConfigurator (default
 * de.audi.tghu.dsitrace.TraceConfigurator), calls initConfigurator() once, and
 * then calls getServiceRegistration() for every registerService() in the VM.
 *
 * NEVER package this stub: per3-reader.jar sits first on -Xbootclasspath and
 * would shadow the framework's own interface.
 */
public interface IServiceDelegateConfigurator {
    void initConfigurator();

    ServiceRegistration getServiceRegistration(IServiceDelegator delegator,
            String[] clazzes, Object service, Dictionary properties);
}
