"use client";

import {
  createApiClient,
  type DataTombstone,
  type DeletionJob,
  type LegalHold,
  type RetentionPolicy,
  type RetentionRunResult,
  type SecurityPolicy,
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
  cn,
  formatDateTime,
  useConfirm,
  useToast,
  type IconName,
} from "@harness/ui";
import { useEffect, useState } from "react";

import { requireAdminToken } from "@/lib/session";

type TabKey = "retention" | "security" | "holds" | "deletions";

const TABS: Array<{ key: TabKey; label: string; icon: IconName }> = [
  { key: "retention", label: "保留策略", icon: "database" },
  { key: "security", label: "安全策略", icon: "lock" },
  { key: "holds", label: "法律保全", icon: "shield" },
  { key: "deletions", label: "删除任务与墓碑", icon: "trash" },
];

const RETENTION_FIELDS: Array<{ key: keyof RetentionPolicy; label: string; hint: string }> = [
  { key: "trash_days", label: "回收站保留天数", hint: "移入回收站超过该天数的邮件将被永久清理" },
  { key: "attachment_temp_days", label: "附件临时内容保留天数", hint: "超过后清理附件原始内容与提取文本" },
  { key: "email_cache_days", label: "邮件缓存保留天数", hint: "超过后清空正文缓存与摘要" },
  { key: "email_metadata_days", label: "邮件元数据保留天数", hint: "超过后永久删除邮件（受法律保全保护）" },
  { key: "audit_log_days", label: "审计日志保留天数", hint: "超过后清理历史审计日志" },
  { key: "backup_days", label: "备份保留天数", hint: "备份脚本按该策略清理旧备份" },
];

function holdStatusMeta(status: string): {
  tone: "warning" | "success" | "neutral" | "danger" | "info";
  label: string;
} {
  switch (status) {
    case "pending_approval":
      return { tone: "warning", label: "待合规官审批" };
    case "active":
      return { tone: "success", label: "生效中" };
    case "release_pending":
      return { tone: "warning", label: "待法务官批准解除" };
    case "released":
      return { tone: "neutral", label: "已解除" };
    case "rejected":
      return { tone: "danger", label: "已驳回" };
    default:
      return { tone: "neutral", label: status };
  }
}

function targetTypeLabel(type: string): string {
  switch (type) {
    case "email_message":
      return "邮件";
    case "email_account":
      return "邮箱账号";
    case "user":
      return "用户";
    default:
      return type;
  }
}

function jobStatusTone(status: string): "success" | "danger" | "warning" | "neutral" {
  if (["completed", "success", "done"].includes(status)) return "success";
  if (status === "failed") return "danger";
  if (["pending", "queued", "running", "processing"].includes(status)) return "warning";
  return "neutral";
}

