"use client";

import {
  createApiClient,
  type EmailAccount,
  type EmailDraft,
  type OutboxItem,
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
} from "@harness/ui";
import { useEffect, useState } from "react";

import { useI18n } from "@/lib/i18n";
import { getAccessToken, requireAccessToken } from "@/lib/session";

function parseAddresses(value: string): string[] {
  return value
    .split(/[;,，\s]+/)
    .map((item) => item.trim())
    .filter(Boolean);
}

function modeLabel(mode: string): string {
  switch (mode) {
    case "new":
      return "新邮件";
    case "reply":
      return "回复";
    case "reply_all":
      return "全部回复";
    case "forward":
      return "转发";
    default:
      return mode;
  }
}

function draftStatusTone(status: string): "neutral" | "success" | "warning" | "danger" | "info" {
  if (status === "sent") return "success";
  if (status === "failed") return "danger";
  if (status === "queued" || status === "sending") return "warning";
  if (status === "draft") return "neutral";
  return "info";
}

function draftStatusLabel(status: string): string {
  switch (status) {
    case "draft":
      return "草稿";
    case "sent":
      return "已发送";
    case "queued":
      return "排队中";
    case "sending":
      return "发送中";
    case "failed":
      return "发送失败";
    default:
      return status;
  }
}

function outboxStatusTone(status: string): "neutral" | "success" | "warning" | "danger" | "info" {
  if (status === "sent") return "success";
  if (status === "failed") return "danger";
  if (status === "queued" || status === "sending") return "warning";
  return "neutral";
}

function outboxStatusLabel(status: string): string {
  switch (status) {
    case "sent":
      return "已发送";
    case "failed":
      return "发送失败";
    case "queued":
      return "排队中";
    case "sending":
      return "发送中";
    default:
      return status;
  }
}

