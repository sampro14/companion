import type { Payload } from "@/lib/api/client";
import { formatDate, formatDateTime, formatDuration } from "@/lib/format";

export type Description = {
  /** What will happen, as a short instruction. */
  label: string;
  /** The same thing once it has happened. */
  done: string;
  title: string;
  details: { term: string; value: string }[];
};

/**
 * Describe an action from its stored payload, never from the model's own words, so the card
 * always matches what the server will run.
 */
export function describe(payload: Payload, timeZone: string): Description {
  switch (payload.kind) {
    case "add_task":
      return {
        label: "Add a task",
        done: "Task added",
        title: payload.title,
        details: [
          ...(payload.person ? [{ term: "For", value: payload.person }] : []),
          { term: "Due", value: payload.due_on ? formatDate(payload.due_on) : "No date" },
        ],
      };
    case "create_event":
      return {
        label: "Create an event",
        done: "Event created",
        title: payload.title,
        details: [
          { term: "When", value: formatDateTime(payload.starts_at, timeZone) },
          { term: "Length", value: formatDuration(payload.duration_minutes) },
          ...clashDetail(payload.clashes_with),
          ...calendarDetail(payload.calendar),
        ],
      };
    case "move_event":
      return {
        label: "Move an event",
        done: "Event moved",
        title: payload.event_title,
        details: [
          { term: "From", value: formatDateTime(payload.current_starts_at, timeZone) },
          { term: "To", value: formatDateTime(payload.new_starts_at, timeZone) },
          ...clashDetail(payload.clashes_with),
          ...calendarDetail(payload.calendar),
        ],
      };
    case "set_reminder":
      return {
        label: "Set a reminder",
        done: "Reminder set",
        title: payload.title,
        details: [{ term: "When", value: formatDateTime(payload.remind_at, timeZone) }],
      };
    case "draft_message":
      return {
        label: "Save a draft",
        done: "Draft saved",
        title: payload.body,
        details: [{ term: "To", value: payload.recipient }],
      };
    case "remember":
      return {
        label: "Remember this",
        done: "Saved to memory",
        title: payload.text,
        details: payload.replaces_text ? [{ term: "Replaces", value: payload.replaces_text }] : [],
      };
  }
}

function clashDetail(titles: string[]) {
  return titles.length > 0 ? [{ term: "Overlaps", value: titles.join(", ") }] : [];
}

/** Say so when an approval will change something outside this app. */
function calendarDetail(calendar?: "companion" | "google") {
  return calendar === "google" ? [{ term: "In", value: "Google Calendar" }] : [];
}
