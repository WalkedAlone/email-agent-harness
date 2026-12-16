"use client";

import { createApiClient, type UsageSummary } from "@harness/api-client";
import { Button } from "@harness/ui";
import { useEffect, useState } from "react";

import { useI18n } from "@/lib/i18n";
import { requireAccessToken } from "@/lib/session";

export default function UsagePage() {
  const { t } = useI18n();
  const [usage, setUsage] = useState<UsageSummary | null>(null);
  const [report, setReport] = useState<Record<string, unknown> | null>(null);
  const [message, setMessage] = useState("");

  async function load() {
    const token = requireAccessToken();
    if (!token) return;
    try {
      const client = createApiClient();
      const [summary, reportData] = await Promise.all([
        client.usage(token),
        client.usageReport(token),
      ]);
      setUsage(summary);
      setReport(reportData);
      setMessage("");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("loadFailed"));
    }
  }

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <main>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <h1>{t("usageTitle")}</h1>
        <Button className="secondary" onClick={() => void load()}>
          Refresh
        </Button>
      </div>
      {message ? <p>{message}</p> : null}
      {!usage ? (
        <p>Loading...</p>
      ) : (
        <>
          <div className="harness-card" style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(160px, 1fr))", gap: 16 }}>
            <div>
              <div>{t("calls")}</div>
              <strong>{usage.calls}</strong>
            </div>
            <div>
              <div>{t("inputTokens")}</div>
              <strong>{usage.input_tokens} / {usage.input_token_limit}</strong>
            </div>
            <div>
              <div>{t("outputTokens")}</div>
              <strong>{usage.output_tokens} / {usage.output_token_limit}</strong>
            </div>
            <div>
              <div>{t("totalTokens")}</div>
              <strong>{usage.total_tokens}</strong>
            </div>
            <div>
              <div>OCR 页数</div>
              <strong>{usage.ocr_pages ?? 0}</strong>
            </div>
            <div>
              <div>配额状态</div>
              <strong>
                输入 {usage.input_quota_level ?? "ok"} / 输出 {usage.output_quota_level ?? "ok"}
              </strong>
            </div>
          </div>
          {Array.isArray(report?.warnings) && (report?.warnings as string[]).length > 0 ? (
            <div className="harness-card" style={{ background: "#fff8e6", marginTop: 12 }}>
              <strong>配额提醒</strong>
              <ul>
                {(report?.warnings as string[]).map((warning) => (
                  <li key={warning}>{warning}</li>
                ))}
              </ul>
            </div>
          ) : null}
          <div className="harness-card" style={{ marginTop: 20 }}>
            <h2>By task</h2>
            <table style={{ width: "100%", borderCollapse: "collapse" }}>
              <thead>
                <tr>
                  <th align="left">Task</th>
                  <th align="right">{t("calls")}</th>
                  <th align="right">{t("inputTokens")}</th>
                  <th align="right">{t("outputTokens")}</th>
                  <th align="right">{t("totalTokens")}</th>
                </tr>
              </thead>
              <tbody>
                {usage.by_task.map((item) => (
                  <tr key={String(item.task_type)}>
                    <td>{String(item.task_type)}</td>
                    <td align="right">{String(item.calls)}</td>
                    <td align="right">{String(item.input_tokens)}</td>
                    <td align="right">{String(item.output_tokens)}</td>
                    <td align="right">{String(item.total_tokens)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </main>
  );
}
