// Registers the service worker that keeps the app shell for offline use (REQ-UIX-001). Production builds only,
// so development and tests always load fresh code.
export function registerServiceWorker(): void {
  if (!import.meta.env.PROD || typeof navigator === "undefined" || !("serviceWorker" in navigator)) return;
  window.addEventListener("load", () => { void navigator.serviceWorker.register("/sw.js").catch(() => {}); });
}
