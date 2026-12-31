import { expect, test, type Page } from "@playwright/test";

async function send(page: Page, text: string) {
  await page.getByLabel("What did you promise?").fill(text);
  await page.getByRole("button", { name: "Send" }).click();
}

async function show(page: Page, view: "chat" | "planner") {
  const toggle = page.getByRole("navigation", { name: "View" });
  if (await toggle.isVisible()) await toggle.getByRole("button", { name: view }).click();
}

test("a fact can be saved, asked about, edited and deleted", async ({ page }) => {
  await page.goto("/");
  await send(page, "Yaad rakhna, Ravi ka budget 5 lakh hai");
  await page.getByRole("button", { name: "Approve" }).click();
  await expect(page.getByRole("heading", { name: "Saved to memory" })).toBeVisible();

  await send(page, "Ravi ka budget kitna tha?");
  await expect(page.getByText("Ravi ka budget 5 lakh hai. You told me today.")).toBeVisible();

  await show(page, "planner");
  const memory = page.getByRole("region", { name: "Memory" });
  await expect(memory.getByText(/You said “Yaad rakhna/)).toBeVisible();
  await memory.getByRole("button", { name: /^Edit/ }).click();
  await memory.getByLabel("What to remember").fill("Ravi ka budget 6 lakh hai");
  await memory.getByRole("button", { name: "Save" }).click();
  await expect(memory.getByText("Ravi ka budget 6 lakh hai")).toBeVisible();
  await expect(memory.getByText(/You edited this/)).toBeVisible();

  await memory.getByRole("button", { name: /^Delete/ }).click();
  await expect(memory.getByText("Approved facts appear here.")).toBeVisible();
  await show(page, "chat");
  await send(page, "Ravi ka budget kitna hai?");
  await expect(page.getByText(/I can add a task/)).toBeVisible();
});
