import createClient from "openapi-fetch";

import type { components, paths } from "./schema";

type Schemas = components["schemas"];
export type Session = Schemas["SessionOut"];
export type Message = Schemas["MessageOut"];
export type Action = Schemas["ActionOut"];
export type Payload = Action["payload"];
export type Planner = Schemas["PlannerOut"];
export type Fact = Schemas["FactOut"];

export const api = createClient<paths>({ baseUrl: "/api" });

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

/** Return the data, or throw an ApiError whose message is safe to show. */
export async function unwrap<T>(
  request: Promise<{ data?: T; error?: unknown; response: Response }>,
): Promise<T> {
  const { data, error, response } = await request.catch(() => {
    throw new ApiError("Can't reach the server. Check your connection and try again.", 0);
  });
  if (response.ok) return data as T;
  throw new ApiError(detailOf(error) ?? "Something went wrong. Try again.", response.status);
}

function detailOf(error: unknown): string | undefined {
  if (typeof error === "object" && error !== null && "detail" in error) {
    return typeof error.detail === "string" ? error.detail : undefined;
  }
}
