"use client";

import { Button } from "@harness/ui";
import Link from "next/link";

import { useI18n } from "@/lib/i18n";

export default function HomePage() {
  const { t } = useI18n();
  return (
    <main>
      <div className="harness-card">
        <h1>{t("appName")}</h1>
        <p>{t("welcome")}</p>
        <p style={{ opacity: 0.75 }}>{t("devNotice")}</p>
        <div style={{ display: "flex", gap: 12, flexWrap: "wrap", marginTop: 20 }}>
          <Link href="/inbox">
            <Button>{t("navInbox")}</Button>
          </Link>
          <Link href="/accounts">
            <Button className="secondary">{t("navAccounts")}</Button>
          </Link>
          <Link href="/search">
            <Button className="secondary">{t("navSearch")}</Button>
          </Link>
          <Link href="/usage">
            <Button className="secondary">{t("navUsage")}</Button>
          </Link>
        </div>
        <div style={{ marginTop: 28, lineHeight: 1.8 }}>
          <div>• {t("navInbox")} / Unified inbox across bound mailboxes</div>
          <div>• {t("navSearch")} / BM25 search + cited read-only AI answers</div>
          <div>• {t("triage")} / urgent / normal / ignore</div>
          <div>• {t("summary")} &amp; {t("digest")}</div>
        </div>
      </div>
    </main>
  );
}
