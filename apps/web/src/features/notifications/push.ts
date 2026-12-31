import { api, unwrap } from "@/lib/api/client";

export function isPushSupported(): boolean {
  return "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;
}

export async function getSubscription(): Promise<PushSubscription | null> {
  const registration = await navigator.serviceWorker.getRegistration();
  return (await registration?.pushManager.getSubscription()) ?? null;
}

/** Ask for permission, subscribe this browser and register it with the API. */
export async function enablePush(publicKey: string): Promise<void> {
  if ((await Notification.requestPermission()) !== "granted") {
    throw new Error("Notifications are blocked. Allow them in your browser's site settings.");
  }
  await navigator.serviceWorker.register("/sw.js");
  const registration = await navigator.serviceWorker.ready;
  const subscription = await registration.pushManager
    .subscribe({ userVisibleOnly: true, applicationServerKey: publicKey })
    .catch(() => {
      throw new Error("Your browser couldn't turn on notifications.");
    });
  await registerSubscription(subscription);
}

/** Safe to repeat. Moves a browser that already allowed notifications to the current session. */
export async function registerSubscription(subscription: PushSubscription): Promise<void> {
  const { endpoint, keys } = subscription.toJSON();
  await unwrap(
    api.POST("/v1/push", {
      body: {
        endpoint: endpoint ?? "",
        keys: { p256dh: keys?.p256dh ?? "", auth: keys?.auth ?? "" },
      },
    }),
  );
}

export async function disablePush(): Promise<void> {
  const subscription = await getSubscription();
  if (!subscription) return;
  await unwrap(api.POST("/v1/push/unsubscribe", { body: { endpoint: subscription.endpoint } }));
  await subscription.unsubscribe();
}
