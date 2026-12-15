"use client";

import { createApiClient, type AskResponse, type EmailAccount, type SearchResultItem } from "@harness/api-client";
import { Button } from "@harness/ui";
import Link from "next/link";
import { useEffect, useState } from "react";

import { useI18n } from "@/lib/i18n";
import { getAccessToken, requireAccessToken } from "@/lib/session";

export default function SearchPage() {
  const { t } = useI18n();
  const [query, setQuery] = useState("");
  const [scope, setScope] = useState("primary");
  const [accounts, setAccounts] = useState<EmailAccount[]>([]);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [results, setResults] = useState<SearchResultItem[]>([]);
  const [answer, setAnswer] = useState<AskResponse | null>(null);
  const [message, setMessage] = useState("");
  const [searchBusy, setSearchBusy] = useState(false);
  const [askBusy, setAskBusy] = useState(false);

  useEffect(() => {
    const token = requireAccessToken();
    if (!token) return;
    createApiClient()
      .accounts(token)
      .then(setAccounts)
      .catch((error) => setMessage(error instanceof Error ? error.message : t("loadFailed")));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function payload() {
    return {
      query,
      scope,
      account_ids: scope === "selected" ? selectedIds : [],
      limit: 20,
    };
  }

  async function doSearch(event?: React.FormEvent) {
    event?.preventDefault();
    const token = getAccessToken();
    if (!token || !query.trim()) return;
    setSearchBusy(true);
    setMessage("");
    try {
      const body = payload();
      const response = await createApiClient().search(token, {
        query: body.query,
        scope: body.scope,
        account_ids: body.account_ids,
        limit: body.limit,
      });
      setResults(response.results);
      if (response.results.length === 0) setMessage(t("noResults"));
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("loadFailed"));
    } finally {
      setSearchBusy(false);
    }
  }

  async function doAsk() {
    const token = getAccessToken();
    if (!token || !query.trim()) return;
    setAskBusy(true);
    setMessage("");
    try {
      const body = payload();
      const response = await createApiClient().ask(token, {
        question: body.query,
        scope: body.scope,
        account_ids: body.account_ids,
        limit: 6,
      });
      setAnswer(response);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("loadFailed"));
    } finally {
      setAskBusy(false);
    }
  }

  return (
    <main>
      <h1>{t("searchTitle")}</h1>
      <form className="harness-card" onSubmit={doSearch} style={{ display: "grid", gap: 12 }}>
        <label>
          {t("question")}
          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="e.g. contract renewal deadline / 付款审批"
            required
            style={{ display: "block", width: "100%", padding: 10, marginTop: 4 }}
          />
        </label>
        <label>
          Scope
          <select
            value={scope}
            onChange={(event) => setScope(event.target.value)}
            style={{ marginLeft: 8, padding: 6 }}
          >
            <option value="primary">{t("scopePrimary")}</option>
            <option value="selected">{t("scopeSelected")}</option>
            <option value="all">{t("scopeAll")}</option>
          </select>
        </label>
        {scope === "selected" ? (
          <div style={{ display: "flex", gap: 12, flexWrap: "wrap" }}>
            {accounts.map((account) => (
              <label key={account.id} style={{ display: "flex", gap: 6, alignItems: "center" }}>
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
            ))}
          </div>
        ) : null}
        <div style={{ display: "flex", gap: 12, flexWrap: "wrap" }}>
          <Button type="submit" disabled={searchBusy}>
            {searchBusy ? "..." : t("ask")}
          </Button>
          <Button type="button" className="secondary" onClick={doAsk} disabled={askBusy}>
            {askBusy ? "..." : t("askAI")}
          </Button>
        </div>
      </form>

      {message ? <p style={{ padding: 12, background: "#eef4ff", borderRadius: 8 }}>{message}</p> : null}

      {answer ? (
        <div className="harness-card" style={{ marginTop: 20 }}>
          <h2>{t("aiAnswer")}</h2>
          <p style={{ whiteSpace: "pre-wrap", lineHeight: 1.7 }}>{answer.answer}</p>
          <p style={{ fontSize: 12, opacity: 0.7 }}>
            Model: {answer.model ?? "-"} · Tokens: {answer.usage?.total_tokens ?? 0}
          </p>
          {answer.citations.length > 0 ? (
            <div>
              <h3>{t("citations")}</h3>
              <ul>
                {answer.citations.map((citation) => (
                  <li key={citation.message_id}>
                    {citation.thread_id ? (
                      <Link href={`/inbox/thread/${citation.thread_id}?message=${citation.message_id}`}>
                        {citation.subject || citation.message_id}
                      </Link>
                    ) : (
                      citation.subject
                    )}{" "}
                    — {citation.snippet}
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
        </div>
      ) : null}

      {results.length > 0 ? (
        <div style={{ marginTop: 20 }}>
          <h2>{t("searchResults")}</h2>
          <div style={{ display: "grid", gap: 12 }}>
            {results.map((item) => (
              <div key={item.message_id} className="harness-card">
                <div style={{ display: "flex", justifyContent: "space-between", gap: 12, flexWrap: "wrap" }}>
                  <strong>
                    {item.thread_id ? (
                      <Link href={`/inbox/thread/${item.thread_id}?message=${item.message_id}`}>
                        {item.subject || "(no subject)"}
                      </Link>
                    ) : (
                      item.subject || "(no subject)"
                    )}
                  </strong>
                  <span style={{ fontSize: 12, opacity: 0.7 }}>
                    {item.account_email} · {item.sent_at ?? ""} · score {item.score}
                  </span>
                </div>
                <p style={{ opacity: 0.85 }}>{item.from_address}</p>
                <p style={{ marginBottom: 0 }}>{item.snippet}</p>
              </div>
            ))}
          </div>
        </div>
      ) : null}
    </main>
  );
}
