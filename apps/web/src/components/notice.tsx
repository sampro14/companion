import type { ReactNode } from "react";

export function Notice({
  children,
  actionLabel,
  onAction,
}: {
  children: ReactNode;
  actionLabel?: string;
  onAction?: () => void;
}) {
  return (
    <div role="alert" className="rounded-lg bg-danger-soft px-4 py-3 text-danger">
      {children}
      {actionLabel && (
        <button type="button" onClick={onAction} className="ml-2 font-semibold underline">
          {actionLabel}
        </button>
      )}
    </div>
  );
}
