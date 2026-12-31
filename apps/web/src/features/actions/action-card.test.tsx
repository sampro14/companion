import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";

import { api, type Action } from "@/lib/api/client";

import { ActionCard } from "./action-card";

const action: Action = {
  id: "0b0f7c5e-0000-4000-8000-000000000001",
  status: "pending",
  payload: {
    kind: "move_event",
    event_id: "0b0f7c5e-0000-4000-8000-000000000002",
    event_title: "Call with Ravi",
    current_starts_at: "2027-01-01T05:30:00Z",
    new_starts_at: "2027-01-04T10:30:00Z",
    calendar: "companion",
    allow_clash: false,
    clashes_with: [],
  },
  failure_reason: null,
  created_at: "2026-12-30T04:30:00Z",
  expires_at: "2026-12-31T04:30:00Z",
  log: [],
};

function renderCard(overrides: Partial<Action> = {}) {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <ActionCard action={{ ...action, ...overrides }} timeZone="Asia/Kolkata" />
    </QueryClientProvider>,
  );
}

test("says when an approval will change Google Calendar", () => {
  renderCard({ payload: { ...action.payload, calendar: "google" } as Action["payload"] });
  expect(screen.getByText("Google Calendar")).toBeVisible();
});

test("says what an event would overlap", () => {
  renderCard({
    payload: { ...action.payload, clashes_with: ["Design review"] } as Action["payload"],
  });
  expect(screen.getByText("Overlaps")).toBeVisible();
  expect(screen.getByText("Design review")).toBeVisible();
});

test("shows which saved fact a correction replaces", () => {
  renderCard({
    payload: {
      kind: "remember",
      text: "Ravi ka budget 6 lakh hai",
      replaces: "0b0f7c5e-0000-4000-8000-000000000003",
      replaces_text: "Ravi ka budget 5 lakh hai",
    },
  });
  expect(screen.getByText("Ravi ka budget 6 lakh hai")).toBeVisible();
  expect(screen.getByText("Replaces")).toBeVisible();
  expect(screen.getByText("Ravi ka budget 5 lakh hai")).toBeVisible();
});

beforeEach(() => vi.restoreAllMocks());

test("shows the exact change in the visitor's time zone", () => {
  renderCard();
  expect(screen.getByText("Call with Ravi")).toBeVisible();
  expect(screen.getByText(/1 Jan.*11:00/)).toBeVisible();
  expect(screen.getByText(/4 Jan.*4:00/)).toBeVisible();
});

test("calls the API only when approved, and blocks a second click", async () => {
  const post = vi.spyOn(api, "POST").mockReturnValue(new Promise(() => {}) as never);
  renderCard();
  expect(post).not.toHaveBeenCalled();

  await userEvent.click(screen.getByRole("button", { name: "Approve" }));
  expect(post).toHaveBeenCalledExactlyOnceWith("/v1/actions/{action_id}/approve", {
    params: { path: { action_id: action.id } },
  });
  expect(screen.getByRole("button", { name: "Approve" })).toBeDisabled();
  expect(screen.getByRole("button", { name: "Dismiss" })).toBeDisabled();
});

test.each(["rejected", "expired", "failed", "undone"] as const)(
  "offers no buttons once %s",
  (status) => {
    renderCard({ status });
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  },
);

test("explains why an action failed", () => {
  renderCard({ status: "failed", failure_reason: "That time has already passed." });
  expect(screen.getByText("That time has already passed.")).toBeVisible();
});
