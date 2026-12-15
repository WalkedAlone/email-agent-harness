"use client";

import { createApiClient, type EmailAccount, type ProviderInfo } from "@harness/api-client";
import { Button } from "@harness/ui";
import { useEffect, useState } from "react";

import { useI18n } from "@/lib/i18n";
import { getAccessToken, requireAccessToken } from "@/lib/session";

export default function AccountsPage() {
  const { t } = useI18n();
  const [accounts, setAccounts] = useState<EmailAccount[]>([]);
  const [providers, setProviders] = useState<ProviderInfo[]>([]);
  const [message, setMessage] = useState("");
  const [busyId, setBusyId] = useState<string | null>(null);
  const [demoEmail, setDemoEmail] = useState("demo3@company.com");
  const [demoName, setDemoName] = useState("演示邮箱");
  const [imapEmail, setImapEmail] = useState("");
  const [imapProfile, setImapProfile] = useState("alibaba");
  const [imapUsername, setImapUsername] = useState("");
  const [imapPassword, setImapPassword] = useState("");
  const [verifyConnection, setVerifyConnection] = useState(false);

  async function load() {
    const token = requireAccessToken();
    if (!token) return;
    try {
      const client = createApiClient();
      const [accountList, providerList] = await Promise.all([
        client.accounts(token),
        client.providers(token),
      ]);
      setAccounts(accountList);
      setProviders(providerList);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("loadFailed"));
    }
  }

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function bindDemo() {
    const token = getAccessToken();
    if (!token) return;
    setBusyId("new");
    setMessage("");
    try {
      await createApiClient().createAccount(token, {
        provider: "mock",
        email_address: demoEmail,
        display_name: demoName,
        verify_connection: false,
      });
      setMessage(t("operationSuccess"));
      await load();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("loadFailed"));
    } finally {
      setBusyId(null);
    }
  }

  async function bindImap(event: React.FormEvent) {
    event.preventDefault();
    const token = getAccessToken();
    if (!token) return;
    setBusyId("new");
    setMessage("");
    try {
      await createApiClient().createAccount(token, {
        provider: "imap",
        email_address: imapEmail,
        display_name: imapEmail,
        provider_profile: imapProfile,
        username: imapUsername || undefined,
        password: imapPassword,
        verify_connection: verifyConnection,
      });
      setImapPassword("");
      setMessage(t("operationSuccess"));
      await load();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("loadFailed"));
    } finally {
      setBusyId(null);
    }
  }

  async function sync(accountId: string) {
    const token = getAccessToken();
    if (!token) return;
    setBusyId(accountId);
    setMessage(t("syncing"));
    try {
      const result = await createApiClient().syncAccount(token, accountId);
      setMessage(
        `Sync: +${result.messages_created} messages, ${result.threads_created} threads, ${result.attachments_created} attachments`,
      );
      await load();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("loadFailed"));
    } finally {
      setBusyId(null);
    }
  }

  async function updateAccount(accountId: string, body: Record<string, unknown>) {
    const token = getAccessToken();
    if (!token) return;
    try {
      await createApiClient().updateAccount(token, accountId, body);
      await load();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("loadFailed"));
    }
  }

  async function unbind(accountId: string) {
    const token = getAccessToken();
    if (!token) return;
    if (!window.confirm("Unbind this mailbox and delete its local synced email cache?")) return;
    try {
      await createApiClient().deleteAccount(token, accountId);
      await load();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("loadFailed"));
    }
  }

  const imapProvider = providers.find((item) => item.provider === "imap");
  const profiles = imapProvider?.profiles ?? [];

  return (
    <main>
      <h1>{t("accounts")}</h1>
      {message ? <p style={{ padding: 12, background: "#eef4ff", borderRadius: 8 }}>{message}</p> : null}

      <div style={{ display: "grid", gap: 16 }}>
        {accounts.map((account) => (
          <div key={account.id} className="harness-card">
            <div style={{ display: "flex", justifyContent: "space-between", gap: 12, flexWrap: "wrap" }}>
              <div>
                <h3 style={{ margin: 0 }}>
                  {account.display_name || account.email_address}{" "}
                  <span style={{ fontSize: 13, opacity: 0.7 }}>{account.email_address}</span>
                </h3>
                <p style={{ margin: "6px 0", opacity: 0.8 }}>
                  {account.provider} · {account.status}
                  {account.is_primary ? ` · ${t("primary")}` : ""}
                  {account.is_default_send ? ` · ${t("defaultSend")}` : ""}
                </p>
                <p style={{ margin: 0, fontSize: 13, opacity: 0.7 }}>
                  {t("lastSync")}: {account.last_sync_at ?? "-"}
                  {account.sync_error ? ` · ${account.sync_error}` : ""}
                </p>
              </div>
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "flex-start" }}>
                <Button onClick={() => sync(account.id)} disabled={busyId === account.id}>
                  {busyId === account.id ? t("syncing") : t("sync")}
                </Button>
                {!account.is_primary ? (
                  <Button className="secondary" onClick={() => updateAccount(account.id, { is_primary: true })}>
                    {t("setPrimary")}
                  </Button>
                ) : null}
                {!account.is_default_send ? (
                  <Button
                    className="secondary"
                    onClick={() => updateAccount(account.id, { is_default_send: true })}
                  >
                    {t("setDefaultSend")}
                  </Button>
                ) : null}
                <Button className="secondary" onClick={() => unbind(account.id)}>
                  {t("unbind")}
                </Button>
              </div>
            </div>
          </div>
        ))}
      </div>

      <div className="harness-card" style={{ marginTop: 24 }}>
        <h2>{t("bindDemo")}</h2>
        <p style={{ opacity: 0.75 }}>
          使用本地合成邮件演示多邮箱同步、统一收件箱、搜索和只读 AI，不需要任何外部凭据。
        </p>
        <div style={{ display: "flex", gap: 12, flexWrap: "wrap", alignItems: "end" }}>
          <label>
            {t("emailAddress")}
            <input
              value={demoEmail}
              onChange={(event) => setDemoEmail(event.target.value)}
              style={{ display: "block", padding: 8, marginTop: 4 }}
            />
          </label>
          <label>
            {t("displayName")}
            <input
              value={demoName}
              onChange={(event) => setDemoName(event.target.value)}
              style={{ display: "block", padding: 8, marginTop: 4 }}
            />
          </label>
          <Button onClick={bindDemo} disabled={busyId === "new"}>
            {t("bindDemo")}
          </Button>
        </div>
      </div>

      <div className="harness-card" style={{ marginTop: 24 }}>
        <h2>IMAP / SMTP 国内企业邮箱</h2>
        <p style={{ opacity: 0.75 }}>
          使用授权码或应用专用密码绑定（凭证加密存储，不在接口返回中暴露）。
        </p>
        <form onSubmit={bindImap} style={{ display: "grid", gap: 12, maxWidth: 520 }}>
          <label>
            {t("emailAddress")}
            <input
              value={imapEmail}
              onChange={(event) => setImapEmail(event.target.value)}
              required
              style={{ display: "block", width: "100%", padding: 8, marginTop: 4 }}
            />
          </label>
          <label>
            {t("providerProfile")}
            <select
              value={imapProfile}
              onChange={(event) => setImapProfile(event.target.value)}
              style={{ display: "block", width: "100%", padding: 8, marginTop: 4 }}
            >
              {profiles.map((profile) => (
                <option key={String(profile.name)} value={String(profile.name)}>
                  {String(profile.display_name ?? profile.name)} ({String(profile.imap_host ?? "")})
                </option>
              ))}
            </select>
          </label>
          <label>
            {t("username")}
            <input
              value={imapUsername}
              onChange={(event) => setImapUsername(event.target.value)}
              style={{ display: "block", width: "100%", padding: 8, marginTop: 4 }}
            />
          </label>
          <label>
            {t("authCode")}
            <input
              type="password"
              value={imapPassword}
              onChange={(event) => setImapPassword(event.target.value)}
              required
              style={{ display: "block", width: "100%", padding: 8, marginTop: 4 }}
            />
          </label>
          <label style={{ display: "flex", gap: 8, alignItems: "center" }}>
            <input
              type="checkbox"
              checked={verifyConnection}
              onChange={(event) => setVerifyConnection(event.target.checked)}
            />
            {t("verifyConnection")}
          </label>
          <Button type="submit" disabled={busyId === "new"}>
            {t("addMailbox")}
          </Button>
        </form>
      </div>
    </main>
  );
}
