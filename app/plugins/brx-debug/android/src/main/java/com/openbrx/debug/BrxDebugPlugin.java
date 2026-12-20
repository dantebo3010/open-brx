package com.openbrx.debug;

import android.content.Context;
import android.content.SharedPreferences;
import android.content.pm.ApplicationInfo;
import android.webkit.WebView;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;

/**
 * B21: WebView debugging (chrome://inspect, the CDP forward) is a switch on the phone, not a build choice.
 * Capacitor builds the WebView inspectable only on a debuggable APK (capacitor.config.json sets no
 * `webContentsDebuggingEnabled`); plugins load after that, so load() applies the stored choice before the page
 * runs. The switch is process-wide and takes effect at once.
 *
 * The default (no stored choice yet) is `plugins.BrxDebug.defaultOn` in capacitor.config.json, the one switch
 * for Android and iOS. A public release sets it to false (app/RELEASING.md).
 */
@CapacitorPlugin(name = "BrxDebug")
public class BrxDebugPlugin extends Plugin {
    /** Used only when capacitor.config.json has no `plugins.BrxDebug.defaultOn`. Tony 2026-09-25: on while MVP is built. */
    static final boolean FALLBACK_DEFAULT_ON = true;
    private static final String PREFS = "brx_debug";
    private static final String KEY = "webview_debugging";

    private SharedPreferences prefs() {
        return getContext().getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }

    private boolean defaultOn() { return getConfig().getBoolean("defaultOn", FALLBACK_DEFAULT_ON); }

    private boolean stored() { return prefs().getBoolean(KEY, defaultOn()); }

    private void apply(boolean on) {
        getActivity().runOnUiThread(() -> WebView.setWebContentsDebuggingEnabled(on));
    }

    /** A debuggable APK (the `android:apk` debug build) is always inspectable: Chromium ignores OFF there. */
    private boolean forced() {
        return (getContext().getApplicationInfo().flags & ApplicationInfo.FLAG_DEBUGGABLE) != 0;
    }

    private JSObject state() {
        JSObject out = new JSObject();
        out.put("enabled", forced() || stored());
        out.put("forced", forced());
        out.put("defaultOn", defaultOn());
        return out;
    }

    @Override
    public void load() {
        super.load();
        apply(stored());
    }

    @PluginMethod
    public void get(PluginCall call) { call.resolve(state()); }

    @PluginMethod
    public void set(PluginCall call) {
        Boolean on = call.getBoolean("enabled");
        if (on == null) { call.reject("enabled (boolean) is required"); return; }
        prefs().edit().putBoolean(KEY, on).apply();
        apply(on);
        call.resolve(state());
    }
}
