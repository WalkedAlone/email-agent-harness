"use client";

import { createApiClient, type ThreadDetail } from "@harness/api-client";
import { Button } from "@harness/ui";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { useI18n } from "@/lib/i18n";
import { getAccessToken, requireAccessToken } from "@/lib/session";

export default function ThreadDetailPage() {
  const { t } = useI18n();
  const router = useRouter();
  const params = useParams();
  const threadId = String(params?.id ?? "");
  const [detail, setDetail] = useState<ThreadDetail | null>(null);
  const [message, setMessage] = useState("");
  const [summaryBusy, setSummaryBusy] = useState(false);
  const [triageBusyId, setTriageBusyId] = useState<string | null>(null);
  const [draftBusyId, setDraftBusyId] = useState<string | null>(null);
  const [extractBusyId, setExtractBusyId] = useState<string | null>(null);
  const [attachmentBusyId, setAttachmentBusyId] = useState<string | null>(null);
  const [deleteBusyId, setDeleteBusyId] = useState<string | null>(null);

  const load = useCallback(async () => {
    const token = requireAccessToken();
    if (!token || !threadId) return;
    try {
      const data = await createApiClient().threadDetail(token, threadId);
      setDetail(data);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("loadFailed"));
    }
  }, [threadId, t]);

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [threadId]);

  async function summarize() {
    const token = getAccessToken();
    if (!token) return;
    setSummaryBusy(true);
    setMessage("");
    try {
      const result = await createApiClient().summarizeThread(token, threadId);
      if (detail) {
        setDetail({ ...detail, summary: result.summary, summary_updated_at: result.updated_at });
      }
      setMessage(t("operationSuccess"));
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("loadFailed"));
    } finally {
      setSummaryBusy(false);
    }
  }

  async function triage(messageId: string) {
    const token = getAccessToken();
    if (!token) return;
    setTriageBusyId(messageId);
    setMessage("");
    try {
      await createApiClient().triage(token, messageId);
      await load();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("loadFailed"));
    } finally {
      setTriageBusyId(null);
    }
  }

  async function generateReply(messageId: string) {
    const token = getAccessToken();
    if (!token) return;
    setDraftBusyId(messageId);
    setMessage("");
    try {
      const draft = await createApiClient().createDraft(token, {
        mode: "reply",
        source_message_id: messageId,
        generate_with_ai: true,
      });
      router.push(`/drafts?draft=${draft.id}`);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("loadFailed"));
    } finally {
      setDraftBusyId(null);
    }
  }

  async function extractFromMessage(messageId: string) {
    const token = getAccessToken();
    if (!token) return;
    setExtractBusyId(messageId);
    setMessage("");
    try {
      const result = await createApiClient().extractMessage(token, messageId);
      setMessage(
        `已提取 ${result.tasks.length} 个待办、${result.events.length} 个日程候选，请前往“待办与日程”确认。`,
      );
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("loadFailed"));
    } finally {
      setExtractBusyId(null);
    }
  }

  async function trashMessage(messageId: string) {
    const token = getAccessToken();
    if (!token) return;
    if (!window.confirm("将该邮件移入回收站？")) return;
    setDeleteBusyId(messageId);
    setMessage("");
    try {
      await createApiClient().trashMessage(token, messageId);
      setMessage("邮件已移入回收站。");
      await load();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("loadFailed"));
    } finally {
      setDeleteBusyId(null);
    }
  }

  async function extractAttachment(attachmentId: string) {
    const token = getAccessToken();
    if (!token) return;
    setAttachmentBusyId(attachmentId);
    setMessage("");
    try {
      const result = await createApiClient().extractAttachment(token, attachmentId);
      setMessage(
        `附件 ${result.filename}: ${result.extraction_status}${result.extraction_error ? `（${result.extraction_error}）` : ""}`,
      );
      await load();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("loadFailed"));
    } finally {
      setAttachmentBusyId(null);
    }
  }

  return (
    <main>
      <p>
        <Link href="/inbox">← {t("backInbox")}</Link>
      </p>
      {message ? (
        <p style={{ padding: 12, background: "#eef4ff", borderRadius: 8 }}>{message}</p>
      ) : null}
      {!detail ? (
        <p>{t("loadFailed")}...</p>
      ) : (
        <div style={{ display: "grid", gap: 16 }}>
          <div className="harness-card">
            <div style={{ display: "flex", justifyContent: "space-between", gap: 12, flexWrap: "wrap" }}>
              <div>
                <h1 style={{ marginTop: 0 }}>{detail.subject || "(no subject)"}</h1>
                <p style={{ opacity: 0.75, margin: 0 }}>
                  {detail.account_email} · {detail.messages.length} {t("messages")}
                </p>
              </div>
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                <Button onClick={summarize} disabled={summaryBusy}>
                  {summaryBusy ? t("summarizing") : t("summarize")}
                </Button>
                {detail.messages.length > 0 ? (
                  <>
                    <Button
                      className="secondary"
                      onClick={() =>
                        void generateReply(detail.messages[detail.messages.length - 1].id)
                      }
                      disabled={draftBusyId !== null}
                    >
                      {draftBusyId ? "生成草稿中..." : "AI 生成回复草稿"}
                    </Button>
                    <Button
                      className="secondary"
                      onClick={() =>
                        void extractFromMessage(detail.messages[detail.messages.length - 1].id)
                      }
                      disabled={extractBusyId !== null}
                    >
                      {extractBusyId ? "提取中..." : "提取待办与日程"}
                    </Button>
                  </>
                ) : null}
              </div>
            </div>
            {detail.summary ? (
              <div style={{ marginTop: 16, padding: 16, background: "#f5f7fb", borderRadius: 8 }}>
                <strong>{t("summary")}</strong>
                <p style={{ whiteSpace: "pre-wrap" }}>{detail.summary}</p>
              </div>
            ) : null}
          </div>

          {detail.messages.map((item) => (
            <div key={item.id} className="harness-card">
              <div style={{ display: "flex", justifyContent: "space-between", gap: 12, flexWrap: "wrap" }}>
                <div>
                  <strong>{item.from_name || item.from_address}</strong>{" "}
                  <span style={{ opacity: 0.7 }}>&lt;{item.from_address}&gt;</span>
                  <div style={{ fontSize: 13, opacity: 0.7 }}>
                    {item.sent_at} · {item.subject}
                  </div>
                </div>
                <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                  <Button
                    className="secondary"
                    onClick={() => triage(item.id)}
                    disabled={triageBusyId === item.id}
                  >
                    {triageBusyId === item.id ? t("triaging") : t("triage")}
                  </Button>
                  <Button
                    className="secondary"
                    onClick={() => void generateReply(item.id)}
                    disabled={draftBusyId === item.id}
                  >
                    生成回复草稿
                  </Button>
                  <Button
                    className="secondary"
                    onClick={() => void extractFromMessage(item.id)}
                    disabled={extractBusyId === item.id}
                  >
                    提取待办/日程
                  </Button>
                  <Button
                    className="secondary"
                    onClick={() => void trashMessage(item.id)}
                    disabled={deleteBusyId === item.id}
                  >
                    {deleteBusyId === item.id ? "删除中..." : "移入回收站"}
                  </Button>
                </div>
              </div>
              {item.triage_category ? (
                <p style={{ margin: "8px 0", fontSize: 13 }}>
                  <strong>AI {t("triage")}:</strong> {item.triage_category}
                  {item.triage_confidence !== null ? ` (${item.triage_confidence})` : ""} —{" "}
                  {item.triage_reason}
                </p>
              ) : null}
              <p style={{ whiteSpace: "pre-wrap", lineHeight: 1.7 }}>
                {item.body_text || item.snippet}
              </p>
              {item.attachments.length > 0 ? (
                <div style={{ fontSize: 13, display: "grid", gap: 6 }}>
                  <strong>{t("attachments")}:</strong>
                  {item.attachments.map((attachment) => (
                    <div
                      key={attachment.id}
                      style={{ padding: 8, border: "1px solid var(--border)", borderRadius: 6 }}
                    >
                      <div
                        style={{
                          display: "flex",
                          justifyContent: "space-between",
                          gap: 8,
                          flexWrap: "wrap",
                        }}
                      >
                        <span>
                          {attachment.filename} ({attachment.mime_type}, {attachment.size_bytes} B) ·{" "}
                          {attachment.extraction_status}
                        </span>
                        <Button
                          className="secondary"
                          onClick={() => void extractAttachment(attachment.id)}
                          disabled={attachmentBusyId === attachment.id}
                        >
                          {attachmentBusyId === attachment.id ? "提取中..." : "提取文本 / OCR"}
                        </Button>
                      </div>
                      {attachment.extraction_error ? (
                        <div style={{ fontSize: 12, color: "#b42318" }}>
                          {attachment.extraction_error}
                        </div>
                      ) : null}
                      {attachment.extracted_text ? (
                        <pre
                          style={{
                            whiteSpace: "pre-wrap",
                            fontSize: 12,
                            maxHeight: 160,
                            overflow: "auto",
                            marginBottom: 0,
                          }}
                        >
                          {attachment.extracted_text}
                        </pre>
                      ) : null}
                    </div>
                  ))}
                </div>
              ) : null}
            </div>
          ))}
        </div>
      )}
    </main>
  );
}
