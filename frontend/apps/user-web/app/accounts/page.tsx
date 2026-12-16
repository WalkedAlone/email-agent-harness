"use client";

import { createApiClient, type EmailAccount, type ProviderInfo } from "@harness/api-client";
import {
  Badge,
  Button,
  Callout,
  Card,
  EmptyState,
  Field,
  Icon,
  PageHeader,
  Skeleton,
  cn,
  formatDateTime,
  useConfirm,
  useToast,
} from "@harness/ui";
import { useEffect, useState } from "react";

import { useI18n } from "@/lib/i18n";
import { clearTokens, getAccessToken, requireAccessToken } from "@/lib/session";

function providerLabel(provider: string): string {
  if (provider === "mock") return "演示邮箱";
  if (provider === "imap") return "IMAP / SMTP";
  if (provider === "gmail") return "Gmail";
  return provider;
}

function statusMeta(status: string): {
  tone: "success" | "danger" | "warning" | "neutral";
  label: string;
} {
  switch (status) {
    case "connected":
    case "active":
      return { tone: "success", label: "已连接" };
    case "error":
      return { tone: "danger", label: "同步异常" };
    case "syncing":
      return { tone: "warning", label: "同步中" };
    case "disabled":
      return { tone: "neutral", label: "已停用" };
    default:
      return { tone: "neutral", label: status || "未知" };
  }
}

