"use client";

import {
  createApiClient,
  type AutomationRule,
  type MessageSummary,
  type RulePreview,
} from "@harness/api-client";
import { Button } from "@harness/ui";
import { useEffect, useState } from "react";

import { useI18n } from "@/lib/i18n";
import { getAccessToken, requireAccessToken } from "@/lib/session";

export default function RulesPage() {
  const { t } = useI18n();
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
  const [message, setMessage] = useState("");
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
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("loadFailed"));
    }
  }

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function createRule() {
    const token = getAccessToken();
    if (!token || !name.trim()) return;
    setBusy(true);
    setMessage("");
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
        setMessage("至少选择一个动作。");
        return;
      }
      const created = await createApiClient().createRule(token, {
        name: name.trim(),
        description,
        trigger: "message_received",
        conditions,
        actions,
      });
      setMessage(
        created.status === "active"
          ? "规则已创建并生效。"
          : "规则已创建，等待管理员审批后生效；可先使用 dry-run 预览。",
      );
      setName("");
      setDescription("");
      setSubjectContains("");
      setFromContains("");
      setHasAttachments(false);
      setAddLabel("");
      setCreateDraft(false);
      await load();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("loadFailed"));
    } finally {
      setBusy(false);
    }
  }

  async function runPreview() {
    const token = getAccessToken();
    if (!token || !previewRuleId || !previewMessageId.trim()) return;
    setBusy(true);
    setMessage("");
    try {
      const result = await createApiClient().previewRule(token, previewRuleId, previewMessageId.trim());
      setPreview(result);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("loadFailed"));
    } finally {
      setBusy(false);
    }
  }

  async function removeRule(ruleId: string) {
    const token = getAccessToken();
    if (!token) return;
    if (!window.confirm("删除这条规则？")) return;
    try {
      await createApiClient().deleteRule(token, ruleId);
      await load();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("loadFailed"));
    }
  }

  return (
    <main>
      <h1>自动规则</h1>
      {message ? <p style={{ padding: 12, background: "#eef4ff", borderRadius: 8 }}>{message}</p> : null}
      <div className="harness-card">
        <h2>创建规则</h2>
        <div style={{ display: "grid", gap: 10, maxWidth: 620 }}>
          <label>
            规则名称
            <input value={name} onChange={(e) => setName(e.target.value)} style={{ display: "block", width: "100%", padding: 8, marginTop: 4 }} />
          </label>
          <label>
            描述
            <input value={description} onChange={(e) => setDescription(e.target.value)} style={{ display: "block", width: "100%", padding: 8, marginTop: 4 }} />
          </label>
          <fieldset style={{ border: "1px solid var(--border)", borderRadius: 8, padding: 12 }}>
            <legend>条件</legend>
            <label>
              主题包含
              <input value={subjectContains} onChange={(e) => setSubjectContains(e.target.value)} placeholder="invoice / 付款" style={{ display: "block", width: "100%", padding: 8, marginTop: 4 }} />
            </label>
            <label>
              发件人包含
              <input value={fromContains} onChange={(e) => setFromContains(e.target.value)} placeholder="finance@ / @acme.example" style={{ display: "block", width: "100%", padding: 8, marginTop: 4 }} />
            </label>
            <label style={{ display: "flex", gap: 8, alignItems: "center", marginTop: 8 }}>
              <input type="checkbox" checked={hasAttachments} onChange={(e) => setHasAttachments(e.target.checked)} />
              必须包含附件
            </label>
          </fieldset>
          <fieldset style={{ border: "1px solid var(--border)", borderRadius: 8, padding: 12 }}>
            <legend>动作（首期仅允许标签/移动/草稿/通知）</legend>
            <label>
              添加标签
              <input value={addLabel} onChange={(e) => setAddLabel(e.target.value)} placeholder="Invoice" style={{ display: "block", width: "100%", padding: 8, marginTop: 4 }} />
            </label>
            <label style={{ display: "flex", gap: 8, alignItems: "center", marginTop: 8 }}>
              <input type="checkbox" checked={notify} onChange={(e) => setNotify(e.target.checked)} />
              发送站内通知
            </label>
            <label style={{ display: "flex", gap: 8, alignItems: "center", marginTop: 8 }}>
              <input type="checkbox" checked={createDraft} onChange={(e) => setCreateDraft(e.target.checked)} />
              生成回复草稿（需用户确认后发送）
            </label>
            {createDraft ? (
              <>
                <label>
                  草稿主题模板
                  <input value={draftSubject} onChange={(e) => setDraftSubject(e.target.value)} style={{ display: "block", width: "100%", padding: 8, marginTop: 4 }} />
                </label>
                <label>
                  草稿正文模板
                  <textarea value={draftBody} onChange={(e) => setDraftBody(e.target.value)} rows={4} style={{ display: "block", width: "100%", padding: 8, marginTop: 4 }} />
                </label>
              </>
            ) : null}
          </fieldset>
          <Button onClick={() => void createRule()} disabled={busy}>
            创建规则
          </Button>
        </div>
      </div>

      <div className="harness-card" style={{ marginTop: 20 }}>
        <h2>规则列表</h2>
        {rules.length === 0 ? <p style={{ opacity: 0.7 }}>暂无规则</p> : null}
        <div style={{ display: "grid", gap: 12 }}>
          {rules.map((rule) => (
            <div key={rule.id} style={{ border: "1px solid var(--border)", borderRadius: 8, padding: 12 }}>
              <div style={{ display: "flex", justifyContent: "space-between", gap: 12, flexWrap: "wrap" }}>
                <div>
                  <strong>{rule.name}</strong> · {rule.status} · {rule.enabled ? "已启用" : "未启用"}
                  <div style={{ fontSize: 12, opacity: 0.75 }}>{rule.description}</div>
                  <div style={{ fontSize: 12, opacity: 0.75 }}>
                    条件：{JSON.stringify(rule.conditions)} · 动作：{rule.actions.map((item) => String(item.type)).join(", ")}
                  </div>
                </div>
                <div style={{ display: "flex", gap: 8, alignItems: "start" }}>
                  <Button className="secondary" onClick={() => setPreviewRuleId(rule.id)}>
                    选择预览
                  </Button>
                  <Button className="secondary" onClick={() => void removeRule(rule.id)}>
                    删除
                  </Button>
                </div>
              </div>
            </div>
          ))}
        </div>
      </div>

      <div className="harness-card" style={{ marginTop: 20 }}>
        <h2>规则 Dry-run 预览</h2>
        <p style={{ fontSize: 12, opacity: 0.7 }}>
          选择一条邮件可预览规则是否命中以及会执行的动作，不会修改任何邮件。
        </p>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "end" }}>
          <label>
            规则
            <select value={previewRuleId} onChange={(e) => setPreviewRuleId(e.target.value)} style={{ display: "block", padding: 8, marginTop: 4 }}>
              {rules.map((rule) => (
                <option key={rule.id} value={rule.id}>
                  {rule.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            邮件
            <select
              value={previewMessageId}
              onChange={(e) => setPreviewMessageId(e.target.value)}
              style={{ display: "block", padding: 8, marginTop: 4, minWidth: 280 }}
            >
              {recentMessages.length === 0 ? <option value="">暂无邮件</option> : null}
              {recentMessages.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.subject || "(无主题)"} — {item.from_address}
                </option>
              ))}
            </select>
          </label>
          <Button onClick={() => void runPreview()} disabled={busy || !previewRuleId}>
            预览
          </Button>
        </div>
        {preview ? (
          <div style={{ marginTop: 12, padding: 12, background: "#f5f7fb", borderRadius: 8 }}>
            <p>命中：{preview.matched ? "是" : "否"}</p>
            <pre style={{ whiteSpace: "pre-wrap", fontSize: 12 }}>{JSON.stringify(preview, null, 2)}</pre>
          </div>
        ) : null}
      </div>
    </main>
  );
}
