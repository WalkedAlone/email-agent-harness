"use client";

import { Button } from "@harness/ui";
import Link from "next/link";
import { useRouter } from "next/navigation";

import { useI18n } from "@/lib/i18n";
import { clearTokens, getAccessToken } from "@/lib/session";

export function Nav() {
  const { locale, toggleLocale, t } = useI18n();
  const router = useRouter();
  const hasToken = typeof window !== "undefined" && Boolean(getAccessToken());
  return (
    <header
      style={{
        borderBottom: "1px solid var(--border)",
        background: "var(--card)",
        padding: "12px 24px",
        display: "flex",
        alignItems: "center",
        gap: 16,
        flexWrap: "wrap",
      }}
    >
      <Link href="/" style={{ fontWeight: 700, textDecoration: "none", color: "inherit" }}>
        {t("appName")}
      </Link>
      <nav style={{ display: "flex", gap: 12, flex: 1, flexWrap: "wrap" }}>
        <Link href="/inbox">{t("navInbox")}</Link>
        <Link href="/accounts">{t("navAccounts")}</Link>
        <Link href="/search">{t("navSearch")}</Link>
        <Link href="/drafts">{t("navDrafts")}</Link>
        <Link href="/rules">{t("navRules")}</Link>
        <Link href="/tasks">{t("navTasks")}</Link>
        <Link href="/models">{t("navModels")}</Link>
        <Link href="/trash">{t("navTrash")}</Link>
        <Link href="/usage">{t("navUsage")}</Link>
      </nav>
      <Button className="secondary" onClick={toggleLocale}>
        {t("language")}: {locale}
      </Button>
      {hasToken ? (
        <Button
          className="secondary"
          onClick={() => {
            clearTokens();
            router.push("/login");
          }}
        >
          {t("logout")}
        </Button>
      ) : (
        <Link href="/login">
          <Button>{t("login")}</Button>
        </Link>
      )}
    </header>
  );
}