export default function AccountsPage() {
  const { t } = useI18n();
  const toast = useToast();
  const confirm = useConfirm();
  const [accounts, setAccounts] = useState<EmailAccount[]>([]);
  const [providers, setProviders] = useState<ProviderInfo[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [busyId, setBusyId] = useState<string | null>(null);
  const [tab, setTab] = useState<"imap" | "demo">("imap");

  const [demoEmail, setDemoEmail] = useState("demo3@company.com");
  const [demoName, setDemoName] = useState("演示邮箱");
  const [imapEmail, setImapEmail] = useState("");
  const [imapProfile, setImapProfile] = useState("alibaba");
  const [imapHost, setImapHost] = useState("");
  const [imapPort, setImapPort] = useState("993");
  const [imapSsl, setImapSsl] = useState(true);
  const [imapUsername, setImapUsername] = useState("");
  const [imapPassword, setImapPassword] = useState("");
  const [verifyConnection, setVerifyConnection] = useState(false);

  async function load() {
    const token = requireAccessToken();
    if (!token) return;
    setLoading(true);
    const client = createApiClient();
    try {
      const providerList = await client.providers(token);
      setProviders(providerList);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : t("loadFailed"));
    }
    try {
      const accountList = await client.accounts(token);
      setAccounts(accountList);
    } catch (caught) {
      const status = (caught as Error & { status?: number }).status;
      if (status === 401) {
        clearTokens();
        window.location.href = "/login";
        return;
      }
      setError(caught instanceof Error ? caught.message : t("loadFailed"));
    } finally {
      setLoading(false);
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
    setError("");
    try {
      await createApiClient().createAccount(token, {
        provider: "mock",
        email_address: demoEmail,
        display_name: demoName,
        verify_connection: false,
      });
      toast.success("演示邮箱已绑定");
      await load();
    } catch (caught) {
      const detail = caught instanceof Error ? caught.message : t("loadFailed");
      setError(detail);
      toast.error("绑定失败", detail);
    } finally {
      setBusyId(null);
    }
  }

  async function bindImap(event: React.FormEvent) {
    event.preventDefault();
    const token = getAccessToken();
    if (!token) return;
    const isCustom = imapProfile === "__custom__";
    if (isCustom && !imapHost.trim()) {
      setError("请填写自定义 IMAP 服务器地址");
      return;
    }
    setBusyId("new");
    setError("");
    try {
      await createApiClient().createAccount(token, {
        provider: "imap",
        email_address: imapEmail,
        display_name: imapEmail,
        provider_profile: isCustom ? undefined : imapProfile,
        imap_host: isCustom ? imapHost.trim() : undefined,
        imap_port: isCustom ? Number(imapPort) || 993 : undefined,
        imap_ssl: isCustom ? imapSsl : undefined,
        username: imapUsername || undefined,
        password: imapPassword,
        verify_connection: verifyConnection,
      });
      setImapPassword("");
      toast.success("邮箱绑定成功", imapEmail);
      await load();
    } catch (caught) {
      const detail = caught instanceof Error ? caught.message : t("loadFailed");
      setError(detail);
      toast.error("绑定邮箱失败", detail);
    } finally {
      setBusyId(null);
    }
  }

  async function sync(accountId: string) {
    const token = getAccessToken();
    if (!token) return;
    setBusyId(accountId);
    try {
      const result = await createApiClient().syncAccount(token, accountId);
      toast.success(
        "同步完成",
        `新增 ${result.messages_created} 封邮件，${result.threads_created} 个会话，${result.attachments_created} 个附件。`,
      );
      await load();
    } catch (caught) {
      const detail = caught instanceof Error ? caught.message : t("loadFailed");
      setError(detail);
      toast.error("同步失败", detail);
    } finally {
      setBusyId(null);
    }
  }

  async function updateAccount(accountId: string, body: Record<string, unknown>) {
    const token = getAccessToken();
    if (!token) return;
    setBusyId(accountId);
    try {
      await createApiClient().updateAccount(token, accountId, body);
      toast.success("账号设置已更新");
      await load();
    } catch (caught) {
      toast.error("更新失败", caught instanceof Error ? caught.message : t("loadFailed"));
    } finally {
      setBusyId(null);
    }
  }

  async function unbind(account: EmailAccount) {
    const token = getAccessToken();
    if (!token) return;
    const ok = await confirm({
      title: "解绑这个邮箱？",
      description: `解绑 ${account.email_address} 后，本地已同步的邮件缓存会被删除，且无法恢复。`,
      confirmLabel: "确认解绑",
      danger: true,
    });
    if (!ok) return;
    setBusyId(account.id);
    try {
      await createApiClient().deleteAccount(token, account.id);
      toast.success("邮箱已解绑");
      await load();
    } catch (caught) {
      toast.error("解绑失败", caught instanceof Error ? caught.message : t("loadFailed"));
    } finally {
      setBusyId(null);
    }
  }

  const imapProvider = providers.find((item) => item.provider === "imap");
  const profiles = imapProvider?.profiles ?? [];

  return (
    <main className="page">
      <PageHeader
        icon="mail"
        title={t("accounts")}
        description="绑定企业邮箱与私人邮箱（QQ、163、126 等），凭证加密存储，不会在接口中明文返回。"
        actions={
          <Button
            variant="secondary"
            icon="refresh"
            loading={loading}
            onClick={() => void load()}
          >
            刷新
          </Button>
        }
      />

      {error ? (
        <div className="mb-4">
          <Callout tone="danger" title="操作提示">
            {error}
          </Callout>
        </div>
      ) : null}

      {loading && accounts.length === 0 ? (
        <div className="grid grid-auto mb-5">
          {[0, 1].map((index) => (
            <Card key={index} className="card-pad">
              <div className="flex gap-3 items-center">
                <Skeleton style={{ width: 44, height: 44, borderRadius: 12 }} />
                <div className="grow stack-sm">
                  <Skeleton className="skeleton-line" style={{ width: "45%" }} />
                  <Skeleton className="skeleton-line" style={{ width: "65%" }} />
                </div>
              </div>
              <Skeleton className="skeleton-line" style={{ width: "90%", marginTop: 16 }} />
            </Card>
          ))}
        </div>
      ) : accounts.length === 0 ? (
        <Card className="mb-5">
          <EmptyState
            icon="mail"
            title="还没有绑定邮箱"
            description="在下方添加一个演示邮箱或 IMAP 邮箱开始体验统一收件箱与 AI 能力。"
          />
        </Card>
      ) : (
        <div className="grid grid-auto mb-5">
          {accounts.map((account) => {
            const status = statusMeta(account.status);
            const config = account.provider_config ?? {};
            const imapHostValue = typeof config.imap_host === "string" ? config.imap_host : "";
            return (
              <Card key={account.id} className="card-pad card-hover" style={{ display: "grid", gap: 14 }}>
                <div className="flex gap-3 items-start">
                  <span className="stat-icon" style={{ width: 44, height: 44, borderRadius: 12 }}>
                    <Icon name={account.provider === "mock" ? "inbox" : "mail"} size={20} />
                  </span>
                  <div className="grow">
                    <div className="flex gap-2 items-center wrap">
                      <span style={{ fontWeight: 650, fontSize: 14 }}>
                        {account.display_name || account.email_address}
                      </span>
                      {account.is_primary ? <Badge tone="primary">主要邮箱</Badge> : null}
                      {account.is_default_send ? <Badge tone="info">默认发件</Badge> : null}
                    </div>
                    <div className="text-sm text-muted truncate">{account.email_address}</div>
                    <div className="flex gap-2 wrap mt-2">
                      <Badge>{providerLabel(account.provider)}</Badge>
                      <Badge tone={status.tone} dot>
                        {status.label}
                      </Badge>
                    </div>
                  </div>
                </div>

                <div className="stack-sm text-xs text-muted" style={{ gap: 4 }}>
                  <div className="flex gap-2 items-center">
                    <Icon name="clock" size={13} />
                    上次同步：{formatDateTime(account.last_sync_at)}
                  </div>
                  {imapHostValue ? (
                    <div className="flex gap-2 items-center">
                      <Icon name="server" size={13} />
                      {imapHostValue}
                    </div>
                  ) : null}
                </div>

                {account.sync_error ? (
                  <Callout tone="danger" icon="alert-triangle">
                    {account.sync_error}
                  </Callout>
                ) : null}

                <div className="flex gap-2 wrap" style={{ marginTop: "auto" }}>
                  <Button
                    size="sm"
                    icon="refresh"
                    loading={busyId === account.id}
                    onClick={() => void sync(account.id)}
                  >
                    同步
                  </Button>
                  {!account.is_primary ? (
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => void updateAccount(account.id, { is_primary: true })}
                    >
                      设为主要
                    </Button>
                  ) : null}
                  {!account.is_default_send ? (
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => void updateAccount(account.id, { is_default_send: true })}
                    >
                      设为默认发件
                    </Button>
                  ) : null}
                  <span className="grow" />
                  <Button
                    size="sm"
                    variant="danger-soft"
                    icon="trash"
                    onClick={() => void unbind(account)}
                  >
                    解绑
                  </Button>
                </div>
              </Card>
            );
          })}
        </div>
      )}

      <Card>
        <div className="card-header" style={{ borderBottom: 0, paddingBottom: 0 }}>
          <h2 className="card-title">
            <Icon name="plus" size={16} className="card-title-icon" />
            添加邮箱
          </h2>
        </div>
        <div style={{ padding: "0 20px" }}>
          <div className="tabs">
            <button
              type="button"
              className={cn("tab", tab === "imap" && "active")}
              onClick={() => setTab("imap")}
            >
              <Icon name="mail" size={15} />
              IMAP / SMTP 邮箱
            </button>
            <button
              type="button"
              className={cn("tab", tab === "demo" && "active")}
              onClick={() => setTab("demo")}
            >
              <Icon name="inbox" size={15} />
              演示邮箱（Mock）
            </button>
          </div>
        </div>
        <div className="card-body">
          {tab === "imap" ? (
            <>
              <Callout tone="info" title="使用授权码而不是登录密码">
                支持企业邮箱及 QQ、163、126 等私人邮箱。私人邮箱请在邮箱设置中生成 IMAP
                授权码后填入下方“授权码 / 应用密码”。
              </Callout>
              <form className="stack mt-4" onSubmit={bindImap} style={{ maxWidth: 680 }}>
                <div className="form-grid">
                  <Field label={t("emailAddress")} htmlFor="imap-email">
                    <input
                      id="imap-email"
                      className="input"
                      value={imapEmail}
                      onChange={(event) => setImapEmail(event.target.value)}
                      placeholder="name@example.com"
                      required
                    />
                  </Field>
                  <Field label={t("providerProfile")} htmlFor="imap-profile">
                    <select
                      id="imap-profile"
                      className="select"
                      value={imapProfile}
                      onChange={(event) => setImapProfile(event.target.value)}
                    >
                      {profiles.map((profile) => (
                        <option key={String(profile.name)} value={String(profile.name)}>
                          {String(profile.display_name ?? profile.name)} (
                          {String(profile.imap_host ?? "")})
                        </option>
                      ))}
                      <option value="__custom__">自定义 IMAP 服务器</option>
                    </select>
                  </Field>
                </div>

                {imapProfile === "__custom__" ? (
                  <div className="form-grid">
                    <Field label="IMAP 服务器" htmlFor="imap-host">
                      <input
                        id="imap-host"
                        className="input"
                        value={imapHost}
                        onChange={(event) => setImapHost(event.target.value)}
                        placeholder="例如 imap.qq.com"
                        required
                      />
                    </Field>
                    <div className="form-grid" style={{ gridTemplateColumns: "1fr 1fr" }}>
                      <Field label="IMAP 端口" htmlFor="imap-port">
                        <input
                          id="imap-port"
                          className="input"
                          type="number"
                          value={imapPort}
                          onChange={(event) => setImapPort(event.target.value)}
                          required
                        />
                      </Field>
                      <Field label="加密方式">
                        <label className="checkbox-row" style={{ height: 38 }}>
                          <input
                            type="checkbox"
                            checked={imapSsl}
                            onChange={(event) => setImapSsl(event.target.checked)}
                          />
                          使用 SSL
                        </label>
                      </Field>
                    </div>
                  </div>
                ) : null}

                <div className="form-grid">
                  <Field label={t("username")} htmlFor="imap-username" optional>
                    <input
                      id="imap-username"
                      className="input"
                      value={imapUsername}
                      onChange={(event) => setImapUsername(event.target.value)}
                      placeholder="默认使用上面的邮箱地址"
                    />
                  </Field>
                  <Field label={t("authCode")} htmlFor="imap-password">
                    <input
                      id="imap-password"
                      className="input"
                      type="password"
                      value={imapPassword}
                      onChange={(event) => setImapPassword(event.target.value)}
                      autoComplete="new-password"
                      required
                    />
                  </Field>
                </div>

                <label className="checkbox-row">
                  <input
                    type="checkbox"
                    checked={verifyConnection}
                    onChange={(event) => setVerifyConnection(event.target.checked)}
                  />
                  {t("verifyConnection")}
                </label>

                <div className="form-actions">
                  <Button type="submit" icon="plus" loading={busyId === "new"}>
                    {t("addMailbox")}
                  </Button>
                </div>
              </form>
            </>
          ) : (
            <>
              <Callout tone="neutral" title="无需任何外部凭据">
                使用本地合成邮件演示多邮箱同步、统一收件箱、搜索和只读 AI。
              </Callout>
              <form
                className="mt-4 stack"
                style={{ maxWidth: 680 }}
                onSubmit={(event) => {
                  event.preventDefault();
                  void bindDemo();
                }}
              >
                <div className="form-grid">
                  <Field label={t("emailAddress")} htmlFor="demo-email">
                    <input
                      id="demo-email"
                      className="input"
                      value={demoEmail}
                      onChange={(event) => setDemoEmail(event.target.value)}
                      required
                    />
                  </Field>
                  <Field label={t("displayName")} htmlFor="demo-name">
                    <input
                      id="demo-name"
                      className="input"
                      value={demoName}
                      onChange={(event) => setDemoName(event.target.value)}
                    />
                  </Field>
                </div>
                <div className="form-actions">
                  <Button type="submit" icon="plus" loading={busyId === "new"}>
                    {t("bindDemo")}
                  </Button>
                </div>
              </form>
            </>
          )}
        </div>
      </Card>
    </main>
  );
}
