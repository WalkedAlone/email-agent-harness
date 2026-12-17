"use client";

import { createApiClient, type AdminAuditLog } from "@harness/api-client";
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
  formatDateTime,
  useToast,
} from "@harness/ui";
import { useEffect, useMemo, useState } from "react";

import { requireAdminToken } from "@/lib/session";

function auditTone(
  action: string,
): "primary" | "success" | "warning" | "danger" | "info" | "neutral" {
  if (action.startsWith("legal_hold")) return "warning";
  if (action.startsWith("auth.")) return "info";
  if (action.includes("delete") || action.includes("revoked")) return "danger";
  if (action.includes("created") || action.includes("accepted")) return "success";
  if (action.includes("updated") || action.includes("decided")) return "primary";
  return "neutral";
}

export default function AdminAuditPage() {
  const toast = useToast();
  const [logs, setLogs] = useState<AdminAuditLog[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [actionFilter, setActionFilter] = useState("all");
  const [limit, setLimit] = useState(200);
  const [exporting, setExporting] = useState<"jsonl" | "csv" | null>(null);

  async function load(limitValue = limit) {
    const token = requireAdminToken();
    if (!token) return;
    setLoading(true);
    try {
      setLogs(await createApiClient().adminAuditLogs(token, { limit: limitValue }));
      setError("");
    } catch (caught) {
      const detail = caught instanceof Error ? caught.message : "加载失败";
      setError(detail);
      toast.error("加载审计日志失败", detail);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const actions = useMemo(
    () => Array.from(new Set(logs.map((log) => log.action))).sort(),
    [logs],
  );

  const filtered = useMemo(() => {
    const keyword = query.trim().toLowerCase();
    return logs.filter((log) => {
      if (actionFilter !== "all" && log.action !== actionFilter) return false;
      if (!keyword) return true;
      const haystack = [
        log.action,
        log.actor_email ?? "",
        log.actor_user_id ?? "",
        log.resource_type,
        log.resource_id,
        log.ip_address ?? "",
        log.request_id ?? "",
        log.details ? JSON.stringify(log.details) : "",
      ]
        .join(" ")
        .toLowerCase();
      return haystack.includes(keyword);
    });
  }, [logs, query, actionFilter]);

  async function exportLogs(format: "jsonl" | "csv") {
    const token = requireAdminToken();
    if (!token) return;
    setExporting(format);
    try {
      const { blob, filename } = await createApiClient().adminAuditExport(token, {
        fmt: format,
        limit: 5000,
        action: actionFilter !== "all" ? actionFilter : undefined,
      });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = filename;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
      toast.success(`审计日志已导出（${format.toUpperCase()}）`, "文件已开始下载。");
    } catch (caught) {
      toast.error("导出失败", caught instanceof Error ? caught.message : undefined);
    } finally {
      setExporting(null);
    }
  }

  return (
    <main className="page">
      <PageHeader
        icon="file-text"
        title="审计日志"
        description="检索登录、管理操作、规则执行、删除与法律保全等关键事件，并导出为 JSONL 或 CSV。"
        actions={
          <>
            <Button
              variant="secondary"
              icon="download"
              loading={exporting === "jsonl"}
              onClick={() => void exportLogs("jsonl")}
            >
              导出 JSONL
            </Button>
            <Button
              variant="secondary"
              icon="download"
              loading={exporting === "csv"}
              onClick={() => void exportLogs("csv")}
            >
              导出 CSV
            </Button>
            <Button variant="secondary" icon="refresh" loading={loading} onClick={() => void load()}>
              刷新
            </Button>
          </>
        }
      />

      {error ? (
        <div className="mb-4">
          <Callout tone="danger" title="加载失败">
            {error}
          </Callout>
        </div>
      ) : null}

      <Card className="card-pad mb-4">
        <div className="flex gap-3 wrap items-end">
          <Field label="搜索" htmlFor="audit-search" className="grow">
            <div className="input-affix">
              <Icon name="search" size={15} className="input-icon" />
              <input
                id="audit-search"
                className="input"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="操作者、动作、资源、IP 或请求 ID"
                style={{ minWidth: 240 }}
              />
            </div>
          </Field>
          <Field label="动作类型" htmlFor="audit-action">
            <select
              id="audit-action"
              className="select"
              value={actionFilter}
              onChange={(event) => setActionFilter(event.target.value)}
              style={{ minWidth: 220 }}
            >
              <option value="all">全部动作</option>
              {actions.map((action) => (
                <option key={action} value={action}>
                  {action}
                </option>
              ))}
            </select>
          </Field>
          <Field label="加载条数" htmlFor="audit-limit">
            <select
              id="audit-limit"
              className="select"
              value={limit}
              onChange={(event) => {
                const value = Number(event.target.value);
                setLimit(value);
                void load(value);
              }}
            >
              <option value={100}>最近 100 条</option>
              <option value={200}>最近 200 条</option>
              <option value={500}>最近 500 条</option>
            </select>
          </Field>
        </div>
        <div className="text-xs text-faint mt-3">
          显示 {filtered.length} / {logs.length} 条审计记录（按时间倒序）
        </div>
      </Card>

      <Card className="list-card">
        {loading && logs.length === 0 ? (
          <div className="card-body stack-sm">
            {[0, 1, 2, 3, 4].map((index) => (
              <div key={index} className="flex gap-3 items-center">
                <Skeleton className="skeleton-line" style={{ width: "15%" }} />
                <Skeleton className="skeleton-line" style={{ width: "25%" }} />
                <Skeleton className="skeleton-line" style={{ width: "20%" }} />
              </div>
            ))}
          </div>
        ) : filtered.length === 0 ? (
          <EmptyState
            icon="file-text"
            title={logs.length === 0 ? "暂无审计记录" : "没有匹配的审计记录"}
            description={
              logs.length === 0
                ? "登录、管理操作与合规动作会在此留下审计轨迹。"
                : "调整搜索关键词或动作筛选后重试。"
            }
          />
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>时间</th>
                  <th>操作者</th>
                  <th>动作</th>
                  <th>资源</th>
                  <th>IP</th>
                  <th>请求 ID</th>
                  <th>详情</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((log) => (
                  <tr key={log.id}>
                    <td className="text-sm" style={{ whiteSpace: "nowrap" }}>
                      {formatDateTime(log.created_at)}
                    </td>
                    <td className="text-sm">
                      {log.actor_email || (
                        <span className="text-faint mono">
                          {log.actor_user_id ? log.actor_user_id.slice(0, 8) : "system"}
                        </span>
                      )}
                    </td>
                    <td>
                      <Badge tone={auditTone(log.action)}>{log.action}</Badge>
                    </td>
                    <td className="text-sm">
                      <div style={{ fontWeight: 600, color: "var(--fg)" }}>{log.resource_type}</div>
                      <div
                        className="text-xs text-faint mono"
                        title={log.resource_id}
                        style={{ maxWidth: 160 }}
                      >
                        {log.resource_id.length > 18
                          ? `${log.resource_id.slice(0, 18)}…`
                          : log.resource_id}
                      </div>
                    </td>
                    <td className="text-sm mono">{log.ip_address || "—"}</td>
                    <td className="text-xs text-muted mono" title={log.request_id ?? undefined}>
                      {log.request_id ? `${log.request_id.slice(0, 12)}…` : "—"}
                    </td>
                    <td style={{ minWidth: 140 }}>
                      {log.details && Object.keys(log.details).length > 0 ? (
                        <details className="attachment-details">
                          <summary>查看 JSON</summary>
                          <pre
                            className="attachment-text"
                            style={{ maxHeight: 180, minWidth: 260 }}
                          >
                            {JSON.stringify(log.details, null, 2)}
                          </pre>
                        </details>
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
