package com.elu.jarvis;

import android.content.Context;

/**
 * Thin reflection wrapper around the Chaquopy runtime (com.chaquo.python.*).
 *
 * Why reflection: build tools that do not run the Chaquopy Gradle plugin
 * (for example CodeAssist's built-in builder) do not put the Chaquopy Java
 * classes on the compile classpath, so direct imports fail with
 * "The import com.chaquo cannot be resolved". Going through reflection lets
 * the Java code compile everywhere; when the app is built with real Gradle +
 * Chaquopy the classes are present at runtime and everything works normally.
 */
final class PythonRuntime {
    private PythonRuntime() {}

    /** True only when the app was built with the Chaquopy plugin. */
    static boolean isAvailable() {
        try {
            Class.forName("com.chaquo.python.Python");
            return true;
        } catch (Throwable t) {
            return false;
        }
    }

    static boolean isStarted() {
        try {
            return (Boolean) Class.forName("com.chaquo.python.Python").getMethod("isStarted").invoke(null);
        } catch (Throwable t) {
            return false;
        }
    }

    static void start(Context context) throws Exception {
        Class<?> python = Class.forName("com.chaquo.python.Python");
        if ((Boolean) python.getMethod("isStarted").invoke(null)) return;
        Class<?> platformType = Class.forName("com.chaquo.python.Python$Platform");
        Class<?> androidPlatform = Class.forName("com.chaquo.python.android.AndroidPlatform");
        Object platform = androidPlatform.getConstructor(Context.class).newInstance(context);
        python.getMethod("start", platformType).invoke(null, platform);
    }

    /** Calls module.function(args...) in the embedded Python interpreter. */
    static void call(String module, String function, Object... args) throws Exception {
        Class<?> python = Class.forName("com.chaquo.python.Python");
        Class<?> pyObject = Class.forName("com.chaquo.python.PyObject");
        Object instance = python.getMethod("getInstance").invoke(null);
        Object mod = python.getMethod("getModule", String.class).invoke(instance, module);
        pyObject.getMethod("callAttr", String.class, Object[].class).invoke(mod, function, (Object) args);
    }
}
