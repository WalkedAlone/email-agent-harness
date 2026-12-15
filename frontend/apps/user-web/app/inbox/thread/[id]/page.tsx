"use client";

import { createApiClient, type ThreadDetail } from "@harness/api-client";
import { Button } from "@harness/ui";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { useI18n } from "@/lib/i18n";
import { getAccessToken, requireAccessToken } from "@/lib/session";

export default function ThreadDetailPage() {
  const { t } = useI18n();
  const params = useParams();
  const threadId = String(params?.id ?? "");
  const [detail, setDetail] = useState<ThreadDetail | null>(null);
  const [message, setMessage] = useState("");
  const [summaryBusy, setSummaryBusy] = useState(false);
  const [triageBusyId, setTriageBusyId] = useState<string | null>(null);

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
      if (detail) setDetail({ ...detail, summary: result.summary, summary_updated_at: result.updated_at });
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

  return (
    <main>
      <p>
        <Link href="/inbox">← {t("backInbox")}</Link>
      </p>
      {message ? <p style={{ padding: 12, background: "#eef4ff", borderRadius: 8 }}>{message}</p> : null}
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
              <Button onClick={summarize} disabled={summaryBusy}>
                {summaryBusy ? t("summarizing") : t("summarize")}
              </Button>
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
                <Button
                  className="secondary"
                  onClick={() => triage(item.id)}
                  disabled={triageBusyId === item.id}
                >
                  {triageBusyId === item.id ? t("triaging") : t("triage")}
                </Button>
              </div>
              {item.triage_category ? (
                <p style={{ margin: "8px 0", fontSize: 13 }}>
                  <strong>AI {t("triage")}:</strong> {item.triage_category}
                  {item.triage_confidence !== null ? ` (${item.triage_confidence})` : ""} — {item.triage_reason}
                </p>
              ) : null}
              <p style={{ whiteSpace: "pre-wrap", lineHeight: 1.7 }}>{item.body_text || item.snippet}</p>
              {item.attachments.length > 0 ? (
                <div style={{ fontSize: 13 }}>
                  <strong>{t("attachments")}:</strong>{" "}
                  {item.attachments.map((attachment) => `${attachment.filename} (${attachment.mime_type}, ${attachment.size_bytes} B)`).join(", ")}
                </div>
              ) : null}
            </div>
          ))}
        </div>
      )}
    </main>
  );
}
