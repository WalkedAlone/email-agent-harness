"use client";

import { Button, SUPPORTED_LOCALES, t } from "@harness/ui";
import Link from "next/link";
import { useState } from "react";

export default function HomePage() {
  const [locale, setLocale] = useState<string>("zh-CN");
  const toggleLocale = () => {
    const index = SUPPORTED_LOCALES.indexOf(locale as (typeof SUPPORTED_LOCALES)[number]);
    setLocale(SUPPORTED_LOCALES[(index + 1) % SUPPORTED_LOCALES.length] ?? "zh-CN");
  };
  return (
    <main>
      <div className="harness-card">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 16 }}>
          <h1>{t(locale, "appName")}</h1>
          <div style={{ display: "flex", gap: 8 }}>
            <Button className="secondary" onClick={toggleLocale}>
              {t(locale, "language")}: {locale}
            </Button>
            <Link href="/login">
              <Button>{t(locale, "login")}</Button>
            </Link>
          </div>
        </div>
        <p>{t(locale, "welcome")}</p>
        <p style={{ opacity: 0.7 }}>{t(locale, "devNotice")}</p>
      </div>
    </main>
  );
}
