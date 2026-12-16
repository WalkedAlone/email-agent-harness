"use client";

import {
  createApiClient,
  type EmailAccount,
  type EmailDraft,
  type OutboxItem,
} from "@harness/api-client";
import { Button } from "@harness/ui";
import { useEffect, useState } from "react";

import { useI18n } from "@/lib/i18n";
import { getAccessToken, requireAccessToken } from "@/lib/session";

function parseAddresses(value: string): string[] {
  return value
    .split(/[;,，\s]+/)
    .map((item) => item.trim())
    .filter(Boolean);
}

export default function DraftsPage() {
  const { t } = useI18n();
  const [accounts, setAccounts] = useState<EmailAccount[]>([]);
  const [drafts, setDrafts] = useState<EmailDraft[]>([]);
  const [outbox, setOutbox] = useState<OutboxItem[]>([]);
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
  const [message, setMessage] = useState("");
  const [warnings, setWarnings] = useState<string[]>([]);

  async function load(selectDraftId?: string | null) {
    const token = requireAccessToken();
    if (!token) return;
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
        const defaultAccount =
          accountList.find((item) => item.is_default_send) ?? accountList[0];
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
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("loadFailed"));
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
    setMessage("");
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
    setMessage("");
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
      setMessage(t("operationSuccess"));
      await load(saved.id);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("loadFailed"));
    } finally {
      setBusy(false);
    }
  }

  async function submitDraft() {
    const token = getAccessToken();
    if (!token || !selectedId) return;
    setBusy(true);
    setMessage("");
    try {
      const client = createApiClient();
      const result = await client.submitDraft(token, selectedId, {
        confirm_warnings: true,
      });
      setWarnings(result.warnings);
      setMessage(
        result.outbox.status === "sent"
          ? "邮件已发送。"
          : `发送队列状态：${result.outbox.status}${result.outbox.last_error ? `（${result.outbox.last_error}）` : ""}`,
      );
      await load(selectedId);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("loadFailed"));
    } finally {
      setBusy(false);
    }
  }

  async function retry(outboxId: string) {
    const token = getAccessToken();
    if (!token) return;
    setBusy(true);
    try {
      const item = await createApiClient().retryOutbox(token, outboxId);
      setMessage(`重试结果：${item.status}${item.last_error ? `（${item.last_error}）` : ""}`);
      await load(selectedId);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("loadFailed"));
    } finally {
      setBusy(false);
    }
  }

  async function removeDraft(draftId: string) {
    const token = getAccessToken();
    if (!token) return;
    if (!window.confirm("删除这个草稿？")) return;
    try {
      await createApiClient().deleteDraft(token, draftId);
      if (selectedId === draftId) resetForm();
      await load();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("loadFailed"));
    }
  }

  return (
    <main>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <h1>草稿与发件箱</h1>
        <Button className="secondary" onClick={resetForm}>
          新建草稿
        </Button>
      </div>
      {message ? <p style={{ padding: 12, background: "#eef4ff", borderRadius: 8 }}>{message}</p> : null}
      {warnings.length > 0 ? (
        <div className="harness-card" style={{ background: "#fff8e6" }}>
          <strong>发送前提醒</strong>
          <ul>
            {warnings.map((warning) => (
              <li key={warning}>{warning}</li>
            ))}
          </ul>
        </div>
      ) : null}
      <div style={{ display: "grid", gridTemplateColumns: "minmax(240px, 1fr) minmax(360px, 2fr)", gap: 16 }}>
        <div className="harness-card">
          <h2>草稿列表</h2>
          {drafts.length === 0 ? <p style={{ opacity: 0.7 }}>暂无草稿</p> : null}
          <div style={{ display: "grid", gap: 8 }}>
            {drafts.map((draft) => (
              <div
                key={draft.id}
                style={{
                  padding: 10,
                  borderRadius: 8,
                  border: "1px solid var(--border)",
                  background: selectedId === draft.id ? "#eef4ff" : "transparent",
                }}
              >
                <button
                  type="button"
                  onClick={() => fillForm(draft)}
                  style={{ border: 0, background: "transparent", textAlign: "left", cursor: "pointer", width: "100%" }}
                >
                  <strong>{draft.subject || "(无主题)"}</strong>
                  <div style={{ fontSize: 12, opacity: 0.7 }}>
                    {draft.mode} · {draft.status} · {draft.to_addresses.join(", ")}
                  </div>
                </button>
                {draft.status !== "sent" ? (
                  <button
                    type="button"
                    onClick={() => void removeDraft(draft.id)}
                    style={{ border: 0, background: "transparent", color: "#b42318", cursor: "pointer", fontSize: 12 }}
                  >
                    删除
                  </button>
                ) : null}
              </div>
            ))}
          </div>
        </div>

        <div className="harness-card" style={{ display: "grid", gap: 10 }}>
          <h2>{selectedId ? "编辑草稿" : "新建草稿"}</h2>
          <label>
            发件账号
            <select
              value={accountId}
              onChange={(event) => setAccountId(event.target.value)}
              style={{ display: "block", width: "100%", padding: 8, marginTop: 4 }}
            >
              {accounts.map((account) => (
                <option key={account.id} value={account.id}>
                  {account.email_address} {account.is_default_send ? "(默认发件)" : ""}
                </option>
              ))}
            </select>
          </label>
          <label>
            模式
            <select
              value={mode}
              onChange={(event) => setMode(event.target.value)}
              style={{ display: "block", width: "100%", padding: 8, marginTop: 4 }}
            >
              <option value="new">新邮件</option>
              <option value="reply">回复</option>
              <option value="reply_all">全部回复</option>
              <option value="forward">转发</option>
            </select>
          </label>
          {mode !== "new" ? (
            <label>
              源邮件 ID（从线程页生成时自动填入）
              <input
                value={sourceMessageId}
                onChange={(event) => setSourceMessageId(event.target.value)}
                style={{ display: "block", width: "100%", padding: 8, marginTop: 4 }}
              />
            </label>
          ) : null}
          <label>
            收件人（逗号分隔）
            <input
              value={to}
              onChange={(event) => setTo(event.target.value)}
              style={{ display: "block", width: "100%", padding: 8, marginTop: 4 }}
            />
          </label>
          <label>
            抄送（可选）
            <input
              value={cc}
              onChange={(event) => setCc(event.target.value)}
              style={{ display: "block", width: "100%", padding: 8, marginTop: 4 }}
            />
          </label>
          <label>
            密送（可选）
            <input
              value={bcc}
              onChange={(event) => setBcc(event.target.value)}
              style={{ display: "block", width: "100%", padding: 8, marginTop: 4 }}
            />
          </label>
          <label>
            主题
            <input
              value={subject}
              onChange={(event) => setSubject(event.target.value)}
              style={{ display: "block", width: "100%", padding: 8, marginTop: 4 }}
            />
          </label>
          <label>
            正文
            <textarea
              value={bodyText}
              onChange={(event) => setBodyText(event.target.value)}
              rows={10}
              style={{ display: "block", width: "100%", padding: 8, marginTop: 4 }}
            />
          </label>
          {!selectedId ? (
            <label style={{ display: "flex", gap: 8, alignItems: "center" }}>
              <input
                type="checkbox"
                checked={generateWithAi}
                onChange={(event) => setGenerateWithAi(event.target.checked)}
              />
              由 AI 生成草稿内容
            </label>
          ) : null}
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <Button onClick={() => void saveDraft()} disabled={busy}>
              {selectedId ? "保存修改" : "创建草稿"}
            </Button>
            {selectedId ? (
              <Button className="secondary" onClick={() => void submitDraft()} disabled={busy}>
                确认并发送
              </Button>
            ) : null}
          </div>
          <p style={{ fontSize: 12, opacity: 0.7 }}>
            发送必须由用户点击“确认并发送”，提交后进入 Outbox 队列；外部域名收件人会在发送前给出提醒。
          </p>
        </div>
      </div>

      <div className="harness-card" style={{ marginTop: 20 }}>
        <h2>发件队列 Outbox</h2>
        {outbox.length === 0 ? <p style={{ opacity: 0.7 }}>暂无发件记录</p> : null}
        <div style={{ display: "grid", gap: 8 }}>
          {outbox.map((item) => (
            <div key={item.id} style={{ display: "flex", justifyContent: "space-between", gap: 12, flexWrap: "wrap" }}>
              <div>
                <strong>{item.status}</strong> · 尝试 {item.attempts}/{item.max_attempts}
                {item.sent_at ? ` · 发送于 ${item.sent_at}` : ""}
                {item.last_error ? ` · 错误：${item.last_error}` : ""}
              </div>
              {["failed", "queued"].includes(item.status) ? (
                <Button className="secondary" onClick={() => void retry(item.id)} disabled={busy}>
                  重试
                </Button>
              ) : null}
            </div>
          ))}
        </div>
      </div>
    </main>
  );
}