export default function AdminGovernancePage() {
  const toast = useToast();
  const confirm = useConfirm();
  const [tab, setTab] = useState<TabKey>("retention");
  const [loading, setLoading] = useState(true);

  // Retention
  const [retentionPolicy, setRetentionPolicy] = useState<RetentionPolicy | null>(null);
  const [retentionForm, setRetentionForm] = useState<Record<string, string>>({});
  const [retentionResult, setRetentionResult] = useState<RetentionRunResult | null>(null);
  const [retentionBusy, setRetentionBusy] = useState(false);
  const [retentionRunning, setRetentionRunning] = useState<"dry" | "real" | null>(null);

  // Security
  const [securityPolicy, setSecurityPolicy] = useState<SecurityPolicy | null>(null);
  const [securityForm, setSecurityForm] = useState({
    require_mfa_for_employees: false,
    session_idle_minutes: "30",
    admin_session_idle_minutes: "30",
    max_session_hours: "12",
    password_min_length: "12",
  });
  const [securityBusy, setSecurityBusy] = useState(false);

  // Legal holds
  const [holds, setHolds] = useState<LegalHold[]>([]);
  const [holdForm, setHoldForm] = useState({
    target_type: "email_message",
    target_id: "",
    reason: "",
    basis: "",
  });
  const [holdBusy, setHoldBusy] = useState(false);
  const [releaseReasons, setReleaseReasons] = useState<Record<string, string>>({});
  const [releasingId, setReleasingId] = useState<string | null>(null);

  // Deletion jobs & tombstones
  const [jobs, setJobs] = useState<DeletionJob[]>([]);
  const [tombstones, setTombstones] = useState<DataTombstone[]>([]);

  function applyRetention(policy: RetentionPolicy) {
    setRetentionPolicy(policy);
    const form: Record<string, string> = {};
    for (const field of RETENTION_FIELDS) {
      form[field.key] = String(policy[field.key] ?? 0);
    }
    setRetentionForm(form);
  }

  function applySecurity(policy: SecurityPolicy) {
    setSecurityPolicy(policy);
    setSecurityForm({
      require_mfa_for_employees: Boolean(policy.require_mfa_for_employees),
      session_idle_minutes: String(policy.session_idle_minutes ?? 30),
      admin_session_idle_minutes: String(policy.admin_session_idle_minutes ?? 30),
      max_session_hours: String(policy.max_session_hours ?? 12),
      password_min_length: String(policy.password_min_length ?? 12),
    });
  }

  async function loadRetention() {
    const token = requireAdminToken();
    if (!token) return;
    setLoading(true);
    try {
      applyRetention(await createApiClient().adminRetentionPolicy(token));
    } catch (caught) {
      toast.error("加载保留策略失败", caught instanceof Error ? caught.message : undefined);
    } finally {
      setLoading(false);
    }
  }

  async function loadSecurity() {
    const token = requireAdminToken();
    if (!token) return;
    setLoading(true);
    try {
      applySecurity(await createApiClient().adminSecurityPolicy(token));
    } catch (caught) {
      toast.error("加载安全策略失败", caught instanceof Error ? caught.message : undefined);
    } finally {
      setLoading(false);
    }
  }

  async function loadHolds() {
    const token = requireAdminToken();
    if (!token) return;
    setLoading(true);
    try {
      setHolds(await createApiClient().adminLegalHolds(token));
    } catch (caught) {
      toast.error("加载法律保全失败", caught instanceof Error ? caught.message : undefined);
    } finally {
      setLoading(false);
    }
  }

  async function loadDeletions() {
    const token = requireAdminToken();
    if (!token) return;
    setLoading(true);
    try {
      const client = createApiClient();
      const [jobList, tombstoneList] = await Promise.all([
        client.adminDeletionJobs(token),
        client.adminTombstones(token),
      ]);
      setJobs(jobList);
      setTombstones(tombstoneList);
    } catch (caught) {
      toast.error("加载删除记录失败", caught instanceof Error ? caught.message : undefined);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (tab === "retention") void loadRetention();
    else if (tab === "security") void loadSecurity();
    else if (tab === "holds") void loadHolds();
    else void loadDeletions();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tab]);

  function refreshCurrent() {
    if (tab === "retention") void loadRetention();
    else if (tab === "security") void loadSecurity();
    else if (tab === "holds") void loadHolds();
    else void loadDeletions();
  }

  async function saveRetention() {
    const token = requireAdminToken();
    if (!token) return;
    setRetentionBusy(true);
    try {
      const body: Record<string, number> = {};
      for (const field of RETENTION_FIELDS) {
        const raw = Number(retentionForm[field.key] ?? 0);
        body[field.key] = Number.isFinite(raw) ? Math.max(0, Math.min(3650, Math.trunc(raw))) : 0;
      }
      const updated = await createApiClient().adminUpdateRetentionPolicy(token, body);
      applyRetention(updated);
      toast.success("保留策略已保存");
    } catch (caught) {
      toast.error("保存失败", caught instanceof Error ? caught.message : undefined);
    } finally {
      setRetentionBusy(false);
    }
  }

  async function runRetention(dryRun: boolean) {
    const token = requireAdminToken();
    if (!token) return;
    if (!dryRun) {
      const ok = await confirm({
        title: "执行保留清理？",
        description:
          "将按当前保留策略永久删除过期邮件、附件内容与审计日志，受法律保全保护的数据会被跳过。该操作不可恢复。",
        confirmLabel: "执行清理",
        danger: true,
      });
      if (!ok) return;
    }
    setRetentionRunning(dryRun ? "dry" : "real");
    try {
      const result = await createApiClient().adminRunRetention(token, dryRun);
      setRetentionResult(result);
      if (dryRun) {
        toast.info("Dry-run 演练完成", "仅统计将被清理的数据，未做任何修改。");
      } else {
        toast.success("保留清理已执行", "过期数据已按策略清理。");
      }
    } catch (caught) {
      toast.error("执行清理失败", caught instanceof Error ? caught.message : undefined);
    } finally {
      setRetentionRunning(null);
    }
  }

  async function saveSecurity() {
    const token = requireAdminToken();
    if (!token) return;
    setSecurityBusy(true);
    try {
      const updated = await createApiClient().adminUpdateSecurityPolicy(token, {
        require_mfa_for_employees: securityForm.require_mfa_for_employees,
        session_idle_minutes: Number(securityForm.session_idle_minutes) || 30,
        admin_session_idle_minutes: Number(securityForm.admin_session_idle_minutes) || 30,
        max_session_hours: Number(securityForm.max_session_hours) || 12,
        password_min_length: Number(securityForm.password_min_length) || 12,
      });
      applySecurity(updated);
      toast.success("安全策略已保存");
    } catch (caught) {
      toast.error("保存失败", caught instanceof Error ? caught.message : undefined);
    } finally {
      setSecurityBusy(false);
    }
  }

  async function createHold(event: React.FormEvent) {
    event.preventDefault();
    const token = requireAdminToken();
    if (!token) return;
    if (!holdForm.target_id.trim() || !holdForm.reason.trim() || !holdForm.basis.trim()) {
      toast.warning("请完整填写保全对象、原因与法律依据");
      return;
    }
    setHoldBusy(true);
    try {
      await createApiClient().adminCreateLegalHold(token, {
        target_type: holdForm.target_type,
        target_id: holdForm.target_id.trim(),
        reason: holdForm.reason.trim(),
        basis: holdForm.basis.trim(),
      });
      toast.success("法律保全申请已提交", "状态为“待合规官审批”，审批通过后生效并阻止相关数据删除。");
      setHoldForm({ target_type: holdForm.target_type, target_id: "", reason: "", basis: "" });
      await loadHolds();
    } catch (caught) {
      toast.error("提交保全申请失败", caught instanceof Error ? caught.message : undefined);
    } finally {
      setHoldBusy(false);
    }
  }

  async function requestRelease(hold: LegalHold) {
    const token = requireAdminToken();
    if (!token) return;
    const reason = (releaseReasons[hold.id] ?? "").trim();
    if (!reason) {
      toast.warning("请填写解除原因");
      return;
    }
    setReleasingId(hold.id);
    try {
      await createApiClient().adminRequestHoldRelease(token, hold.id, reason);
      toast.success("已提交解除申请", "等待法务官（legal_officer）批准后解除保全。");
      setReleaseReasons((current) => ({ ...current, [hold.id]: "" }));
      await loadHolds();
    } catch (caught) {
      toast.error("申请解除失败", caught instanceof Error ? caught.message : undefined);
    } finally {
      setReleasingId(null);
    }
  }

  return (
    <main className="page">
      <PageHeader
        icon="shield"
        title="合规与保留"
        description="管理数据保留策略、会话与 MFA 安全策略、法律保全（Legal Hold）以及删除任务与数据墓碑。"
        actions={
          <Button
            variant="secondary"
            icon="refresh"
            loading={loading}
            onClick={() => refreshCurrent()}
          >
            刷新
          </Button>
        }
      />

      <div className="tabs mb-4">
        {TABS.map((item) => (
          <button
            key={item.key}
            type="button"
            className={cn("tab", tab === item.key && "active")}
            onClick={() => setTab(item.key)}
          >
            <Icon name={item.icon} size={15} />
            {item.label}
          </button>
        ))}
      </div>

      {tab === "retention" ? (
        loading && !retentionPolicy ? (
          <Card className="card-pad">
            <div className="loading-panel">
              <span className="spinner" />
              正在加载保留策略…
            </div>
          </Card>
        ) : retentionPolicy ? (
          <div className="stack-lg">
            <Card>
              <div className="card-header">
                <h2 className="card-title">
                  <Icon name="database" size={16} className="card-title-icon" />
                  保留策略
                </h2>
                <Badge tone="primary">单位：天</Badge>
              </div>
              <div className="card-body stack">
                <div className="form-grid">
                  {RETENTION_FIELDS.map((field) => (
                    <Field
                      key={field.key}
                      label={field.label}
                      hint={field.hint}
                      htmlFor={`retention-${field.key}`}
                    >
                      <input
                        id={`retention-${field.key}`}
                        className="input"
                        type="number"
                        min={0}
                        max={3650}
                        value={retentionForm[field.key] ?? ""}
                        onChange={(event) =>
                          setRetentionForm({
                            ...retentionForm,
                            [field.key]: event.target.value,
                          })
                        }
                      />
                    </Field>
                  ))}
                </div>
                <div className="form-actions">
                  <Button icon="check" loading={retentionBusy} onClick={() => void saveRetention()}>
                    保存保留策略
                  </Button>
                  <Button
                    variant="secondary"
                    icon="rotate-ccw"
                    disabled={retentionBusy}
                    onClick={() => applyRetention(retentionPolicy)}
                  >
                    重置修改
                  </Button>
                </div>
              </div>
            </Card>

            <Card>
              <div className="card-header">
                <h2 className="card-title">
                  <Icon name="zap" size={16} className="card-title-icon" />
                  执行保留清理
                </h2>
                <Badge
                  tone={
                    retentionResult ? (retentionResult.dry_run ? "info" : "success") : "neutral"
                  }
                >
                  {retentionResult
                    ? retentionResult.dry_run
                      ? "Dry-run 结果"
                      : "已执行"
                    : "待执行"}
                </Badge>
              </div>
              <div className="card-body stack">
                <p className="text-sm text-muted">
                  按上述保留策略清理过期数据；处于法律保全（Legal Hold）保护范围内的数据会被自动跳过。
                  建议先执行 Dry-run 演练确认影响范围。
                </p>
                <div className="form-actions">
                  <Button
                    variant="secondary"
                    icon="eye"
                    loading={retentionRunning === "dry"}
                    disabled={retentionRunning !== null}
                    onClick={() => void runRetention(true)}
                  >
                    Dry-run 演练
                  </Button>
                  <Button
                    variant="danger-soft"
                    icon="trash"
                    loading={retentionRunning === "real"}
                    disabled={retentionRunning !== null}
                    onClick={() => void runRetention(false)}
                  >
                    执行清理
                  </Button>
                </div>
                {retentionResult ? (
                  <div className="stack">
                    <Callout
                      tone={retentionResult.dry_run ? "info" : "success"}
                      title={retentionResult.dry_run ? "演练完成（未修改数据）" : "清理执行完成"}
                    >
                      执行时间：{formatDateTime(retentionResult.ran_at)}
                    </Callout>
                    <div className="grid grid-stats">
                      {[
                        { label: "回收站已删除", value: retentionResult.trash_deleted },
                        { label: "回收站被保全阻止", value: retentionResult.trash_blocked },
                        { label: "过期元数据删除", value: retentionResult.metadata_deleted },
                        { label: "元数据被保全阻止", value: retentionResult.metadata_blocked },
                        { label: "附件内容过期", value: retentionResult.attachment_content_expired },
                        { label: "邮件缓存清理", value: retentionResult.message_cache_cleared },
                        { label: "审计日志删除", value: retentionResult.audit_logs_deleted },
                      ].map((item) => (
                        <div key={item.label} className="item-card" style={{ gap: 4 }}>
                          <span className="text-xs text-muted">{item.label}</span>
                          <span
                            style={{
                              fontSize: 22,
                              fontWeight: 700,
                              fontVariantNumeric: "tabular-nums",
                            }}
                          >
                            {item.value}
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>
                ) : null}
              </div>
            </Card>
          </div>
        ) : null
      ) : null}

      {tab === "security" ? (
        loading && !securityPolicy ? (
          <Card className="card-pad">
            <div className="loading-panel">
              <span className="spinner" />
              正在加载安全策略…
            </div>
          </Card>
        ) : securityPolicy ? (
          <Card>
            <div className="card-header">
              <h2 className="card-title">
                <Icon name="lock" size={16} className="card-title-icon" />
                安全策略
              </h2>
              <Badge tone="primary">会话与 MFA</Badge>
            </div>
            <div className="card-body stack">
              <label className="check-card">
                <input
                  type="checkbox"
                  checked={securityForm.require_mfa_for_employees}
                  onChange={(event) =>
                    setSecurityForm({
                      ...securityForm,
                      require_mfa_for_employees: event.target.checked,
                    })
                  }
                />
                <span className="check-card-body">
                  <span className="check-card-title">要求所有员工启用 MFA</span>
                  <span className="check-card-hint">
                    开启后员工未绑定 MFA 时需完成 TOTP 绑定；管理员与受保护角色始终强制 MFA。
                  </span>
                </span>
              </label>

              <div className="form-grid">
                <Field
                  label="普通会话空闲超时（分钟）"
                  hint="范围 5–480；超过该时间无操作会话失效"
                  htmlFor="security-session-idle"
                >
                  <input
                    id="security-session-idle"
                    className="input"
                    type="number"
                    min={5}
                    max={480}
                    value={securityForm.session_idle_minutes}
                    onChange={(event) =>
                      setSecurityForm({
                        ...securityForm,
                        session_idle_minutes: event.target.value,
                      })
                    }
                  />
                </Field>
                <Field
                  label="管理员会话空闲超时（分钟）"
                  hint="范围 5–240；管理员会话更短以降低风险"
                  htmlFor="security-admin-idle"
                >
                  <input
                    id="security-admin-idle"
                    className="input"
                    type="number"
                    min={5}
                    max={240}
                    value={securityForm.admin_session_idle_minutes}
                    onChange={(event) =>
                      setSecurityForm({
                        ...securityForm,
                        admin_session_idle_minutes: event.target.value,
                      })
                    }
                  />
                </Field>
                <Field
                  label="会话最长有效时长（小时）"
                  hint="范围 1–24；到期后需重新登录"
                  htmlFor="security-max-hours"
                >
                  <input
                    id="security-max-hours"
                    className="input"
                    type="number"
                    min={1}
                    max={24}
                    value={securityForm.max_session_hours}
                    onChange={(event) =>
                      setSecurityForm({ ...securityForm, max_session_hours: event.target.value })
                    }
                  />
                </Field>
                <Field
                  label="密码最小长度"
                  hint="范围 12–128；密码仍需满足复杂度要求"
                  htmlFor="security-password-length"
                >
                  <input
                    id="security-password-length"
                    className="input"
                    type="number"
                    min={12}
                    max={128}
                    value={securityForm.password_min_length}
                    onChange={(event) =>
                      setSecurityForm({
                        ...securityForm,
                        password_min_length: event.target.value,
                      })
                    }
                  />
                </Field>
              </div>

              <div className="form-actions">
                <Button icon="check" loading={securityBusy} onClick={() => void saveSecurity()}>
                  保存安全策略
                </Button>
                <Button
                  variant="secondary"
                  icon="rotate-ccw"
                  disabled={securityBusy}
                  onClick={() => applySecurity(securityPolicy)}
                >
                  重置修改
                </Button>
              </div>

              <Callout tone="info" icon="info">
                安全策略保存后对新登录会话生效；已有会话在下次刷新令牌时按新策略校验。
              </Callout>
            </div>
          </Card>
        ) : null
      ) : null}

      {tab === "holds" ? (
        <div className="stack-lg">
          <Card>
            <div className="card-header">
              <h2 className="card-title">
                <Icon name="plus" size={16} className="card-title-icon" />
                新建法律保全
              </h2>
              <Badge tone="warning">需合规官审批</Badge>
            </div>
            <div className="card-body">
              <form className="stack" onSubmit={createHold}>
                <div className="form-grid">
                  <Field label="保全对象类型" htmlFor="hold-target-type">
                    <select
                      id="hold-target-type"
                      className="select"
                      value={holdForm.target_type}
                      onChange={(event) =>
                        setHoldForm({ ...holdForm, target_type: event.target.value })
                      }
                    >
                      <option value="email_message">邮件（email_message）</option>
                      <option value="email_account">邮箱账号（email_account）</option>
                      <option value="user">用户（user）</option>
                    </select>
                  </Field>
                  <Field label="对象 ID" htmlFor="hold-target-id">
                    <input
                      id="hold-target-id"
                      className="input mono"
                      value={holdForm.target_id}
                      onChange={(event) =>
                        setHoldForm({ ...holdForm, target_id: event.target.value })
                      }
                      placeholder="邮件 / 邮箱 / 用户的 ID"
                      required
                    />
                  </Field>
                </div>
                <Field label="保全原因" htmlFor="hold-reason">
                  <textarea
                    id="hold-reason"
                    className="textarea"
                    rows={2}
                    value={holdForm.reason}
                    onChange={(event) =>
                      setHoldForm({ ...holdForm, reason: event.target.value })
                    }
                    placeholder="例如：涉及正在进行的诉讼或内部调查"
                    required
                  />
                </Field>
                <Field label="法律依据" htmlFor="hold-basis">
                  <textarea
                    id="hold-basis"
                    className="textarea"
                    rows={2}
                    value={holdForm.basis}
                    onChange={(event) => setHoldForm({ ...holdForm, basis: event.target.value })}
                    placeholder="例如：案件编号 / 法务通知书编号"
                    required
                  />
                </Field>
                <div className="form-actions">
                  <Button type="submit" icon="plus" loading={holdBusy}>
                    提交保全申请
                  </Button>
                </div>
              </form>
            </div>
          </Card>

          <Card className="list-card">
            <div className="card-header">
              <h2 className="card-title">
                <Icon name="shield" size={16} className="card-title-icon" />
                法律保全列表
              </h2>
              <Badge>{holds.length}</Badge>
            </div>
            {loading && holds.length === 0 ? (
              <div className="card-body stack-sm">
                <Skeleton className="skeleton-line" style={{ width: "55%" }} />
                <Skeleton className="skeleton-line" style={{ width: "80%" }} />
              </div>
            ) : holds.length === 0 ? (
              <EmptyState
                icon="shield"
                title="暂无法律保全"
                description="创建法律保全申请后，相关数据将在保全生效期间禁止删除或清理。"
              />
            ) : (
              <div className="card-body stack">
                {holds.map((hold) => {
                  const status = holdStatusMeta(hold.status);
                  const requestBy = hold.requested_by_user_id
                    ? `申请人 ${hold.requested_by_user_id.slice(0, 8)}`
                    : "";
                  return (
                    <div key={hold.id} className="item-card">
                      <div className="item-title">
                        <span className="grow">
                          保全对象：{targetTypeLabel(hold.target_type)} ·{" "}
                          <span className="mono">{hold.target_id}</span>
                        </span>
                        <Badge tone={status.tone} dot>
                          {status.label}
                        </Badge>
                      </div>
                      <div className="item-desc">原因：{hold.reason}</div>
                      <div className="item-desc">法律依据：{hold.basis}</div>
                      <div className="item-meta-row text-xs text-faint">
                        <span className="inline-flex items-center gap-1">
                          <Icon name="clock" size={12} />
                          创建于 {formatDateTime(hold.created_at)}
                        </span>
                        {hold.approved_at ? (
                          <span className="inline-flex items-center gap-1">
                            <Icon name="check-circle" size={12} />
                            批准于 {formatDateTime(hold.approved_at)}
                          </span>
                        ) : null}
                        {requestBy ? <span>{requestBy}</span> : null}
                        {hold.release_reason ? <span>解除原因：{hold.release_reason}</span> : null}
                      </div>

                      {hold.status === "active" ? (
                        <div className="item-inline-form">
                          <Field label="解除原因" htmlFor={`release-${hold.id}`} className="grow">
                            <input
                              id={`release-${hold.id}`}
                              className="input input-sm"
                              value={releaseReasons[hold.id] ?? ""}
                              onChange={(event) =>
                                setReleaseReasons({
                                  ...releaseReasons,
                                  [hold.id]: event.target.value,
                                })
                              }
                              placeholder="说明解除保全的原因"
                            />
                          </Field>
                          <Button
                            size="sm"
                            variant="secondary"
                            icon="rotate-ccw"
                            loading={releasingId === hold.id}
                            onClick={() => void requestRelease(hold)}
                          >
                            申请解除
                          </Button>
                        </div>
                      ) : hold.status === "pending_approval" ? (
                        <div className="text-xs text-faint">
                          等待合规官（compliance_officer）审批后生效。
                        </div>
                      ) : hold.status === "release_pending" ? (
                        <div className="text-xs text-faint">
                          等待法务官（legal_officer）批准解除。
                        </div>
                      ) : null}
                    </div>
                  );
                })}
              </div>
            )}
          </Card>
        </div>
      ) : null}

      {tab === "deletions" ? (
        <div className="stack-lg">
          <Card className="list-card">
            <div className="card-header">
              <h2 className="card-title">
                <Icon name="trash" size={16} className="card-title-icon" />
                删除任务
              </h2>
              <Badge>{jobs.length}</Badge>
            </div>
            {loading && jobs.length === 0 ? (
              <div className="card-body stack-sm">
                <Skeleton className="skeleton-line" style={{ width: "60%" }} />
                <Skeleton className="skeleton-line" style={{ width: "45%" }} />
              </div>
            ) : jobs.length === 0 ? (
              <EmptyState
                icon="trash"
                title="暂无删除任务"
                description="管理员批量删除或保留清理产生的删除任务会记录在这里。"
              />
            ) : (
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th>目标</th>
                      <th>模式</th>
                      <th>状态</th>
                      <th>原因</th>
                      <th className="num">尝试</th>
                      <th>错误</th>
                      <th>创建时间</th>
                    </tr>
                  </thead>
                  <tbody>
                    {jobs.map((job) => (
                      <tr key={job.id}>
                        <td>
                          <div className="strong">{job.target_type}</div>
                          <div
                            className="text-xs text-faint mono"
                            title={job.target_id}
                            style={{ maxWidth: 160 }}
                          >
                            {job.target_id.length > 18
                              ? `${job.target_id.slice(0, 18)}…`
                              : job.target_id}
                          </div>
                        </td>
                        <td>
                          <Badge>{job.mode}</Badge>
                        </td>
                        <td>
                          <Badge tone={jobStatusTone(job.status)} dot>
                            {job.status}
                          </Badge>
                        </td>
                        <td className="text-sm">{job.reason || "—"}</td>
                        <td className="num">{job.attempts}</td>
                        <td
                          className="text-sm"
                          style={{ color: job.error ? "var(--danger)" : undefined }}
                        >
                          {job.error || "—"}
                        </td>
                        <td className="text-sm" style={{ whiteSpace: "nowrap" }}>
                          {formatDateTime(job.created_at)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>

          <Card className="list-card">
            <div className="card-header">
              <h2 className="card-title">
                <Icon name="database" size={16} className="card-title-icon" />
                数据墓碑（防复活记录）
              </h2>
              <Badge>{tombstones.length}</Badge>
            </div>
            {loading && tombstones.length === 0 ? (
              <div className="card-body stack-sm">
                <Skeleton className="skeleton-line" style={{ width: "50%" }} />
              </div>
            ) : tombstones.length === 0 ? (
              <EmptyState
                icon="database"
                title="暂无数据墓碑"
                description="永久删除数据后会写入墓碑，备份恢复后也不会被重新复活。"
              />
            ) : (
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th>类型</th>
                      <th>目标 ID</th>
                      <th>原因</th>
                      <th>删除时间</th>
                    </tr>
                  </thead>
                  <tbody>
                    {tombstones.map((item) => (
                      <tr key={item.id}>
                        <td>
                          <Badge>{item.target_type}</Badge>
                        </td>
                        <td className="mono text-xs" title={item.target_id}>
                          {item.target_id.length > 24
                            ? `${item.target_id.slice(0, 24)}…`
                            : item.target_id}
                        </td>
                        <td className="text-sm">{item.reason}</td>
                        <td className="text-sm" style={{ whiteSpace: "nowrap" }}>
                          {formatDateTime(item.deleted_at)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </div>
      ) : null}
    </main>
  );
}
