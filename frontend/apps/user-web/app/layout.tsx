import type { Metadata, Viewport } from "next";
import "@harness/ui/styles.css";
import "./globals.css";
import { Nav } from "./nav";
import { Providers } from "./providers";

export const metadata: Metadata = {
  title: "Harness · 企业邮件智能体",
  description: "统一多邮箱、可溯源 AI 问答、智能草稿与规则、安全合规的企业邮件工作台。",
  manifest: "/manifest.webmanifest",
  applicationName: "Harness",
};

export const viewport: Viewport = {
  themeColor: "#1f6feb",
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
          <Nav>{children}</Nav>
        </Providers>
      </body>
    </html>
  );
}
