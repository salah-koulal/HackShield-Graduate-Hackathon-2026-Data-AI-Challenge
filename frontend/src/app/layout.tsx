import type { Metadata } from "next";
import { Navbar } from "@/components/Navbar";
import { PolicyContextProvider } from "@/components/PolicyContextProvider";
import { ThemeProvider } from "@/components/ThemeProvider";
import "./globals.css";

export const metadata: Metadata = {
  title: "VeriClaim | AXA AI Insurance Claim Assessment",
  description:
    "Submit insurance claims, upload supporting evidence, track AI triage progress, and review explainable claim assessments.",
};

const THEME_INIT_SCRIPT = `
(function() {
  try {
    var saved = localStorage.getItem('vericlaim-theme');
    var dark = saved ? saved === 'dark' : window.matchMedia('(prefers-color-scheme: dark)').matches;
    if (dark) {
      document.documentElement.classList.add('dark');
      document.documentElement.dataset.theme = 'dark';
    } else {
      document.documentElement.classList.remove('dark');
      document.documentElement.dataset.theme = 'light';
    }
  } catch (e) {}
})();
`;

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_INIT_SCRIPT }} />
      </head>
      <body className="min-h-screen flex flex-col bg-[var(--bg-canvas)] text-[var(--text-primary)]">
        <ThemeProvider>
          <PolicyContextProvider>
            <Navbar />
            <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-8 sm:px-6 lg:px-8">
              {children}
            </main>
            <footer className="border-t border-slate-200/80 bg-white/60 py-5 text-xs text-slate-500 dark:border-slate-800 dark:bg-[#0B1120]/60 dark:text-slate-400">
              <div className="mx-auto flex max-w-7xl flex-col items-center justify-between gap-2 px-4 sm:flex-row sm:px-6 lg:px-8">
                <div className="flex items-center gap-2">
                  <span className="inline-block h-2 w-2 rounded-full bg-[#FF1721]" />
                  <span className="font-semibold text-slate-700 dark:text-slate-200">
                    VeriClaim
                  </span>
                  <span>·</span>
                  <span>AI-Assisted Insurance Claim Assessment Platform</span>
                </div>
                <p>
                  AXA Hackathon · Transparent Evidence-First Triage &amp; Policy
                  RAG
                </p>
              </div>
            </footer>
          </PolicyContextProvider>
        </ThemeProvider>
      </body>
    </html>
  );
}
