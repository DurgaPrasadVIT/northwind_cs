import "./globals.css";
import type { Metadata } from "next";
import { NavLink } from "./components/NavLink";

export const metadata: Metadata = {
  title: "Northwind · Expense Pre-Review",
  description: "AI-assisted expense pre-review for finance reviewers",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <header className="sticky top-0 z-20 border-b border-line bg-bg/80 backdrop-blur-md">
          <nav className="mx-auto flex h-14 max-w-6xl items-center gap-1 px-4 sm:px-6">
            <div className="mr-4 flex items-center gap-2">
              <span className="grid h-7 w-7 place-items-center rounded-lg bg-brand text-sm font-bold text-brand-fg">
                N
              </span>
              <span className="hidden text-sm font-semibold tracking-tight sm:inline">
                Northwind
                <span className="text-muted"> · Expense Pre-Review</span>
              </span>
            </div>

            <NavLink href="/">Submissions</NavLink>
            <NavLink href="/new">New submission</NavLink>
            <NavLink href="/qa">Policy Q&amp;A</NavLink>

            <span className="flex-1" />

            <span className="flex items-center gap-2 rounded-full border border-line bg-surface px-3 py-1 text-xs text-muted">
              <span className="h-1.5 w-1.5 rounded-full bg-success" />
              reviewer
            </span>
          </nav>
        </header>

        <main className="mx-auto max-w-6xl px-4 py-8 sm:px-6">{children}</main>
      </body>
    </html>
  );
}
