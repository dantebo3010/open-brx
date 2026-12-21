import Foundation
import WebKit
import Capacitor

/**
 * B21: WebView debugging switch, iOS half. UserDefaults holds the phone's stored choice; `load()`
 * applies it to the Capacitor WKWebView through `isInspectable` before the page runs, same shape as
 * the Android plugin (BrxDebugPlugin.java: SharedPreferences + `WebView.setWebContentsDebuggingEnabled`).
 *
 * `isInspectable` needs iOS 16.4 (WWDC 2023); the bench phone (an iPhone X) is on iOS 16.x, which may
 * sit below that floor. Below it there is no such switch on this OS, so `get`/`set` report
 * `supported: false` rather than pretending the toggle did something. The JS side (app/src/webdebug.js)
 * treats that as its own state, `'unsupported'`, distinct from `enabled`/`disabled`, and the ⓘ panel's
 * DEVELOPER row shows it as UNSUPPORTED with the button disabled, never as an error.
 *
 * Uncompiled: this repo builds Swift only on a MacBook (no Xcode on this box), so treat this file as
 * reviewed-but-unverified until an iOS build exercises it (`iphone-build` skill).
 */
@objc(BrxDebugPlugin)
public class BrxDebugPlugin: CAPPlugin, CAPBridgedPlugin {
    public let identifier = "BrxDebugPlugin"
    public let jsName = "BrxDebug"
    public let pluginMethods: [CAPPluginMethod] = [
        CAPPluginMethod(name: "get", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "set", returnType: CAPPluginReturnPromise)
    ]

    // The default (no stored choice yet) is `plugins.BrxDebug.defaultOn` in capacitor.config.json, the one
    // switch for Android and iOS (BrxDebugPlugin.java reads the same key). A public release sets it to false
    // (app/RELEASING.md). The fallback is used only when the key is missing.
    static let fallbackDefaultOn = true
    private var defaultOn: Bool { getConfig().getBoolean("defaultOn", BrxDebugPlugin.fallbackDefaultOn) }
    private let key = "brx_debug_webview_debugging"

    private var supported: Bool {
        if #available(iOS 16.4, *) { return true }
        return false
    }

    private func stored() -> Bool {
        let d = UserDefaults.standard
        if d.object(forKey: key) == nil { return defaultOn }
        return d.bool(forKey: key)
    }

    private func apply(_ on: Bool) {
        guard #available(iOS 16.4, *) else { return }
        DispatchQueue.main.async { [weak self] in
            self?.bridge?.webView?.isInspectable = on
        }
    }

    private func state() -> [String: Any] {
        let sup = supported
        return [
            "enabled": sup && stored(),
            "forced": false,
            "defaultOn": defaultOn,
            "supported": sup
        ]
    }

    override public func load() {
        if supported { apply(stored()) }
    }

    @objc func get(_ call: CAPPluginCall) {
        call.resolve(state())
    }

    @objc func set(_ call: CAPPluginCall) {
        guard supported else { call.resolve(state()); return }
        guard let on = call.getBool("enabled") else { call.reject("enabled (boolean) is required"); return }
        UserDefaults.standard.set(on, forKey: key)
        apply(on)
        call.resolve(state())
    }
}
