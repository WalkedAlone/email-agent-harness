import type { Metadata } from "next";
import "./globals.css";
import { Nav } from "./nav";
import { Providers } from "./providers";

export const metadata: Metadata = {
  title: "企业邮件智能体",
  description: "Enterprise internal email agent harness",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="zh-CN">
      <body>
        <Providers>
          <Nav />
          {children}
        </Providers>
      </body>
    </html>
  );
}
