"use client";

import {
  createApiClient,
  type AdminAuditLog,
  type AdminInvite,
  type AdminSystemStatus,
  type AdminUsageReport,
  type AdminUser,
  type AutomationRule,
  type LegalHold,
} from "@harness/api-client";
import {
  Badge,
  Button,
  Callout,
  Card,
  EmptyState,
  Icon,
  PageHeader,
  Skeleton,
  formatCompact,
  formatDateTime,
  formatNumber,
  formatTime,
  useToast,
  type IconName,
} from "@harness/ui";
import Link from "next/link";
import { useEffect, useState } from "react";

import { API_BASE_URL, USER_WEB_URL } from "@/lib/config";
import { requireAdminToken } from "@/lib/session";

interface HealthState {
  loading: boolean;
  ok: boolean | null;
  latency?: number;
  detail?: string;
  checkedAt?: string;
}

interface QuickAction {
  href: string;
  icon: IconName;
  title: string;
  description: string;
}

const QUICK_ACTIONS: QuickAction[] = [
  { href: "/invites", icon: "plus", title: "生成邀请链接", description: "邀请新成员加入企业工作区" },
  { href: "/users", icon: "users", title: "用户管理", description: "调整角色、启用或停用账号" },
  { href: "/rules", icon: "zap", title: "规则审批", description: "审核员工提交的自动化规则" },
  { href: "/governance", icon: "shield", title: "合规与保留", description: "保留策略、法律保全与安全管理" },
];

function isPendingInvite(invite: AdminInvite): boolean {
  return (
    !invite.accepted_at &&
    !invite.revoked_at &&
    new Date(invite.expires_at).getTime() > Date.now()
  );
}

function auditTone(
  action: string,
): "primary" | "success" | "warning" | "danger" | "info" | "neutral" {
  if (action.startsWith("legal_hold")) return "warning";
  if (action.startsWith("auth.")) return "info";
  if (action.includes("delete") || action.includes("revoked")) return "danger";
  if (action.includes("created") || action.includes("accepted")) return "success";
  if (action.includes("updated") || action.includes("decided")) return "primary";
  return "neutral";
}

