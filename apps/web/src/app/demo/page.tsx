import type { Metadata } from "next";

import { DemoScreen } from "@/features/demo/demo-screen";

export const metadata: Metadata = {
  title: "Companion demo: earbuds and glasses",
  description: "Watch a spoken promise become an approved task, on simulated earbuds and glasses.",
};

export default function Page() {
  return <DemoScreen />;
}
