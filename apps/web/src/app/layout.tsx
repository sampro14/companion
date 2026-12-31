import type { Metadata, Viewport } from "next";
import { Anek_Latin, Mukta } from "next/font/google";

import { Providers } from "@/components/providers";

import "./globals.css";

// Mukta covers Latin and Devanagari in one design, so mixed Hindi and English text matches.
const body = Mukta({
  variable: "--font-mukta",
  subsets: ["latin", "devanagari"],
  weight: ["400", "500", "600"],
});
const display = Anek_Latin({ variable: "--font-anek", subsets: ["latin"] });

export const metadata: Metadata = {
  title: "Companion: the assistant that asks first",
  description:
    "Capture what you promised, in English or Hinglish. Nothing happens until you approve it.",
};

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#f4f6f5" },
    { media: "(prefers-color-scheme: dark)", color: "#121917" },
  ],
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${body.variable} ${display.variable} antialiased`}>
      <body>
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
