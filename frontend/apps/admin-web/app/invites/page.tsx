"use client";

import {
  createApiClient,
  type AdminInvite,
  type AdminInviteCreated,
} from "@harness/api-client";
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
  formatDateTime,
  useConfirm,
  useToast,
} from "@harness/ui";
import { useEffect, useState } from "react";

import { USER_WEB_URL } from "@/lib/config";
import { requireAdminToken } from "@/lib/session";

const ROLE_OPTIONS = [
  { value: "employee", label: "员工（employee）" },
  { value: "admin", label: "管理员（admin）" },
  { value: "compliance_officer", label: "合规官（compliance_officer）" },
  { value: "legal_officer", label: "法务官（legal_officer）" },
  { value: "system_admin", label: "系统管理员（system_admin）" },
];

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

function inviteStatus(invite: AdminInvite): {
  tone: "success" | "neutral" | "warning" | "info";
  label: string;
} {
  if (invite.accepted_at) return { tone: "success", label: "已接受" };
  if (invite.revoked_at) return { tone: "neutral", label: "已撤销" };
  if (new Date(invite.expires_at).getTime() <= Date.now()) {
    return { tone: "warning", label: "已过期" };
  }
  return { tone: "info", label: "待接受" };
}

export default function AdminInvitesPage() {
  const toast = useToast();
  const confirm = useConfirm();
  const [invites, setInvites] = useState<AdminInvite[]>([]);
  const [loading, setLoading] = useState(true);
  const [email, setEmail] = useState("");
  const [role, setRole] = useState("employee");
  const [busy, setBusy] = useState(false);
  const [revokingId, setRevokingId] = useState<string | null>(null);
  const [created, setCreated] = useState<AdminInviteCreated | null>(null);
  const [error, setError] = useState("");

  async function load() {
    const token = requireAdminToken();
    if (!token) return;
    setLoading(true);
    try {
      setInvites(await createApiClient().adminInvites(token));
    } catch (caught) {
      toast.error("加载邀请失败", caught instanceof Error ? caught.message : undefined);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function copy(text: string, label: string) {
    try {
      await navigator.clipboard.writeText(text);
      toast.success(`${label}已复制`);
    } catch {
      toast.error("复制失败", "请手动选择文本后复制。");
    }
  }

  async function createInvite(event: React.FormEvent) {
    event.preventDefault();
    const token = requireAdminToken();
    if (!token) return;
    setBusy(true);
    setError("");
    try {
      const invite = await createApiClient().adminCreateInvite(token, {
        email: email.trim(),
        role,
      });
      setCreated(invite);
      setEmail("");
      toast.success("邀请链接已生成", "邀请码仅显示一次，请立即复制并发送给成员。");
      await load();
    } catch (caught) {
      const detail = caught instanceof Error ? caught.message : "创建邀请失败";
      setError(detail);
      toast.error("创建邀请失败", detail);
    } finally {
      setBusy(false);
    }
  }

  async function revoke(invite: AdminInvite) {
    const token = requireAdminToken();
    if (!token) return;
    const ok = await confirm({
      title: `撤销发给 ${invite.email} 的邀请？`,
      description: "撤销后该邀请链接立即失效，无法再用于注册。",
      confirmLabel: "撤销邀请",
      danger: true,
    });
    if (!ok) return;
    setRevokingId(invite.id);
    try {
      await createApiClient().adminRevokeInvite(token, invite.id);
      if (created && created.id === invite.id) setCreated(null);
      toast.success("邀请已撤销");
      await load();
    } catch (caught) {
      toast.error("撤销失败", caught instanceof Error ? caught.message : undefined);
    } finally {
      setRevokingId(null);
    }
  }

  const fullInviteUrl = created ? `${USER_WEB_URL}${created.invite_url}` : "";

  return (
    <main className="page">
      <PageHeader
        icon="key"
        title="邀请管理"
        description="生成一次性邀请链接并发送给新成员，对方在用户端接受邀请并设置密码后即可加入。"
        actions={
          <Button variant="secondary" icon="refresh" loading={loading} onClick={() => void load()}>
            刷新
          </Button>
        }
      />

      {created ? (
        <Card
          className="card-pad mb-4"
          style={{ borderColor: "var(--primary-border)", background: "var(--primary-softer)" }}
        >
          <div className="flex justify-between gap-2 wrap items-center mb-3">
            <h2 className="card-title">
              <span style={{ color: "var(--primary)", display: "inline-flex" }}>
                <Icon name="check-circle" size={16} />
              </span>
              邀请链接已生成
            </h2>
            <div className="flex gap-2 items-center">
              <Badge tone="warning">仅显示一次</Badge>
              <Button
                variant="ghost"
                size="sm"
                className="btn-icon"
                onClick={() => setCreated(null)}
                aria-label="关闭"
              >
                <Icon name="x" size={14} />
              </Button>
            </div>
          </div>
          <div className="stack-sm">
            <Field label="邀请链接（发送给成员）">
              <div className="code-block">
                <span>{fullInviteUrl}</span>
                <Button
                  variant="secondary"
                  size="sm"
                  icon="copy"
                  onClick={() => void copy(fullInviteUrl, "邀请链接")}
                >
                  复制
                </Button>
              </div>
            </Field>
            <Field label="邀请码（Token）">
              <div className="code-block">
                <span>{created.token}</span>
                <Button
                  variant="secondary"
                  size="sm"
                  icon="copy"
                  onClick={() => void copy(created.token, "邀请码")}
                >
                  复制
                </Button>
              </div>
            </Field>
            <div className="text-sm text-muted">
              收件人：{created.email} · 角色：{roleLabel(created.role)} · 有效期至{" "}
              {formatDateTime(created.expires_at)}
            </div>
            <div className="text-xs text-faint">
              请立即复制链接或邀请码；页面刷新或关闭后无法再次查看，只能重新生成。
            </div>
          </div>
        </Card>
      ) : null}

      <Card className="mb-4">
        <div className="card-header">
          <h2 className="card-title">
            <Icon name="plus" size={16} className="card-title-icon" />
            创建邀请
          </h2>
          <span className="text-xs text-faint">默认有效期请以系统配置为准</span>
        </div>
        <div className="card-body">
          {error ? (
            <div className="mb-3">
              <Callout tone="danger">{error}</Callout>
            </div>
          ) : null}
          <form className="stack" onSubmit={createInvite} style={{ maxWidth: 760 }}>
            <div className="form-grid">
              <Field label="成员邮箱" htmlFor="invite-email">
                <input
                  id="invite-email"
                  className="input"
                  type="email"
                  value={email}
                  onChange={(event) => setEmail(event.target.value)}
                  placeholder="newmember@example.com"
                  required
                />
              </Field>
              <Field label="角色" htmlFor="invite-role">
                <select
                  id="invite-role"
                  className="select"
                  value={role}
                  onChange={(event) => setRole(event.target.value)}
                >
                  {ROLE_OPTIONS.map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </select>
              </Field>
            </div>
            <div className="form-actions">
              <Button type="submit" icon="plus" loading={busy}>
                生成邀请链接
              </Button>
            </div>
          </form>
        </div>
      </Card>

      <Card className="list-card">
        <div className="card-header">
          <h2 className="card-title">
            <Icon name="mail" size={16} className="card-title-icon" />
            邀请记录
          </h2>
          <Badge>{invites.length}</Badge>
        </div>
        {loading && invites.length === 0 ? (
          <div className="card-body stack-sm">
            {[0, 1, 2].map((index) => (
              <div key={index} className="flex gap-3 items-center">
                <Skeleton className="skeleton-line" style={{ width: "30%" }} />
                <Skeleton className="skeleton-line" style={{ width: "20%" }} />
              </div>
            ))}
          </div>
        ) : invites.length === 0 ? (
          <EmptyState
            icon="key"
            title="暂无邀请记录"
            description="在上方填写成员邮箱并生成邀请链接，记录会显示在这里。"
          />
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>邮箱</th>
                  <th>角色</th>
                  <th>状态</th>
                  <th>创建时间</th>
                  <th>有效期至</th>
                  <th style={{ textAlign: "right" }}>操作</th>
                </tr>
              </thead>
              <tbody>
                {invites.map((invite) => {
                  const status = inviteStatus(invite);
                  return (
                    <tr key={invite.id}>
                      <td className="strong">{invite.email}</td>
                      <td>
                        <Badge tone={roleTone(invite.role)}>{roleLabel(invite.role)}</Badge>
                      </td>
                      <td>
                        <Badge tone={status.tone} dot>
                          {status.label}
                        </Badge>
                      </td>
                      <td className="text-sm">{formatDateTime(invite.created_at)}</td>
                      <td className="text-sm">{formatDateTime(invite.expires_at)}</td>
                      <td style={{ textAlign: "right" }}>
                        {status.label === "待接受" ? (
                          <Button
                            size="sm"
                            variant="danger-soft"
                            icon="x"
                            loading={revokingId === invite.id}
                            onClick={() => void revoke(invite)}
                          >
                            撤销
                          </Button>
                        ) : (
                          <span className="text-faint">—</span>
                        )}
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
        <Callout tone="info" title="邀请码查看规则">
          邀请码只在创建成功时返回一次，后端仅保存其哈希值，之后无法再次查看；
          如果丢失请撤销后重新生成。成员接受邀请的入口为{" "}
          <span className="mono">{USER_WEB_URL}/accept-invite?token=…</span>。
        </Callout>
      </div>
    </main>
  );
}
