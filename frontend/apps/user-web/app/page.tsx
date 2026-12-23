"use client";

import {
  createApiClient,
  type DigestResult,
  type EmailAccount,
  type EmailDraft,
  type ExtractedEvent,
  type ExtractedTask,
  type ReminderItem,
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
  type IconName,
} from "@harness/ui";
import Link from "next/link";
import { useEffect, useState } from "react";

import { requireAccessToken } from "@/lib/session";

interface QuickAction {
  href: string;
  icon: IconName;
  title: string;
  description: string;
}

const QUICK_ACTIONS: QuickAction[] = [
  { href: "/search", icon: "sparkles", title: "AI 搜索问答", description: "跨邮箱提问，回答附带引用" },
  { href: "/accounts", icon: "plus", title: "添加邮箱", description: "绑定企业邮箱或私人邮箱" },
  { href: "/rules", icon: "zap", title: "自动规则", description: "标签、通知与草稿自动化" },
  { href: "/tasks", icon: "check-square", title: "待办与日程", description: "从邮件中提取行动项" },
];

function greetingForHour(hour: number): string {
  if (hour < 6) return "夜深了";
  if (hour < 12) return "早上好";
  if (hour < 18) return "下午好";
  return "晚上好";
}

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

export default function HomePage() {
  const toast = useToast();
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [fullName, setFullName] = useState("");
  const [accounts, setAccounts] = useState<EmailAccount[]>([]);
  const [threads, setThreads] = useState<ThreadItem[]>([]);
  const [drafts, setDrafts] = useState<EmailDraft[]>([]);
  const [tasks, setTasks] = useState<ExtractedTask[]>([]);
  const [events, setEvents] = useState<ExtractedEvent[]>([]);
  const [digest, setDigest] = useState<DigestResult | null>(null);
  const [digestLoading, setDigestLoading] = useState(false);
  const [reminders, setReminders] = useState<ReminderItem[]>([]);
  const [reminderOverdue, setReminderOverdue] = useState(0);
  const [reminderDueSoon, setReminderDueSoon] = useState(0);
  const [candidateBusy, setCandidateBusy] = useState<string | null>(null);
  const [greeting, setGreeting] = useState("你好");

  useEffect(() => {
    setGreeting(greetingForHour(new Date().getHours()));
    const token = requireAccessToken();
    if (!token) return;
    const client = createApiClient();
    let cancelled = false;
    setLoading(true);
    Promise.all([
      client.me(token).catch(() => ({}) as Record<string, unknown>),
      client.accounts(token).catch(() => [] as EmailAccount[]),
      client.threads(token, { limit: 60 }).catch(() => [] as ThreadItem[]),
      client.drafts(token).catch(() => [] as EmailDraft[]),
      client.extractions(token).catch(() => ({ tasks: [] as ExtractedTask[], events: [] as ExtractedEvent[] })),
      client
        .extractionReminders(token, 48)
        .catch(() => ({ within_hours: 48, overdue: 0, due_soon: 0, items: [] as ReminderItem[] })),
    ])
      .then(([me, accountList, threadList, draftList, extractionList, reminderList]) => {
        if (cancelled) return;
        if (typeof me.full_name === "string") setFullName(me.full_name);
        setAccounts(accountList);
        setThreads(threadList);
        setDrafts(draftList);
        setTasks(extractionList.tasks ?? []);
        setEvents(extractionList.events ?? []);
        setReminders(reminderList.items ?? []);
        setReminderOverdue(reminderList.overdue ?? 0);
        setReminderDueSoon(reminderList.due_soon ?? 0);
      })
      .catch((caught) => {
        if (!cancelled) setError(caught instanceof Error ? caught.message : "加载失败");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  async function decideCandidate(item: ExtractedTask | ExtractedEvent, status: "confirmed" | "dismissed") {
    const token = requireAccessToken();
    if (!token) return;
    const isTask = "due_at" in item && !("start_at" in item);
    const key = `${isTask ? "task" : "event"}:${item.id}`;
    setCandidateBusy(key);
    try {
      const client = createApiClient();
      if (isTask) {
        await client.updateExtractedTask(token, item.id, { status });
        setTasks((items) =>
          items.map((task) => (task.id === item.id ? { ...task, status } : task)),
        );
      } else {
        await client.updateExtractedEvent(token, item.id, { status });
        setEvents((items) =>
          items.map((event) => (event.id === item.id ? { ...event, status } : event)),
        );
      }
      toast.success(status === "confirmed" ? "已确认" : "已忽略", item.title);
      const nextReminders = await client.extractionReminders(token, 48);
      setReminders(nextReminders.items ?? []);
      setReminderOverdue(nextReminders.overdue ?? 0);
      setReminderDueSoon(nextReminders.due_soon ?? 0);
    } catch (caught) {
      toast.error("更新失败", caught instanceof Error ? caught.message : undefined);
    } finally {
      setCandidateBusy(null);
    }
  }

  async function generateDigest() {
    const token = requireAccessToken();
    if (!token) return;
    setDigestLoading(true);
    try {
      const result = await createApiClient().digest(token, { scope: "all" });
      setDigest(result);
      toast.success("今日摘要已生成");
    } catch (caught) {
      toast.error("生成摘要失败", caught instanceof Error ? caught.message : undefined);
    } finally {
      setDigestLoading(false);
    }
  }

  const unreadThreads = threads.filter((thread) => thread.unread_count > 0);
  const pendingTasks = tasks.filter((task) => task.status === "candidate");
  const pendingEvents = events.filter((event) => event.status === "candidate");
  const errorAccounts = accounts.filter((account) => Boolean(account.sync_error));
  const recentThreads = threads.slice(0, 5);
  const pendingList = [...pendingTasks, ...pendingEvents].slice(0, 4);
  const analyzedThreads = threads
    .filter((thread) => thread.summary || thread.latest_message?.triage_category)
    .slice(0, 6);
  const urgentCount = analyzedThreads.filter(
    (thread) => thread.latest_message?.triage_category === "urgent",
  ).length;
  const normalCount = analyzedThreads.filter(
    (thread) => thread.latest_message?.triage_category === "normal",
  ).length;
  const ignoreCount = analyzedThreads.filter(
    (thread) => thread.latest_message?.triage_category === "ignore",
  ).length;

  return (
    <main className="page">
      <PageHeader
        title={`${greeting}${fullName ? `，${fullName}` : ""}`}
        description="这里是你的邮件智能工作台，快速掌握今日概况并开始处理。"
        actions={
          <>
            <Link href="/drafts" className="btn btn-secondary">
              <Icon name="pen" size={15} />
              写邮件
            </Link>
            <Link href="/inbox" className="btn btn-primary">
              <Icon name="inbox" size={15} />
              进入收件箱
            </Link>
          </>
        }
      />

      {error ? (
        <div className="mb-4">
          <Callout tone="danger" title="部分数据加载失败">
            {error}
          </Callout>
        </div>
      ) : null}

      <Card className="home-summary-panel mb-4">
        <div className="home-summary-head">
          <div>
            <div className="section-label">新邮件摘要与紧急程度</div>
            <h2 className="home-summary-title">
              <Icon name="sparkles" size={17} />
              最新邮件 AI 摘要
            </h2>
          </div>
          <span className="grow" />
          {!loading ? (
            <div className="flex gap-2 items-center wrap">
              <Badge tone="danger">紧急 {urgentCount}</Badge>
              <Badge tone="info">普通 {normalCount}</Badge>
              <Badge tone="neutral">忽略 {ignoreCount}</Badge>
              <Link href="/inbox" className="stat-link inline-flex items-center gap-1">
                查看全部
                <Icon name="chevron-right" size={13} />
              </Link>
            </div>
          ) : null}
        </div>
        {loading ? (
          <div className="home-summary-grid">
            {[0, 1, 2].map((index) => (
              <div key={index} className="home-summary-card">
                <Skeleton className="skeleton-line" style={{ width: "35%" }} />
                <Skeleton className="skeleton-line" style={{ width: "75%", height: 18 }} />
                <Skeleton className="skeleton-line" style={{ width: "95%" }} />
                <Skeleton className="skeleton-line" style={{ width: "85%" }} />
              </div>
            ))}
          </div>
        ) : analyzedThreads.length === 0 ? (
          <EmptyState
            icon="sparkles"
            title="暂无已分析的新邮件"
            description="绑定邮箱并同步后，AI 会自动生成中文摘要和紧急程度，并直接展示在这里。"
            action={
              <Link href="/accounts" className="btn btn-primary btn-sm">
                <Icon name="plus" size={14} />
                绑定邮箱
              </Link>
            }
          />
        ) : (
          <div className="home-summary-grid">
            {analyzedThreads.map((thread) => {
              const latest = thread.latest_message;
              const category = latest?.triage_category;
              const summaryText = thread.summary || latest?.snippet || "摘要生成中…";
              return (
                <Link
                  key={thread.id}
                  href={`/inbox/thread/${thread.id}`}
                  className={cn(
                    "home-summary-card",
                    category === "urgent" && "triage-urgent",
                    category === "normal" && "triage-normal",
                    category === "ignore" && "triage-ignore",
                    !category && "triage-pending",
                  )}
                >
                  <div className="home-summary-card-top">
                    {category ? (
                      <Badge tone={triageTone(category)}>{triageLabel(category)}</Badge>
                    ) : (
                      <Badge tone="neutral">待分析</Badge>
                    )}
                    <span className="home-summary-meta">
                      {latest?.from_name || latest?.from_address || "未知发件人"}
                    </span>
                    <span className="grow" />
                    <span className="home-summary-meta">
                      {formatDateTime(thread.last_message_at)}
                    </span>
                  </div>
                  <div className="home-summary-card-title">
                    {thread.subject || "(无主题)"}
                  </div>
                  <div className="home-summary-meta">
                    <span>{thread.account_email}</span>
                    <span>·</span>
                    <span>{thread.message_count} 封邮件</span>
                    {latest?.triage_confidence !== null &&
                    latest?.triage_confidence !== undefined ? (
                      <>
                        <span>·</span>
                        <span>置信度 {Math.round(latest.triage_confidence * 100)}%</span>
                      </>
                    ) : null}
                  </div>
                  <div className="home-summary-text pre-wrap">{summaryText}</div>
                  {latest?.triage_reason ? (
                    <div className="home-summary-reason">分诊理由：{latest.triage_reason}</div>
                  ) : null}
                </Link>
              );
            })}
          </div>
        )}
      </Card>

      <div className="grid grid-stats mb-4">
        <Link href="/accounts" className="card card-hover stat-card" style={{ textDecoration: "none" }}>
          <div className="stat-top">
            <span className="stat-label">
              <span className="stat-icon">
                <Icon name="mail" size={15} />
              </span>
              已绑定邮箱
            </span>
          </div>
          {loading ? (
            <Skeleton className="skeleton-line" style={{ width: "50%", height: 26, marginTop: 8 }} />
          ) : (
            <div className="stat-value">{accounts.length}</div>
          )}
          <div className="stat-meta">
            {errorAccounts.length > 0 ? (
              <span style={{ color: "var(--danger)" }}>{errorAccounts.length} 个账号同步异常</span>
            ) : accounts.length > 0 ? (
              <span style={{ color: "var(--success)" }}>全部同步正常</span>
            ) : (
              "尚未绑定邮箱"
            )}
          </div>
        </Link>

        <Link href="/inbox" className="card card-hover stat-card" style={{ textDecoration: "none" }}>
          <div className="stat-top">
            <span className="stat-label">
              <span className="stat-icon">
                <Icon name="inbox" size={15} />
              </span>
              未读会话
            </span>
          </div>
          {loading ? (
            <Skeleton className="skeleton-line" style={{ width: "50%", height: 26, marginTop: 8 }} />
          ) : (
            <div className="stat-value">{unreadThreads.length}</div>
          )}
          <div className="stat-meta">共 {threads.length} 个最近会话</div>
        </Link>

        <Link href="/tasks" className="card card-hover stat-card" style={{ textDecoration: "none" }}>
          <div className="stat-top">
            <span className="stat-label">
              <span className="stat-icon">
                <Icon name="check-square" size={15} />
              </span>
              待确认事项
            </span>
          </div>
          {loading ? (
            <Skeleton className="skeleton-line" style={{ width: "50%", height: 26, marginTop: 8 }} />
          ) : (
            <div className="stat-value">{pendingTasks.length + pendingEvents.length}</div>
          )}
          <div className="stat-meta">
            {pendingTasks.length} 个待办 · {pendingEvents.length} 个日程
          </div>
        </Link>

        <Link href="/drafts" className="card card-hover stat-card" style={{ textDecoration: "none" }}>
          <div className="stat-top">
            <span className="stat-label">
              <span className="stat-icon">
                <Icon name="pen" size={15} />
              </span>
              草稿
            </span>
          </div>
          {loading ? (
            <Skeleton className="skeleton-line" style={{ width: "50%", height: 26, marginTop: 8 }} />
          ) : (
            <div className="stat-value">{drafts.length}</div>
          )}
          <div className="stat-meta">
            {drafts.filter((draft) => draft.status !== "sent").length} 个待发送
          </div>
        </Link>
      </div>

      <div className="quick-grid home-quick-grid">
        {QUICK_ACTIONS.map((action) => (
          <Link key={action.href} href={action.href} className="quick-tile">
            <span className="quick-tile-icon">
              <Icon name={action.icon} size={18} />
            </span>
            <span className="quick-tile-copy">
              <span className="quick-tile-title">{action.title}</span>
              <span className="quick-tile-desc">{action.description}</span>
            </span>
          </Link>
        ))}
      </div>

      <div className="home-main-grid">
        <Card className="list-card home-mail-card">
          <div className="card-header">
            <h2 className="card-title">
              <Icon name="inbox" size={16} className="card-title-icon" />
              最近邮件
            </h2>
            <Link href="/inbox" className="stat-link inline-flex items-center gap-1">
              查看全部
              <Icon name="chevron-right" size={13} />
            </Link>
          </div>
          {loading ? (
            <div>
              {[0, 1, 2, 3].map((index) => (
                <div key={index} className="skeleton-row">
                  <Skeleton style={{ width: 36, height: 36, borderRadius: 10 }} />
                  <div className="grow stack-sm">
                    <Skeleton className="skeleton-line" style={{ width: "32%" }} />
                    <Skeleton className="skeleton-line" style={{ width: "68%", height: 14 }} />
                    <Skeleton className="skeleton-line" style={{ width: "90%" }} />
                  </div>
                </div>
              ))}
            </div>
          ) : recentThreads.length === 0 ? (
            <EmptyState
              icon="inbox"
              title="还没有邮件"
              description="绑定邮箱并同步后，最近的会话会出现在这里。"
              action={
                <Link href="/accounts" className="btn btn-primary btn-sm">
                  <Icon name="plus" size={14} />
                  绑定邮箱
                </Link>
              }
            />
          ) : (
            recentThreads.map((thread) => {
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
                      <span className="mail-from">{sender}</span>
                      <span className="mail-time">{formatTime(thread.last_message_at)}</span>
                    </div>
                    <div className="mail-subject-line">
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
                    <div className="flex gap-2 text-xs text-faint wrap home-mail-meta">
                      <span>{thread.account_email}</span>
                      <span>·</span>
                      <span>{thread.message_count} 封邮件</span>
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
                    </div>
                  </div>
                </Link>
              );
            })
          )}
        </Card>

        <div className="home-side-stack">
          <Card className="card-pad home-reminder-card">
            <div className="flex justify-between items-center gap-3 mb-3">
              <h2 className="card-title">
                <Icon name="clock" size={16} className="card-title-icon" />
                到期提醒
              </h2>
              <div className="flex gap-1 wrap">
                {reminderOverdue > 0 ? <Badge tone="danger">逾期 {reminderOverdue}</Badge> : null}
                {reminderDueSoon > 0 ? <Badge tone="warning">24h 内 {reminderDueSoon}</Badge> : null}
              </div>
            </div>
            {loading ? (
              <div className="stack-sm">
                <Skeleton className="skeleton-line" style={{ width: "80%" }} />
                <Skeleton className="skeleton-line" style={{ width: "60%" }} />
              </div>
            ) : reminders.length === 0 ? (
              <p className="text-sm text-muted home-empty-text">
                未来 48 小时暂无已确认的到期待办或日程。
              </p>
            ) : (
              <div className="stack-sm reminder-list">
                {reminders.slice(0, 5).map((item) => (
                  <div key={`${item.kind}:${item.id}`} className="reminder-item">
                    <div className="flex gap-2 items-center">
                      <Badge
                        tone={item.urgency === "overdue" ? "danger" : item.urgency === "due_soon" ? "warning" : "info"}
                      >
                        {item.urgency === "overdue"
                          ? "已逾期"
                          : item.urgency === "due_soon"
                            ? "24h 内"
                            : "即将到期"}
                      </Badge>
                      <span className="text-xs text-faint">{item.kind === "task" ? "待办" : "日程"}</span>
                      <span className="grow" />
                      <span className="text-xs text-muted">{formatDateTime(item.when)}</span>
                    </div>
                    <div className="reminder-title">{item.title}</div>
                    {item.hours_until !== null && item.hours_until < 0 ? (
                      <div className="text-xs" style={{ color: "var(--danger)" }}>
                        已逾期 {Math.abs(item.hours_until).toFixed(1)} 小时
                      </div>
                    ) : null}
                  </div>
                ))}
                <Link href="/tasks" className="stat-link inline-flex items-center gap-1">
                  查看全部待办与日程
                  <Icon name="chevron-right" size={13} />
                </Link>
              </div>
            )}
          </Card>

          <Card className="card-pad">
            <div className="flex justify-between items-center gap-3 mb-3">
              <h2 className="card-title">
                <span style={{ color: "var(--primary)" }}>
                  <Icon name="sparkles" size={16} />
                </span>
                AI 每日摘要
              </h2>
              {digest ? <Badge tone="primary">{digest.date}</Badge> : null}
            </div>
            {digest ? (
              <div className="ai-panel">
                <div className="ai-panel-body pre-wrap">{digest.digest}</div>
                <div className="ai-panel-meta">
                  <span>覆盖 {digest.message_count} 封邮件</span>
                  {digest.model ? <span>模型：{digest.model}</span> : null}
                  {digest.usage ? <span>{digest.usage.total_tokens} tokens</span> : null}
                </div>
              </div>
            ) : (
              <>
                <p className="text-sm text-muted" style={{ lineHeight: 1.65 }}>
                  让 AI 汇总今天所有邮箱的重要邮件、待办与需要你关注的事项。
                </p>
                <Button
                  className="mt-3"
                  icon="sparkles"
                  loading={digestLoading}
                  onClick={() => void generateDigest()}
                >
                  {digestLoading ? "生成中..." : "生成今日摘要"}
                </Button>
              </>
            )}
          </Card>

          <Card className="list-card">
            <div className="card-header">
              <h2 className="card-title">
                <Icon name="check-square" size={16} className="card-title-icon" />
                待确认事项
              </h2>
              <Link href="/tasks" className="stat-link inline-flex items-center gap-1">
                全部
                <Icon name="chevron-right" size={13} />
              </Link>
            </div>
            {loading ? (
              <div className="card-body stack-sm">
                <Skeleton className="skeleton-line" style={{ width: "80%" }} />
                <Skeleton className="skeleton-line" style={{ width: "60%" }} />
              </div>
            ) : pendingList.length === 0 ? (
              <div className="card-body text-sm text-muted">
                暂无待确认的待办或日程。可以在邮件线程页点击“提取待办与日程”。
              </div>
            ) : (
              <div style={{ padding: "8px 0" }}>
                {pendingList.map((item) => {
                  const isTask = "title" in item && "due_at" in item && !("start_at" in item);
                  const when = isTask
                    ? (item as ExtractedTask).due_at
                    : (item as ExtractedEvent).start_at;
                  return (
                    <div
                      key={item.id}
                      style={{
                        display: "flex",
                        alignItems: "center",
                        gap: 10,
                        padding: "10px 20px",
                        borderBottom: "1px solid var(--border)",
                      }}
                    >
                      <span
                        className="stat-icon"
                        style={{ width: 28, height: 28, borderRadius: 8 }}
                      >
                        <Icon name={isTask ? "check-square" : "calendar"} size={14} />
                      </span>
                      <div className="grow">
                        <div className="text-sm font-semibold truncate" style={{ color: "var(--fg)" }}>
                          {item.title}
                        </div>
                        <div className="text-xs text-muted">
                          {isTask ? "待办" : "日程"}
                          {when ? ` · ${formatDateTime(when)}` : " · 时间未识别"}
                        </div>
                      </div>
                      <Button
                        size="sm"
                        icon="check"
                        loading={candidateBusy === `${isTask ? "task" : "event"}:${item.id}`}
                        disabled={candidateBusy !== null}
                        onClick={() => void decideCandidate(item, "confirmed")}
                      >
                        确认
                      </Button>
                      <Button
                        size="sm"
                        variant="ghost"
                        icon="x"
                        disabled={candidateBusy !== null}
                        onClick={() => void decideCandidate(item, "dismissed")}
                      >
                        忽略
                      </Button>
                    </div>
                  );
                })}
              </div>
            )}
          </Card>
        </div>
      </div>
    </main>
  );
}
