"use client";

import { createApiClient, type AutomationRule } from "@harness/api-client";
import {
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

function conditionLabel(key: string): string {
  switch (key) {
    case "subject_contains":
      return "主题包含";
    case "from_contains":
      return "发件人包含";
    case "has_attachments":
      return "含附件";
    default:
      return key;
  }
}

function actionLabel(type: string): string {
  switch (type) {
    case "add_label":
      return "添加标签";
    case "move_folder":
      return "移动到文件夹";
    case "create_draft":
      return "生成草稿";
    case "notify":
      return "站内通知";
    default:
      return type;
  }
}

function ruleStatusMeta(status: string): {
  tone: "success" | "warning" | "neutral" | "danger";
  label: string;
} {
  switch (status) {
    case "active":
      return { tone: "success", label: "已生效" };
    case "pending_approval":
      return { tone: "warning", label: "待审批" };
    case "rejected":
      return { tone: "danger", label: "已驳回" };
    case "disabled":
      return { tone: "neutral", label: "已停用" };
    default:
      return { tone: "neutral", label: status };
  }
}

export default function AdminRulesPage() {
  const toast = useToast();
  const confirm = useConfirm();
  const [rules, setRules] = useState<AutomationRule[]>([]);
  const [loading, setLoading] = useState(true);
  const [filter, setFilter] = useState("all");
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState("");

  async function load() {
    const token = requireAdminToken();
    if (!token) return;
    setLoading(true);
    try {
      setRules(await createApiClient().adminRules(token));
      setError("");
    } catch (caught) {
      const detail = caught instanceof Error ? caught.message : "加载失败";
      setError(detail);
      toast.error("加载规则失败", detail);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function decide(rule: AutomationRule, approve: boolean) {
    const token = requireAdminToken();
    if (!token) return;
    const ok = await confirm({
      title: approve ? `通过规则“${rule.name}”？` : `驳回规则“${rule.name}”？`,
      description: approve
        ? "通过后规则立即生效，后续命中的邮件会自动执行规则动作（打标签、通知或生成草稿，不会自动外发邮件）。"
        : "驳回后该规则不会自动执行，员工可修改后重新提交。",
      confirmLabel: approve ? "通过" : "驳回",
      danger: !approve,
    });
    if (!ok) return;
    setBusyId(rule.id);
    try {
      await createApiClient().adminDecideRule(token, rule.id, approve);
      toast.success(approve ? "规则已通过并生效" : "规则已驳回");
      await load();
    } catch (caught) {
      toast.error("审批失败", caught instanceof Error ? caught.message : undefined);
    } finally {
      setBusyId(null);
    }
  }

  const filtered = useMemo(() => {
    if (filter === "all") return rules;
    if (filter === "other") {
      return rules.filter((rule) => !["pending_approval", "active"].includes(rule.status));
    }
    return rules.filter((rule) => rule.status === filter);
  }, [rules, filter]);

  const pendingCount = rules.filter((rule) => rule.status === "pending_approval").length;
  const activeCount = rules.filter((rule) => rule.status === "active").length;

  return (
    <main className="page">
      <PageHeader
        icon="zap"
        title="规则审批"
        description="审批员工提交的自动化规则。规则仅允许打标签、移动文件夹、发送站内通知与生成回复草稿，不会自动外发邮件。"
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
          <span className="text-sm text-muted">状态筛选</span>
          <div className="segmented">
            {(
              [
                ["all", "全部"],
                ["pending_approval", "待审批"],
                ["active", "已生效"],
                ["other", "已驳回 / 其他"],
              ] as const
            ).map(([value, label]) => (
              <button
                key={value}
                type="button"
                className={cn("segmented-btn", filter === value && "active")}
                onClick={() => setFilter(value)}
              >
                {label}
              </button>
            ))}
          </div>
          <span className="grow" />
          <span className="text-sm text-muted">
            共 {rules.length} 条 · 待审批 {pendingCount} · 已生效 {activeCount}
          </span>
        </div>
      </Card>

      <Card className="list-card">
        {loading && rules.length === 0 ? (
          <div className="card-body stack">
            {[0, 1, 2].map((index) => (
              <div key={index} className="stack-sm">
                <Skeleton className="skeleton-line" style={{ width: "35%", height: 16 }} />
                <Skeleton className="skeleton-line" style={{ width: "60%" }} />
                <Skeleton className="skeleton-line" style={{ width: "45%" }} />
              </div>
            ))}
          </div>
        ) : filtered.length === 0 ? (
          <EmptyState
            icon="zap"
            title={rules.length === 0 ? "暂无自动化规则" : "没有符合条件的规则"}
            description={
              rules.length === 0
                ? "员工在用户端创建自动化规则后会出现在这里，等待管理员审批。"
                : "切换状态筛选查看其他规则。"
            }
          />
        ) : (
          <div className="card-body stack">
            {filtered.map((rule) => {
              const status = ruleStatusMeta(rule.status);
              return (
                <div key={rule.id} className="item-card">
                  <div className="item-title">
                    <span className="grow">{rule.name}</span>
                    <Badge tone={status.tone} dot>
                      {status.label}
                    </Badge>
                    <Badge tone={rule.enabled ? "primary" : "neutral"}>
                      {rule.enabled ? "已启用" : "已停用"}
                    </Badge>
                  </div>
                  {rule.description ? <div className="item-desc">{rule.description}</div> : null}
                  <div className="item-meta-row">
                    {Object.entries(rule.conditions).length === 0 ? (
                      <span className="chip">无附加条件</span>
                    ) : (
                      Object.entries(rule.conditions).map(([key, value]) => (
                        <span key={key} className="chip">
                          <Icon name="tag" size={12} />
                          {conditionLabel(key)}
                          {typeof value === "boolean" ? "" : `：${String(value)}`}
                        </span>
                      ))
                    )}
                  </div>
                  <div className="item-meta-row">
                    {rule.actions.map((action, index) => (
                      <span key={index} className="chip chip-outline">
                        <Icon name="arrow-right" size={11} />
                        {actionLabel(String(action.type))}
                        {action.type === "add_label" && action.label
                          ? `：${String(action.label)}`
                          : ""}
                      </span>
                    ))}
                  </div>
                  <div className="item-meta-row text-xs text-faint">
                    <span className="inline-flex items-center gap-1">
                      <Icon name="clock" size={12} />
                      创建于 {formatDateTime(rule.created_at)}
                    </span>
                    {rule.approved_at ? (
                      <span className="inline-flex items-center gap-1">
                        <Icon name="check-circle" size={12} />
                        审批于 {formatDateTime(rule.approved_at)}
                      </span>
                    ) : null}
                    <span>触发方式：{rule.trigger}</span>
                  </div>
                  {rule.status === "pending_approval" ? (
                    <div className="item-actions">
                      <Button
                        size="sm"
                        icon="check"
                        loading={busyId === rule.id}
                        onClick={() => void decide(rule, true)}
                      >
                        通过
                      </Button>
                      <Button
                        size="sm"
                        variant="danger-soft"
                        icon="x"
                        loading={busyId === rule.id}
                        onClick={() => void decide(rule, false)}
                      >
                        驳回
                      </Button>
                    </div>
                  ) : null}
                </div>
              );
            })}
          </div>
        )}
      </Card>
    </main>
  );
}
