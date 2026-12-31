import { expect, test, type Page } from "@playwright/test";

// No microphone is allowed here: the demo must work without one.
test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => {
    speechSynthesis.speak = (utterance) =>
      void setTimeout(() => utterance.onend?.(new Event("end") as SpeechSynthesisEvent), 50);
  });
});

const steps = (page: Page) => page.getByRole("list", { name: "How this request was handled" });

test("plays recorded requests through the real assistant", async ({ page }) => {
  test.setTimeout(60_000);
  await page.goto("/demo");
  await page.getByRole("button", { name: "Play demo" }).click();

  await expect(steps(page).getByText(/Ravi ko Friday tak/)).toBeVisible({ timeout: 15_000 });
  await expect(steps(page).getByText(/clashes with/)).toBeVisible();
  const lens = page.getByRole("region", { name: "View through the glasses" });
  await expect(lens.getByText("Tap to approve, hold to dismiss")).toBeVisible();

  const saved = page.getByRole("region", { name: "Saved with your approval" });
  await expect(saved.getByRole("listitem")).toHaveCount(2, { timeout: 15_000 });
  await expect(steps(page).getByText(/Design review at 3:00 pm/)).toBeVisible({ timeout: 15_000 });
  await expect(saved.getByText("Ravi ka budget 5 lakh rupaye hai")).toBeVisible({
    timeout: 15_000,
  });
  // The last answer comes from what was saved a moment ago, with its source.
  await expect(steps(page).getByText(/From your memory/)).toBeVisible({ timeout: 15_000 });
  await expect(steps(page).getByText(/You told me today/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Play demo" })).toBeEnabled({ timeout: 15_000 });
});

test("stopping the demo leaves the proposal unapproved", async ({ page }) => {
  await page.goto("/demo");
  await page.getByRole("button", { name: "Play demo" }).click();
  await expect(steps(page).getByText("Waiting").first()).toBeVisible({ timeout: 15_000 });
  await page.getByRole("button", { name: "Stop the demo" }).click();
  await page.waitForTimeout(2_500);
  await expect(page.getByText("Only what you approve appears here.")).toBeVisible();
});

test("replaying asks before it replaces an earlier conversation", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("What did you promise?").fill("Ravi ko Friday tak proposal bhejna hai");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByText("Needs approval")).toBeVisible();

  await page.goto("/demo");
  let question = "";
  page.once("dialog", (dialog) => {
    question = dialog.message();
    void dialog.dismiss();
  });
  await page.getByRole("button", { name: "Play demo" }).click();
  expect(question).toMatch(/deletes your conversation/);
  await page.goto("/");
  await expect(page.getByText("Needs approval")).toBeVisible();
});
