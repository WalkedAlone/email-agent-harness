"use client";

import {
  createApiClient,
  type AutomationRule,
  type MessageSummary,
  type RulePreview,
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
  cn,
  formatDateTime,
  useConfirm,
  useToast,
} from "@harness/ui";
import { useEffect, useState } from "react";

import { useI18n } from "@/lib/i18n";
import { getAccessToken, requireAccessToken } from "@/lib/session";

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

function ruleStatusMeta(status: string): {
  tone: "success" | "warning" | "neutral" | "danger";
  label: string;
} {
  switch (status) {
    case "active":
      return { tone: "success", label: "生效中" };
    case "pending_approval":
      return { tone: "warning", label: "待管理员审批" };
    case "disabled":
      return { tone: "neutral", label: "已停用" };
    case "rejected":
      return { tone: "danger", label: "已驳回" };
    default:
      return { tone: "neutral", label: status };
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

export default function RulesPage() {
  const { t } = useI18n();
  const toast = useToast();
  const confirm = useConfirm();
  const [rules, setRules] = useState<AutomationRule[]>([]);
  const [recentMessages, setRecentMessages] = useState<MessageSummary[]>([]);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [subjectContains, setSubjectContains] = useState("");
  const [fromContains, setFromContains] = useState("");
  const [hasAttachments, setHasAttachments] = useState(false);
  const [addLabel, setAddLabel] = useState("");
  const [notify, setNotify] = useState(true);
  const [createDraft, setCreateDraft] = useState(false);
  const [draftSubject, setDraftSubject] = useState("Re: {subject}");
  const [draftBody, setDraftBody] = useState("您好，已收到您的邮件，我们会尽快处理。");
  const [previewMessageId, setPreviewMessageId] = useState("");
  const [previewRuleId, setPreviewRuleId] = useState("");
  const [preview, setPreview] = useState<RulePreview | null>(null);
  const [busy, setBusy] = useState(false);

  async function load() {
    const token = requireAccessToken();
    if (!token) return;
    try {
      const client = createApiClient();
      const [list, messages] = await Promise.all([
        client.rules(token),
        client.messages(token, { limit: 50 }).catch(() => []),
      ]);
      setRules(list);
      setRecentMessages(messages);
      if (!previewRuleId && list.length > 0) setPreviewRuleId(list[0].id);
      if (!previewMessageId && messages.length > 0) setPreviewMessageId(messages[0].id);
    } catch (caught) {
      toast.error("加载失败", caught instanceof Error ? caught.message : t("loadFailed"));
    }
  }

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function createRule() {
    const token = getAccessToken();
    if (!token || !name.trim()) {
      toast.warning("请填写规则名称");
      return;
    }
    setBusy(true);
    try {
      const conditions: Record<string, unknown> = {};
      if (subjectContains.trim()) conditions.subject_contains = subjectContains.trim();
      if (fromContains.trim()) conditions.from_contains = fromContains.trim();
      if (hasAttachments) conditions.has_attachments = true;
      const actions: Array<Record<string, unknown>> = [];
      if (addLabel.trim()) actions.push({ type: "add_label", label: addLabel.trim() });
      if (notify) {
        actions.push({
          type: "notify",
          title_template: "规则命中：{subject}",
          body_template: "{snippet}",
        });
      }
      if (createDraft) {
        actions.push({
          type: "create_draft",
          subject_template: draftSubject,
          body_template: draftBody,
        });
      }
      if (actions.length === 0) {
        toast.warning("至少选择一个动作", "可以添加标签、发送站内通知或生成回复草稿。");
        setBusy(false);
        return;
      }
      const created = await createApiClient().createRule(token, {
        name: name.trim(),
        description,
        trigger: "message_received",
        conditions,
        actions,
      });
      if (created.status === "active") {
        toast.success("规则已创建并生效");
      } else {
        toast.info(
          "规则已创建，等待管理员审批后生效",
          "审批前可先使用 Dry-run 预览规则效果。",
        );
      }
      setName("");
      setDescription("");
      setSubjectContains("");
      setFromContains("");
      setHasAttachments(false);
      setAddLabel("");
      setCreateDraft(false);
      await load();
    } catch (caught) {
      toast.error("创建规则失败", caught instanceof Error ? caught.message : t("loadFailed"));
    } finally {
      setBusy(false);
    }
  }

  async function runPreview() {
    const token = getAccessToken();
    if (!token || !previewRuleId || !previewMessageId.trim()) return;
    setBusy(true);
    try {
      const result = await createApiClient().previewRule(token, previewRuleId, previewMessageId.trim());
      setPreview(result);
    } catch (caught) {
      toast.error("预览失败", caught instanceof Error ? caught.message : t("loadFailed"));
    } finally {
      setBusy(false);
    }
  }

  async function removeRule(ruleId: string) {
    const token = getAccessToken();
    if (!token) return;
    const ok = await confirm({
      title: "删除这条规则？",
      description: "删除后该规则不再执行，且不可恢复。",
      confirmLabel: "删除",
      danger: true,
    });
    if (!ok) return;
    try {
      await createApiClient().deleteRule(token, ruleId);
      toast.success("规则已删除");
      setPreview(null);
      await load();
    } catch (caught) {
      toast.error("删除失败", caught instanceof Error ? caught.message : t("loadFailed"));
    }
  }

  return (
    <main className="page">
      <PageHeader
        icon="zap"
        title="自动规则"
        description="根据主题、发件人或附件条件自动打标签、发送站内通知或生成回复草稿。支持先 Dry-run 预览，再执行。"
      />

      <div
        className="grid"
        style={{ gridTemplateColumns: "repeat(auto-fit, minmax(360px, 1fr))", alignItems: "start" }}
      >
        <Card className="list-card">
          <div className="card-header">
            <h2 className="card-title">
              <Icon name="zap" size={16} className="card-title-icon" />
              规则列表
            </h2>
            <Badge>{rules.length}</Badge>
          </div>
          {rules.length === 0 ? (
            <EmptyState
              icon="zap"
              title="还没有规则"
              description="在右侧创建第一条规则，例如自动给财务邮件打标签并通知你。"
            />
          ) : (
            <div className="card-body stack">
              {rules.map((rule) => {
                const status = ruleStatusMeta(rule.status);
                return (
                  <div
                    key={rule.id}
                    className={cn("item-card", previewRuleId === rule.id && "selected")}
                  >
                    <div className="item-title">
                      <span>{rule.name}</span>
                      <Badge tone={status.tone} dot>
                        {status.label}
                      </Badge>
                      <Badge tone={rule.enabled ? "primary" : "neutral"}>
                        {rule.enabled ? "已启用" : "已停用"}
                      </Badge>
                    </div>
                    {rule.description ? <div className="item-desc">{rule.description}</div> : null}
                    <div className="item-meta-row">
                      {Object.entries(rule.conditions).map(([key, value]) => (
                        <span key={key} className="chip">
                          <Icon name="tag" size={12} />
                          {conditionLabel(key)}
                          {typeof value === "boolean" ? "" : `：${String(value)}`}
                        </span>
                      ))}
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
                      <Icon name="clock" size={12} />
                      创建于 {formatDateTime(rule.created_at)}
                    </div>
                    <div className="item-actions">
                      <Button
                        size="sm"
                        variant="secondary"
                        icon="eye"
                        onClick={() => setPreviewRuleId(rule.id)}
                      >
                        设为预览
                      </Button>
                      <Button
                        size="sm"
                        variant="ghost"
                        icon="trash"
                        style={{ color: "var(--danger)" }}
                        onClick={() => void removeRule(rule.id)}
                      >
                        删除
                      </Button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </Card>

        <Card>
          <div className="card-header">
            <h2 className="card-title">
              <Icon name="plus" size={16} className="card-title-icon" />
              创建规则
            </h2>
          </div>
          <div className="card-body stack">
            <div className="form-grid">
              <Field label="规则名称" htmlFor="rule-name">
                <input
                  id="rule-name"
                  className="input"
                  value={name}
                  onChange={(event) => setName(event.target.value)}
                  placeholder="例如：财务发票提醒"
                />
              </Field>
              <Field label="描述" optional htmlFor="rule-desc">
                <input
                  id="rule-desc"
                  className="input"
                  value={description}
                  onChange={(event) => setDescription(event.target.value)}
                  placeholder="这条规则的用途"
                />
              </Field>
            </div>

            <div>
              <div className="section-label">触发条件</div>
              <div className="stack-sm">
                <div className="form-grid">
                  <Field label="主题包含" htmlFor="rule-subject">
                    <input
                      id="rule-subject"
                      className="input"
                      value={subjectContains}
                      onChange={(event) => setSubjectContains(event.target.value)}
                      placeholder="invoice / 付款"
                    />
                  </Field>
                  <Field label="发件人包含" htmlFor="rule-from">
                    <input
                      id="rule-from"
                      className="input"
                      value={fromContains}
                      onChange={(event) => setFromContains(event.target.value)}
                      placeholder="finance@ / @acme.example"
                    />
                  </Field>
                </div>
                <label className="checkbox-row">
                  <input
                    type="checkbox"
                    checked={hasAttachments}
                    onChange={(event) => setHasAttachments(event.target.checked)}
                  />
                  必须包含附件
                </label>
              </div>
            </div>

            <div>
              <div className="section-label">执行动作（仅允许标签 / 移动 / 草稿 / 通知）</div>
              <div className="stack-sm">
                <Field label="添加标签" optional htmlFor="rule-label">
                  <input
                    id="rule-label"
                    className="input"
                    value={addLabel}
                    onChange={(event) => setAddLabel(event.target.value)}
                    placeholder="Invoice"
                  />
                </Field>
                <label className="check-card">
                  <input
                    type="checkbox"
                    checked={notify}
                    onChange={(event) => setNotify(event.target.checked)}
                  />
                  <span className="check-card-body">
                    <span className="check-card-title">发送站内通知</span>
                    <span className="check-card-hint">规则命中时在通知中心提醒你。</span>
                  </span>
                </label>
                <label className="check-card">
                  <input
                    type="checkbox"
                    checked={createDraft}
                    onChange={(event) => setCreateDraft(event.target.checked)}
                  />
                  <span className="check-card-body">
                    <span className="check-card-title">生成回复草稿</span>
                    <span className="check-card-hint">草稿需用户确认后才会发送，不会自动外发。</span>
                  </span>
                </label>
                {createDraft ? (
                  <>
                    <Field label="草稿主题模板" htmlFor="rule-draft-subject">
                      <input
                        id="rule-draft-subject"
                        className="input"
                        value={draftSubject}
                        onChange={(event) => setDraftSubject(event.target.value)}
                      />
                    </Field>
                    <Field
                      label="草稿正文模板"
                      htmlFor="rule-draft-body"
                      hint="可使用占位符 {subject}、{snippet}、{from_address}"
                    >
                      <textarea
                        id="rule-draft-body"
                        className="textarea"
                        value={draftBody}
                        onChange={(event) => setDraftBody(event.target.value)}
                        rows={4}
                      />
                    </Field>
                  </>
                ) : null}
              </div>
            </div>

            <div className="form-actions">
              <Button icon="plus" loading={busy} onClick={() => void createRule()}>
                创建规则
              </Button>
            </div>
            <Callout tone="info" icon="shield">
              非管理员创建的规则需要管理员审批后才会自动生效，审批前可先使用下方 Dry-run 预览。
            </Callout>
          </div>
        </Card>
      </div>

      <Card className="mt-5">
        <div className="card-header">
          <h2 className="card-title">
            <Icon name="eye" size={16} className="card-title-icon" />
            规则 Dry-run 预览
          </h2>
          <span className="text-xs text-faint">不会修改任何邮件</span>
        </div>
        <div className="card-body stack">
          <div className="flex gap-3 wrap items-end">
            <Field label="规则" htmlFor="preview-rule" className="grow">
              <select
                id="preview-rule"
                className="select"
                value={previewRuleId}
                onChange={(event) => setPreviewRuleId(event.target.value)}
                style={{ minWidth: 200 }}
              >
                {rules.length === 0 ? <option value="">暂无规则</option> : null}
                {rules.map((rule) => (
                  <option key={rule.id} value={rule.id}>
                    {rule.name}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="选择邮件" htmlFor="preview-message" className="grow">
              <select
                id="preview-message"
                className="select"
                value={previewMessageId}
                onChange={(event) => setPreviewMessageId(event.target.value)}
                style={{ minWidth: 260 }}
              >
                {recentMessages.length === 0 ? <option value="">暂无邮件</option> : null}
                {recentMessages.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.subject || "(无主题)"} — {item.from_address}
                  </option>
                ))}
              </select>
            </Field>
            <Button
              icon="eye"
              loading={busy}
              disabled={!previewRuleId || !previewMessageId}
              onClick={() => void runPreview()}
            >
              预览
            </Button>
          </div>

          {preview ? (
            <div className="stack">
              <Callout
                tone={preview.matched ? "success" : "neutral"}
                title={preview.matched ? "规则命中，将执行以下动作" : "规则未命中"}
              >
                {preview.matched ? (
                  <div className="flex gap-2 wrap mt-2">
                    {preview.actions.map((action, index) => (
                      <span key={index} className="chip">
                        <Icon name="arrow-right" size={11} />
                        {actionLabel(String(action.type))}
                        {action.type === "add_label" && action.label
                          ? `：${String(action.label)}`
                          : ""}
                      </span>
                    ))}
                  </div>
                ) : (
                  "该邮件不满足规则条件。"
                )}
              </Callout>
              <pre className="attachment-text" style={{ maxHeight: 240 }}>
                {JSON.stringify(preview, null, 2)}
              </pre>
            </div>
          ) : (
            <p className="text-sm text-muted">
              选择一条规则和一封邮件，预览是否命中以及会执行的动作。
            </p>
          )}
        </div>
      </Card>
    </main>
  );
}
