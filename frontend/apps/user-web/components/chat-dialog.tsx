"use client";

import {
  createApiClient,
  type ChatContextUsage,
  type ChatConversation,
  type ChatConversationDetail,
  type ChatFile,
  type ChatFileReference,
  type ChatMemory,
  type ChatMessage,
  type SearchHistoryItem,
} from "@harness/api-client";
import {
  Avatar,
  Badge,
  Button,
  Callout,
  Icon,
  cn,
  formatBytes,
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

interface ReferenceCandidate {
  message_id: string;
  subject: string;
  from_address: string;
  account_email?: string | null;
  sent_at: string | null;
  snippet: string;
}

const MAX_REFERENCES = 10;
const MAX_REFERENCE_FILES = 10;

function filesFromConversation(detail: ChatConversationDetail): ChatFileReference[] {
  const source = [...detail.messages]
    .reverse()
    .find((message) => (message.referenced_files?.length ?? 0) > 0);
  if (!source) return [];
  const seen = new Set<string>();
  const result: ChatFileReference[] = [];
  for (const file of source.referenced_files) {
    if (seen.has(file.id)) continue;
    seen.add(file.id);
    result.push(file);
    if (result.length >= MAX_REFERENCE_FILES) break;
  }
  return result;
}

function fileExtractionLabel(status: string): string {
  switch (status) {
    case "extracted":
      return "已提取文本";
    case "needs_ocr":
      return "需 OCR";
    case "empty":
      return "未识别到文本";
    case "failed":
      return "提取失败";
    case "unsupported":
      return "不支持读取";
    default:
      return status || "待处理";
  }
}

function referencesFromConversation(detail: ChatConversationDetail): ChatReference[] {
  if (detail.kind === "email") return [];
  const source = [...detail.messages]
    .reverse()
    .find((message) => (message.referenced_messages?.length ?? 0) > 0);
  if (!source) return [];
  const seen = new Set<string>();
  const result: ChatReference[] = [];
  for (const citation of source.referenced_messages) {
    if (seen.has(citation.message_id)) continue;
    seen.add(citation.message_id);
    result.push({ id: citation.message_id, subject: citation.subject });
    if (result.length >= MAX_REFERENCES) break;
  }
  return result;
}

interface ChatDialogProps {
  open: boolean;
  onClose: () => void;
  initialConversationId?: string | null;
  onConversationChange?: (conversationId: string | null) => void;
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

function memoryScopeLabel(scope: string): string {
  if (scope === "search") return "搜索问答";
  if (scope === "email") return "邮件对话";
  return "全局";
}

export function ChatDialog({
  open,
  onClose,
  initialConversationId = null,
  onConversationChange,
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
  const [conversationQuery, setConversationQuery] = useState("");
  const [active, setActive] = useState<ChatConversationDetail | null>(null);
  const [memories, setMemories] = useState<ChatMemory[]>([]);
  const [memorySearch, setMemorySearch] = useState("");
  const [memoryCreateScope, setMemoryCreateScope] = useState("global");
  const [editingMemoryId, setEditingMemoryId] = useState<string | null>(null);
  const [editMemoryContent, setEditMemoryContent] = useState("");
  const [editMemoryKind, setEditMemoryKind] = useState("fact");
  const [editMemoryScope, setEditMemoryScope] = useState("global");
  const [memoryUpdateBusy, setMemoryUpdateBusy] = useState(false);
  const [loadingList, setLoadingList] = useState(false);
  const [loadingActive, setLoadingActive] = useState(false);
  const [sending, setSending] = useState(false);
  const [input, setInput] = useState("");
  const [saveToMemory, setSaveToMemory] = useState(false);
  const [references, setReferences] = useState<ChatReference[]>([]);
  const [fileReferences, setFileReferences] = useState<ChatFileReference[]>([]);
  const [contextUsage, setContextUsage] = useState<ChatContextUsage | null>(null);
  const [filePickerOpen, setFilePickerOpen] = useState(false);
  const [fileQuery, setFileQuery] = useState("");
  const [fileLibrary, setFileLibrary] = useState<ChatFile[]>([]);
  const [filePickerBusy, setFilePickerBusy] = useState(false);
  const [fileUploadBusy, setFileUploadBusy] = useState(false);
  const [fileError, setFileError] = useState("");
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [pickerOpen, setPickerOpen] = useState(false);
  const [pickerQuery, setPickerQuery] = useState("");
  const [pickerResults, setPickerResults] = useState<ReferenceCandidate[]>([]);
  const [pickerSelected, setPickerSelected] = useState<string[]>([]);
  const [pickerBusy, setPickerBusy] = useState(false);
  const [pickerError, setPickerError] = useState("");
  const [sideTab, setSideTab] = useState<"conversations" | "memories">("conversations");
  const [recentSearches, setRecentSearches] = useState<SearchHistoryItem[]>([]);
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
    setFileReferences([]);
    setContextUsage(null);
    setPickerOpen(false);
    setPickerQuery("");
    setPickerResults([]);
    setPickerSelected([]);
    setPickerError("");
    setFilePickerOpen(false);
    setFileQuery("");
    setFileLibrary([]);
    setFileError("");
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
    client
      .searchHistory(token, { limit: 6 })
      .then(setRecentSearches)
      .catch(() => setRecentSearches([]));
    if (initialConversationId) {
      setLoadingActive(true);
      client
        .chatConversation(token, initialConversationId)
        .then((detail) => {
          setActive(detail);
          setReferences(referencesFromConversation(detail));
          setFileReferences(filesFromConversation(detail));
        })
        .catch((caught) => {
          setError(caught instanceof Error ? caught.message : "加载对话失败");
        })
        .finally(() => setLoadingActive(false));
    }
    // Only restore conversation state when the dialog opens/context changes;
    // parent echoes of the active conversation id must not reset the composer.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, initialThreadId, initialMessageId, referenceKey]);

  useEffect(() => {
    if (!open) return;
    endRef.current?.scrollIntoView({ block: "end" });
  }, [open, active?.messages.length, sending]);

  useEffect(() => {
    if (!open) return;
    const token = getAccessToken();
    if (!token) return;
    const timer = window.setTimeout(() => {
      createApiClient()
        .chatConversations(token, conversationQuery.trim() || undefined)
        .then(setConversations)
        .catch(() => {
          // Keep the existing list if search fails transiently.
        });
    }, 300);
    return () => window.clearTimeout(timer);
  }, [conversationQuery, open]);

  async function refreshSidebar() {
    const token = getAccessToken();
    if (!token) return;
    const client = createApiClient();
    const [conversationList, memoryList] = await Promise.all([
      client.chatConversations(token, conversationQuery.trim() || undefined),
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
      onConversationChange?.(detail.id);
      setReferences(referencesFromConversation(detail));
      setFileReferences(filesFromConversation(detail));
      setContextUsage(null);
      setPickerOpen(false);
      setFilePickerOpen(false);
      setSideTab("conversations");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "加载对话失败");
    } finally {
      setLoadingActive(false);
    }
  }

  function newConversation() {
    setActive(null);
    onConversationChange?.(null);
    setInput("");
    setError("");
    setSaveToMemory(false);
    setReferences(initialReferences.slice(0, MAX_REFERENCES));
    setFileReferences([]);
    setContextUsage(null);
    setPickerOpen(false);
    setPickerQuery("");
    setPickerResults([]);
    setPickerSelected([]);
    setPickerError("");
    setFilePickerOpen(false);
    setFileQuery("");
    setFileLibrary([]);
    setFileError("");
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
      if (active?.id === conversation.id) {
        setActive(null);
        onConversationChange?.(null);
      }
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
        enabled: true,
        scope: memoryCreateScope,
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

  async function updateMemoryItem(
    memory: ChatMemory,
    body: { content?: string; kind?: string; enabled?: boolean; scope?: string },
    successMessage?: string,
  ) {
    const token = getAccessToken();
    if (!token) return;
    setMemoryUpdateBusy(true);
    try {
      const updated = await createApiClient().updateChatMemory(token, memory.id, body);
      setMemories((items) => items.map((item) => (item.id === memory.id ? updated : item)));
      if (successMessage) toast.success(successMessage);
    } catch (caught) {
      toast.error("更新长期记忆失败", caught instanceof Error ? caught.message : undefined);
    } finally {
      setMemoryUpdateBusy(false);
    }
  }

  function startEditMemory(memory: ChatMemory) {
    setEditingMemoryId(memory.id);
    setEditMemoryContent(memory.content);
    setEditMemoryKind(memory.kind);
    setEditMemoryScope(memory.scope || "global");
  }

  async function saveMemoryEdit(memory: ChatMemory) {
    if (!editMemoryContent.trim()) return;
    await updateMemoryItem(
      memory,
      {
        content: editMemoryContent.trim(),
        kind: editMemoryKind,
        scope: editMemoryScope,
      },
      "长期记忆已更新",
    );
    setEditingMemoryId(null);
  }

  async function exportActiveConversation(format: "markdown" | "json" = "markdown") {
    const token = getAccessToken();
    if (!token || !active) return;
    try {
      const content = await createApiClient().exportChatConversation(token, active.id, format);
      const blob = new Blob([content], {
        type: format === "json" ? "application/json;charset=utf-8" : "text/markdown;charset=utf-8",
      });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `conversation-${active.id.slice(0, 8)}.${format === "json" ? "json" : "md"}`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
      toast.success("对话已导出");
    } catch (caught) {
      toast.error("导出对话失败", caught instanceof Error ? caught.message : undefined);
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

  function addFileReference(file: ChatFile | ChatFileReference) {
    setFileReferences((current) => {
      if (current.some((item) => item.id === file.id)) return current;
      if (current.length >= MAX_REFERENCE_FILES) {
        toast.warning(`最多引用 ${MAX_REFERENCE_FILES} 个文件`, "请先移除部分已引用文件。");
        return current;
      }
      return [
        ...current,
        {
          id: file.id,
          filename: file.filename,
          mime_type: file.mime_type,
          size_bytes: file.size_bytes,
          source: file.source,
          extraction_status: file.extraction_status,
          page_count: file.page_count,
          text_chars: file.text_chars,
        },
      ];
    });
  }

  async function loadFileLibrary(queryText = fileQuery) {
    const token = getAccessToken();
    if (!token) return;
    setFilePickerBusy(true);
    setFileError("");
    try {
      const list = await createApiClient().chatFiles(token, queryText.trim() || undefined);
      setFileLibrary(list);
    } catch (caught) {
      setFileError(caught instanceof Error ? caught.message : "加载本地文件失败");
    } finally {
      setFilePickerBusy(false);
    }
  }

  function toggleFileReferencePicker() {
    if (filePickerOpen) {
      setFilePickerOpen(false);
      return;
    }
    setFilePickerOpen(true);
    setPickerOpen(false);
    setFileError("");
    void loadFileLibrary(fileQuery);
  }

  async function uploadChatFiles(files: FileList | null) {
    if (!files || files.length === 0) return;
    const token = getAccessToken();
    if (!token) return;
    setFileUploadBusy(true);
    setFileError("");
    let uploadedCount = 0;
    try {
      const client = createApiClient();
      for (const file of Array.from(files)) {
        try {
          const stored = await client.uploadChatFile(token, file);
          uploadedCount += 1;
          setFileLibrary((items) => [stored, ...items.filter((item) => item.id !== stored.id)]);
          addFileReference(stored);
        } catch (caught) {
          const detail = caught instanceof Error ? caught.message : "上传失败";
          setFileError(`文件 ${file.name} 上传失败：${detail}`);
          toast.error(`文件 ${file.name} 上传失败`, detail);
        }
      }
      if (uploadedCount > 0) {
        toast.success(`已上传 ${uploadedCount} 个文件`, "已保存到本地文件库并自动加入引用。");
        await loadFileLibrary(fileQuery);
      }
    } finally {
      setFileUploadBusy(false);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  }

  async function deleteLibraryFile(file: ChatFile) {
    const token = getAccessToken();
    if (!token) return;
    const ok = await confirm({
      title: `删除本地文件“${file.filename}”？`,
      description: "删除后需重新上传才能引用。",
      confirmLabel: "删除",
      danger: true,
    });
    if (!ok) return;
    try {
      await createApiClient().deleteChatFile(token, file.id);
      setFileLibrary((items) => items.filter((item) => item.id !== file.id));
      setFileReferences((items) => items.filter((item) => item.id !== file.id));
      toast.success("本地文件已删除", file.filename);
    } catch (caught) {
      toast.error("删除文件失败", caught instanceof Error ? caught.message : undefined);
    }
  }

  function addReferenceCandidate(candidate: ReferenceCandidate) {
    setReferences((current) => {
      if (current.some((item) => item.id === candidate.message_id)) return current;
      if (current.length >= MAX_REFERENCES) {
        toast.warning(`最多引用 ${MAX_REFERENCES} 封邮件`, "请先移除部分已引用邮件。");
        return current;
      }
      return [
        ...current,
        { id: candidate.message_id, subject: candidate.subject || "(无主题)" },
      ];
    });
  }

  function togglePickerSelection(messageId: string) {
    setPickerSelected((current) =>
      current.includes(messageId)
        ? current.filter((item) => item !== messageId)
        : [...current, messageId],
    );
  }

  function addSelectedReferences() {
    const selected = pickerResults.filter((item) => pickerSelected.includes(item.message_id));
    if (selected.length === 0) return;
    setReferences((current) => {
      const next = [...current];
      let skipped = 0;
      for (const item of selected) {
        if (next.some((reference) => reference.id === item.message_id)) continue;
        if (next.length >= MAX_REFERENCES) {
          skipped += 1;
          continue;
        }
        next.push({ id: item.message_id, subject: item.subject || "(无主题)" });
      }
      if (skipped > 0) {
        toast.warning(`最多引用 ${MAX_REFERENCES} 封邮件`, `已跳过 ${skipped} 封超出上限的邮件。`);
      }
      return next;
    });
    setPickerSelected([]);
  }

  async function loadReferenceCandidates(queryText: string) {
    const token = getAccessToken();
    if (!token) return;
    setPickerBusy(true);
    setPickerError("");
    setPickerSelected([]);
    try {
      const client = createApiClient();
      const queryValue = queryText.trim();
      if (!queryValue) {
        const list = await client.messages(token, { limit: 30 });
        setPickerResults(
          list.map((item) => ({
            message_id: item.id,
            subject: item.subject,
            from_address: item.from_address,
            account_email: item.account_email,
            sent_at: item.sent_at,
            snippet: item.snippet,
          })),
        );
        return;
      }
      const scope = active?.scope || initialScope || "all";
      const accountIds =
        active?.account_ids && active.account_ids.length > 0
          ? active.account_ids
          : initialAccountIds;
      const effectiveScope =
        scope === "selected" && accountIds.length > 0 ? "selected" : "all";
      const response = await client.search(token, {
        query: queryValue,
        scope: effectiveScope,
        account_ids: effectiveScope === "selected" ? accountIds : [],
        limit: 20,
      });
      setPickerResults(
        response.results.map((item) => ({
          message_id: item.message_id,
          subject: item.subject,
          from_address: item.from_address,
          account_email: item.account_email,
          sent_at: item.sent_at,
          snippet: item.snippet,
        })),
      );
    } catch (caught) {
      setPickerError(caught instanceof Error ? caught.message : "搜索邮件失败");
    } finally {
      setPickerBusy(false);
    }
  }

  function toggleReferencePicker() {
    if (pickerOpen) {
      setPickerOpen(false);
      return;
    }
    setPickerOpen(true);
    setFilePickerOpen(false);
    setPickerError("");
    if (!pickerQuery.trim()) {
      void loadReferenceCandidates("");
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
      const isEmailConversation =
        (active?.kind ?? (isEmailContext ? "email" : "search")) === "email";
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
        onConversationChange?.(created.id);
      }
      const conversationScope = active?.scope || initialScope;
      const conversationAccountIds =
        active?.account_ids && active.account_ids.length > 0
          ? active.account_ids
          : initialAccountIds;
      const sent = await client.sendChatMessage(token, conversationId, {
        content,
        reference_message_ids: references.map((item) => item.id),
        reference_file_ids: fileReferences.map((item) => item.id),
        save_to_long_term_memory: saveToMemory,
        ...(isEmailConversation
          ? {}
          : { scope: conversationScope, account_ids: conversationAccountIds }),
      });
      setContextUsage(sent.context_usage ?? null);
      // References stay exactly as selected by the user; never auto-replace them.
      setInput("");
      setSaveToMemory(false);
      const [detail, conversationList, memoryList] = await Promise.all([
        client.chatConversation(token, conversationId),
        client.chatConversations(token, conversationQuery.trim() || undefined),
        client.chatMemories(token),
      ]);
      setActive(detail);
      onConversationChange?.(detail.id);
      setConversations(conversationList);
      setMemories(memoryList);
      client
        .searchHistory(token, { limit: 6 })
        .then(setRecentSearches)
        .catch(() => undefined);
    } catch (caught) {
      const detail = caught instanceof Error ? caught.message : "发送失败";
      setError(detail);
      toast.error("发送失败", detail);
    } finally {
      setSending(false);
    }
  }

  const filteredMemories = memories.filter((memory) => {
    const query = memorySearch.trim().toLowerCase();
    if (!query) return true;
    return (
      memory.content.toLowerCase().includes(query) ||
      memory.scope.toLowerCase().includes(query) ||
      memory.kind.toLowerCase().includes(query)
    );
  });
  const enabledMemoryCount = memories.filter((memory) => memory.enabled).length;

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
            <>
              <div className="chat-conversation-search">
                <Icon name="search" size={13} />
                <input
                  className="input input-sm"
                  value={conversationQuery}
                  onChange={(event) => setConversationQuery(event.target.value)}
                  placeholder="搜索历史会话内容或标题…"
                  aria-label="搜索历史会话"
                />
              </div>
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
            </>
          ) : (
            <div className="chat-memory-panel">
              <p className="text-xs text-faint">
                长期记忆会跨会话保存并自动注入后续提问；可按“全局 / 搜索问答 / 邮件对话”场景启用，会话历史会按 1M token 上下文预算自动纳入。
              </p>
              <div className="chat-memory-search">
                <Icon name="search" size={13} />
                <input
                  className="input input-sm"
                  value={memorySearch}
                  onChange={(event) => setMemorySearch(event.target.value)}
                  placeholder="搜索长期记忆…"
                  aria-label="搜索长期记忆"
                />
              </div>
              <div className="chat-memory-form">
                <textarea
                  className="textarea"
                  rows={3}
                  value={memoryInput}
                  onChange={(event) => setMemoryInput(event.target.value)}
                  placeholder="例如：以后都用中文简洁回复；我负责华东区续约…"
                />
                <div className="flex gap-2 items-center wrap">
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
                  <select
                    className="select select-sm"
                    value={memoryCreateScope}
                    onChange={(event) => setMemoryCreateScope(event.target.value)}
                    aria-label="记忆场景"
                  >
                    <option value="global">全局</option>
                    <option value="search">搜索问答</option>
                    <option value="email">邮件对话</option>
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
                {filteredMemories.length === 0 ? (
                  <p className="text-sm text-muted">
                    {memories.length === 0 ? "暂无长期记忆。" : "没有匹配的长期记忆。"}
                  </p>
                ) : (
                  filteredMemories.map((memory) => (
                    <div
                      key={memory.id}
                      className={cn("chat-memory-item", !memory.enabled && "disabled")}
                    >
                      <div className="flex gap-2 items-center wrap">
                        <Badge tone="neutral">{memoryKindLabel(memory.kind)}</Badge>
                        <Badge tone={memory.scope === "global" ? "neutral" : "info"}>
                          {memoryScopeLabel(memory.scope)}
                        </Badge>
                        <label className="checkbox-row text-xs">
                          <input
                            type="checkbox"
                            checked={memory.enabled}
                            onChange={() =>
                              void updateMemoryItem(memory, {
                                enabled: !memory.enabled,
                              })
                            }
                          />
                          启用
                        </label>
                        <span className="grow" />
                        <select
                          className="select select-sm"
                          value={memory.scope || "global"}
                          onChange={(event) =>
                            void updateMemoryItem(memory, { scope: event.target.value })
                          }
                          aria-label="调整记忆场景"
                        >
                          <option value="global">全局</option>
                          <option value="search">搜索问答</option>
                          <option value="email">邮件对话</option>
                        </select>
                        <button
                          type="button"
                          className="chat-link-btn"
                          aria-label="编辑长期记忆"
                          onClick={() => startEditMemory(memory)}
                        >
                          <Icon name="pen" size={13} />
                        </button>
                        <button
                          type="button"
                          className="chat-link-btn"
                          aria-label="删除长期记忆"
                          onClick={() => void deleteMemoryItem(memory.id)}
                        >
                          <Icon name="x" size={13} />
                        </button>
                      </div>
                      {editingMemoryId === memory.id ? (
                        <div className="chat-memory-edit">
                          <textarea
                            className="textarea"
                            rows={3}
                            value={editMemoryContent}
                            onChange={(event) => setEditMemoryContent(event.target.value)}
                          />
                          <div className="flex gap-2 items-center wrap">
                            <select
                              className="select select-sm"
                              value={editMemoryKind}
                              onChange={(event) => setEditMemoryKind(event.target.value)}
                              aria-label="编辑记忆类型"
                            >
                              <option value="fact">事实</option>
                              <option value="preference">偏好</option>
                              <option value="instruction">指令</option>
                            </select>
                            <select
                              className="select select-sm"
                              value={editMemoryScope}
                              onChange={(event) => setEditMemoryScope(event.target.value)}
                              aria-label="编辑记忆场景"
                            >
                              <option value="global">全局</option>
                              <option value="search">搜索问答</option>
                              <option value="email">邮件对话</option>
                            </select>
                            <Button
                              size="sm"
                              icon="check"
                              loading={memoryUpdateBusy}
                              disabled={!editMemoryContent.trim()}
                              onClick={() => void saveMemoryEdit(memory)}
                            >
                              保存
                            </Button>
                            <Button
                              size="sm"
                              variant="ghost"
                              onClick={() => setEditingMemoryId(null)}
                            >
                              取消
                            </Button>
                          </div>
                        </div>
                      ) : (
                        <div className="text-sm">{memory.content}</div>
                      )}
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
                <span title="上下文预算包含系统提示、工具定义、长期记忆、用户引用、工具结果、压缩摘要与会话历史">
                  <Icon name="database" size={12} />
                  上下文窗口{" "}
                  {contextUsage
                    ? `${contextUsage.estimated_input_tokens.toLocaleString()} / ${contextUsage.window_tokens.toLocaleString()}`
                    : "1,000,000"}{" "}
                  tokens
                </span>
                <span>
                  <Icon name="clock" size={12} />
                  历史消息{" "}
                  {contextUsage
                    ? `${contextUsage.history_messages_included}/${contextUsage.history_messages_total}`
                    : active?.messages.length ?? 0}{" "}
                  条
                </span>
                {contextUsage?.history_compressed ? (
                  <span title={`已压缩较早的 ${contextUsage.compressed_messages ?? 0} 条历史消息`}>
                    <Icon name="layers" size={12} />
                    已压缩 {contextUsage.compressed_messages ?? 0} 条
                  </span>
                ) : null}
                {contextUsage && (contextUsage.tool_schema_tokens ?? 0) > 0 ? (
                  <span title="工具定义与工具结果上下文">
                    <Icon name="zap" size={12} />
                    工具 {contextUsage.tool_schema_tokens ?? 0} tokens
                  </span>
                ) : null}
                <span>
                  <Icon name="sparkles" size={12} />
                  长期记忆：{enabledMemoryCount} 条已启用
                </span>
                {contextUsage && (contextUsage.referenced_file_count ?? 0) > 0 ? (
                  <span>
                    <Icon name="paperclip" size={12} />
                    引用文件：{contextUsage.referenced_file_count} 个 ·{" "}
                    {contextUsage.file_context_tokens ?? 0} tokens
                  </span>
                ) : null}
              </div>
            </div>
            <div className="flex gap-1 items-center">
              {active ? (
                <Button
                  variant="ghost"
                  size="sm"
                  icon="download"
                  onClick={() => void exportActiveConversation("markdown")}
                >
                  导出
                </Button>
              ) : null}
              <Button
                variant="ghost"
                size="sm"
                className="btn-icon"
                aria-label="关闭对话"
                onClick={onClose}
              >
                <Icon name="x" size={16} />
              </Button>
            </div>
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
                    ? "AI 会读取当前邮件内容与手动添加的引用邮件，并结合长期记忆和完整历史回答；在下方继续追问即可。"
                    : references.length > 0 || fileReferences.length > 0
                      ? `已手动引用 ${references.length} 封邮件、${fileReferences.length} 个文件，输入问题即可开始问答。`
                      : "直接输入问题：AI 会识别意图并按需调用检索工具作为内部依据；引用邮件与文件由你手动添加，系统不会自动把邮件或文件加入引用列表。"}
                </p>
                {recentSearches.length > 0 ? (
                  <div className="chat-empty-history">
                    <span className="text-xs text-faint">最近搜索</span>
                    <div className="flex gap-2 wrap justify-center">
                      {recentSearches.map((item) => (
                        <button
                          key={item.id}
                          type="button"
                          className="chip chip-outline"
                          onClick={() => setInput(item.query)}
                        >
                          <Icon name="clock" size={12} />
                          <span className="truncate" style={{ maxWidth: 220 }}>
                            {item.query}
                          </span>
                        </button>
                      ))}
                    </div>
                  </div>
                ) : null}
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
                    {!isUser && (message.tool_calls?.length ?? 0) > 0 ? (
                      <div className="chat-tool-calls">
                        {message.tool_calls?.map((tool, index) => (
                          <span
                            key={`${tool.name}-${index}`}
                            className={cn(
                              "chat-tool-chip",
                              tool.status !== "ok" && "error",
                            )}
                            title={JSON.stringify(tool.arguments ?? {})}
                          >
                            <Icon name="zap" size={12} />
                            {tool.label || tool.name}
                            {tool.summary ? ` · ${tool.summary}` : ""}
                          </span>
                        ))}
                      </div>
                    ) : null}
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
                    {(message.referenced_files?.length ?? 0) > 0 ? (
                      <div className="chat-citations">
                        <span className="text-xs text-muted">
                          引用文件 {message.referenced_files.length}:
                        </span>
                        {message.referenced_files.map((file) => (
                          <span key={file.id} className="chat-citation-item">
                            <Icon name="paperclip" size={12} />
                            <span className="truncate" style={{ maxWidth: 190 }}>
                              {file.filename}
                            </span>
                          </span>
                        ))}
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
            <div className="chat-ref-head">
              <span className="text-xs text-muted">
                引用邮件 {references.length}/{MAX_REFERENCES} · 引用文件{" "}
                {fileReferences.length}/{MAX_REFERENCE_FILES}
              </span>
              <div className="flex gap-2 items-center wrap">
                <button
                  type="button"
                  className="chat-link-btn"
                  onClick={toggleReferencePicker}
                >
                  <Icon name={pickerOpen ? "x" : "plus"} size={12} />
                  {pickerOpen ? "收起邮件选择器" : "手动添加邮件"}
                </button>
                <button
                  type="button"
                  className="chat-link-btn"
                  onClick={toggleFileReferencePicker}
                >
                  <Icon name={filePickerOpen ? "x" : "paperclip"} size={12} />
                  {filePickerOpen ? "收起文件选择器" : "添加本地文件"}
                </button>
              </div>
            </div>
            {references.length > 0 || fileReferences.length > 0 ? (
              <div className="chat-references">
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
                {fileReferences.map((file) => (
                  <span key={`file-${file.id}`} className="chat-ref-chip">
                    <Icon name="paperclip" size={12} />
                    <span className="truncate" style={{ maxWidth: 170 }}>
                      {file.filename}
                    </span>
                    <button
                      type="button"
                      aria-label="移除引用文件"
                      onClick={() =>
                        setFileReferences((items) =>
                          items.filter((item) => item.id !== file.id),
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
                  ? "当前对话已绑定邮件上下文，也可手动添加邮件或本地文件作为引用"
                  : "引用邮件与文件由你手动选择，系统不会自动引用；未引用时 AI 可按需调用检索工具作为内部依据"}
              </div>
            )}
            {pickerOpen ? (
              <div className="chat-ref-picker">
                <div className="chat-ref-picker-search">
                  <input
                    className="input input-sm grow"
                    value={pickerQuery}
                    onChange={(event) => setPickerQuery(event.target.value)}
                    onKeyDown={(event) => {
                      if (event.key === "Enter") {
                        event.preventDefault();
                        void loadReferenceCandidates(pickerQuery);
                      }
                    }}
                    placeholder="搜索主题、发件人或正文关键词；留空查看最近邮件"
                  />
                  <Button
                    size="sm"
                    variant="secondary"
                    icon="search"
                    loading={pickerBusy}
                    onClick={() => void loadReferenceCandidates(pickerQuery)}
                  >
                    搜索
                  </Button>
                </div>
                {pickerError ? <div className="field-error">{pickerError}</div> : null}
                <div className="chat-ref-results">
                  {pickerBusy ? (
                    <p className="text-xs text-muted">正在搜索邮件…</p>
                  ) : pickerResults.length === 0 ? (
                    <p className="text-xs text-muted">没有找到可引用的邮件。</p>
                  ) : (
                    pickerResults.map((item) => {
                      const added = references.some(
                        (reference) => reference.id === item.message_id,
                      );
                      return (
                        <div key={item.message_id} className="chat-ref-result">
                          <input
                            type="checkbox"
                            checked={pickerSelected.includes(item.message_id)}
                            disabled={added}
                            onChange={() => togglePickerSelection(item.message_id)}
                            aria-label={`选择引用邮件 ${item.subject || "(无主题)"}`}
                          />
                          <div className="grow">
                            <div className="chat-ref-result-title">
                              {item.subject || "(无主题)"}
                            </div>
                            <div className="chat-ref-result-meta">
                              {item.from_address}
                              {item.account_email ? ` · ${item.account_email}` : ""}
                              {item.sent_at ? ` · ${formatDateTime(item.sent_at)}` : ""}
                            </div>
                            <div className="chat-ref-result-snippet">{item.snippet}</div>
                          </div>
                          <Button
                            size="sm"
                            variant={added ? "ghost" : "secondary"}
                            disabled={added}
                            onClick={() => addReferenceCandidate(item)}
                          >
                            {added ? "已引用" : "引用"}
                          </Button>
                        </div>
                      );
                    })
                  )}
                </div>
                {pickerResults.length > 0 ? (
                  <div className="chat-ref-picker-foot">
                    <span className="text-xs text-muted">已勾选 {pickerSelected.length} 封</span>
                    <span className="grow" />
                    <Button
                      size="sm"
                      icon="plus"
                      disabled={pickerSelected.length === 0}
                      onClick={addSelectedReferences}
                    >
                      批量引用所选
                    </Button>
                  </div>
                ) : null}
              </div>
            ) : null}
            {filePickerOpen ? (
              <div className="chat-ref-picker">
                <div className="chat-ref-picker-search">
                  <input
                    className="input input-sm grow"
                    value={fileQuery}
                    onChange={(event) => setFileQuery(event.target.value)}
                    onKeyDown={(event) => {
                      if (event.key === "Enter") {
                        event.preventDefault();
                        void loadFileLibrary(fileQuery);
                      }
                    }}
                    placeholder="搜索已保存的本地文件…"
                  />
                  <Button
                    size="sm"
                    variant="secondary"
                    icon="search"
                    loading={filePickerBusy}
                    onClick={() => void loadFileLibrary(fileQuery)}
                  >
                    搜索
                  </Button>
                  <input
                    ref={fileInputRef}
                    type="file"
                    multiple
                    style={{ display: "none" }}
                    onChange={(event) => void uploadChatFiles(event.target.files)}
                  />
                  <Button
                    size="sm"
                    icon="upload"
                    loading={fileUploadBusy}
                    onClick={() => fileInputRef.current?.click()}
                  >
                    从电脑上传
                  </Button>
                </div>
                <p className="text-xs text-faint" style={{ margin: 0 }}>
                  可引用下方已保存的本地文件，也可从本机电脑上传 PDF、Word、Excel、PPT、TXT、CSV、图片（OCR）等文件；上传后自动保存并加入引用，单个文件不超过 25MB。
                </p>
                {fileError ? <div className="field-error">{fileError}</div> : null}
                <div className="chat-ref-results">
                  {filePickerBusy ? (
                    <p className="text-xs text-muted">正在加载本地文件…</p>
                  ) : fileLibrary.length === 0 ? (
                    <p className="text-xs text-muted">
                      暂无本地文件，点击“从电脑上传”添加。
                    </p>
                  ) : (
                    fileLibrary.map((file) => {
                      const added = fileReferences.some((item) => item.id === file.id);
                      return (
                        <div key={file.id} className="chat-ref-result">
                          <div className="grow">
                            <div className="chat-ref-result-title">{file.filename}</div>
                            <div className="chat-ref-result-meta">
                              {formatBytes(file.size_bytes)} · {file.mime_type} ·{" "}
                              {fileExtractionLabel(file.extraction_status)}
                              {file.text_chars > 0 ? ` · ${file.text_chars} 字符` : ""}
                            </div>
                            {file.extraction_error ? (
                              <div className="chat-ref-result-snippet">
                                {file.extraction_error}
                              </div>
                            ) : null}
                          </div>
                          <Button
                            size="sm"
                            variant={added ? "ghost" : "secondary"}
                            disabled={added}
                            onClick={() => addFileReference(file)}
                          >
                            {added ? "已引用" : "引用"}
                          </Button>
                          <Button
                            size="sm"
                            variant="danger-soft"
                            icon="trash"
                            aria-label={`删除本地文件 ${file.filename}`}
                            onClick={() => void deleteLibraryFile(file)}
                          />
                        </div>
                      );
                    })
                  )}
                </div>
              </div>
            ) : null}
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
