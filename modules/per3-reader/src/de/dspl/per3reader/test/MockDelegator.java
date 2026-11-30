package de.dspl.per3reader.test;

import java.util.Dictionary;

import org.osgi.framework.ServiceRegistration;

import de.dreisoft.lsd.IServiceDelegator;

/**
 * Records createServiceRegistration calls, as the framework's ServiceDelegator
 * would receive them from TraceConfigurator. Offline tests only.
 */
public class MockDelegator implements IServiceDelegator {

    public volatile int calls = 0;
    public volatile String clazz = null;
    public volatile Object service = null;
    public volatile Dictionary props = null;

    public synchronized ServiceRegistration createServiceRegistration(String c, Object s, Dictionary p) {
        calls++;
        clazz = c;
        service = s;
        props = p;
        notifyAll();
        return null;
    }

    public synchronized ServiceRegistration createServiceRegistration(String[] c, Object s, Dictionary p) {
        return createServiceRegistration(c.length > 0 ? c[0] : null, s, p);
    }

    public synchronized boolean waitForCall(long timeoutMs) throws InterruptedException {
        long deadline = System.currentTimeMillis() + timeoutMs;
        while (calls == 0) {
            long left = deadline - System.currentTimeMillis();
            if (left <= 0) return false;
            wait(left);
        }
        return true;
    }
}
