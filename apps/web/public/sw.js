// Shows reminder notifications, including when the app is closed.
self.addEventListener("push", (event) => {
  const { title, body, tag } = event.data.json();
  event.waitUntil(self.registration.showNotification(title, { body, tag }));
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  event.waitUntil(
    self.clients
      .matchAll({ type: "window" })
      .then((open) => (open.length > 0 ? open[0].focus() : self.clients.openWindow("/"))),
  );
});
