//! macOS-specific popover window configuration so the panel appears above the menu bar.

use crate::popover_trace::trace as popover_trace;
use std::sync::atomic::{AtomicBool, Ordering};

static WINDOW_CONFIGURED: AtomicBool = AtomicBool::new(false);

#[cfg(target_os = "macos")]
use objc2::MainThreadMarker;
#[cfg(target_os = "macos")]
use objc2_app_kit::{
    NSApplication, NSColor, NSFloatingWindowLevel, NSWindow, NSWindowCollectionBehavior,
};
#[cfg(target_os = "macos")]
use tauri::WebviewWindow;

/// Apply NSWindow popover settings once (defer until first open so webview init is stable).
pub fn ensure_popover_window_configured<R: tauri::Runtime>(window: &WebviewWindow<R>) {
    if WINDOW_CONFIGURED.load(Ordering::SeqCst) {
        popover_trace("Activation: NSWindow already configured");
        return;
    }
    popover_trace("Activation: configure_popover_window (first open)");
    if window.ns_window().is_ok() {
        configure_popover_window(window);
        WINDOW_CONFIGURED.store(true, Ordering::SeqCst);
    } else {
        popover_trace("Activation: configure deferred (ns_window unavailable)");
    }
}

/// Raise the app and popover window so a borderless panel is actually visible.
#[cfg(target_os = "macos")]
pub(crate) fn activate_app_for_popover<R: tauri::Runtime>(
    window: &WebviewWindow<R>,
    _popover: &crate::PopoverState,
) {
    popover_trace("Activation: start");
    ensure_popover_window_configured(window);
    let Some(mtm) = MainThreadMarker::new() else {
        popover_trace("Activation: fallback (not main thread) — no NSApplication.activate");
        popover_trace("Window.show()");
        let _ = window.show();
        popover_trace("Window.focus()");
        let _ = window.set_focus();
        return;
    };
    let app = NSApplication::sharedApplication(mtm);
    popover_trace("Activation: NSApplication.activate(front)");
    #[allow(deprecated)]
    app.activateIgnoringOtherApps(true);
    app.activate();
    let _ = window.set_always_on_top(true);
    if let Ok(ns_ptr) = window.ns_window() {
        if !ns_ptr.is_null() {
            unsafe {
                let ns_window: &NSWindow = &*ns_ptr.cast();
                ns_window.makeKeyAndOrderFront(None);
            }
            popover_trace("Activation: NSWindow.makeKeyAndOrderFront");
        }
    }
    popover_trace("Window.show()");
    let _ = window.show();
    popover_trace("Window.focus()");
    let _ = window.set_focus();
    popover_trace("Activation: complete");
}

#[cfg(target_os = "macos")]
fn apply_floating_clear_style<R: tauri::Runtime>(window: &WebviewWindow<R>) -> bool {
    if MainThreadMarker::new().is_none() {
        return false;
    }
    let Ok(ns_ptr) = window.ns_window() else {
        return false;
    };
    if ns_ptr.is_null() {
        return false;
    }
    unsafe {
        let ns_window: &NSWindow = &*ns_ptr.cast();
        ns_window.setLevel(NSFloatingWindowLevel);
        let behavior = NSWindowCollectionBehavior::CanJoinAllSpaces
            | NSWindowCollectionBehavior::FullScreenAuxiliary;
        ns_window.setCollectionBehavior(behavior);
        ns_window.setHasShadow(true);
        ns_window.setOpaque(false);
        ns_window.setBackgroundColor(Some(&NSColor::clearColor()));
    }
    true
}

/// Configure the webview window as a floating popover (above menu bar, all spaces).
#[cfg(target_os = "macos")]
pub fn configure_popover_window<R: tauri::Runtime>(window: &WebviewWindow<R>) {
    if !apply_floating_clear_style(window) {
        popover_trace("Activation: configure FAILED (ns_window unavailable)");
        return;
    }
    popover_trace("Activation: NSFloatingWindowLevel + clear background");
}

#[cfg(not(target_os = "macos"))]
pub(crate) fn activate_app_for_popover<R: tauri::Runtime>(
    window: &WebviewWindow<R>,
    popover: &crate::PopoverState,
) {
    popover_trace("Activation: start (non-macOS)");
    ensure_popover_window_configured(window);
    let _ = window.set_always_on_top(true);
    popover_trace("Window.show()");
    let _ = window.show();
    popover_trace("Window.focus()");
    let _ = window.set_focus();
}

#[cfg(not(target_os = "macos"))]
pub fn configure_popover_window<R: tauri::Runtime>(_window: &WebviewWindow<R>) {}

static HUD_WINDOW_CONFIGURED: AtomicBool = AtomicBool::new(false);

/// Apply NSWindow settings for the floating progress HUD (non-activating, all spaces).
pub fn ensure_hud_window_configured<R: tauri::Runtime>(window: &WebviewWindow<R>) {
    if HUD_WINDOW_CONFIGURED.load(Ordering::SeqCst) {
        return;
    }
    if window.ns_window().is_ok() {
        configure_hud_window(window);
        HUD_WINDOW_CONFIGURED.store(true, Ordering::SeqCst);
    }
}

/// Show the HUD above other windows without stealing focus from the user's app.
#[cfg(target_os = "macos")]
pub fn present_hud_window<R: tauri::Runtime>(window: &WebviewWindow<R>) {
    ensure_hud_window_configured(window);
    let _ = window.set_always_on_top(true);
    if MainThreadMarker::new().is_some() {
        if let Ok(ns_ptr) = window.ns_window() {
            if !ns_ptr.is_null() {
                unsafe {
                    let ns_window: &NSWindow = &*ns_ptr.cast();
                    ns_window.orderFrontRegardless();
                }
            }
        }
    }
    let _ = window.show();
}

#[cfg(not(target_os = "macos"))]
pub fn present_hud_window<R: tauri::Runtime>(window: &WebviewWindow<R>) {
    let _ = window.set_always_on_top(true);
    let _ = window.show();
}

#[cfg(target_os = "macos")]
pub fn configure_hud_window<R: tauri::Runtime>(window: &WebviewWindow<R>) {
    let _ = apply_floating_clear_style(window);
}

#[cfg(not(target_os = "macos"))]
pub fn configure_hud_window<R: tauri::Runtime>(_window: &WebviewWindow<R>) {}