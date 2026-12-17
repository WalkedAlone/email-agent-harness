"use client";

import { createApiClient, type AdminUser } from "@harness/api-client";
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
  useConfirm,
  useToast,
} from "@harness/ui";
import { useEffect, useMemo, useState } from "react";

import { requireAdminToken } from "@/lib/session";

function roleLabel(role: string): string {
  switch (role) {
    case "admin":
      return "管理员";
    case "employee":
      return "员工";
    case "compliance_officer":
      return "合规官";
    case "legal_officer":
      return "法务官";
    case "system_admin":
      return "系统管理员";
    default:
      return role;
  }
}

function roleTone(role: string): "primary" | "neutral" | "info" | "warning" | "danger" {
  switch (role) {
    case "admin":
      return "primary";
    case "compliance_officer":
      return "info";
    case "legal_officer":
      return "warning";
    case "system_admin":
      return "danger";
    default:
      return "neutral";
  }
}

const ROLE_OPTIONS = [
  { value: "admin", label: "管理员（admin）" },
  { value: "employee", label: "员工（employee）" },
  { value: "compliance_officer", label: "合规官（compliance_officer）" },
  { value: "legal_officer", label: "法务官（legal_officer）" },
  { value: "system_admin", label: "系统管理员（system_admin）" },
];

