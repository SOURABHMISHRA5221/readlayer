// Gloss service worker (finals w1-reach). It does two things: makes the app installable (which
// is what gives Android "Share to Gloss") and shows the weekly digest notification.
//
// It caches nothing and has no fetch listener at all, so the browser never starts it for a page
// load: every page, API call and podcast audio request goes to the network exactly as it does
// without a worker, and Hosting's cache rules (decision 69 E) keep deciding what is fresh.
// Chrome no longer needs a fetch handler to offer install (checked: no installability errors).
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (event) => event.waitUntil(self.clients.claim()));

var DIGEST_URL = "/digest";
var TITLE = "Your week in Gloss";
var BODY = "Your digest is ready.";

// A local path only: a push can never send the reader to another site.
function localPath(value) {
  return typeof value === "string" && /^\/[A-Za-z0-9\-_/]*$/.test(value) ? value : DIGEST_URL;
}

// The API sends a data-only message: { data: { title, body, url } }. A notification is shown for
// every push, whatever arrives: iOS withdraws a subscription that receives a push silently.
self.addEventListener("push", (event) => {
  var data = {};
  try {
    data = (event.data && event.data.json().data) || {};
  } catch (e) {
    data = {};
  }
  event.waitUntil(
    self.registration.showNotification(typeof data.title === "string" ? data.title : TITLE, {
      body: typeof data.body === "string" ? data.body : BODY,
      icon: "/icons/gloss-192.png",
      badge: "/icons/gloss-192.png",
      tag: "gloss-digest", // a new digest replaces an unread one
      data: { url: localPath(data.url) },
    }),
  );
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  var path = localPath(event.notification.data && event.notification.data.url);
  event.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((windows) => {
      var open = windows.find((w) => new URL(w.url).origin === self.location.origin);
      if (!open) return self.clients.openWindow(path);
      return open.focus().then((w) => (w && w.navigate ? w.navigate(path) : self.clients.openWindow(path)));
    }),
  );
});
