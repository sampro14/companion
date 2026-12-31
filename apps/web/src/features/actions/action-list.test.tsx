import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";

import { api, type Action } from "@/lib/api/client";

import { ActionList } from "./action-list";

const task = (id: string, status: Action["status"] = "pending"): Action => ({
  id,
  status,
  payload: { kind: "add_task", title: `Task ${id}`, person: null, due_on: null },
  failure_reason: null,
  created_at: "2026-12-30T04:30:00Z",
  expires_at: "2026-12-31T04:30:00Z",
  log: [],
});

function renderList(...actions: Action[]) {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <ActionList actions={actions} timeZone="Asia/Kolkata" />
    </QueryClientProvider>,
  );
}

const approvedIds = (post: { mock: { calls: unknown[][] } }) =>
  post.mock.calls.map(
    (call) => (call[1] as { params: { path: { action_id: string } } }).params.path.action_id,
  );

beforeEach(() => vi.restoreAllMocks());

test("approve all sends one approval for each pending proposal, in order", async () => {
  const post = vi
    .spyOn(api, "POST")
    .mockResolvedValue({ data: task("x", "executed"), response: new Response() } as never);
  renderList(task("a"), task("b", "rejected"), task("c"));
  await userEvent.click(screen.getByRole("button", { name: "Approve all 2" }));
  await vi.waitFor(() => expect(approvedIds(post)).toEqual(["a", "c"]));
});

test("approve all blocks the single buttons and stops at an error", async () => {
  let fail: (error: Error) => void = () => {};
  const post = vi
    .spyOn(api, "POST")
    .mockReturnValue(new Promise((_, reject) => (fail = reject)) as never);
  renderList(task("a"), task("b"));
  await userEvent.click(screen.getByRole("button", { name: "Approve all 2" }));
  for (const button of screen.getAllByRole("button", { name: "Approve" })) {
    expect(button).toBeDisabled();
  }
  fail(new Error("offline"));
  expect(await screen.findByRole("alert")).toHaveTextContent("Can't reach the server");
  expect(approvedIds(post)).toEqual(["a"]);
});

test("a single proposal has no approve all button", () => {
  renderList(task("a"), task("b", "executed"));
  expect(screen.queryByRole("button", { name: /Approve all/ })).not.toBeInTheDocument();
});
