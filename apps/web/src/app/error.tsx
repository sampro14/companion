"use client";

import { Notice } from "@/components/notice";

export default function ErrorPage() {
  return (
    <main className="p-8">
      <Notice actionLabel="Reload the page" onAction={() => window.location.reload()}>
        This page stopped working.
      </Notice>
    </main>
  );
}
