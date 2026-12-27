import type { Metadata, Viewport } from "next";
import Link from "next/link";
import { connection } from "next/server";
import type { ReactNode } from "react";

import { DemoBanner } from "@/components/demo-banner";
import { Logo } from "@/components/logo";
import { getDataMode } from "@/lib/api";

import "./globals.css";

export const metadata: Metadata = {
  title: { default: "셔틀원 ShuttleOne", template: "%s | 셔틀원" },
  description: "배드민턴의 모든 것, 하나로. 전국 배드민턴 대회와 동호회 경기를 한곳에서.",
  // A demo must not be indexed as real tournament information. Revisit at release (M6).
  robots: { index: false, follow: false },
};

export const viewport: Viewport = { themeColor: "#101b2d" };

export default async function RootLayout({ children }: { children: ReactNode }) {
  await connection(); // the data mode is read per request, never at build time
  const dataMode = await getDataMode();

  return (
    <html lang="ko">
      <body className="flex min-h-dvh flex-col bg-canvas text-navy antialiased">
        {dataMode === "demo" && <DemoBanner />}
        <header className="bg-navy text-white">
          <div className="mx-auto flex h-16 max-w-5xl items-center gap-8 px-5">
            <Link href="/" aria-label="셔틀원 홈">
              <Logo />
            </Link>
            <nav aria-label="주 메뉴" className="flex gap-6">
              <Link href="/tournaments" className="block py-3 font-bold hover:text-mint">
                대회
              </Link>
              <Link href="/players/statistics" className="block py-3 font-bold hover:text-mint">
                선수
              </Link>
              <Link href="/products" className="block py-3 font-bold hover:text-mint">
                용품
              </Link>
            </nav>
          </div>
        </header>
        <main className="flex-1">{children}</main>
        <footer className="border-t border-line px-5 py-8 text-center text-sm text-muted">
          셔틀원은 아직 개발 중이에요.
        </footer>
      </body>
    </html>
  );
}
