"use client";

import { useState, type FormEvent } from "react";

import { Notice } from "@/components/notice";
import type { Fact } from "@/lib/api/client";
import { formatDateTime } from "@/lib/format";

import { useChangeFact, useMemory } from "./use-memory";

/** Everything the assistant remembers, where it came from, and a way to change it. */
export function Memory({ timeZone }: { timeZone: string }) {
  const { data, error, refetch } = useMemory();
  return (
    <section aria-label="Memory">
      <h2 className="font-display text-lg font-semibold">Memory</h2>
      {error && !data ? (
        <Notice actionLabel="Reload" onAction={() => refetch()}>
          {error.message}
        </Notice>
      ) : data?.length ? (
        <ul className="mt-1 divide-y divide-line">
          {data.map((fact) => (
            <FactItem key={fact.id} fact={fact} timeZone={timeZone} />
          ))}
        </ul>
      ) : (
        <p className="mt-1 text-muted">Approved facts appear here.</p>
      )}
    </section>
  );
}

function FactItem({ fact, timeZone }: { fact: Fact; timeZone: string }) {
  const [draft, setDraft] = useState<string | null>(null);
  const change = useChangeFact(fact.id);

  function save(event: FormEvent) {
    event.preventDefault();
    const text = draft?.trim();
    if (text) change.mutate(text, { onSuccess: () => setDraft(null) });
  }

  return (
    <li className="py-2">
      {draft === null ? (
        <>
          <p className="font-medium wrap-anywhere">{fact.text}</p>
          <p className="text-muted wrap-anywhere">
            {fact.edited_at
              ? `You edited this ${formatDateTime(fact.edited_at, timeZone)}`
              : `${fact.said ? `You said “${fact.said}”, ` : "Saved "}${formatDateTime(fact.saved_at, timeZone)}`}
          </p>
          <div className="flex gap-4">
            <button
              type="button"
              className="min-h-11 underline"
              aria-label={`Edit “${fact.text}”`}
              onClick={() => setDraft(fact.text)}
            >
              Edit
            </button>
            <button
              type="button"
              className="min-h-11 underline disabled:opacity-60"
              aria-label={`Delete “${fact.text}”`}
              disabled={change.isPending}
              onClick={() => change.mutate(null)}
            >
              Delete
            </button>
          </div>
        </>
      ) : (
        <form onSubmit={save} className="flex flex-col gap-2">
          <textarea
            autoFocus
            aria-label="What to remember"
            rows={2}
            maxLength={300}
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            className="w-full rounded-xl border border-line-strong bg-surface px-3 py-2"
          />
          <div className="flex gap-2">
            <button
              type="submit"
              className="button-primary"
              disabled={!draft.trim() || change.isPending}
            >
              Save
            </button>
            <button type="button" className="button-quiet" onClick={() => setDraft(null)}>
              Cancel
            </button>
          </div>
        </form>
      )}
      {change.isError && (
        <p role="alert" className="text-danger">
          {change.error.message}
        </p>
      )}
    </li>
  );
}
