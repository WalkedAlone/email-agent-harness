"use client";

import {
  createApiClient,
  type AdminUsageReport,
  type AdminUser,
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
  Skeleton,
  cn,
  formatCompact,
  formatNumber,
  useToast,
} from "@harness/ui";
import { useEffect, useMemo, useState } from "react";

import { requireAdminToken } from "@/lib/session";

function quotaTone(level?: string): "success" | "warning" | "danger" {
  if (level === "exceeded" || level === "exhausted") return "danger";
  if (level === "warning" || level === "warn") return "warning";
  return "success";
}

function quotaLabel(level?: string): string {
  if (level === "exceeded" || level === "exhausted") return "已超出配额";
  if (level === "warning" || level === "warn") return "接近配额";
  return "配额正常";
}

export default function AdminUsagePage() {
  const toast = useToast();
  const [report, setReport] = useState<AdminUsageReport | null>(null);
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  async function load() {
    const token = requireAdminToken();
    if (!token) return;
    setLoading(true);
    try {
      const client = createApiClient();
      const [reportData, userList] = await Promise.all([
        client.adminUsageReport(token),
        client.adminUsers(token).catch(() => [] as AdminUser[]),
      ]);
      setReport(reportData);
      setUsers(userList);
      setError("");
    } catch (caught) {
      const detail = caught instanceof Error ? caught.message : "加载失败";
      setError(detail);
      toast.error("加载用量数据失败", detail);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const userMap = useMemo(() => {
    const map: Record<string, AdminUser> = {};
    for (const user of users) map[user.id] = user;
    return map;
  }, [users]);

  const inputLimit = report?.input_token_limit ?? 0;
  const outputLimit = report?.output_token_limit ?? 0;
  const inputPercent =
    report && inputLimit > 0
      ? Math.min(100, Math.round((report.input_tokens / inputLimit) * 100))
      : 0;
  const outputPercent =
    report && outputLimit > 0
      ? Math.min(100, Math.round((report.output_tokens / outputLimit) * 100))
      : 0;

  const warnings: string[] = [];
  if (report) {
    if (["warning", "exceeded"].includes(report.input_quota_level)) {
      warnings.push(
        `企业月度输入 Token 配额：${quotaLabel(report.input_quota_level)}（${formatNumber(
          report.input_tokens,
        )} / ${formatNumber(report.input_token_limit)}）`,
      );
    }
    if (["warning", "exceeded"].includes(report.output_quota_level)) {
      warnings.push(
        `企业月度输出 Token 配额：${quotaLabel(report.output_quota_level)}（${formatNumber(
          report.output_tokens,
        )} / ${formatNumber(report.output_token_limit)}）`,
      );
    }
  }

  const rows = useMemo(
    () => [...(report?.by_user ?? [])].sort((a, b) => b.total_tokens - a.total_tokens),
    [report],
  );
  const totalTokens = report?.total_tokens ?? 0;

  return (
    <main className="page">
      <PageHeader
        icon="bar-chart"
        title="用量与配额"
        description="企业本月模型调用总量、配额进度与按用户分布；BYOK 个人额度调用不计入企业配额。"
        actions={
          <Button variant="secondary" icon="refresh" loading={loading} onClick={() => void load()}>
            刷新
          </Button>
        }
      />

      {error ? (
        <div className="mb-4">
          <Callout tone="danger" title="加载失败">
            {error}
          </Callout>
        </div>
      ) : null}

      {warnings.length > 0 ? (
        <div className="mb-4">
          <Callout tone="warning" title="企业配额提醒">
            <ul>
              {warnings.map((warning) => (
                <li key={warning}>{warning}</li>
              ))}
            </ul>
          </Callout>
        </div>
      ) : null}

      {loading && !report ? (
        <div className="grid grid-stats mb-4">
          {[0, 1, 2, 3, 4].map((index) => (
            <Card key={index} className="stat-card">
              <Skeleton className="skeleton-line" style={{ width: "55%" }} />
              <Skeleton
                className="skeleton-line"
                style={{ width: "40%", height: 26, marginTop: 8 }}
              />
            </Card>
          ))}
        </div>
      ) : null}

      {report ? (
        <>
          <div className="grid grid-stats mb-4">
            <Card className="stat-card">
              <div className="stat-top">
                <span className="stat-label">
                  <span className="stat-icon">
                    <Icon name="zap" size={15} />
                  </span>
                  调用次数
                </span>
              </div>
              <div className="stat-value">{formatNumber(report.calls)}</div>
              <div className="stat-meta">统计月份 {report.month}</div>
            </Card>

            <Card className="stat-card">
              <div className="stat-top">
                <span className="stat-label">
                  <span className="stat-icon">
                    <Icon name="bar-chart" size={15} />
                  </span>
                  总 Token
                </span>
              </div>
              <div className="stat-value">{formatCompact(report.total_tokens)}</div>
              <div className="stat-meta">
                输入 {formatCompact(report.input_tokens)} · 输出 {formatCompact(report.output_tokens)}
              </div>
            </Card>

            <Card className="stat-card">
              <div className="stat-top">
                <span className="stat-label">
                  <span className="stat-icon">
                    <Icon name="upload" size={15} />
                  </span>
                  输入配额
                </span>
              </div>
              <div className="stat-value">{inputPercent}%</div>
              <div
                className={cn(
                  "progress",
                  quotaTone(report.input_quota_level) === "warning" && "progress-warning",
                  quotaTone(report.input_quota_level) === "danger" && "progress-danger",
                )}
              >
                <div className="progress-bar" style={{ width: `${inputPercent}%` }} />
              </div>
              <div className="stat-meta">
                {formatNumber(report.input_tokens)} / {formatNumber(report.input_token_limit)}
                <Badge tone={quotaTone(report.input_quota_level)}>
                  {quotaLabel(report.input_quota_level)}
                </Badge>
              </div>
            </Card>

            <Card className="stat-card">
              <div className="stat-top">
                <span className="stat-label">
                  <span className="stat-icon">
                    <Icon name="download" size={15} />
                  </span>
                  输出配额
                </span>
              </div>
              <div className="stat-value">{outputPercent}%</div>
              <div
                className={cn(
                  "progress",
                  quotaTone(report.output_quota_level) === "warning" && "progress-warning",
                  quotaTone(report.output_quota_level) === "danger" && "progress-danger",
                )}
              >
                <div className="progress-bar" style={{ width: `${outputPercent}%` }} />
              </div>
              <div className="stat-meta">
                {formatNumber(report.output_tokens)} / {formatNumber(report.output_token_limit)}
                <Badge tone={quotaTone(report.output_quota_level)}>
                  {quotaLabel(report.output_quota_level)}
                </Badge>
              </div>
            </Card>

            <Card className="stat-card">
              <div className="stat-top">
                <span className="stat-label">
                  <span className="stat-icon">
                    <Icon name="file-text" size={15} />
                  </span>
                  OCR 页数
                </span>
              </div>
              <div className="stat-value">{formatNumber(report.ocr_pages)}</div>
              <div className="stat-meta">按账本汇总的附件 OCR 页数</div>
            </Card>
          </div>

          <Card className="list-card">
            <div className="card-header">
              <h2 className="card-title">
                <Icon name="users" size={16} className="card-title-icon" />
                按用户用量
              </h2>
              <Badge>{rows.length}</Badge>
            </div>
            {rows.length === 0 ? (
              <EmptyState
                icon="bar-chart"
                title="本月暂无企业额度用量"
                description="员工使用公司默认模型完成 AI 问答、摘要或草稿后，这里会按用户汇总显示。"
              />
            ) : (
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th>用户</th>
                      <th className="num">调用次数</th>
                      <th className="num">输入 Token</th>
                      <th className="num">输出 Token</th>
                      <th className="num">总 Token</th>
                      <th className="num">OCR 页</th>
                      <th style={{ minWidth: 160 }}>占比</th>
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map((row) => {
                      const user = userMap[row.user_id];
                      const share =
                        totalTokens > 0 ? Math.round((row.total_tokens / totalTokens) * 100) : 0;
                      return (
                        <tr key={row.user_id}>
                          <td>
                            <div className="flex gap-2 items-center">
                              <Avatar
                                name={user?.full_name || user?.email || row.user_id}
                                size="sm"
                              />
                              <div style={{ minWidth: 0 }}>
                                <div className="flex gap-2 items-center wrap">
                                  <span className="strong">
                                    {user?.full_name || user?.username || "未知用户"}
                                  </span>
                                  {user ? (
                                    <Badge
                                      tone={
                                        user.role === "admin"
                                          ? "primary"
                                          : user.role === "employee"
                                            ? "neutral"
                                            : "info"
                                      }
                                    >
                                      {user.role}
                                    </Badge>
                                  ) : null}
                                </div>
                                <div className="text-xs text-muted">
                                  {user?.email || row.user_id}
                                </div>
                              </div>
                            </div>
                          </td>
                          <td className="num">{formatNumber(row.calls)}</td>
                          <td className="num">{formatNumber(row.input_tokens)}</td>
                          <td className="num">{formatNumber(row.output_tokens)}</td>
                          <td className="num strong">{formatNumber(row.total_tokens)}</td>
                          <td className="num">{formatNumber(row.ocr_pages)}</td>
                          <td>
                            <div className="flex gap-2 items-center">
                              <div className="progress" style={{ flex: 1, minWidth: 70 }}>
                                <div
                                  className="progress-bar"
                                  style={{ width: `${Math.max(2, share)}%` }}
                                />
                              </div>
                              <span className="text-xs text-muted" style={{ width: 34, textAlign: "right" }}>
                                {share}%
                              </span>
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </>
      ) : null}
    </main>
  );
}
