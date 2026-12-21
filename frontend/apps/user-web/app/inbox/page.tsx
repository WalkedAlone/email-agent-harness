"use client";

import {
  createApiClient,
  type DigestResult,
  type EmailAccount,
  type ThreadItem,
} from "@harness/api-client";
import {
  Avatar,
  Badge,
  Button,
  Callout,
  Card,
  EmptyState,
  Icon,
  PageHeader,
  Skeleton,
  cn,
  formatDateTime,
  formatTime,
  useToast,
} from "@harness/ui";
import Link from "next/link";
import { useEffect, useState } from "react";

import { useI18n } from "@/lib/i18n";
import { getAccessToken, requireAccessToken } from "@/lib/session";

function triageTone(category?: string | null): "danger" | "info" | "neutral" {
  if (category === "urgent") return "danger";
  if (category === "normal") return "info";
  return "neutral";
}

function triageLabel(category: string): string {
  if (category === "urgent") return "紧急";
  if (category === "normal") return "普通";
  if (category === "ignore") return "忽略";
  return category;
}

function ThreadSkeleton() {
  return (
    <div>
      {[0, 1, 2, 3, 4].map((index) => (
        <div key={index} className="skeleton-row">
          <Skeleton style={{ width: 36, height: 36, borderRadius: 10 }} />
          <div className="grow stack-sm">
            <Skeleton className="skeleton-line" style={{ width: "30%" }} />
            <Skeleton className="skeleton-line" style={{ width: "65%", height: 14 }} />
            <Skeleton className="skeleton-line" style={{ width: "88%" }} />
          </div>
        </div>
      ))}
    </div>
  );
}

