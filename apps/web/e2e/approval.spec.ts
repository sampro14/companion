import { expect, test, type Page } from "@playwright/test";

const REQUEST = "Ravi ko Friday tak proposal bhejna hai";

async function send(page: Page, text: string) {
  await page.getByLabel("What did you promise?").fill(text);
  await page.getByRole("button", { name: "Send" }).click();
}

/** On small screens the planner is behind a toggle. */
async function show(page: Page, view: "chat" | "planner") {
  const toggle = page.getByRole("navigation", { name: "View" });
  if (await toggle.isVisible()) await toggle.getByRole("button", { name: view }).click();
}

test("a task appears only after approval, and undo removes it", async ({ page }) => {
  await page.goto("/");
  await send(page, REQUEST);
  await expect(page.getByText("Needs approval")).toBeVisible();

  const tasks = page.getByRole("region", { name: "Tasks" });
  await show(page, "planner");
  await expect(tasks.getByText("Approved tasks appear here.")).toBeVisible();

  await show(page, "chat");
  await page.getByRole("button", { name: "Approve" }).click();
  await expect(page.getByRole("heading", { name: "Task added" })).toBeVisible();
  await show(page, "planner");
  await expect(tasks.getByText("Ravi ko proposal bhejna hai")).toBeVisible();

  // The result survives a reload, so it came from the server and not local state.
  await page.reload();
  await page.getByRole("button", { name: "Undo" }).click();
  await expect(page.getByRole("heading", { name: "Undone" })).toBeVisible();
  await show(page, "planner");
  await expect(tasks.getByText("Approved tasks appear here.")).toBeVisible();
});

test("one message can propose several things, approved together", async ({ page }) => {
  await page.goto("/");
  await send(page, "Ravi ko Friday tak proposal bhejna hai, aur Monday ko 4 baje call rakho");
  await expect(page.getByText("Needs approval")).toHaveCount(2);

  await page.getByRole("button", { name: "Approve all 2" }).click();
  await expect(page.getByRole("heading", { name: "Task added" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Event created" })).toBeVisible();
  await expect(page.getByText("Needs approval")).toHaveCount(0);

  // The same time is now taken, so the assistant says so and proposes a free one.
  await send(page, "Monday ko 4 baje Neha ke saath call rakho");
  await expect(page.getByText(/4:00 pm on Monday .* clashes with/)).toBeVisible();
  await expect(page.getByText("Needs approval")).toHaveCount(1);
});

test("a failed send can be retried without losing the message", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("button", { name: REQUEST })).toBeVisible();
  await page.route("**/api/v1/messages", (route) => route.abort(), { times: 1 });
  await send(page, REQUEST);
  await page.getByRole("button", { name: "Send again" }).click();
  await expect(page.getByText("Needs approval")).toHaveCount(1);
});

test("deleting the session clears the conversation", async ({ page }) => {
  await page.goto("/");
  await send(page, REQUEST);
  await expect(page.getByText("Needs approval")).toBeVisible();
  page.on("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: "Delete my data" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expect(page.getByText("Needs approval")).toHaveCount(0);
});

test("explains a cancelled Google sign-in once", async ({ page }) => {
  await page.goto("/?google=failed");
  const notice = page.getByText("Google Calendar wasn't connected.");
  await expect(notice).toBeVisible();
  await page.reload();
  await expect(page.getByLabel("What did you promise?")).toBeVisible();
  await expect(notice).toHaveCount(0);
});
