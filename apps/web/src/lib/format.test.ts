import { expect, test } from "vitest";

import { formatDate, formatDateTime, formatDuration } from "./format";

test("a date without a time never shifts to another day", () => {
  expect(formatDate("2027-01-01")).toMatch(/Fri.*1 Jan/);
});

test("times follow the given time zone", () => {
  expect(formatDateTime("2027-01-01T20:00:00Z", "Asia/Kolkata")).toMatch(/Sat.*2 Jan.*1:30/);
  expect(formatDateTime("2027-01-01T20:00:00Z", "UTC")).toMatch(/Fri.*1 Jan.*8:00/);
});

test.each([
  [30, "30 min"],
  [60, "1 h"],
  [90, "1 h 30 min"],
])("%i minutes reads as %s", (minutes, expected) => {
  expect(formatDuration(minutes)).toBe(expected);
});