export default function InboxPage() {
  const { t } = useI18n();
  const toast = useToast();
  const [accounts, setAccounts] = useState<EmailAccount[]>([]);
  const [threads, setThreads] = useState<ThreadItem[]>([]);
  const [selectedAccount, setSelectedAccount] = useState("");
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);
  const [digest, setDigest] = useState<DigestResult | null>(null);
  const [digestLoading, setDigestLoading] = useState(false);
  const [error, setError] = useState("");

  async function loadThreads(
    accountFilter = selectedAccount,
    unreadFilter = unreadOnly,
    silent = false,
  ) {
    const token = requireAccessToken();
    if (!token) return;
    if (!silent) setLoading(true);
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
      setError("");
    } catch (caught) {
      if (!silent) setError(caught instanceof Error ? caught.message : t("loadFailed"));
    } finally {
      if (!silent) setLoading(false);
    }
  }

  useEffect(() => {
    void loadThreads();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    const handleThreadRead = (event: Event) => {
      const threadId = (event as CustomEvent<{ threadId?: string }>).detail?.threadId;
      if (!threadId) return;
      setThreads((items) =>
        items.map((thread) =>
          thread.id === threadId
            ? {
                ...thread,
                unread_count: 0,
                latest_message: thread.latest_message
                  ? { ...thread.latest_message, is_read: true }
                  : thread.latest_message,
              }
            : thread,
        ),
      );
    };
    window.addEventListener("harness:thread-read", handleThreadRead);
    return () => window.removeEventListener("harness:thread-read", handleThreadRead);
  }, []);

  useEffect(() => {
    const timer = window.setInterval(() => {
      if (document.visibilityState === "visible") {
        void loadThreads(selectedAccount, unreadOnly, true);
      }
    }, 30000);
    return () => window.clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedAccount, unreadOnly]);

  async function syncAll() {
    const token = getAccessToken();
    if (!token) return;
    if (accounts.length === 0) {
      toast.warning("还没有可同步的邮箱", "请先前往“邮箱账号”绑定邮箱。");
      return;
    }
    setSyncing(true);
    setError("");
    try {
      const client = createApiClient();
      let created = 0;
      let updated = 0;
      let attachmentsExtracted = 0;
      let triaged = 0;
      let summarized = 0;
      let tasks = 0;
      let events = 0;
      for (const account of accounts) {
        const result = await client.syncAccount(token, account.id);
        created += result.messages_created;
        updated += result.messages_updated;
        attachmentsExtracted += result.attachments_extracted ?? 0;
        triaged += result.auto_triaged ?? 0;
        summarized += result.auto_summarized ?? 0;
        tasks += result.tasks_created ?? 0;
        events += result.events_created ?? 0;
      }
      const automaticParts: string[] = [];
      if (attachmentsExtracted) automaticParts.push(`解析/OCR 附件 ${attachmentsExtracted} 个`);
      if (triaged) automaticParts.push(`自动分诊 ${triaged} 封`);
      if (summarized) automaticParts.push(`生成摘要 ${summarized} 个会话`);
      if (tasks) automaticParts.push(`待办候选 ${tasks} 个`);
      if (events) automaticParts.push(`日程候选 ${events} 个`);
      const automatic = automaticParts.length > 0 ? `；${automaticParts.join("、")}` : "";
      toast.success("同步完成", `新增 ${created} 封邮件，更新 ${updated} 封邮件${automatic}。`);
      await loadThreads();
    } catch (caught) {
      const detail = caught instanceof Error ? caught.message : t("loadFailed");
      setError(detail);
      toast.error("同步失败", detail);
    } finally {
      setSyncing(false);
    }
  }

  async function generateDigest() {
    const token = getAccessToken();
    if (!token) return;
    setDigestLoading(true);
    try {
      const result = await createApiClient().digest(token, { scope: "all" });
      setDigest(result);
      toast.success("今日摘要已生成");
    } catch (caught) {
      const detail = caught instanceof Error ? caught.message : t("loadFailed");
      setError(detail);
      toast.error("生成摘要失败", detail);
    } finally {
      setDigestLoading(false);
    }
  }

  function selectAccount(accountId: string) {
    setSelectedAccount(accountId);
    void loadThreads(accountId, unreadOnly);
  }

  return (
    <main className="page">
      <PageHeader
        icon="inbox"
        title={t("inbox")}
        description="聚合所有已绑定邮箱的邮件会话；后台定时接收新邮件并自动解析/OCR 附件、分诊、生成中文摘要与待办/日程候选，页面每 30 秒静默刷新。"
        actions={
          <>
            <Button
              variant="secondary"
              icon="refresh"
              onClick={() => void loadThreads()}
              loading={loading}
            >
              刷新
            </Button>
            <Button
              variant="secondary"
              icon="sparkles"
              onClick={() => void generateDigest()}
              loading={digestLoading}
            >
              {t("generateDigest")}
            </Button>
            <Button icon="refresh" onClick={() => void syncAll()} loading={syncing}>
              {syncing ? t("syncing") : "同步全部"}
            </Button>
          </>
        }
      />

      {error ? (
        <div className="mb-4">
          <Callout tone="danger" title="操作未完成">
            {error}
          </Callout>
        </div>
      ) : null}

      {digest ? (
        <div className="ai-panel mb-4">
          <div className="ai-panel-head">
            <span className="ai-panel-badge">
              <Icon name="sparkles" size={15} />
              {t("digest")} · {digest.date}
            </span>
            <span className="grow" />
            <span className="text-xs text-faint">
              {digest.message_count} 封邮件{digest.model ? ` · ${digest.model}` : ""}
            </span>
            <Button
              variant="ghost"
              size="sm"
              className="btn-icon"
              onClick={() => setDigest(null)}
              aria-label="关闭摘要"
            >
              <Icon name="x" size={14} />
            </Button>
          </div>
          <div className="ai-panel-body pre-wrap">{digest.digest}</div>
        </div>
      ) : null}

      <Card className="card-pad mb-4">
        <div className="flex gap-3 items-center wrap">
          <div className="segmented">
            <button
              type="button"
              className={cn("segmented-btn", selectedAccount === "" && "active")}
              onClick={() => selectAccount("")}
            >
              全部邮箱
            </button>
            {accounts.map((account) => (
              <button
                key={account.id}
                type="button"
                className={cn("segmented-btn", selectedAccount === account.id && "active")}
                onClick={() => selectAccount(account.id)}
              >
                {account.display_name || account.email_address}
              </button>
            ))}
          </div>
          <label className="checkbox-row">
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
          <span className="grow" />
          <span className="text-sm text-muted">
            {loading ? "加载中…" : `${threads.length} 个会话`}
          </span>
        </div>
      </Card>

      <Card className="list-card">
        {loading && threads.length === 0 ? (
          <ThreadSkeleton />
        ) : threads.length === 0 ? (
          accounts.length === 0 ? (
            <EmptyState
              icon="mail"
              title="还没有绑定邮箱"
              description={t("noAccounts")}
              action={
                <Link href="/accounts" className="btn btn-primary">
                  <Icon name="plus" size={15} />
                  去绑定邮箱
                </Link>
              }
            />
          ) : (
            <EmptyState
              icon="inbox"
              title="没有符合条件的会话"
              description='点击"同步全部"从已绑定邮箱拉取最新邮件，或调整邮箱与未读筛选条件。'
              action={
                <Button icon="refresh" onClick={() => void syncAll()} loading={syncing}>
                  {syncing ? t("syncing") : "同步全部"}
                </Button>
              }
            />
          )
        ) : (
          threads.map((thread) => {
            const latest = thread.latest_message;
            const sender = latest?.from_name || latest?.from_address || thread.subject || "邮件";
            return (
              <Link
                key={thread.id}
                href={`/inbox/thread/${thread.id}`}
                className={cn("mail-item", thread.unread_count > 0 && "unread")}
              >
                <Avatar name={sender} />
                <div className="mail-main">
                  <div className="mail-top">
                    <span className="mail-from">
                      {sender}
                      {latest?.from_address && latest.from_address !== sender ? (
                        <span className="text-faint" style={{ fontWeight: 400 }}>
                          {" "}
                          &lt;{latest.from_address}&gt;
                        </span>
                      ) : null}
                    </span>
                    <span className="mail-time">{formatTime(thread.last_message_at)}</span>
                  </div>
                  <div className="mail-subject-line">
                    {thread.unread_count > 0 ? (
                      <span
                        style={{
                          width: 8,
                          height: 8,
                          borderRadius: "50%",
                          background: "var(--primary)",
                          flexShrink: 0,
                        }}
                      />
                    ) : null}
                    <span className="mail-subject">{thread.subject || "(无主题)"}</span>
                    {latest?.triage_category ? (
                      <Badge tone={triageTone(latest.triage_category)}>
                        {triageLabel(latest.triage_category)}
                      </Badge>
                    ) : null}
                    {thread.has_attachments ? (
                      <span className="text-faint" title="含附件">
                        <Icon name="paperclip" size={13} />
                      </span>
                    ) : null}
                  </div>
                  <div className="mail-snippet">{latest?.snippet || "（无正文预览）"}</div>
                  <div className="flex gap-2 text-xs text-faint wrap" style={{ marginTop: 2 }}>
                    <span className="inline-flex items-center gap-1">
                      <Icon name="mail" size={11} />
                      {thread.account_email}
                    </span>
                    <span>·</span>
                    <span>{thread.message_count} 封邮件</span>
                    {thread.unread_count > 0 ? (
                      <>
                        <span>·</span>
                        <span style={{ color: "var(--primary)", fontWeight: 600 }}>
                          {thread.unread_count} 封未读
                        </span>
                      </>
                    ) : null}
                    {thread.summary ? (
                      <>
                        <span>·</span>
                        <span
                          className="inline-flex items-center gap-1"
                          style={{ color: "var(--primary)" }}
                        >
                          <Icon name="sparkles" size={11} />
                          已有摘要
                        </span>
                      </>
                    ) : null}
                    {thread.last_message_at ? (
                      <>
                        <span className="hide-mobile">·</span>
                        <span className="hide-mobile">{formatDateTime(thread.last_message_at)}</span>
                      </>
                    ) : null}
                  </div>
                </div>
              </Link>
            );
          })
        )}
      </Card>
    </main>
  );
}
