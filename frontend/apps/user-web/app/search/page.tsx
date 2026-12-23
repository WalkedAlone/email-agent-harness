"use client";

import {
  createApiClient,
  type AskResponse,
  type EmailAccount,
  type SearchHistoryItem,
  type SearchResultItem,
} from "@harness/api-client";
import {
  Avatar,
  Badge,
  Button,
  Callout,
  Card,
  EmptyState,
  Icon,
  PageHeader,
  cn,
  formatDateTime,
  useToast,
} from "@harness/ui";
import Link from "next/link";
import { useEffect, useState } from "react";

import { ChatDialog, type ChatReference } from "@/components/chat-dialog";
import { useI18n } from "@/lib/i18n";
import { getAccessToken, requireAccessToken } from "@/lib/session";

const SEARCH_WORKSPACE_KEY = "harness_search_workspace_v1";

type SearchMode = "search" | "qa";

interface StoredSearchWorkspace {
  mode?: SearchMode;
  query?: string;
  qaQuestion?: string;
  scope?: string;
  selectedIds?: string[];
  results?: SearchResultItem[];
  answer?: AskResponse | null;
  searched?: boolean;
  references?: ChatReference[];
  chatOpen?: boolean;
  chatConversationId?: string | null;
}

function historyKindLabel(kind: string): string {
  if (kind === "qa") return "AI 问答";
  if (kind === "chat") return "对话";
  return "搜索";
}

