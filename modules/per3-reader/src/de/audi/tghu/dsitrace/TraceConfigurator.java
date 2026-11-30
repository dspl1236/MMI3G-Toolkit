package de.audi.tghu.dsitrace;

import java.util.Dictionary;
import java.util.Hashtable;

import org.dsi.ifc.persistence.DSIPersistence;
import org.osgi.framework.ServiceRegistration;

import de.dreisoft.lsd.IServiceDelegateConfigurator;
import de.dreisoft.lsd.IServiceDelegator;
import de.dspl.per3reader.Per3Reader;
import de.dspl.per3reader.TriggerLoop;

/**
 * per3-reader's start hook. It takes this name because the LSD framework asks
 * for it: de.dreisoft.lsd.ServiceDelegator.&lt;clinit&gt; does
 * Class.forName(System.getProperty("de.audi.tghu.serviceDelegateConfigurator",
 * "de.audi.tghu.dsitrace.TraceConfigurator")), and when the class implements
 * IServiceDelegateConfigurator it instantiates it and calls initConfigurator().
 * lsd.sh puts /lsd/DSITracer.jar first on -Xbootclasspath, so installing
 * per3-reader.jar as DSITracer.jar makes this class the one it finds (Harman's
 * own tracer of the same name is inert in production: its embedded config has
 * no appender, so its initConfigurator throws and the framework drops it).
 *
 * Failure behaviour:
 * - Loading this class and initConfigurator(): the framework catches Throwable
 *   and carries on without a configurator.
 * - getServiceRegistration(): NOT guarded by the framework, and called for
 *   every registerService() in the HMI VM. It must never throw, never block,
 *   never call into DSI on the caller's thread, and always return null (null
 *   = the framework builds its normal ServiceInfo, i.e. registration is
 *   unchanged).
 *
 * Java 1.3 source, class version 46.0, Foundation 1.0 API only (see build.sh).
 */
public class TraceConfigurator implements IServiceDelegateConfigurator {

    private static final String PERSISTENCE = "org.dsi.ifc.persistence.DSIPersistence";
    private static final String DSI_LISTENER = "org.dsi.ifc.base.DSIListener";
    private static final String LISTENER_NAME = "org.dsi.ifc.persistence.DSIPersistenceListener";
    /** Delay before registering, so JDSI finishes setting up the adapter. */
    private static final long START_DELAY_MS = 5000L;

    private static volatile boolean started = false;

    public TraceConfigurator() {
    }

    public void initConfigurator() {
        try {
            TriggerLoop.log("hook loaded (ServiceDelegator)");
        } catch (Throwable t) {
            // nothing may escape: an exception here would only disable the hook
        }
    }

    public ServiceRegistration getServiceRegistration(IServiceDelegator delegator,
            String[] clazzes, Object service, Dictionary props) {
        try {
            if (started || clazzes == null || delegator == null) return null;
            for (int i = 0; i < clazzes.length; i++) {
                if (!PERSISTENCE.equals(clazzes[i])) continue;
                Object dev = (props == null) ? null : props.get("DEVICE_NAME");
                // The GEM's fake persistence registers under the same class name.
                if (dev != null && dev.toString().endsWith("[FakePer]")) return null;
                if (!(service instanceof DSIPersistence)) return null;
                started = true;
                final IServiceDelegator d = delegator;
                final DSIPersistence dsi = (DSIPersistence) service;
                Thread t = new Thread("per3-reader-init") {
                    public void run() {
                        startReader(d, dsi);
                    }
                };
                t.setDaemon(true);
                t.setPriority(Thread.MIN_PRIORITY);
                t.start();
                return null;
            }
        } catch (Throwable t) {
            // never disturb the registering bundle
        }
        return null;
    }

    static void startReader(IServiceDelegator delegator, DSIPersistence dsi) {
        try {
            TriggerLoop.log("DSIPersistence registered; listener in " + (START_DELAY_MS / 1000) + " s");
            Thread.sleep(START_DELAY_MS);
            Per3Reader reader = new Per3Reader(dsi);
            Hashtable p = new Hashtable();
            p.put("DEVICE_NAME", LISTENER_NAME);
            p.put("DEVICE_INSTANCE", new Integer(0));
            // ServiceInfo's constructor registers at once, on behalf of the bundle
            // that registered DSIPersistence (JDSI). JDSIActivator's tracker on
            // org.dsi.ifc.base.DSIListener then hands it to JDSIManager.addListener.
            delegator.createServiceRegistration(DSI_LISTENER, reader, p);
            TriggerLoop.log("listener registered");
            new TriggerLoop(reader).start();
        } catch (Throwable t) {
            TriggerLoop.log("start failed: " + t);
        }
    }
}
