// Service worker V.A.B.S: l'interfaccia resta apribile anche a PC spento (mostra la guida «accendi la presa»).
const CACHE = "vabs-__VABS_VER__";   // versione messa dal server: ogni aggiornamento butta la cache vecchia
const SHELL = ["/", "/manifest.json", "/icon-192.png", "/icon-512.png", "/apple-touch-icon.png"];
self.addEventListener("install", e => e.waitUntil(caches.open(CACHE).then(c => c.addAll(SHELL)).then(() => self.skipWaiting())));
self.addEventListener("activate", e => e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k)))).then(() => self.clients.claim())));
self.addEventListener("fetch", e => {
  const u = new URL(e.request.url);
  if (e.request.method !== "GET" || u.origin !== location.origin || u.pathname.startsWith("/api/")) return;  // API: mai in cache
  const key = u.pathname === "/" ? "/" : u.pathname;
  e.respondWith(fetch(e.request).then(r => {
    if (r.ok && SHELL.includes(key)) { const copy = r.clone(); caches.open(CACHE).then(c => c.put(key, copy)); }
    return r;
  }).catch(() => caches.match(key)));
});
// Notifiche push (G2): il PC manda il messaggio cifrato; se l'app è aperta e visibile non serve disturbare.
self.addEventListener("push", e => {
  let d = {}; try { d = e.data ? e.data.json() : {}; } catch (x) { d = {body: e.data ? e.data.text() : ""}; }
  e.waitUntil(self.clients.matchAll({type: "window", includeUncontrolled: true}).then(cs => {
    // app aperta davanti: salta solo ciò che la chat mostra già (risposte, Sì/No); lavori e dispositivi si notificano sempre
    if ((d.tag === "reply" || d.tag === "confirm") && cs.some(c => c.visibilityState === "visible" && c.focused)) return;
    return self.registration.showNotification(d.title || "V.A.B.S", {body: d.body || "", tag: d.tag || "vabs", renotify: true,
      icon: "/icon-192.png", badge: "/icon-192.png", data: {url: d.url || "/"}, requireInteraction: d.tag === "confirm" || d.tag === "device-new",
      actions: d.tag === "device-new" ? [{action: "block", title: "⛔ Blocca"}, {action: "ok", title: "Lascia"}] : []});
  }));
});
self.addEventListener("notificationclick", e => {
  e.notification.close();
  const url = (e.notification.data && e.notification.data.url) || "/";
  const nm = url.match(/^\/#nuovo-([0-9a-f]{16})$/);   // «Blocca» direttamente dalla notifica
  if (nm && e.action === "ok") {   // «Lascia entrare» (col link pubblico il dispositivo aspetta questo)
    e.waitUntil(fetch("/api/devices/admit", {method: "POST", credentials: "same-origin",
      headers: {"Content-Type": "application/json", "X-Vabs": "1"}, body: JSON.stringify({id: nm[1], ok: true})}));
    return;
  }
  if (nm && e.action === "block") {
    e.waitUntil(fetch("/api/devices/block", {method: "POST", credentials: "same-origin",
      headers: {"Content-Type": "application/json", "X-Vabs": "1"}, body: JSON.stringify({id: nm[1], ok: true})})
      .then(r => self.registration.showNotification(r.ok ? "Dispositivo bloccato" : "Blocco non riuscito: apri l'app",
        {body: r.ok ? "Non può più usare V.A.B.S." : "", tag: "device-new", icon: "/icon-192.png", data: {url: url}})));
    return;
  }
  e.waitUntil(self.clients.matchAll({type: "window", includeUncontrolled: true}).then(cs => {
    const c = cs.find(c => new URL(c.url).origin === location.origin);
    if (c) { c.postMessage({open: url}); return c.focus(); }   // apri ciò che la notifica indica
    return self.clients.openWindow(url);
  }));
});
