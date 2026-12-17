"use client";

import {
  createApiClient,
  type ChatConversation,
  type ChatConversationDetail,
  type ChatMemory,
  type ChatMessage,
} from "@harness/api-client";
import {
  Avatar,
  Badge,
  Button,
  Callout,
  Icon,
  cn,
  formatDateTime,
  useConfirm,
  useToast,
} from "@harness/ui";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { getAccessToken, requireAccessToken } from "@/lib/session";

export interface ChatReference {
  id: string;
  subject: string;
}

const MAX_REFERENCES = 10;

interface ChatDialogProps {
  open: boolean;
  onClose: () => void;
  initialConversationId?: string | null;
  initialReferences?: ChatReference[];
  initialThreadId?: string | null;
  initialMessageId?: string | null;
  initialTitle?: string;
  initialScope?: string;
  initialAccountIds?: string[];
}

function memoryKindLabel(kind: string): string {
  if (kind === "preference") return "偏好";
  if (kind === "instruction") return "指令";
  return "事实";
}

export function ChatDialog({
  open,
  onClose,
  initialConversationId = null,
  initialReferences = [],
  initialThreadId = null,
  initialMessageId = null,
  initialTitle = "",
  initialScope = "primary",
  initialAccountIds = [],
}: ChatDialogProps) {
  const toast = useToast();
  const confirm = useConfirm();
  const [conversations, setConversations] = useState<ChatConversation[]>([]);
  const [active, setActive] = useState<ChatConversationDetail | null>(null);
  const [memories, setMemories] = useState<ChatMemory[]>([]);
  const [loadingList, setLoadingList] = useState(false);
  const [loadingActive, setLoadingActive] = useState(false);
  const [sending, setSending] = useState(false);
  const [input, setInput] = useState("");
  const [saveToMemory, setSaveToMemory] = useState(false);
  const [references, setReferences] = useState<ChatReference[]>([]);
  const [sideTab, setSideTab] = useState<"conversations" | "memories">("conversations");
  const [memoryInput, setMemoryInput] = useState("");
  const [memoryKind, setMemoryKind] = useState("fact");
  const [memoryBusy, setMemoryBusy] = useState(false);
  const [error, setError] = useState("");
  const endRef = useRef<HTMLDivElement | null>(null);
  const isEmailContext = Boolean(initialThreadId || initialMessageId);
  const referenceKey = initialReferences.map((item) => item.id).join(",");

  useEffect(() => {
    if (!open) return;
    setError("");
    setInput("");
    setSaveToMemory(false);
    setSideTab("conversations");
    setReferences(initialReferences.slice(0, MAX_REFERENCES));
    setActive(null);
    const token = requireAccessToken();
    if (!token) return;
    const client = createApiClient();
    setLoadingList(true);
    Promise.all([client.chatConversations(token), client.chatMemories(token)])
      .then(([conversationList, memoryList]) => {
        setConversations(conversationList);
        setMemories(memoryList);
      })
      .catch((caught) => {
        setError(caught instanceof Error ? caught.message : "加载对话失败");
      })
      .finally(() => setLoadingList(false));
    if (initialConversationId) {
      setLoadingActive(true);
      client
        .chatConversation(token, initialConversationId)
        .then(setActive)
        .catch((caught) => {
          setError(caught instanceof Error ? caught.message : "加载对话失败");
        })
        .finally(() => setLoadingActive(false));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, initialConversationId, initialThreadId, initialMessageId, referenceKey]);

  useEffect(() => {
    if (!open) return;
    endRef.current?.scrollIntoView({ block: "end" });
  }, [open, active?.messages.length, sending]);

  async function refreshSidebar() {
    const token = getAccessToken();
    if (!token) return;
    const client = createApiClient();
    const [conversationList, memoryList] = await Promise.all([
      client.chatConversations(token),
      client.chatMemories(token),
    ]);
    setConversations(conversationList);
    setMemories(memoryList);
  }

  async function openConversation(conversationId: string) {
    const token = getAccessToken();
    if (!token) return;
    setLoadingActive(true);
    setError("");
    try {
      const detail = await createApiClient().chatConversation(token, conversationId);
      setActive(detail);
      setSideTab("conversations");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "加载对话失败");
    } finally {
      setLoadingActive(false);
    }
  }

  function newConversation() {
    setActive(null);
    setInput("");
    setError("");
    setSaveToMemory(false);
    setReferences(initialReferences.slice(0, MAX_REFERENCES));
    setSideTab("conversations");
  }

  async function removeConversation(conversation: ChatConversation) {
    const token = getAccessToken();
    if (!token) return;
    const ok = await confirm({
      title: `删除对话“${conversation.title}”？`,
      description: "对话中的短期记忆消息将被删除；长期记忆不受影响。",
      confirmLabel: "删除",
      danger: true,
    });
    if (!ok) return;
    try {
      await createApiClient().deleteChatConversation(token, conversation.id);
      if (active?.id === conversation.id) setActive(null);
      await refreshSidebar();
      toast.success("对话已删除");
    } catch (caught) {
      toast.error("删除失败", caught instanceof Error ? caught.message : undefined);
    }
  }

  async function submitMemory() {
    const token = getAccessToken();
    if (!token || !memoryInput.trim()) return;
    setMemoryBusy(true);
    try {
      await createApiClient().createChatMemory(token, {
        content: memoryInput.trim(),
        kind: memoryKind,
      });
      setMemoryInput("");
      await refreshSidebar();
      toast.success("已保存到长期记忆");
    } catch (caught) {
      toast.error("保存失败", caught instanceof Error ? caught.message : undefined);
    } finally {
      setMemoryBusy(false);
    }
  }

  async function deleteMemoryItem(memoryId: string) {
    const token = getAccessToken();
    if (!token) return;
    try {
      await createApiClient().deleteChatMemory(token, memoryId);
      await refreshSidebar();
      toast.success("长期记忆已删除");
    } catch (caught) {
      toast.error("删除失败", caught instanceof Error ? caught.message : undefined);
    }
  }

  async function memorizeMessage(message: ChatMessage) {
    const token = getAccessToken();
    if (!token) return;
    try {
      await createApiClient().createChatMemory(token, {
        content: message.content,
        kind: "fact",
        source_conversation_id: message.conversation_id,
      });
      await refreshSidebar();
      toast.success("已保存到长期记忆", "后续对话会自动参考这条记忆。");
    } catch (caught) {
      toast.error("保存失败", caught instanceof Error ? caught.message : undefined);
    }
  }

  async function handleSend() {
    const token = getAccessToken();
    const content = input.trim();
    if (!token || !content || sending) return;
    setSending(true);
    setError("");
    try {
      const client = createApiClient();
      let conversationId = active?.id ?? null;
      if (!conversationId) {
        const created = await client.createChatConversation(token, {
          title: initialTitle || undefined,
          kind: isEmailContext ? "email" : "search",
          scope: initialScope,
          account_ids: initialAccountIds,
          thread_id: initialThreadId || undefined,
          message_id: initialMessageId || undefined,
        });
        conversationId = created.id;
      }
      await client.sendChatMessage(token, conversationId, {
        content,
        reference_message_ids: references.map((item) => item.id),
        save_to_long_term_memory: saveToMemory,
        ...(isEmailContext
          ? {}
          : { scope: initialScope, account_ids: initialAccountIds }),
      });
      setInput("");
      setSaveToMemory(false);
      const [detail, conversationList, memoryList] = await Promise.all([
        client.chatConversation(token, conversationId),
        client.chatConversations(token),
        client.chatMemories(token),
      ]);
      setActive(detail);
      setConversations(conversationList);
      setMemories(memoryList);
    } catch (caught) {
      const detail = caught instanceof Error ? caught.message : "发送失败";
      setError(detail);
      toast.error("发送失败", detail);
    } finally {
      setSending(false);
    }
  }

  if (!open) return null;

  return (
    <div
      className="chat-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label="AI 对话与记忆"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <div className="chat-modal">
        <aside className="chat-sidebar">
          <div className="chat-sidebar-head">
            <div className="flex gap-2 items-center">
              <Icon name="message-square" size={17} />
              <strong>AI 对话</strong>
            </div>
            <Button size="sm" variant="secondary" icon="plus" onClick={newConversation}>
              新对话
            </Button>
          </div>
          <div className="chat-sidebar-tabs">
            <button
              type="button"
              className={cn("chat-side-tab", sideTab === "conversations" && "active")}
              onClick={() => setSideTab("conversations")}
            >
              会话 <span>{conversations.length}</span>
            </button>
            <button
              type="button"
              className={cn("chat-side-tab", sideTab === "memories" && "active")}
              onClick={() => setSideTab("memories")}
            >
              长期记忆 <span>{memories.length}</span>
            </button>
          </div>
          {sideTab === "conversations" ? (
            <div className="chat-conversation-list">
              {loadingList ? (
                <p className="text-sm text-muted">加载中…</p>
              ) : conversations.length === 0 ? (
                <p className="text-sm text-muted">暂无历史会话，输入问题即可开始。</p>
              ) : (
                conversations.map((conversation) => (
                  <div
                    key={conversation.id}
                    className={cn(
                      "chat-conversation-item",
                      active?.id === conversation.id && "active",
                    )}
                  >
                    <button
                      type="button"
                      className="chat-conversation-main"
                      onClick={() => void openConversation(conversation.id)}
                    >
                      <span className="chat-conversation-title">{conversation.title}</span>
                      <span className="chat-conversation-preview">
                        {conversation.last_message_preview ||
                          (conversation.kind === "email" ? "邮件上下文对话" : "新对话")}
                      </span>
                      <span className="chat-conversation-meta">
                        {formatDateTime(conversation.updated_at)} · {conversation.message_count} 条
                      </span>
                    </button>
                    <button
                      type="button"
                      className="chat-conversation-delete"
                      aria-label="删除对话"
                      onClick={() => void removeConversation(conversation)}
                    >
                      <Icon name="trash" size={13} />
                    </button>
                  </div>
                ))
              )}
            </div>
          ) : (
            <div className="chat-memory-panel">
              <p className="text-xs text-faint">
                长期记忆会跨会话保存，并自动注入后续提问；短期记忆是当前会话最近的消息。
              </p>
              <div className="chat-memory-form">
                <textarea
                  className="textarea"
                  rows={3}
                  value={memoryInput}
                  onChange={(event) => setMemoryInput(event.target.value)}
                  placeholder="例如：以后都用中文简洁回复；我负责华东区续约…"
                />
                <div className="flex gap-2 items-center">
                  <select
                    className="select select-sm"
                    value={memoryKind}
                    onChange={(event) => setMemoryKind(event.target.value)}
                    aria-label="记忆类型"
                  >
                    <option value="fact">事实</option>
                    <option value="preference">偏好</option>
                    <option value="instruction">指令</option>
                  </select>
                  <Button
                    size="sm"
                    icon="plus"
                    loading={memoryBusy}
                    disabled={!memoryInput.trim()}
                    onClick={() => void submitMemory()}
                  >
                    保存记忆
                  </Button>
                </div>
              </div>
              <div className="chat-memory-list">
                {memories.length === 0 ? (
                  <p className="text-sm text-muted">暂无长期记忆。</p>
                ) : (
                  memories.map((memory) => (
                    <div key={memory.id} className="chat-memory-item">
                      <div className="flex gap-2 items-center">
                        <Badge tone="neutral">{memoryKindLabel(memory.kind)}</Badge>
                        <span className="text-xs text-faint">
                          {formatDateTime(memory.updated_at)}
                        </span>
                        <span className="grow" />
                        <button
                          type="button"
                          className="chat-link-btn"
                          aria-label="删除长期记忆"
                          onClick={() => void deleteMemoryItem(memory.id)}
                        >
                          <Icon name="x" size={13} />
                        </button>
                      </div>
                      <div className="text-sm">{memory.content}</div>
                    </div>
                  ))
                )}
              </div>
            </div>
          )}
        </aside>

        <section className="chat-main">
          <header className="chat-main-head">
            <div className="chat-main-title">
              <div className="flex gap-2 items-center wrap">
                <h2>{active?.title || initialTitle || "新对话"}</h2>
                {active?.kind === "email" || (!active && isEmailContext) ? (
                  <Badge tone="info">邮件上下文</Badge>
                ) : null}
              </div>
              <div className="chat-memory-indicators">
                <span>
                  <Icon name="clock" size={12} />
                  短期记忆：本会话 {active?.messages.length ?? 0} 条消息
                </span>
                <span>
                  <Icon name="sparkles" size={12} />
                  长期记忆：{memories.length} 条已启用
                </span>
              </div>
            </div>
            <Button
              variant="ghost"
              size="sm"
              className="btn-icon"
              aria-label="关闭对话"
              onClick={onClose}
            >
              <Icon name="x" size={16} />
            </Button>
          </header>

          <div className="chat-messages">
            {loadingActive ? (
              <div className="loading-panel">
                <span className="spinner" />
                <span>正在加载对话…</span>
              </div>
            ) : !active || active.messages.length === 0 ? (
              <div className="chat-empty">
                <Icon name="sparkles" size={24} />
                <strong>{isEmailContext ? "针对当前邮件开始对话" : "开始新的邮件问答"}</strong>
                <p>
                  {isEmailContext
                    ? "AI 会读取当前邮件内容，并结合你的长期记忆回答；在下方继续追问即可。"
                    : references.length > 0
                      ? `已引用 ${references.length} 封邮件，输入问题即可开始问答（最多引用 ${MAX_REFERENCES} 封）。`
                      : "直接输入问题：AI 会自动检索相关邮件并给出带引用的回答，支持连续追问。"}
                </p>
              </div>
            ) : (
              active.messages.map((message) => {
                const isUser = message.role === "user";
                return (
                  <div
                    key={message.id}
                    className={cn("chat-message", isUser ? "user" : "assistant")}
                  >
                    <div className="chat-message-head">
                      {isUser ? (
                        <span>你</span>
                      ) : (
                        <>
                          <Avatar name="AI" size="sm" />
                          <span>AI 助手</span>
                          {message.model ? <Badge tone="neutral">{message.model}</Badge> : null}
                          {message.usage ? (
                            <span className="text-xs text-faint">
                              {message.usage.total_tokens.toLocaleString()} tokens
                            </span>
                          ) : null}
                        </>
                      )}
                      <span className="grow" />
                      <span className="text-xs text-faint">
                        {formatDateTime(message.created_at)}
                      </span>
                    </div>
                    <div className="chat-bubble pre-wrap">{message.content}</div>
                    {!isUser && message.citations.length > 0 ? (
                      <div className="chat-citations">
                        <span className="text-xs text-muted">
                          引用邮件 {message.citations.length}:
                        </span>
                        {message.citations.map((citation) =>
                          citation.thread_id ? (
                            <Link
                              key={citation.message_id}
                              href={`/inbox/thread/${citation.thread_id}?message=${citation.message_id}`}
                              className="chat-citation-item"
                              onClick={onClose}
                            >
                              <Icon name="file-text" size={12} />
                              <span className="truncate" style={{ maxWidth: 190 }}>
                                {citation.subject || "(无主题)"}
                              </span>
                            </Link>
                          ) : (
                            <span key={citation.message_id} className="chat-citation-item">
                              <Icon name="file-text" size={12} />
                              <span className="truncate" style={{ maxWidth: 190 }}>
                                {citation.subject || "(无主题)"}
                              </span>
                            </span>
                          ),
                        )}
                      </div>
                    ) : null}
                    {!isUser ? (
                      <div className="chat-message-actions">
                        <button
                          type="button"
                          className="chat-link-btn"
                          onClick={() => void memorizeMessage(message)}
                        >
                          <Icon name="sparkles" size={12} />
                          保存为长期记忆
                        </button>
                      </div>
                    ) : null}
                  </div>
                );
              })
            )}
            <div ref={endRef} />
          </div>

          {error ? (
            <div className="chat-error">
              <Callout tone="danger">{error}</Callout>
            </div>
          ) : null}

          <div className="chat-composer">
            {references.length > 0 ? (
              <div className="chat-references">
                <span className="text-xs text-muted">
                  引用邮件 {references.length}/{MAX_REFERENCES}:
                </span>
                {references.map((reference) => (
                  <span key={reference.id} className="chat-ref-chip">
                    <span className="truncate" style={{ maxWidth: 170 }}>
                      {reference.subject || "(无主题)"}
                    </span>
                    <button
                      type="button"
                      aria-label="移除引用邮件"
                      onClick={() =>
                        setReferences((items) =>
                          items.filter((item) => item.id !== reference.id),
                        )
                      }
                    >
                      <Icon name="x" size={12} />
                    </button>
                  </span>
                ))}
              </div>
            ) : (
              <div className="text-xs text-faint">
                {isEmailContext || active?.kind === "email"
                  ? "当前对话已绑定邮件上下文"
                  : "未手动引用邮件时，将自动检索相关邮件（最多 10 封）"}
              </div>
            )}
            <textarea
              className="textarea chat-input"
              rows={3}
              value={input}
              onChange={(event) => setInput(event.target.value)}
              placeholder={
                isEmailContext || active?.kind === "email"
                  ? "就当前邮件提问，Enter 发送，Shift+Enter 换行…"
                  : "输入问题或追问，Enter 发送，Shift+Enter 换行…"
              }
              onKeyDown={(event) => {
                if (
                  event.key === "Enter" &&
                  !event.shiftKey &&
                  !event.nativeEvent.isComposing
                ) {
                  event.preventDefault();
                  void handleSend();
                }
              }}
            />
            <div className="chat-composer-actions">
              <label className="checkbox-row">
                <input
                  type="checkbox"
                  checked={saveToMemory}
                  onChange={(event) => setSaveToMemory(event.target.checked)}
                />
                同时保存到长期记忆
              </label>
              <span className="grow" />
              <Button
                icon="send"
                loading={sending}
                disabled={!input.trim()}
                onClick={() => void handleSend()}
              >
                发送
              </Button>
            </div>
          </div>
        </section>
      </div>
    </div>
  );
}