export default function AdminHomePage() {
  const toast = useToast();
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [status, setStatus] = useState<AdminSystemStatus | null>(null);
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [invites, setInvites] = useState<AdminInvite[]>([]);
  const [rules, setRules] = useState<AutomationRule[]>([]);
  const [holds, setHolds] = useState<LegalHold[]>([]);
  const [audit, setAudit] = useState<AdminAuditLog[]>([]);
  const [usage, setUsage] = useState<AdminUsageReport | null>(null);
  const [health, setHealth] = useState<HealthState | null>(null);

  async function load() {
    const token = requireAdminToken();
    if (!token) return;
    setLoading(true);
    setError("");
    const client = createApiClient();
    try {
      const systemStatus = await client.adminSystemStatus(token);
      const [userList, inviteList, ruleList, holdList, auditList, usageReport] =
        await Promise.all([
          client.adminUsers(token).catch(() => [] as AdminUser[]),
          client.adminInvites(token).catch(() => [] as AdminInvite[]),
          client.adminRules(token).catch(() => [] as AutomationRule[]),
          client.adminLegalHolds(token).catch(() => [] as LegalHold[]),
          client.adminAuditLogs(token, { limit: 8 }).catch(() => [] as AdminAuditLog[]),
          client.adminUsageReport(token).catch(() => null),
        ]);
      setStatus(systemStatus);
      setUsers(userList);
      setInvites(inviteList);
      setRules(ruleList);
      setHolds(holdList);
      setAudit(auditList);
      setUsage(usageReport);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "加载失败");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function checkHealth() {
    setHealth({ loading: true, ok: null });
    const started = typeof performance !== "undefined" ? performance.now() : Date.now();
    try {
      const response = await fetch(`${API_BASE_URL}/healthz`, {
        headers: { Accept: "application/json" },
      });
      const elapsed = (typeof performance !== "undefined" ? performance.now() : Date.now()) - started;
      const latency = Math.max(1, Math.round(elapsed));
      const text = await response.text();
      if (response.ok) {
        setHealth({
          loading: false,
          ok: true,
          latency,
          detail: text || "ok",
          checkedAt: new Date().toLocaleTimeString("zh-CN"),
        });
        toast.success("后端连接正常", `${API_BASE_URL} · ${latency}ms`);
      } else {
        setHealth({ loading: false, ok: false, detail: `HTTP ${response.status}` });
        toast.error("后端返回异常状态", `HTTP ${response.status}`);
      }
    } catch (caught) {
      const detail = caught instanceof Error ? caught.message : "网络错误";
      setHealth({ loading: false, ok: false, detail });
      toast.error("无法连接后端", `${API_BASE_URL} · ${detail}`);
    }
  }

  const activeUsers = users.filter((user) => user.is_active).length;
  const mfaUsers = users.filter((user) => user.mfa_enabled).length;
  const pendingInvites = invites.filter(isPendingInvite);
  const pendingRules = rules.filter((rule) => rule.status === "pending_approval");
  const activeHolds = holds.filter((hold) => hold.status === "active");
  const inProgressHolds = holds.filter(
    (hold) => hold.status === "pending_approval" || hold.status === "release_pending",
  );

  const pendingItems: Array<{
    key: string;
    href: string;
    icon: IconName;
    title: string;
    meta: string;
  }> = [
    ...pendingRules.map((rule) => ({
      key: `rule-${rule.id}`,
      href: "/rules",
      icon: "zap" as IconName,
      title: `规则待审批：${rule.name}`,
      meta: `创建于 ${formatDateTime(rule.created_at)}`,
    })),
    ...pendingInvites.slice(0, 3).map((invite) => ({
      key: `invite-${invite.id}`,
      href: "/invites",
      icon: "mail" as IconName,
      title: `邀请待接受：${invite.email}`,
      meta: `有效期至 ${formatDateTime(invite.expires_at)}`,
    })),
    ...inProgressHolds.map((hold) => ({
      key: `hold-${hold.id}`,
      href: "/governance",
      icon: "shield" as IconName,
      title:
        hold.status === "pending_approval"
          ? `法律保全待审批：${hold.target_id}`
          : `法律保全待解除审批：${hold.target_id}`,
      meta: hold.reason,
    })),
  ];

  return (
    <main className="page">
      <PageHeader
        icon="shield"
        title="控制台首页"
        description="组织成员、策略与合规状态总览，快速进入各项管理操作。"
        actions={
          <>
            <Button variant="secondary" icon="refresh" loading={loading} onClick={() => void load()}>
              刷新
            </Button>
            <Link href="/invites" className="btn btn-primary">
              <Icon name="plus" size={15} />
              新建邀请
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

      <div className="grid grid-stats mb-4">
        <Link href="/users" className="card card-hover stat-card" style={{ textDecoration: "none" }}>
          <div className="stat-top">
            <span className="stat-label">
              <span className="stat-icon">
                <Icon name="users" size={15} />
              </span>
              用户总数
            </span>
          </div>
          {loading && users.length === 0 ? (
            <Skeleton className="skeleton-line" style={{ width: "50%", height: 26, marginTop: 8 }} />
          ) : (
            <div className="stat-value">{users.length}</div>
          )}
          <div className="stat-meta">
            活跃 {activeUsers} · MFA {mfaUsers}
          </div>
        </Link>

        <Link href="/invites" className="card card-hover stat-card" style={{ textDecoration: "none" }}>
          <div className="stat-top">
            <span className="stat-label">
              <span className="stat-icon">
                <Icon name="mail" size={15} />
              </span>
              待接受邀请
            </span>
          </div>
          {loading && invites.length === 0 ? (
            <Skeleton className="skeleton-line" style={{ width: "50%", height: 26, marginTop: 8 }} />
          ) : (
            <div className="stat-value">{pendingInvites.length}</div>
          )}
          <div className="stat-meta">共 {invites.length} 条邀请记录</div>
        </Link>

        <Link href="/rules" className="card card-hover stat-card" style={{ textDecoration: "none" }}>
          <div className="stat-top">
            <span className="stat-label">
              <span className="stat-icon">
                <Icon name="zap" size={15} />
              </span>
              待审批规则
            </span>
          </div>
          {loading && rules.length === 0 ? (
            <Skeleton className="skeleton-line" style={{ width: "50%", height: 26, marginTop: 8 }} />
          ) : (
            <div className="stat-value">{pendingRules.length}</div>
          )}
          <div className="stat-meta">共 {rules.length} 条自动化规则</div>
        </Link>

        <Link
          href="/governance"
          className="card card-hover stat-card"
          style={{ textDecoration: "none" }}
        >
          <div className="stat-top">
            <span className="stat-label">
              <span className="stat-icon">
                <Icon name="shield" size={15} />
              </span>
              生效法律保全
            </span>
          </div>
          {loading && holds.length === 0 ? (
            <Skeleton className="skeleton-line" style={{ width: "50%", height: 26, marginTop: 8 }} />
          ) : (
            <div className="stat-value">{activeHolds.length}</div>
          )}
          <div className="stat-meta">流程中 {inProgressHolds.length} 条</div>
        </Link>

        <Link href="/usage" className="card card-hover stat-card" style={{ textDecoration: "none" }}>
          <div className="stat-top">
            <span className="stat-label">
              <span className="stat-icon">
                <Icon name="bar-chart" size={15} />
              </span>
              本月 Token
            </span>
          </div>
          {loading && !usage ? (
            <Skeleton className="skeleton-line" style={{ width: "50%", height: 26, marginTop: 8 }} />
          ) : (
            <div className="stat-value">{usage ? formatCompact(usage.total_tokens) : "—"}</div>
          )}
          <div className="stat-meta">
            {usage
              ? `${formatNumber(usage.calls)} 次调用 · OCR ${usage.ocr_pages} 页`
              : "暂无用量数据"}
          </div>
        </Link>
      </div>

      <div className="quick-grid mb-5">
        {QUICK_ACTIONS.map((action) => (
          <Link key={action.href} href={action.href} className="quick-tile">
            <span className="quick-tile-icon">
              <Icon name={action.icon} size={17} />
            </span>
            <span>
              <span className="quick-tile-title" style={{ display: "block" }}>
                {action.title}
              </span>
              <span className="quick-tile-desc" style={{ display: "block" }}>
                {action.description}
              </span>
            </span>
          </Link>
        ))}
      </div>

      <div
        className="grid"
        style={{
          gridTemplateColumns: "repeat(auto-fit, minmax(360px, 1fr))",
          alignItems: "start",
        }}
      >
        <div className="stack">
          <Card className="card-pad">
            <div className="flex justify-between items-center gap-2 mb-3">
              <h2 className="card-title">
                <Icon name="server" size={16} className="card-title-icon" />
                系统状态
              </h2>
              <Button
                variant="secondary"
                size="sm"
                icon="refresh"
                loading={Boolean(health?.loading)}
                onClick={() => void checkHealth()}
              >
                检查连接
              </Button>
            </div>

            {status ? (
              <div className="stack-sm">
                <div className="flex justify-between gap-3 wrap items-center">
                  <span className="text-sm text-muted">应用</span>
                  <span className="text-sm font-semibold" style={{ color: "var(--fg)" }}>
                    {status.app_name}{" "}
                    <span className="text-faint" style={{ fontWeight: 400 }}>
                      v{status.version}
                    </span>
                  </span>
                </div>
                <div className="flex justify-between gap-3 wrap items-center">
                  <span className="text-sm text-muted">运行环境</span>
                  <Badge tone="info">{status.app_env}</Badge>
                </div>
                <div className="flex justify-between gap-3 wrap items-center">
                  <span className="text-sm text-muted">数据库</span>
                  <Badge tone={status.database_ok ? "success" : "danger"} dot>
                    {status.database_ok ? "连接正常" : "连接异常"}
                  </Badge>
                </div>
                <div className="flex justify-between gap-3 wrap items-center">
                  <span className="text-sm text-muted">管理员初始化</span>
                  <Badge tone={status.bootstrap_completed ? "success" : "warning"} dot>
                    {status.bootstrap_completed ? "已完成" : "未完成"}
                  </Badge>
                </div>
                <div className="divider" style={{ margin: "6px 0" }} />
                <div className="flex gap-2 items-center wrap">
                  <span className="text-xs text-muted" style={{ width: 56 }}>
                    API
                  </span>
                  <span className="chip mono" style={{ fontSize: 11.5 }}>
                    {API_BASE_URL}
                  </span>
                </div>
                <div className="flex gap-2 items-center wrap">
                  <span className="text-xs text-muted" style={{ width: 56 }}>
                    用户端
                  </span>
                  <span className="chip mono" style={{ fontSize: 11.5 }}>
                    {USER_WEB_URL}
                  </span>
                </div>
                {health ? (
                  health.loading ? (
                    <div className="loading-panel" style={{ padding: 12 }}>
                      <span className="spinner" />
                      检查中…
                    </div>
                  ) : (
                    <Callout
                      tone={health.ok ? "success" : "danger"}
                      title={health.ok ? "后端连接正常" : "后端连接失败"}
                    >
                      {health.ok
                        ? `延迟 ${health.latency}ms · 检查于 ${health.checkedAt}`
                        : health.detail}
                    </Callout>
                  )
                ) : null}
              </div>
            ) : loading ? (
              <div className="stack-sm">
                <Skeleton className="skeleton-line" style={{ width: "80%" }} />
                <Skeleton className="skeleton-line" style={{ width: "65%" }} />
                <Skeleton className="skeleton-line" style={{ width: "72%" }} />
              </div>
            ) : (
              <p className="text-sm text-muted">暂无系统状态数据。</p>
            )}
          </Card>

          <Card className="list-card">
            <div className="card-header">
              <h2 className="card-title">
                <Icon name="file-text" size={16} className="card-title-icon" />
                最新审计
              </h2>
              <Link href="/audit" className="stat-link inline-flex items-center gap-1">
                查看全部
                <Icon name="chevron-right" size={13} />
              </Link>
            </div>
            {loading && audit.length === 0 ? (
              <div className="card-body stack-sm">
                <Skeleton className="skeleton-line" style={{ width: "85%" }} />
                <Skeleton className="skeleton-line" style={{ width: "70%" }} />
                <Skeleton className="skeleton-line" style={{ width: "80%" }} />
              </div>
            ) : audit.length === 0 ? (
              <div className="card-body text-sm text-muted">暂无审计记录。</div>
            ) : (
              <div>
                {audit.map((entry) => (
                  <div
                    key={entry.id}
                    className="flex items-center gap-2"
                    style={{
                      padding: "10px 20px",
                      borderBottom: "1px solid var(--border)",
                    }}
                  >
                    <Badge tone={auditTone(entry.action)}>{entry.action}</Badge>
                    <div className="grow truncate text-sm">
                      <span className="font-semibold" style={{ color: "var(--fg)" }}>
                        {entry.actor_email || "system"}
                      </span>{" "}
                      <span className="text-muted">→ {entry.resource_type}</span>
                    </div>
                    <span className="text-xs text-faint" style={{ whiteSpace: "nowrap" }}>
                      {formatTime(entry.created_at)}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </Card>
        </div>

        <div className="stack">
          <Card className="list-card">
            <div className="card-header">
              <h2 className="card-title">
                <Icon name="layers" size={16} className="card-title-icon" />
                待处理事项
              </h2>
              <Badge tone={pendingItems.length > 0 ? "warning" : "neutral"}>
                {pendingItems.length}
              </Badge>
            </div>
            {loading ? (
              <div className="card-body stack-sm">
                <Skeleton className="skeleton-line" style={{ width: "80%" }} />
                <Skeleton className="skeleton-line" style={{ width: "60%" }} />
              </div>
            ) : pendingItems.length === 0 ? (
              <EmptyState
                icon="check-circle"
                title="当前没有待处理事项"
                description="新的规则审批、待接受邀请或法律保全流程会出现在这里。"
              />
            ) : (
              <div>
                {pendingItems.slice(0, 6).map((item) => (
                  <Link
                    key={item.key}
                    href={item.href}
                    className="flex gap-2 items-center"
                    style={{
                      padding: "12px 20px",
                      borderBottom: "1px solid var(--border)",
                      textDecoration: "none",
                      color: "inherit",
                    }}
                  >
                    <span
                      className="stat-icon"
                      style={{ width: 30, height: 30, borderRadius: 9 }}
                    >
                      <Icon name={item.icon} size={15} />
                    </span>
                    <span className="grow" style={{ minWidth: 0 }}>
                      <span
                        className="text-sm font-semibold truncate"
                        style={{ display: "block", color: "var(--fg)" }}
                      >
                        {item.title}
                      </span>
                      <span className="text-xs text-muted truncate" style={{ display: "block" }}>
                        {item.meta}
                      </span>
                    </span>
                    <Icon name="chevron-right" size={14} className="text-faint" />
                  </Link>
                ))}
              </div>
            )}
          </Card>

          <Card className="card-pad">
            <h2 className="card-title mb-3">
              <Icon name="external-link" size={16} className="card-title-icon" />
              快捷工具
            </h2>
            <div className="stack-sm">
              <a
                className="btn btn-secondary btn-block"
                href={`${API_BASE_URL}/docs`}
                target="_blank"
                rel="noreferrer"
                style={{ textDecoration: "none" }}
              >
                <Icon name="file-text" size={15} />
                打开 API 文档
              </a>
              <a
                className="btn btn-secondary btn-block"
                href={USER_WEB_URL}
                style={{ textDecoration: "none" }}
              >
                <Icon name="mail" size={15} />
                前往用户端工作台
              </a>
            </div>
            <p className="text-xs text-faint mt-3" style={{ lineHeight: 1.6 }}>
              管理接口需要 admin 角色且已启用 MFA；合规官 / 法务官的审批接口需使用对应角色账号调用。
            </p>
          </Card>
        </div>
      </div>
    </main>
  );
}