export default function DraftsPage() {
  const { t } = useI18n();
  const toast = useToast();
  const confirm = useConfirm();
  const [accounts, setAccounts] = useState<EmailAccount[]>([]);
  const [drafts, setDrafts] = useState<EmailDraft[]>([]);
  const [outbox, setOutbox] = useState<OutboxItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [accountId, setAccountId] = useState("");
  const [mode, setMode] = useState("new");
  const [sourceMessageId, setSourceMessageId] = useState("");
  const [to, setTo] = useState("");
  const [cc, setCc] = useState("");
  const [bcc, setBcc] = useState("");
  const [subject, setSubject] = useState("");
  const [bodyText, setBodyText] = useState("");
  const [generateWithAi, setGenerateWithAi] = useState(false);
  const [busy, setBusy] = useState(false);
  const [warnings, setWarnings] = useState<string[]>([]);

  async function load(selectDraftId?: string | null) {
    const token = requireAccessToken();
    if (!token) return;
    setLoading(true);
    try {
      const client = createApiClient();
      const [accountList, draftList, outboxList] = await Promise.all([
        client.accounts(token),
        client.drafts(token),
        client.outbox(token),
      ]);
      setAccounts(accountList);
      setDrafts(draftList);
      setOutbox(outboxList);
      if (!accountId && accountList.length > 0) {
        const defaultAccount = accountList.find((item) => item.is_default_send) ?? accountList[0];
        setAccountId(defaultAccount.id);
      }
      const targetId =
        selectDraftId ??
        (typeof window !== "undefined"
          ? new URLSearchParams(window.location.search).get("draft")
          : null);
      if (targetId) {
        const target = draftList.find((item) => item.id === targetId);
        if (target) fillForm(target, accountList);
      }
    } catch (caught) {
      toast.error("加载失败", caught instanceof Error ? caught.message : t("loadFailed"));
    } finally {
      setLoading(false);
    }
  }

  function fillForm(draft: EmailDraft, accountList = accounts) {
    setSelectedId(draft.id);
    setAccountId(draft.account_id);
    setMode(draft.mode);
    setSourceMessageId(draft.source_message_id ?? "");
    setTo(draft.to_addresses.join(", "));
    setCc(draft.cc_addresses.join(", "));
    setBcc(draft.bcc_addresses.join(", "));
    setSubject(draft.subject);
    setBodyText(draft.body_text);
    setWarnings([]);
    if (!accountList.some((item) => item.id === draft.account_id)) {
      setAccountId(draft.account_id);
    }
  }

  function resetForm() {
    setSelectedId(null);
    setMode("new");
    setSourceMessageId("");
    setTo("");
    setCc("");
    setBcc("");
    setSubject("");
    setBodyText("");
    setGenerateWithAi(false);
    setWarnings([]);
    const defaultAccount = accounts.find((item) => item.is_default_send) ?? accounts[0];
    if (defaultAccount) setAccountId(defaultAccount.id);
  }

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function saveDraft() {
    const token = getAccessToken();
    if (!token) return;
    setBusy(true);
    try {
      const client = createApiClient();
      const payload: Record<string, unknown> = {
        account_id: accountId || undefined,
        mode,
        source_message_id: sourceMessageId || undefined,
        to: parseAddresses(to),
        cc: parseAddresses(cc),
        bcc: parseAddresses(bcc),
        subject,
        body_text: bodyText,
        generate_with_ai: selectedId ? false : generateWithAi,
      };
      const saved = selectedId
        ? await client.updateDraft(token, selectedId, payload)
        : await client.createDraft(token, payload);
      toast.success(selectedId ? "草稿已保存" : "草稿已创建");
      await load(saved.id);
    } catch (caught) {
      toast.error("保存失败", caught instanceof Error ? caught.message : t("loadFailed"));
    } finally {
      setBusy(false);
    }
  }

  async function submitDraft() {
    const token = getAccessToken();
    if (!token || !selectedId) return;
    const ok = await confirm({
      title: "确认发送这封邮件？",
      description: "提交后邮件将进入发送队列 Outbox，并按账号配置通过 SMTP 发送。",
      confirmLabel: "确认并发送",
    });
    if (!ok) return;
    setBusy(true);
    try {
      const client = createApiClient();
      const result = await client.submitDraft(token, selectedId, {
        confirm_warnings: true,
      });
      setWarnings(result.warnings);
      if (result.outbox.status === "sent") {
        toast.success("邮件已发送", "草稿已自动删除，发送记录保留在 Outbox。");
        resetForm();
        await load();
      } else {
        toast.info(
          `发送队列状态：${outboxStatusLabel(result.outbox.status)}`,
          result.outbox.last_error ?? undefined,
        );
        await load(selectedId);
      }
    } catch (caught) {
      toast.error("发送失败", caught instanceof Error ? caught.message : t("loadFailed"));
    } finally {
      setBusy(false);
    }
  }

  async function retry(outboxId: string) {
    const token = getAccessToken();
    if (!token) return;
    const retryDraftId = outbox.find((item) => item.id === outboxId)?.draft_id ?? null;
    setBusy(true);
    try {
      const item = await createApiClient().retryOutbox(token, outboxId);
      if (item.status === "sent") {
        toast.success("邮件已发送", "草稿已自动删除，发送记录保留在 Outbox。");
        if (selectedId !== null && selectedId === retryDraftId) {
          resetForm();
        }
        await load();
      } else {
        toast.info(
          `重试结果：${outboxStatusLabel(item.status)}`,
          item.last_error ?? undefined,
        );
        await load();
      }
    } catch (caught) {
      toast.error("重试失败", caught instanceof Error ? caught.message : t("loadFailed"));
    } finally {
      setBusy(false);
    }
  }

  async function removeDraft(draftId: string) {
    const token = getAccessToken();
    if (!token) return;
    const ok = await confirm({
      title: "删除这个草稿？",
      description: "草稿删除后无法恢复。",
      confirmLabel: "删除",
      danger: true,
    });
    if (!ok) return;
    try {
      await createApiClient().deleteDraft(token, draftId);
      if (selectedId === draftId) resetForm();
      toast.success("草稿已删除");
      await load();
    } catch (caught) {
      toast.error("删除失败", caught instanceof Error ? caught.message : t("loadFailed"));
    }
  }

  const selectedDraft = drafts.find((draft) => draft.id === selectedId) ?? null;

  return (
    <main className="page">
      <PageHeader
        icon="pen"
        title="草稿与发件"
        description="AI 生成的回复草稿与手动撰写的邮件都在这里编辑，发送前需要人工确认并进入 Outbox 队列。"
        actions={
          <Button variant="secondary" icon="plus" onClick={resetForm}>
            新建草稿
          </Button>
        }
      />

      {warnings.length > 0 ? (
        <div className="mb-4">
          <Callout tone="warning" title="发送前提醒">
            <ul>
              {warnings.map((warning) => (
                <li key={warning}>{warning}</li>
              ))}
            </ul>
          </Callout>
        </div>
      ) : null}

      <div className="split-layout">
        <Card>
          <div className="card-header">
            <h2 className="card-title">
              <Icon name="file-text" size={16} className="card-title-icon" />
              草稿列表
            </h2>
            <Badge>{drafts.length}</Badge>
          </div>
          {loading && drafts.length === 0 ? (
            <div className="card-body stack-sm">
              <Skeleton className="skeleton-line" style={{ width: "85%", height: 16 }} />
              <Skeleton className="skeleton-line" style={{ width: "60%" }} />
              <Skeleton className="skeleton-line" style={{ width: "75%", height: 16 }} />
              <Skeleton className="skeleton-line" style={{ width: "50%" }} />
            </div>
          ) : drafts.length === 0 ? (
            <EmptyState
              icon="pen"
              title="暂无草稿"
              description="点击右上角“新建草稿”，或在邮件线程页用 AI 生成回复草稿；发送成功的草稿会自动删除。"
            />
          ) : (
            <div className="draft-list">
              {drafts.map((draft) => (
                <div
                  key={draft.id}
                  className={cn("draft-item", selectedId === draft.id && "active")}
                >
                  <button
                    type="button"
                    onClick={() => fillForm(draft)}
                    style={{
                      background: "transparent",
                      border: 0,
                      padding: 0,
                      textAlign: "left",
                      cursor: "pointer",
                      display: "grid",
                      gap: 4,
                      width: "100%",
                      color: "inherit",
                    }}
                  >
                    <span className="draft-item-title">{draft.subject || "(无主题)"}</span>
                    <span className="draft-item-meta">
                      {draft.to_addresses.length > 0
                        ? draft.to_addresses.join(", ")
                        : "未填写收件人"}
                    </span>
                    <span className="draft-item-badges">
                      <Badge>{modeLabel(draft.mode)}</Badge>
                      <Badge tone={draftStatusTone(draft.status)}>
                        {draftStatusLabel(draft.status)}
                      </Badge>
                      {draft.generated_by_ai ? <Badge tone="primary">AI</Badge> : null}
                    </span>
                  </button>
                  {draft.status !== "sent" ? (
                    <button
                      type="button"
                      className="draft-item-delete"
                      onClick={() => void removeDraft(draft.id)}
                      aria-label="删除草稿"
                    >
                      <Icon name="trash" size={13} />
                    </button>
                  ) : null}
                </div>
              ))}
            </div>
          )}
        </Card>

        <Card>
          <div className="card-header">
            <h2 className="card-title">
              <Icon name={selectedId ? "pen" : "plus"} size={16} className="card-title-icon" />
              {selectedId ? "编辑草稿" : "新建草稿"}
            </h2>
            {selectedDraft ? (
              <Badge tone={draftStatusTone(selectedDraft.status)}>
                {draftStatusLabel(selectedDraft.status)}
              </Badge>
            ) : null}
          </div>
          <div className="card-body stack">
            <div className="form-grid">
              <Field label="发件账号" htmlFor="draft-account">
                <select
                  id="draft-account"
                  className="select"
                  value={accountId}
                  onChange={(event) => setAccountId(event.target.value)}
                >
                  {accounts.length === 0 ? <option value="">暂无可用账号</option> : null}
                  {accounts.map((account) => (
                    <option key={account.id} value={account.id}>
                      {account.email_address}
                      {account.is_default_send ? "（默认发件）" : ""}
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="模式" htmlFor="draft-mode">
                <select
                  id="draft-mode"
                  className="select"
                  value={mode}
                  onChange={(event) => setMode(event.target.value)}
                >
                  <option value="new">新邮件</option>
                  <option value="reply">回复</option>
                  <option value="reply_all">全部回复</option>
                  <option value="forward">转发</option>
                </select>
              </Field>
            </div>

            {mode !== "new" ? (
              <Field label="源邮件 ID" hint="从线程页生成回复时自动填入" htmlFor="draft-source">
                <input
                  id="draft-source"
                  className="input mono"
                  value={sourceMessageId}
                  onChange={(event) => setSourceMessageId(event.target.value)}
                />
              </Field>
            ) : null}

            <Field label="收件人" hint="多个地址用逗号或空格分隔" htmlFor="draft-to">
              <input
                id="draft-to"
                className="input"
                value={to}
                onChange={(event) => setTo(event.target.value)}
                placeholder="alice@example.com, bob@example.com"
              />
            </Field>

            <div className="form-grid">
              <Field label="抄送" optional htmlFor="draft-cc">
                <input
                  id="draft-cc"
                  className="input"
                  value={cc}
                  onChange={(event) => setCc(event.target.value)}
                />
              </Field>
              <Field label="密送" optional htmlFor="draft-bcc">
                <input
                  id="draft-bcc"
                  className="input"
                  value={bcc}
                  onChange={(event) => setBcc(event.target.value)}
                />
              </Field>
            </div>

            <Field label="主题" htmlFor="draft-subject">
              <input
                id="draft-subject"
                className="input"
                value={subject}
                onChange={(event) => setSubject(event.target.value)}
                placeholder="邮件主题"
              />
            </Field>

            <Field label="正文" htmlFor="draft-body">
              <textarea
                id="draft-body"
                className="textarea"
                value={bodyText}
                onChange={(event) => setBodyText(event.target.value)}
                rows={12}
                placeholder="在这里撰写邮件正文…"
              />
            </Field>

            {!selectedId ? (
              <label className="check-card">
                <input
                  type="checkbox"
                  checked={generateWithAi}
                  onChange={(event) => setGenerateWithAi(event.target.checked)}
                />
                <span className="check-card-body">
                  <span className="check-card-title">由 AI 生成草稿内容</span>
                  <span className="check-card-hint">
                    根据模式与上下文自动生成主题与正文，生成后仍可人工编辑。
                  </span>
                </span>
              </label>
            ) : null}

            <div className="form-actions">
              <Button
                icon={selectedId ? "check" : "plus"}
                loading={busy}
                onClick={() => void saveDraft()}
              >
                {selectedId ? "保存修改" : "创建草稿"}
              </Button>
              {selectedId ? (
                <Button
                  variant="success"
                  icon="send"
                  loading={busy}
                  onClick={() => void submitDraft()}
                >
                  确认并发送
                </Button>
              ) : null}
              {selectedId ? (
                <Button
                  variant="danger-soft"
                  icon="trash"
                  disabled={busy}
                  onClick={() => void removeDraft(selectedId)}
                >
                  删除草稿
                </Button>
              ) : null}
            </div>
            <p className="text-xs text-faint">
              发送必须由用户点击“确认并发送”，提交后进入 Outbox 队列；外部域名收件人会在发送前给出提醒。
              发送成功后草稿会被自动删除（不可恢复），发送记录保留在 Outbox；未发送草稿可手动删除。
            </p>
          </div>
        </Card>
      </div>

      <Card className="mt-5 list-card">
        <div className="card-header">
          <h2 className="card-title">
            <Icon name="send" size={16} className="card-title-icon" />
            发件队列 Outbox
          </h2>
          <Badge>{outbox.length}</Badge>
        </div>
        {outbox.length === 0 ? (
          <EmptyState
            icon="send"
            title="暂无发件记录"
            description="确认发送的邮件会出现在这里，支持失败重试与状态追踪。"
          />
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>状态</th>
                  <th>尝试次数</th>
                  <th>发送时间</th>
                  <th>错误信息</th>
                  <th style={{ textAlign: "right" }}>操作</th>
                </tr>
              </thead>
              <tbody>
                {outbox.map((item) => (
                  <tr key={item.id}>
                    <td>
                      <Badge tone={outboxStatusTone(item.status)} dot>
                        {outboxStatusLabel(item.status)}
                      </Badge>
                    </td>
                    <td>
                      {item.attempts} / {item.max_attempts}
                    </td>
                    <td>{formatDateTime(item.sent_at)}</td>
                    <td style={{ color: item.last_error ? "var(--danger)" : undefined }}>
                      {item.last_error || "—"}
                    </td>
                    <td style={{ textAlign: "right" }}>
                      {["failed", "queued"].includes(item.status) && item.draft_id ? (
                        <Button
                          size="sm"
                          variant="secondary"
                          icon="refresh"
                          loading={busy}
                          onClick={() => void retry(item.id)}
                        >
                          重试
                        </Button>
                      ) : (
                        <span className="text-faint">—</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </main>
  );
}