export default function SearchPage() {
  const { t } = useI18n();
  const toast = useToast();
  const [mode, setMode] = useState<SearchMode>("search");
  const [query, setQuery] = useState("");
  const [qaQuestion, setQaQuestion] = useState("");
  const [scope, setScope] = useState("primary");
  const [accounts, setAccounts] = useState<EmailAccount[]>([]);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [results, setResults] = useState<SearchResultItem[]>([]);
  const [answer, setAnswer] = useState<AskResponse | null>(null);
  const [error, setError] = useState("");
  const [searched, setSearched] = useState(false);
  const [searchBusy, setSearchBusy] = useState(false);
  const [askBusy, setAskBusy] = useState(false);
  const [chatOpen, setChatOpen] = useState(false);
  const [chatConversationId, setChatConversationId] = useState<string | null>(null);
  const [references, setReferences] = useState<ChatReference[]>([]);
  const [history, setHistory] = useState<SearchHistoryItem[]>([]);
  const [hydrated, setHydrated] = useState(false);

  async function refreshHistory(token = getAccessToken()) {
    if (!token) return;
    try {
      const items = await createApiClient().searchHistory(token, { limit: 8 });
      setHistory(items);
    } catch {
      // Keep any locally known history if the endpoint is unavailable.
    }
  }

  useEffect(() => {
    const token = requireAccessToken();
    if (!token) return;
    let stored: StoredSearchWorkspace | null = null;
    try {
      const raw = window.sessionStorage.getItem(SEARCH_WORKSPACE_KEY);
      if (raw) stored = JSON.parse(raw) as StoredSearchWorkspace;
    } catch {
      stored = null;
    }
    if (stored) {
      setMode(stored.mode === "qa" ? "qa" : "search");
      setQuery(stored.query ?? "");
      setQaQuestion(stored.qaQuestion ?? "");
      setScope(stored.scope ?? "primary");
      setSelectedIds(Array.isArray(stored.selectedIds) ? stored.selectedIds : []);
      setResults(Array.isArray(stored.results) ? stored.results : []);
      setAnswer(stored.answer ?? null);
      setSearched(Boolean(stored.searched));
      setReferences(Array.isArray(stored.references) ? stored.references : []);
      setChatOpen(Boolean(stored.chatOpen));
      setChatConversationId(stored.chatConversationId ?? null);
    }
    setHydrated(true);
    createApiClient()
      .accounts(token)
      .then(setAccounts)
      .catch((caught) => {
        setError(caught instanceof Error ? caught.message : t("loadFailed"));
      });
    void refreshHistory(token);
    const initialQuery = new URLSearchParams(window.location.search).get("q")?.trim();
    if (initialQuery && stored?.query !== initialQuery) {
      setMode("search");
      setQuery(initialQuery);
      void runSearch(initialQuery, stored?.scope ?? "primary", stored?.selectedIds ?? []);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!hydrated) return;
    try {
      const snapshot: StoredSearchWorkspace = {
        mode,
        query,
        qaQuestion,
        scope,
        selectedIds,
        results,
        answer,
        searched,
        references,
        chatOpen,
        chatConversationId,
      };
      window.sessionStorage.setItem(SEARCH_WORKSPACE_KEY, JSON.stringify(snapshot));
    } catch {
      // Ignore storage failures (private mode/quota).
    }
  }, [
    hydrated,
    mode,
    query,
    qaQuestion,
    scope,
    selectedIds,
    results,
    answer,
    searched,
    references,
    chatOpen,
    chatConversationId,
  ]);

  async function runSearch(
    queryText = query,
    scopeValue = scope,
    selected = selectedIds,
  ) {
    const token = getAccessToken();
    if (!token || !queryText.trim()) return;
    setSearchBusy(true);
    setError("");
    setSearched(true);
    try {
      const response = await createApiClient().search(token, {
        query: queryText.trim(),
        scope: scopeValue,
        account_ids: scopeValue === "selected" ? selected : [],
        limit: 20,
      });
      setResults(response.results);
      setReferences((items) =>
        items.filter((reference) =>
          response.results.some((item) => item.message_id === reference.id),
        ),
      );
      if (response.results.length === 0) {
        setResults([]);
      }
      void refreshHistory(token);
    } catch (caught) {
      const detail = caught instanceof Error ? caught.message : t("loadFailed");
      setError(detail);
      toast.error("搜索失败", detail);
    } finally {
      setSearchBusy(false);
    }
  }

  async function doAsk(questionText = qaQuestion) {
    const token = getAccessToken();
    if (!token || !questionText.trim()) return;
    setAskBusy(true);
    setError("");
    try {
      const response = await createApiClient().ask(token, {
        question: questionText.trim(),
        scope,
        account_ids: scope === "selected" ? selectedIds : [],
        limit: 6,
      });
      setAnswer(response);
      void refreshHistory(token);
    } catch (caught) {
      const detail = caught instanceof Error ? caught.message : t("loadFailed");
      setError(detail);
      toast.error("AI 问答失败", detail);
    } finally {
      setAskBusy(false);
    }
  }

  async function clearHistory() {
    const token = getAccessToken();
    if (!token) return;
    try {
      await createApiClient().clearSearchHistory(token);
      setHistory([]);
      toast.success("已清空搜索记录");
    } catch (caught) {
      toast.error("清空失败", caught instanceof Error ? caught.message : undefined);
    }
  }

  function reuseHistoryItem(item: SearchHistoryItem) {
    if (item.kind === "search") {
      setMode("search");
      setQuery(item.query);
      void runSearch(item.query, scope, selectedIds);
    } else {
      setMode("qa");
      setQaQuestion(item.query);
      void doAsk(item.query);
    }
  }

  function toggleReference(item: SearchResultItem) {
    setReferences((current) => {
      if (current.some((reference) => reference.id === item.message_id)) {
        return current.filter((reference) => reference.id !== item.message_id);
      }
      if (current.length >= 10) {
        toast.warning("最多引用 10 封邮件", "请先取消部分已选邮件。");
        return current;
      }
      return [...current, { id: item.message_id, subject: item.subject }];
    });
  }

  return (
    <main className="page">
      <PageHeader
        icon="sparkles"
        title={t("searchTitle")}
        description="跨邮箱混合检索（向量 + BM25 + 关键词）邮件正文与 OCR 附件文本，或让 AI 识别意图、调用工具并在约 1M token 上下文内整理回答。"
        actions={
          <Button
            variant="secondary"
            icon="message-square"
            onClick={() => setChatOpen(true)}
          >
            对话与记忆
          </Button>
        }
      />

      <Card className="search-hero">
        <div className="segmented search-mode-tabs" role="tablist" aria-label="搜索与问答模式">
          <button
            type="button"
            role="tab"
            aria-selected={mode === "search"}
            className={cn("segmented-btn", mode === "search" && "active")}
            onClick={() => setMode("search")}
          >
            <Icon name="search" size={14} />
            邮件搜索
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={mode === "qa"}
            className={cn("segmented-btn", mode === "qa" && "active")}
            onClick={() => setMode("qa")}
          >
            <Icon name="sparkles" size={14} />
            AI 问答
          </button>
        </div>
        <div className="search-hero-row">
          <div className="input-affix grow">
            <Icon name="search" size={18} className="input-icon" />
            <input
              className="input input-lg"
              value={mode === "search" ? query : qaQuestion}
              onChange={(event) =>
                mode === "search"
                  ? setQuery(event.target.value)
                  : setQaQuestion(event.target.value)
              }
              onKeyDown={(event) => {
                if (event.key === "Enter") {
                  event.preventDefault();
                  if (mode === "search") {
                    void runSearch();
                  } else {
                    void doAsk();
                  }
                }
              }}
              placeholder={
                mode === "search"
                  ? "例如：续约截止日期是哪天？/ 差旅报销标准 / 付款审批"
                  : "输入问题，AI 会识别意图并通过检索工具整理回答…"
              }
              aria-label={t("question")}
              style={{ paddingLeft: 42 }}
            />
          </div>
        </div>

        <div className="search-hero-actions">
          <div className="flex gap-2 wrap items-center">
            <span className="text-sm text-muted">检索范围</span>
            <div className="segmented">
              {(
                [
                  ["primary", t("scopePrimary")],
                  ["selected", t("scopeSelected")],
                  ["all", t("scopeAll")],
                ] as const
              ).map(([value, label]) => (
                <button
                  key={value}
                  type="button"
                  className={cn("segmented-btn", scope === value && "active")}
                  onClick={() => setScope(value)}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>
          <div className="flex gap-2 wrap">
            {mode === "search" ? (
              <Button
                variant="secondary"
                icon="search"
                loading={searchBusy}
                onClick={() => void runSearch()}
              >
                {searchBusy ? "搜索中..." : t("ask")}
              </Button>
            ) : (
              <Button icon="sparkles" loading={askBusy} onClick={() => void doAsk()}>
                {askBusy ? "思考中..." : t("askAI")}
              </Button>
            )}
            <Button
              variant="secondary"
              icon="message-square"
              onClick={() => setChatOpen(true)}
            >
              {references.length > 0
                ? `引用对话（${references.length}/10）`
                : "开启对话"}
            </Button>
          </div>
        </div>

        {scope === "selected" ? (
          <div className="flex gap-3 wrap items-center">
            <span className="text-sm text-muted">指定邮箱</span>
            {accounts.length === 0 ? (
              <span className="text-sm text-faint">暂无可选邮箱</span>
            ) : (
              accounts.map((account) => (
                <label key={account.id} className="checkbox-row">
                  <input
                    type="checkbox"
                    checked={selectedIds.includes(account.id)}
                    onChange={(event) => {
                      if (event.target.checked) {
                        setSelectedIds([...selectedIds, account.id]);
                      } else {
                        setSelectedIds(selectedIds.filter((item) => item !== account.id));
                      }
                    }}
                  />
                  {account.email_address}
                </label>
              ))
            )}
          </div>
        ) : null}
      </Card>

      {error ? (
        <div className="mt-4">
          <Callout tone="danger" title="请求失败">
            {error}
          </Callout>
        </div>
      ) : null}

      {history.length > 0 ? (
        <Card className="card-pad mt-4 search-history-panel">
          <div className="flex justify-between items-center gap-3 mb-3">
            <div className="section-label flex items-center gap-2" style={{ marginBottom: 0 }}>
              <Icon name="clock" size={13} />
              最近搜索记录
            </div>
            <button type="button" className="chat-link-btn" onClick={() => void clearHistory()}>
              清空记录
            </button>
          </div>
          <div className="flex gap-2 wrap">
            {history.map((item) => (
              <button
                key={item.id}
                type="button"
                className="chip chip-outline search-history-chip"
                title={`${historyKindLabel(item.kind)} · ${formatDateTime(item.created_at)}`}
                onClick={() => reuseHistoryItem(item)}
              >
                <span className="search-history-kind">{historyKindLabel(item.kind)}</span>
                <span className="truncate" style={{ maxWidth: 280 }}>
                  {item.query}
                </span>
              </button>
            ))}
          </div>
        </Card>
      ) : null}

      {((mode === "search" && !searched && !searchBusy) ||
        (mode === "qa" && !answer && !askBusy)) ? (
        <Card className="card-pad mt-4">
          <div className="section-label">
            {mode === "search" ? "试试这样搜" : "试试这样问"}
          </div>
          <div className="flex gap-2 wrap">
            {[
              "差旅报销标准是什么？",
              "最近的付款审批要求有哪些变化？",
              "续约截止日期是哪天？",
            ].map((suggestion) => (
              <button
                key={suggestion}
                type="button"
                className="chip chip-outline"
                style={{ cursor: "pointer", padding: "7px 12px", fontSize: 13 }}
                onClick={() => {
                  if (mode === "search") {
                    setQuery(suggestion);
                    void runSearch(suggestion, scope, selectedIds);
                  } else {
                    setQaQuestion(suggestion);
                    void doAsk(suggestion);
                  }
                }}
              >
                <Icon name="sparkles" size={13} />
                {suggestion}
              </button>
            ))}
          </div>
        </Card>
      ) : null}

      {askBusy ? (
        <Card className="card-pad mt-4">
          <div className="loading-panel">
            <span className="spinner" />
            <span>AI 正在识别意图、调用工具并整理回答…</span>
          </div>
        </Card>
      ) : null}

      {mode === "qa" && answer ? (
        <div className="ai-panel mt-4">
          <div className="ai-panel-head">
            <span className="ai-panel-badge">
              <Icon name="sparkles" size={16} />
              AI {t("aiAnswer")}
            </span>
            <span className="grow" />
            {answer.model ? <Badge tone="neutral">{answer.model}</Badge> : null}
            <span className="text-xs text-faint">
              {(answer.usage?.total_tokens ?? 0).toLocaleString()} tokens
            </span>
          </div>
          <div className="ai-panel-body pre-wrap">{answer.answer}</div>
          {answer.citations.length > 0 ? (
            <>
              <div className="section-label mt-4" style={{ marginBottom: 6 }}>
                {t("citations")} · {answer.citations.length}
              </div>
              <div className="citation-list">
                {answer.citations.map((citation, index) =>
                  citation.thread_id ? (
                    <Link
                      key={citation.message_id}
                      href={`/inbox/thread/${citation.thread_id}?message=${citation.message_id}`}
                      className="citation-item"
                    >
                      <span className="citation-index">{index + 1}</span>
                      <div className="grow">
                        <div className="citation-title">
                          {citation.subject || "(无主题)"}
                        </div>
                        <div className="citation-snippet">{citation.snippet}</div>
                        <div className="text-xs text-faint mt-1">
                          {citation.from_address} · {formatDateTime(citation.sent_at)}
                        </div>
                      </div>
                    </Link>
                  ) : (
                    <div key={citation.message_id} className="citation-item">
                      <span className="citation-index">{index + 1}</span>
                      <div className="grow">
                        <div className="citation-title">
                          {citation.subject || "(无主题)"}
                        </div>
                        <div className="citation-snippet">{citation.snippet}</div>
                        <div className="text-xs text-faint mt-1">
                          {citation.from_address} · {formatDateTime(citation.sent_at)}
                        </div>
                      </div>
                    </div>
                  ),
                )}
              </div>
            </>
          ) : null}
        </div>
      ) : null}

      {mode === "search" && results.length > 0 ? (
        <div className="mt-5">
          <div className="flex justify-between items-center gap-3 mb-3">
            <h2 style={{ fontSize: 16 }}>{t("searchResults")}</h2>
            <div className="flex gap-2 items-center wrap">
              <span className="text-sm text-muted">
                共 {results.length} 条结果 · 已选引用 {references.length}/10
              </span>
              <Button
                size="sm"
                icon="message-square"
                onClick={() => setChatOpen(true)}
              >
                用所选邮件对话
              </Button>
            </div>
          </div>
          <div className="stack">
            {results.map((item) => (
              <Card key={item.message_id} className="card-hover result-card">
                <div className="flex justify-between gap-3 wrap items-center">
                  <div className="flex gap-2 items-center grow">
                    <Avatar name={item.from_address} size="sm" />
                    <div className="result-title">
                      {item.thread_id ? (
                        <Link href={`/inbox/thread/${item.thread_id}?message=${item.message_id}`}>
                          {item.subject || "(无主题)"}
                        </Link>
                      ) : (
                        item.subject || "(无主题)"
                      )}
                    </div>
                  </div>
                  <div className="flex gap-2 items-center">
                    <label className="checkbox-row">
                      <input
                        type="checkbox"
                        checked={references.some(
                          (reference) => reference.id === item.message_id,
                        )}
                        onChange={() => toggleReference(item)}
                      />
                      引用
                    </label>
                    <Badge tone="primary">相关度 {Math.round(item.score * 100) / 100}</Badge>
                    <span className="text-xs text-faint">{formatDateTime(item.sent_at)}</span>
                  </div>
                </div>
                <div className="text-sm text-muted">
                  {item.from_address}
                  {item.account_email ? ` · ${item.account_email}` : ""}
                </div>
                <div className="text-sm text-secondary" style={{ lineHeight: 1.6 }}>
                  {item.snippet}
                </div>
              </Card>
            ))}
          </div>
        </div>
      ) : null}

      {mode === "search" && searched && !searchBusy && results.length === 0 ? (
        <Card className="mt-4">
          <EmptyState
            icon="search"
            title="没有找到匹配的邮件"
            description="换个关键词，或切换到“全部已绑定邮箱”范围；也可以切换到“AI 问答”让模型综合相关邮件作答。"
          />
        </Card>
      ) : null}

      <ChatDialog
        open={chatOpen}
        onClose={() => setChatOpen(false)}
        initialConversationId={chatConversationId}
        onConversationChange={setChatConversationId}
        initialReferences={references}
        initialScope={scope}
        initialAccountIds={scope === "selected" ? selectedIds : []}
      />
    </main>
  );
}
