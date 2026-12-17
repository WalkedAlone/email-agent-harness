import type { Metadata } from "next";
import "@harness/ui/styles.css";
import "./globals.css";
import { AdminShell } from "./admin-shell";
import { Providers } from "./providers";

export const metadata: Metadata = {
  title: "Harness Admin · 管理控制台",
  description: "Enterprise email agent harness admin console",
};

const THEME_SCRIPT = `(function(){try{var t=localStorage.getItem('harness_theme');if(!t){t=window.matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light';}document.documentElement.dataset.theme=t;}catch(e){document.documentElement.dataset.theme='light';}})();`;

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="zh-CN" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
      </head>
      <body>
        <Providers>
          <AdminShell>{children}</AdminShell>
        </Providers>
      </body>
    </html>
  );
}
