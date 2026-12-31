import { expect, test } from "@playwright/test";

test("simulated devices report gestures and failures", async ({ page }) => {
  await page.goto("/");
  await page
    .getByRole("button", { name: "devices", exact: true })
    .filter({ visible: true })
    .click();
  const earbuds = page.getByRole("region", { name: "Earbuds" });
  const activity = page.getByRole("region", { name: "Device activity" });
  const surface = earbuds.getByRole("button", { name: "Touch the earbuds" });

  await surface.click();
  await expect(activity.getByText("Earbuds: Tap")).toBeVisible();
  await surface.dblclick();
  await expect(activity.getByText("Earbuds: Double tap")).toBeVisible();
  await surface.press("Enter", { delay: 800 });
  await expect(activity.getByText("Earbuds: Press and hold")).toBeVisible();

  await earbuds.getByLabel("Wearing").uncheck();
  await surface.click({ force: true });
  await expect(earbuds.getByRole("status")).toHaveText("Connected, not worn");
  await expect(activity.getByRole("listitem")).toHaveCount(4);

  await earbuds.getByLabel("Wearing").check();
  await earbuds.getByRole("button", { name: "Drop connection" }).click();
  await expect(earbuds.getByRole("status")).toHaveText("Reconnecting…");
  await expect(earbuds.getByRole("status")).toHaveText("Connected", { timeout: 8_000 });
});
