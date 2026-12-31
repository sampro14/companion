import { expect, test, type Page } from "@playwright/test";

// Chromium plays a test tone as the microphone, so recording and encoding are real.
test.use({
  permissions: ["microphone"],
  launchOptions: { args: ["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"] },
});

const spoken = (page: Page) =>
  page.evaluate(() => (window as unknown as { spoken: string[] }).spoken);

test.beforeEach(async ({ page }) => {
  // Test browsers have no voices. Record what would be said and finish at once.
  await page.addInitScript(() => {
    const said: string[] = [];
    Object.assign(window, { spoken: said });
    speechSynthesis.speak = (utterance) => {
      said.push(utterance.text);
      setTimeout(() => utterance.onend?.(new Event("end") as SpeechSynthesisEvent), 50);
    };
  });
  // Only the speech model is replaced: its transcript goes through the real API.
  await page.route("**/api/v1/messages/voice", async (route) => {
    if (route.request().method() === "GET") return route.fulfill({ json: { available: true } });
    expect(route.request().postDataBuffer()?.includes("WAVEfmt ")).toBe(true);
    const response = await page.request.post("/api/v1/messages", {
      data: { client_id: crypto.randomUUID(), text: "Ravi ko Friday tak proposal bhejna hai" },
    });
    return route.fulfill({ response });
  });
  await page.goto("/");
  await page
    .getByRole("button", { name: "devices", exact: true })
    .filter({ visible: true })
    .click();
});

test("talk through the earbuds, hear the proposal and tap to approve", async ({ page }) => {
  const earbuds = page.getByRole("button", { name: "Touch the earbuds" });
  const status = (text: string) => page.getByText(text).filter({ visible: true }).first();

  await earbuds.click();
  await expect(status("Listening…")).toBeVisible();
  await page.waitForTimeout(700);
  await earbuds.click();
  await expect(status("Approve this?")).toBeVisible();
  expect((await spoken(page))[0]).toMatch(
    /^Add a task: Ravi ko proposal bhejna hai\. For: Ravi\. Due: Fri/,
  );

  await earbuds.click();
  await expect.poll(() => spoken(page)).toContain("Task added");
  await expect(status("after you stopped talking")).toBeVisible();
  await page
    .getByRole("button", { name: "planner", exact: true })
    .filter({ visible: true })
    .click();
  await expect(
    page.getByRole("region", { name: "Tasks" }).getByText("Ravi ko proposal bhejna hai"),
  ).toBeVisible();
});

test("taking the earbuds off before answering approves nothing", async ({ page }) => {
  const earbuds = page.getByRole("button", { name: "Touch the earbuds" });
  await earbuds.click();
  await page.waitForTimeout(700);
  await earbuds.click();
  await expect(page.getByText("Approve this?").filter({ visible: true }).first()).toBeVisible();
  await page.getByRole("region", { name: "Earbuds" }).getByLabel("Wearing").uncheck();
  await expect(
    page.getByText("nothing was approved").filter({ visible: true }).first(),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "planner", exact: true })
    .filter({ visible: true })
    .click();
  await expect(page.getByText("Approved tasks appear here.")).toBeVisible();
});