export default function AdminUsersPage() {
  const toast = useToast();
  const confirm = useConfirm();
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [meId, setMeId] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [roleFilter, setRoleFilter] = useState("all");
  const [busyId, setBusyId] = useState<string | null>(null);

  async function load() {
    const token = requireAdminToken();
    if (!token) return;
    setLoading(true);
    try {
      const client = createApiClient();
      const [list, me] = await Promise.all([
        client.adminUsers(token),
        client.me(token).catch(() => null),
      ]);
      setUsers(list);
      if (me && typeof me.id === "string") setMeId(me.id);
      setError("");
    } catch (caught) {
      const detail = caught instanceof Error ? caught.message : "加载失败";
      setError(detail);
      toast.error("加载用户失败", detail);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function updateUser(user: AdminUser, body: Record<string, unknown>, successText: string) {
    const token = requireAdminToken();
    if (!token) return;
    setBusyId(user.id);
    try {
      await createApiClient().adminUpdateUser(token, user.id, body);
      toast.success(successText);
      await load();
    } catch (caught) {
      setUsers((current) => [...current]);
      toast.error("更新失败", caught instanceof Error ? caught.message : undefined);
    } finally {
      setBusyId(null);
    }
  }

  async function toggleActive(user: AdminUser) {
    if (user.is_active) {
      const ok = await confirm({
        title: `停用用户 ${user.full_name || user.email}？`,
        description: "停用后该用户将无法登录，也无法调用任何 API，可随时重新启用。",
        confirmLabel: "停用",
        danger: true,
      });
      if (!ok) return;
      await updateUser(user, { is_active: false }, "用户已停用");
    } else {
      await updateUser(user, { is_active: true }, "用户已启用");
    }
  }

  async function changeRole(user: AdminUser, role: string) {
    if (role === user.role) return;
    const ok = await confirm({
      title: `将 ${user.full_name || user.email} 的角色改为“${roleLabel(role)}”？`,
      description:
        role === "admin"
          ? "管理员可访问管理控制台与全部管理接口，请谨慎授予。"
          : "该用户将失去管理员权限，无法再访问管理接口。",
      confirmLabel: "确认修改",
      danger: role === "employee",
    });
    if (!ok) {
      setUsers((current) => [...current]);
      return;
    }
    await updateUser(user, { role }, "用户角色已更新");
  }

  const filtered = useMemo(() => {
    const keyword = query.trim().toLowerCase();
    return users.filter((user) => {
      if (roleFilter === "admin" && user.role !== "admin") return false;
      if (roleFilter === "employee" && user.role !== "employee") return false;
      if (roleFilter === "other" && ["admin", "employee"].includes(user.role)) return false;
      if (!keyword) return true;
      return [user.full_name, user.email, user.username, user.role, user.id].some((value) =>
        (value ?? "").toLowerCase().includes(keyword),
      );
    });
  }, [users, query, roleFilter]);

  const activeCount = users.filter((user) => user.is_active).length;
  const mfaCount = users.filter((user) => user.mfa_enabled).length;

  return (
    <main className="page">
      <PageHeader
        icon="users"
        title="用户管理"
        description="查看企业成员、调整角色、启用或停用账号；管理员与受保护角色必须启用 MFA。"
        actions={
          <Button variant="secondary" icon="refresh" loading={loading} onClick={() => void load()}>
            刷新
          </Button>
        }
      />

      {error ? (
        <div className="mb-4">
          <Callout tone="danger" title="加载失败">
            {error}
          </Callout>
        </div>
      ) : null}

      <Card className="card-pad mb-4">
        <div className="flex gap-3 wrap items-center">
          <div className="input-affix grow" style={{ minWidth: 220 }}>
            <Icon name="search" size={15} className="input-icon" />
            <input
              className="input"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="搜索姓名、邮箱、用户名或 ID…"
              aria-label="搜索用户"
            />
          </div>
          <div className="segmented">
            {(
              [
                ["all", "全部"],
                ["admin", "管理员"],
                ["employee", "员工"],
                ["other", "其他角色"],
              ] as const
            ).map(([value, label]) => (
              <button
                key={value}
                type="button"
                className={cn("segmented-btn", roleFilter === value && "active")}
                onClick={() => setRoleFilter(value)}
              >
                {label}
              </button>
            ))}
          </div>
          <span className="grow" />
          <span className="text-sm text-muted">
            共 {users.length} 人 · 启用 {activeCount} · MFA {mfaCount}
          </span>
        </div>
      </Card>

      <Card className="list-card">
        {loading && users.length === 0 ? (
          <div className="card-body stack-sm">
            {[0, 1, 2, 3].map((index) => (
              <div key={index} className="flex gap-3 items-center">
                <Skeleton style={{ width: 32, height: 32, borderRadius: 9 }} />
                <div className="grow stack-sm">
                  <Skeleton className="skeleton-line" style={{ width: "30%" }} />
                  <Skeleton className="skeleton-line" style={{ width: "45%" }} />
                </div>
              </div>
            ))}
          </div>
        ) : filtered.length === 0 ? (
          <EmptyState
            icon="users"
            title={users.length === 0 ? "暂无用户" : "没有匹配的用户"}
            description={
              users.length === 0
                ? "通过“邀请管理”生成邀请链接，成员接受邀请后会出现在这里。"
                : "调整搜索关键词或角色筛选条件后重试。"
            }
          />
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>用户</th>
                  <th>角色</th>
                  <th>状态</th>
                  <th>最近登录</th>
                  <th>创建时间</th>
                  <th style={{ textAlign: "right" }}>操作</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((user) => {
                  const isSelf = user.id === meId;
                  const locked =
                    user.locked_until !== null &&
                    new Date(user.locked_until).getTime() > Date.now();
                  const editableRole = ["admin", "employee"].includes(user.role);
                  return (
                    <tr key={user.id}>
                      <td>
                        <div className="flex gap-2 items-center">
                          <Avatar name={user.full_name || user.email} size="sm" />
                          <div style={{ minWidth: 0 }}>
                            <div
                              className="flex gap-2 items-center wrap"
                              style={{ fontWeight: 600, color: "var(--fg)" }}
                            >
                              <span>{user.full_name || user.username || user.email}</span>
                              {isSelf ? <Badge tone="primary">当前账号</Badge> : null}
                              {user.bootstrap_credential ? (
                                <Badge tone="warning">引导管理员</Badge>
                              ) : null}
                            </div>
                            <div className="text-xs text-muted">
                              {user.email} · @{user.username}
                            </div>
                          </div>
                        </div>
                      </td>
                      <td>
                        {editableRole && !isSelf ? (
                          <select
                            className="select input-sm"
                            style={{ width: 120 }}
                            value={user.role}
                            disabled={busyId === user.id}
                            onChange={(event) => void changeRole(user, event.target.value)}
                            aria-label="修改角色"
                          >
                            <option value="admin">管理员</option>
                            <option value="employee">员工</option>
                          </select>
                        ) : (
                          <Badge tone={roleTone(user.role)}>{roleLabel(user.role)}</Badge>
                        )}
                      </td>
                      <td>
                        <div className="flex gap-1 wrap">
                          <Badge tone={user.is_active ? "success" : "neutral"} dot>
                            {user.is_active ? "已启用" : "已停用"}
                          </Badge>
                          <Badge tone={user.mfa_enabled ? "success" : "warning"}>
                            {user.mfa_enabled ? "MFA 已启用" : "MFA 未启用"}
                          </Badge>
                          {locked ? <Badge tone="danger">已锁定</Badge> : null}
                        </div>
                      </td>
                      <td className="text-sm">{formatDateTime(user.last_login_at)}</td>
                      <td className="text-sm">{formatDateTime(user.created_at)}</td>
                      <td style={{ textAlign: "right" }}>
                        <Button
                          size="sm"
                          variant={user.is_active ? "danger-soft" : "secondary"}
                          icon={user.is_active ? "lock" : "check"}
                          disabled={isSelf || busyId === user.id}
                          title={isSelf ? "不能停用自己的账号" : undefined}
                          onClick={() => void toggleActive(user)}
                        >
                          {user.is_active ? "停用" : "启用"}
                        </Button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <div className="mt-4">
        <Callout tone="info" title="角色说明">
          管理员（admin）可访问管理控制台；合规官（compliance_officer）与法务官（legal_officer）
          分别负责法律保全审批与解除审批；角色变更接口仅支持在管理员与员工之间切换，其他角色需通过邀请时指定。
        </Callout>
      </div>
    </main>
  );
}
