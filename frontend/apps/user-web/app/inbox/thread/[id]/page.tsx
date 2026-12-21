"use client";

import { createApiClient, type EmailContact, type ThreadDetail } from "@harness/api-client";
import {
  Avatar,
  Badge,
  Button,
  Callout,
  Card,
  EmptyState,
  Field,
  Icon,
  Skeleton,
  formatBytes,
  formatDateTime,
  useConfirm,
  useToast,
} from "@harness/ui";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { ChatDialog } from "@/components/chat-dialog";
import { useI18n } from "@/lib/i18n";
import { getAccessToken, requireAccessToken } from "@/lib/session";

function triageTone(category?: string | null): "danger" | "info" | "warning" | "neutral" {
  if (category === "urgent") return "danger";
  if (category === "normal") return "info";
  if (category === "ignore") return "neutral";
  return "warning";
}

function triageLabel(category: string): string {
  if (category === "urgent") return "紧急";
  if (category === "normal") return "普通";
  if (category === "ignore") return "忽略";
  return category;
}

function extractionTone(status?: string | null): "success" | "warning" | "danger" | "neutral" {
  if (status === "extracted") return "success";
  if (status === "failed") return "danger";
  if (status === "pending" || status === "needs_ocr") return "warning";
  return "neutral";
}

function extractionLabel(status?: string | null): string {
  switch (status) {
    case "extracted":
      return "已提取";
    case "pending":
      return "待处理";
    case "needs_ocr":
      return "需 OCR";
    case "failed":
      return "提取失败";
    case "skipped":
      return "已跳过";
    default:
      return status || "未知";
  }
}

function ThreadSkeleton() {
  return (
    <div className="stack">
      <Card className="card-pad">
        <Skeleton className="skeleton-line" style={{ width: "30%", height: 24 }} />
        <Skeleton className="skeleton-line" style={{ width: "55%", marginTop: 12 }} />
      </Card>
      {[0, 1].map((index) => (
        <Card key={index} className="message-card">
          <div className="flex gap-3 items-center">
            <Skeleton style={{ width: 36, height: 36, borderRadius: 10 }} />
            <div className="grow stack-sm">
              <Skeleton className="skeleton-line" style={{ width: "35%" }} />
              <Skeleton className="skeleton-line" style={{ width: "20%" }} />
            </div>
          </div>
          <Skeleton className="skeleton-line" style={{ width: "95%", marginTop: 18 }} />
          <Skeleton className="skeleton-line" style={{ width: "85%", marginTop: 8 }} />
          <Skeleton className="skeleton-line" style={{ width: "60%", marginTop: 8 }} />
        </Card>
      ))}
    </div>
  );
}

