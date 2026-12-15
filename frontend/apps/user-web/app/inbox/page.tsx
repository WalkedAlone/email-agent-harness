"use client";

import { createApiClient, type EmailAccount, type ThreadItem } from "@harness/api-client";
import { Button } from "@harness/ui";
import Link from "next/link";
import { useEffect, useState } from "react";

import { useI18n } from "@/lib/i18n";
import { getAccessToken, requireAccessToken } from "@/lib/session";

export default function InboxPage() {
  const { t } = useI18n();
  const [accounts, setAccounts] = useState<EmailAccount[]>([]);
  const [threads, setThreads] = useState<ThreadItem[]>([]);
  const [selectedAccount, setSelectedAccount] = useState("");
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(false);

  async function loadThreads(accountFilter = selectedAccount, unreadFilter = unreadOnly) {
    const token = requireAccessToken();
    if (!token) return;
    setLoading(true);
    try {
      const client = createApiClient();
      const [accountList, threadList] = await Promise.all([
        client.accounts(token),
        client.threads(token, {
          account_ids: accountFilter ? [accountFilter] : undefined,
          unread: unreadFilter ? true : undefined,
          limit: 100,
        }),
      ]);
      setAccounts(accountList);
      setThreads(threadList);
      setMessage("");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("loadFailed"));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadThreads();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function syncAll() {
    const token = getAccessToken();
    if (!token) return;
    setMessage(t("syncing"));
    try {
      const client = createApiClient();
      let created = 0;
      for (const account of accounts) {
        const result = await client.syncAccount(token, account.id);
        created += result.messages_created;
      }
      setMessage(`Sync finished: +${created} messages`);
      await loadThreads();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("loadFailed"));
    }
  }

  async function generateDigest() {
    const token = getAccessToken();
    if (!token) return;
    setMessage(t("summarizing"));
    try {
      const result = await createApiClient().digest(token, { scope: "all" });
      setMessage(`${t("digest")}: ${result.digest}`);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("loadFailed"));
    }
  }

  return (
    <main>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 16, flexWrap: "wrap" }}>
        <h1>{t("inbox")}</h1>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <Button onClick={() => loadThreads()} disabled={loading}>
            {loading ? t("syncing") : t("sync")}
          </Button>
          <Button className="secondary" onClick={syncAll}>
            {t("sync")} All
          </Button>
          <Button className="secondary" onClick={generateDigest}>
            {t("generateDigest")}
          </Button>
        </div>
      </div>

      <div className="harness-card" style={{ display: "flex", gap: 16, flexWrap: "wrap", alignItems: "center", marginBottom: 16 }}>
        <label>
          {t("accounts")}
          <select
            value={selectedAccount}
            onChange={(event) => {
              setSelectedAccount(event.target.value);
              void loadThreads(event.target.value, unreadOnly);
            }}
            style={{ marginLeft: 8, padding: 6 }}
          >
            <option value="">{t("allAccounts")}</option>
            {accounts.map((account) => (
              <option key={account.id} value={account.id}>
                {account.email_address}
              </option>
            ))}
          </select>
        </label>
        <label style={{ display: "flex", gap: 6, alignItems: "center" }}>
          <input
            type="checkbox"
            checked={unreadOnly}
            onChange={(event) => {
              setUnreadOnly(event.target.checked);
              void loadThreads(selectedAccount, event.target.checked);
            }}
          />
          {t("unread")}
        </label>
        {message ? <div style={{ flexBasis: "100%", padding: 10, background: "#eef4ff", borderRadius: 8 }}>{message}</div> : null}
      </div>

      {threads.length === 0 && !loading ? (
        <div className="harness-card">
          <p>{t("noAccounts")}</p>
          <Link href="/accounts">
            <Button>{t("navAccounts")}</Button>
          </Link>
        </div>
      ) : null}

      <div style={{ display: "grid", gap: 12 }}>
        {threads.map((thread) => (
          <Link key={thread.id} href={`/inbox/thread/${thread.id}`} style={{ textDecoration: "none", color: "inherit" }}>
            <div className="harness-card" style={{ cursor: "pointer" }}>
              <div style={{ display: "flex", justifyContent: "space-between", gap: 12, flexWrap: "wrap" }}>
                <strong>
                  {thread.subject || "(no subject)"}{" "}
                  {thread.unread_count > 0 ? <span style={{ color: "#d93025" }}>●</span> : null}
                </strong>
                <span style={{ fontSize: 12, opacity: 0.7 }}>
                  {thread.account_email} · {thread.last_message_at ?? ""}
                </span>
              </div>
              {thread.latest_message ? (
                <div style={{ marginTop: 8, fontSize: 14 }}>
                  <div style={{ opacity: 0.8 }}>
                    {thread.latest_message.from_name || thread.latest_message.from_address} &lt;
                    {thread.latest_message.from_address}&gt;
                  </div>
                  <div style={{ opacity: 0.75, marginTop: 4 }}>{thread.latest_message.snippet}</div>
                </div>
              ) : null}
              <div style={{ display: "flex", gap: 12, marginTop: 8, fontSize: 12, opacity: 0.7 }}>
                <span>{thread.message_count} {t("messages")}</span>
                {thread.has_attachments ? <span>📎 {t("attachments")}</span> : null}
                {thread.summary ? <span>AI {t("summary")} ✓</span> : null}
                {thread.latest_message?.triage_category ? (
                  <span>AI {t("triage")}: {thread.latest_message.triage_category}</span>
                ) : null}
              </div>
            </div>
          </Link>
        ))}
      </div>
    </main>
  );
}