export default function ThreadDetailPage() {
  const { t } = useI18n();
  const router = useRouter();
  const toast = useToast();
  const confirm = useConfirm();
  const params = useParams();
  const threadId = String(params?.id ?? "");
  const [detail, setDetail] = useState<ThreadDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [summaryBusy, setSummaryBusy] = useState(false);
  const [triageBusyId, setTriageBusyId] = useState<string | null>(null);
  const [draftBusyId, setDraftBusyId] = useState<string | null>(null);
  const [extractBusyId, setExtractBusyId] = useState<string | null>(null);
  const [attachmentBusyId, setAttachmentBusyId] = useState<string | null>(null);
  const [downloadBusyId, setDownloadBusyId] = useState<string | null>(null);
  const [deleteBusyId, setDeleteBusyId] = useState<string | null>(null);
  const [contacts, setContacts] = useState<EmailContact[]>([]);
  const [senderBusyId, setSenderBusyId] = useState<string | null>(null);
  const [isAdmin, setIsAdmin] = useState(false);
  const [feedbackMessageId, setFeedbackMessageId] = useState<string | null>(null);
  const [feedbackCategory, setFeedbackCategory] = useState<"urgent" | "normal" | "ignore">(
    "normal",
  );
  const [feedbackReason, setFeedbackReason] = useState("");
  const [feedbackNote, setFeedbackNote] = useState("");
  const [feedbackSaveExample, setFeedbackSaveExample] = useState(true);
  const [feedbackTeamScope, setFeedbackTeamScope] = useState(false);
  const [feedbackSaving, setFeedbackSaving] = useState(false);
  const [chatContext, setChatContext] = useState<{
    threadId?: string;
    messageId?: string;
  } | null>(null);

  const load = useCallback(async () => {
    const token = requireAccessToken();
    if (!token || !threadId) return;
    setLoading(true);
    try {
      const client = createApiClient();
      const data = await client.threadDetail(token, threadId);
      setDetail(data);
      setError("");
      if (data.messages.some((message) => !message.is_read)) {
        try {
          await client.markThreadRead(token, threadId);
          setDetail((current) =>
            current
              ? {
                  ...current,
                  messages: current.messages.map((message) => ({
                    ...message,
                    is_read: true,
                  })),
                }
              : current,
          );
          if (typeof window !== "undefined") {
            window.dispatchEvent(
              new CustomEvent("harness:thread-read", { detail: { threadId } }),
            );
          }
        } catch {
          // Keep the thread visible even if marking read fails transiently.
        }
      }
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : t("loadFailed"));
    } finally {
      setLoading(false);
    }
  }, [threadId, t]);

  useEffect(() => {
    void load();
    const token = getAccessToken();
    if (token) {
      createApiClient()
        .contacts(token)
        .then(setContacts)
        .catch(() => setContacts([]));
      createApiClient()
        .me(token)
        .then((me) => {
          const role = typeof me.role === "string" ? me.role : "";
          setIsAdmin(role === "admin" || role === "system_admin");
        })
        .catch(() => setIsAdmin(false));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [threadId]);

  function openFeedback(item: ThreadDetail["messages"][number]) {
    const category = item.triage_category;
    setFeedbackMessageId(item.id);
    setFeedbackCategory(
      category === "urgent" || category === "ignore" ? category : "normal",
    );
    setFeedbackReason(item.triage_reason || "");
    setFeedbackNote("");
    setFeedbackSaveExample(true);
    setFeedbackTeamScope(false);
  }

  async function submitFeedback(messageId: string) {
    const token = getAccessToken();
    if (!token) return;
    setFeedbackSaving(true);
    try {
      await createApiClient().submitTriageFeedback(token, messageId, {
        category: feedbackCategory,
        reason: feedbackReason.trim() || undefined,
        note: feedbackNote.trim() || undefined,
        save_as_example: feedbackSaveExample,
        scope: feedbackSaveExample && isAdmin && feedbackTeamScope ? "team" : "user",
      });
      toast.success(
        "分诊分类已更新",
        feedbackSaveExample ? "已保存为后续分诊的校准样本。" : undefined,
      );
      setFeedbackMessageId(null);
      await load();
    } catch (caught) {
      toast.error("保存校准失败", caught instanceof Error ? caught.message : t("loadFailed"));
    } finally {
      setFeedbackSaving(false);
    }
  }

  useEffect(() => {
    if (!detail) return;
    const messageId = new URLSearchParams(window.location.search).get("message");
    if (!messageId) return;
    const element = document.getElementById(`msg-${messageId}`);
    if (element) {
      element.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }, [detail]);

  async function summarize() {
    const token = getAccessToken();
    if (!token) return;
    setSummaryBusy(true);
    try {
      const result = await createApiClient().summarizeThread(token, threadId);
      if (detail) {
        setDetail({ ...detail, summary: result.summary, summary_updated_at: result.updated_at });
      }
      toast.success("线程摘要已生成", result.model ? `模型：${result.model}` : undefined);
    } catch (caught) {
      toast.error("生成摘要失败", caught instanceof Error ? caught.message : t("loadFailed"));
    } finally {
      setSummaryBusy(false);
    }
  }

  async function triage(messageId: string) {
    const token = getAccessToken();
    if (!token) return;
    setTriageBusyId(messageId);
    try {
      const result = await createApiClient().triage(token, messageId);
      toast.success("AI 分诊完成", `${triageLabel(result.category)}${result.reason ? ` · ${result.reason}` : ""}`);
      await load();
    } catch (caught) {
      toast.error("AI 分诊失败", caught instanceof Error ? caught.message : t("loadFailed"));
    } finally {
      setTriageBusyId(null);
    }
  }

  async function generateReply(messageId: string) {
    const token = getAccessToken();
    if (!token) return;
    setDraftBusyId(messageId);
    try {
      const draft = await createApiClient().createDraft(token, {
        mode: "reply",
        source_message_id: messageId,
        generate_with_ai: true,
      });
      toast.success("AI 回复草稿已生成", "请在草稿页确认后发送。");
      router.push(`/drafts?draft=${draft.id}`);
    } catch (caught) {
      toast.error("生成草稿失败", caught instanceof Error ? caught.message : t("loadFailed"));
    } finally {
      setDraftBusyId(null);
    }
  }

  async function extractFromMessage(messageId: string) {
    const token = getAccessToken();
    if (!token) return;
    setExtractBusyId(messageId);
    try {
      const result = await createApiClient().extractMessage(token, messageId);
      toast.success(
        "提取完成",
        `已提取 ${result.tasks.length} 个待办、${result.events.length} 个日程候选，请前往“待办与日程”确认。`,
      );
    } catch (caught) {
      toast.error("提取失败", caught instanceof Error ? caught.message : t("loadFailed"));
    } finally {
      setExtractBusyId(null);
    }
  }

  async function trashMessage(messageId: string) {
    const token = getAccessToken();
    if (!token) return;
    const ok = await confirm({
      title: "将邮件移入回收站？",
      description: "邮件会进入回收站，可在保留期内恢复；超过保留期或手动永久删除后将无法恢复。",
      confirmLabel: "移入回收站",
      danger: true,
    });
    if (!ok) return;
    setDeleteBusyId(messageId);
    try {
      await createApiClient().trashMessage(token, messageId);
      toast.success("邮件已移入回收站");
      await load();
    } catch (caught) {
      toast.error("移入回收站失败", caught instanceof Error ? caught.message : t("loadFailed"));
    } finally {
      setDeleteBusyId(null);
    }
  }

  async function toggleSenderContact(item: ThreadDetail["messages"][number]) {
    const token = getAccessToken();
    if (!token) return;
    const email = (item.from_address || "").trim().toLowerCase();
    if (!email) return;
    const existing = contacts.find(
      (contact) => contact.email_address.toLowerCase() === email,
    );
    setSenderBusyId(item.id);
    try {
      if (existing) {
        const ok = await confirm({
          title: `取消保存发件人“${existing.display_name || existing.email_address}”？`,
          description: "该联系人会从联系人列表中删除，历史邮件不受影响。",
          confirmLabel: "取消保存",
          danger: true,
        });
        if (!ok) return;
        await createApiClient().deleteContact(token, existing.id);
        setContacts((items) => items.filter((contact) => contact.id !== existing.id));
        toast.info("已取消保存发件人", existing.email_address);
      } else {
        const result = await createApiClient().saveSenderFromMessage(token, item.id);
        setContacts((items) => [
          ...items.filter(
            (contact) =>
              contact.id !== result.contact.id &&
              contact.email_address.toLowerCase() !== email,
          ),
          result.contact,
        ]);
        toast.success(
          result.created ? "已保存为联系人" : "发件人已在联系人中",
          result.contact.email_address,
        );
      }
    } catch (caught) {
      toast.error("更新联系人失败", caught instanceof Error ? caught.message : t("loadFailed"));
    } finally {
      setSenderBusyId(null);
    }
  }

  async function downloadAttachment(attachment: ThreadDetail["messages"][number]["attachments"][number]) {
    const token = getAccessToken();
    if (!token) return;
    setDownloadBusyId(attachment.id);
    try {
      const blob = await createApiClient().downloadAttachment(token, attachment.id);
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = attachment.filename || "attachment";
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
      toast.success("附件已开始下载", attachment.filename);
    } catch (caught) {
      toast.error("下载附件失败", caught instanceof Error ? caught.message : t("loadFailed"));
    } finally {
      setDownloadBusyId(null);
    }
  }

  async function extractAttachment(attachmentId: string) {
    const token = getAccessToken();
    if (!token) return;
    setAttachmentBusyId(attachmentId);
    try {
      const result = await createApiClient().extractAttachment(token, attachmentId);
      if (result.extraction_status === "extracted") {
        toast.success(`附件 ${result.filename} 已提取`);
      } else if (result.extraction_status === "failed") {
        toast.error(
          `附件 ${result.filename} 提取失败`,
          result.extraction_error ?? undefined,
        );
      } else {
        toast.info(
          `附件 ${result.filename}：${extractionLabel(result.extraction_status)}`,
          result.extraction_error ?? undefined,
        );
      }
      await load();
    } catch (caught) {
      toast.error("提取附件失败", caught instanceof Error ? caught.message : t("loadFailed"));
    } finally {
      setAttachmentBusyId(null);
    }
  }

  const lastMessage = detail && detail.messages.length > 0
    ? detail.messages[detail.messages.length - 1]
    : null;
  const contactByEmail = new Map(
    contacts.map((contact) => [contact.email_address.toLowerCase(), contact]),
  );

  return (
    <main className="page" style={{ maxWidth: 1080 }}>
      <div className="mb-4">
        <Link href="/inbox" className="btn btn-ghost btn-sm" style={{ textDecoration: "none" }}>
          <Icon name="arrow-left" size={15} />
          {t("backInbox")}
        </Link>
      </div>

      {loading && !detail ? <ThreadSkeleton /> : null}

      {!loading && !detail ? (
        <Card>
          <EmptyState
            icon="alert-circle"
            title="无法加载该邮件线程"
            description={error || "请稍后重试，或返回收件箱选择其他会话。"}
            action={
              <Button icon="refresh" onClick={() => void load()}>
                重试
              </Button>
            }
          />
        </Card>
      ) : null}

      {detail ? (
        <>
          <Card className="card-pad mb-4">
            <div className="flex justify-between gap-4 wrap items-start">
              <div className="grow">
                <div className="flex gap-2 wrap items-center mb-2">
                  <Badge tone="primary">{detail.account_email || "未知邮箱"}</Badge>
                  <Badge>{detail.messages.length} 封邮件</Badge>
                  <Badge>{formatDateTime(detail.last_message_at)}</Badge>
                </div>
                <h1 className="page-title" style={{ fontSize: 22 }}>
                  {detail.subject || "(无主题)"}
                </h1>
              </div>
              <div className="page-actions">
                <Button
                  variant="secondary"
                  icon="message-square"
                  onClick={() => setChatContext({ threadId })}
                >
                  开启对话
                </Button>
                <Button icon="sparkles" loading={summaryBusy} onClick={() => void summarize()}>
                  {summaryBusy ? t("summarizing") : t("summarize")}
                </Button>
                {lastMessage ? (
                  <>
                    <Button
                      variant="secondary"
                      icon="pen"
                      loading={draftBusyId === lastMessage.id}
                      onClick={() => void generateReply(lastMessage.id)}
                    >
                      AI 回复草稿
                    </Button>
                    <Button
                      variant="secondary"
                      icon="check-square"
                      loading={extractBusyId === lastMessage.id}
                      onClick={() => void extractFromMessage(lastMessage.id)}
                    >
                      提取待办与日程
                    </Button>
                  </>
                ) : null}
              </div>
            </div>

            {detail.summary ? (
              <div className="ai-panel mt-4">
                <div className="ai-panel-head">
                  <span className="ai-panel-badge">
                    <Icon name="sparkles" size={15} />
                    AI {t("summary")}
                  </span>
                  {detail.summary_updated_at ? (
                    <span className="text-xs text-faint" style={{ marginLeft: "auto" }}>
                      更新于 {formatDateTime(detail.summary_updated_at)}
                    </span>
                  ) : null}
                </div>
                <div className="ai-panel-body pre-wrap">{detail.summary}</div>
              </div>
            ) : null}
          </Card>

          <div className="stack-lg">
            {detail.messages.map((item) => {
              const senderEmail = (item.from_address || "").trim().toLowerCase();
              const savedContact = contactByEmail.get(senderEmail);
              const isOwnSender =
                Boolean(detail.account_email) &&
                senderEmail === (detail.account_email || "").toLowerCase();
              return (
              <Card key={item.id} id={`msg-${item.id}`} className="message-card">
                <div className="message-head">
                  <div className="message-sender">
                    <Avatar name={item.from_name || item.from_address} />
                    <div className="grow">
                      <div className="message-sender-name">
                        {item.from_name || item.from_address}{" "}
                        <span className="text-xs text-muted" style={{ fontWeight: 400 }}>
                          &lt;{item.from_address}&gt;
                        </span>
                      </div>
                      <div className="message-sender-meta flex gap-2 wrap items-center">
                        <span className="inline-flex items-center gap-1">
                          <Icon name="clock" size={12} />
                          {formatDateTime(item.sent_at)}
                        </span>
                        {item.to_addresses && item.to_addresses.length > 0 ? (
                          <span className="truncate" style={{ maxWidth: 420 }}>
                            收件人：{item.to_addresses.join(", ")}
                          </span>
                        ) : null}
                        {savedContact ? (
                          <Badge tone="info">联系人</Badge>
                        ) : null}
                      </div>
                    </div>
                  </div>
                  <div className="message-actions">
                    {!isOwnSender ? (
                      <Button
                        variant="ghost"
                        size="sm"
                        icon={savedContact ? "check" : "user"}
                        loading={senderBusyId === item.id}
                        onClick={() => void toggleSenderContact(item)}
                      >
                        {savedContact ? "已保存发件人" : "保存发件人"}
                      </Button>
                    ) : null}
                    <Button
                      variant="ghost"
                      size="sm"
                      icon="message-square"
                      onClick={() => setChatContext({ messageId: item.id })}
                    >
                      对话
                    </Button>
                    <Button
                      variant="ghost"
                      size="sm"
                      icon="sparkles"
                      loading={triageBusyId === item.id}
                      onClick={() => void triage(item.id)}
                    >
                      {t("triage")}
                    </Button>
                    <Button
                      variant="ghost"
                      size="sm"
                      icon="pen"
                      onClick={() => openFeedback(item)}
                    >
                      纠正分类
                    </Button>
                    <Button
                      variant="ghost"
                      size="sm"
                      icon="pen"
                      loading={draftBusyId === item.id}
                      onClick={() => void generateReply(item.id)}
                    >
                      回复草稿
                    </Button>
                    <Button
                      variant="ghost"
                      size="sm"
                      icon="check-square"
                      loading={extractBusyId === item.id}
                      onClick={() => void extractFromMessage(item.id)}
                    >
                      提取
                    </Button>
                    <Button
                      variant="ghost"
                      size="sm"
                      icon="trash"
                      loading={deleteBusyId === item.id}
                      onClick={() => void trashMessage(item.id)}
                      style={{ color: "var(--danger)" }}
                    >
                      移入回收站
                    </Button>
                  </div>
                </div>

                {item.triage_category ? (
                  <div className="mt-3">
                    <Callout
                      tone={
                        triageTone(item.triage_category) === "danger"
                          ? "danger"
                          : triageTone(item.triage_category) === "info"
                            ? "info"
                            : "neutral"
                      }
                      icon="zap"
                      title={`AI ${t("triage")} · ${triageLabel(item.triage_category)}${
                        item.triage_confidence !== null && item.triage_confidence !== undefined
                          ? `（置信度 ${item.triage_confidence}）`
                          : ""
                      }`}
                    >
                      {item.triage_reason}
                    </Callout>
                  </div>
                ) : null}

                {feedbackMessageId === item.id ? (
                  <div className="triage-feedback-form">
                    <div className="section-label">人工纠正分诊并保存校准</div>
                    <div className="form-grid">
                      <Field label="分类" htmlFor={`feedback-category-${item.id}`}>
                        <select
                          id={`feedback-category-${item.id}`}
                          className="select"
                          value={feedbackCategory}
                          onChange={(event) =>
                            setFeedbackCategory(
                              event.target.value as "urgent" | "normal" | "ignore",
                            )
                          }
                        >
                          <option value="urgent">紧急（urgent）</option>
                          <option value="normal">普通（normal）</option>
                          <option value="ignore">忽略（ignore）</option>
                        </select>
                      </Field>
                      <Field label="校准理由" htmlFor={`feedback-reason-${item.id}`}>
                        <input
                          id={`feedback-reason-${item.id}`}
                          className="input"
                          value={feedbackReason}
                          onChange={(event) => setFeedbackReason(event.target.value)}
                          placeholder="说明为什么这样判定，将写入分诊理由"
                        />
                      </Field>
                    </div>
                    <Field label="补充说明（可选）" htmlFor={`feedback-note-${item.id}`}>
                      <input
                        id={`feedback-note-${item.id}`}
                        className="input"
                        value={feedbackNote}
                        onChange={(event) => setFeedbackNote(event.target.value)}
                        placeholder="例如：发票类邮件默认 normal，不按 ignore 处理"
                      />
                    </Field>
                    <div className="flex gap-3 wrap items-center">
                      <label className="checkbox-row">
                        <input
                          type="checkbox"
                          checked={feedbackSaveExample}
                          onChange={(event) => setFeedbackSaveExample(event.target.checked)}
                        />
                        保存为校准样本，用于后续分诊
                      </label>
                      {feedbackSaveExample && isAdmin ? (
                        <label className="checkbox-row">
                          <input
                            type="checkbox"
                            checked={feedbackTeamScope}
                            onChange={(event) => setFeedbackTeamScope(event.target.checked)}
                          />
                          作为团队级校准样本
                        </label>
                      ) : null}
                    </div>
                    <div className="flex gap-2">
                      <Button
                        size="sm"
                        icon="check"
                        loading={feedbackSaving}
                        onClick={() => void submitFeedback(item.id)}
                      >
                        保存校准
                      </Button>
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => setFeedbackMessageId(null)}
                      >
                        取消
                      </Button>
                    </div>
                  </div>
                ) : null}

                <div className="message-body">{item.body_text || item.snippet}</div>

                {item.attachments.length > 0 ? (
                  <div className="attachments-block">
                    <div className="attachments-title">
                      <Icon name="paperclip" size={13} />
                      {t("attachments")} · {item.attachments.length}
                    </div>
                    {item.attachments.map((attachment) => (
                      <div key={attachment.id} className="attachment-row">
                        <div className="attachment-head">
                          <div className="attachment-name">
                            <Icon name="file-text" size={16} className="text-muted" />
                            <span className="truncate">{attachment.filename}</span>
                            <span className="attachment-meta">
                              {formatBytes(attachment.size_bytes)} · {attachment.mime_type}
                            </span>
                            <Badge tone={extractionTone(attachment.extraction_status)}>
                              {extractionLabel(attachment.extraction_status)}
                            </Badge>
                          </div>
                          <div className="flex gap-2 items-center">
                            <Button
                              variant="secondary"
                              size="sm"
                              icon="download"
                              loading={downloadBusyId === attachment.id}
                              onClick={() => void downloadAttachment(attachment)}
                            >
                              下载
                            </Button>
                            <Button
                              variant="secondary"
                              size="sm"
                              icon="upload"
                              loading={attachmentBusyId === attachment.id}
                              onClick={() => void extractAttachment(attachment.id)}
                            >
                              提取文本 / OCR
                            </Button>
                          </div>
                        </div>
                        {attachment.extraction_error ? (
                          <div className="field-error">{attachment.extraction_error}</div>
                        ) : null}
                        {attachment.extracted_text ? (
                          <details className="attachment-details">
                            <summary>
                              查看提取文本（{attachment.extracted_text.length} 字符
                              {attachment.page_count ? ` · ${attachment.page_count} 页` : ""}）
                            </summary>
                            <pre className="attachment-text">{attachment.extracted_text}</pre>
                          </details>
                        ) : null}
                      </div>
                    ))}
                  </div>
                ) : null}
              </Card>
              );
            })}
          </div>
        </>
      ) : null}

      <ChatDialog
        open={chatContext !== null}
        onClose={() => setChatContext(null)}
        initialThreadId={chatContext?.threadId ?? null}
        initialMessageId={chatContext?.messageId ?? null}
        initialTitle={detail?.subject || "邮件对话"}
      />
    </main>
  );
}
