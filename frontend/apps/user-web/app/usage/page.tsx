"use client";

import { createApiClient, type UsageSummary } from "@harness/api-client";
import {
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
  formatDateTime,
  formatNumber,
  useToast,
} from "@harness/ui";
import { useEffect, useState } from "react";

import { useI18n } from "@/lib/i18n";
import { requireAccessToken } from "@/lib/session";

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

function taskLabel(taskType: string): string {
  switch (taskType) {
    case "email_qa":
      return "邮件问答";
    case "summary":
      return "线程摘要";
    case "priority":
      return "优先级分诊";
    case "draft":
      return "草稿生成";
    case "extraction":
      return "待办/日程提取";
    case "digest":
      return "每日摘要";
    default:
      return taskType;
  }
}

interface DailyPoint {
  day: string;
  total_tokens: number;
  calls: number;
}

function parseDaily(report: Record<string, unknown> | null): DailyPoint[] {
  if (!report || !Array.isArray(report.daily)) return [];
  return (report.daily as Array<Record<string, unknown>>).map((item) => ({
    day: String(item.day ?? ""),
    total_tokens: Number(item.total_tokens ?? 0),
    calls: Number(item.calls ?? 0),
  }));
}

export default function UsagePage() {
  const { t } = useI18n();
  const toast = useToast();
  const [usage, setUsage] = useState<UsageSummary | null>(null);
  const [report, setReport] = useState<Record<string, unknown> | null>(null);
  const [loading, setLoading] = useState(true);

  async function load() {
    const token = requireAccessToken();
    if (!token) return;
    setLoading(true);
    try {
      const client = createApiClient();
      const [summary, reportData] = await Promise.all([
        client.usage(token),
        client.usageReport(token),
      ]);
      setUsage(summary);
      setReport(reportData);
    } catch (caught) {
      toast.error("加载失败", caught instanceof Error ? caught.message : t("loadFailed"));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const inputLimit = usage?.input_token_limit ?? 0;
  const outputLimit = usage?.output_token_limit ?? 0;
  const inputPercent =
    inputLimit > 0 ? Math.min(100, Math.round(((usage?.input_tokens ?? 0) / inputLimit) * 100)) : 0;
  const outputPercent =
    outputLimit > 0
      ? Math.min(100, Math.round(((usage?.output_tokens ?? 0) / outputLimit) * 100))
      : 0;
  const warnings = Array.isArray(report?.warnings) ? (report?.warnings as string[]) : [];
  const daily = parseDaily(report);
  const maxDaily = daily.reduce((max, point) => Math.max(max, point.total_tokens), 0);
  const byTask = usage?.by_task ?? [];
  const byModel = usage?.by_model ?? [];
  const maxTaskTokens = byTask.reduce(
    (max, item) => Math.max(max, Number(item.total_tokens ?? 0)),
    0,
  );
  const maxModelTokens = byModel.reduce(
    (max, item) => Math.max(max, Number(item.total_tokens ?? 0)),
    0,
  );

  return (
    <main className="page">
      <PageHeader
        icon="bar-chart"
        title={t("usageTitle")}
        description="本月模型调用次数、Token 配额与按任务、模型的用量分布。"
        actions={
          <Button variant="secondary" icon="refresh" loading={loading} onClick={() => void load()}>
            刷新
          </Button>
        }
      />

      {warnings.length > 0 ? (
        <div className="mb-4">
          <Callout tone="warning" title="配额提醒">
            <ul>
              {warnings.map((warning) => (
                <li key={warning}>{warning}</li>
              ))}
            </ul>
          </Callout>
        </div>
      ) : null}

      {loading && !usage ? (
        <div className="grid grid-stats">
          {[0, 1, 2, 3].map((index) => (
            <Card key={index} className="stat-card">
              <Skeleton className="skeleton-line" style={{ width: "55%" }} />
              <Skeleton className="skeleton-line" style={{ width: "40%", height: 26, marginTop: 8 }} />
            </Card>
          ))}
        </div>
      ) : null}

      {usage ? (
        <>
          <div className="grid grid-stats mb-4">
            <Card className="stat-card">
              <div className="stat-top">
                <span className="stat-label">
                  <span className="stat-icon">
                    <Icon name="zap" size={15} />
                  </span>
                  {t("calls")}
                </span>
              </div>
              <div className="stat-value">{formatNumber(usage.calls)}</div>
              <div className="stat-meta">统计月份 {usage.month}</div>
            </Card>

            <Card className="stat-card">
              <div className="stat-top">
                <span className="stat-label">
                  <span className="stat-icon">
                    <Icon name="bar-chart" size={15} />
                  </span>
                  {t("totalTokens")}
                </span>
              </div>
              <div className="stat-value">{formatCompact(usage.total_tokens)}</div>
              <div className="stat-meta">
                输入 {formatCompact(usage.input_tokens)} · 输出 {formatCompact(usage.output_tokens)}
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
                  quotaTone(usage.input_quota_level) === "warning" && "progress-warning",
                  quotaTone(usage.input_quota_level) === "danger" && "progress-danger",
                )}
              >
                <div className="progress-bar" style={{ width: `${inputPercent}%` }} />
              </div>
              <div className="stat-meta">
                {formatNumber(usage.input_tokens)} / {formatNumber(inputLimit)}
                <Badge tone={quotaTone(usage.input_quota_level)}>
                  {quotaLabel(usage.input_quota_level)}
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
                  quotaTone(usage.output_quota_level) === "warning" && "progress-warning",
                  quotaTone(usage.output_quota_level) === "danger" && "progress-danger",
                )}
              >
                <div className="progress-bar" style={{ width: `${outputPercent}%` }} />
              </div>
              <div className="stat-meta">
                {formatNumber(usage.output_tokens)} / {formatNumber(outputLimit)}
                <Badge tone={quotaTone(usage.output_quota_level)}>
                  {quotaLabel(usage.output_quota_level)}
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
              <div className="stat-value">{formatNumber(usage.ocr_pages ?? 0)}</div>
              <div className="stat-meta">缓存命中 {formatNumber(usage.cached_tokens)} tokens</div>
            </Card>

            <Card className="stat-card">
              <div className="stat-top">
                <span className="stat-label">
                  <span className="stat-icon">
                    <Icon name="database" size={15} />
                  </span>
                  预估费用
                </span>
              </div>
              <div className="stat-value">${(usage.cost_usd ?? 0).toFixed(4)}</div>
              <div className="stat-meta">按用量账本记录估算</div>
            </Card>
          </div>

          {daily.length > 0 ? (
            <Card className="card-pad mb-4">
              <div className="flex justify-between items-center wrap gap-2 mb-2">
                <h2 className="card-title">
                  <Icon name="bar-chart" size={16} className="card-title-icon" />
                  每日 Token 趋势
                </h2>
                <span className="text-xs text-faint">峰值 {formatCompact(maxDaily)} tokens</span>
              </div>
              <div className="spark-chart">
                {daily.map((point) => {
                  const height = maxDaily > 0 ? Math.max(2, (point.total_tokens / maxDaily) * 100) : 2;
                  return (
                    <div
                      key={point.day}
                      className="spark-col"
                      title={`${point.day} · ${formatNumber(point.total_tokens)} tokens · ${point.calls} 次调用`}
                    >
                      <div className="spark-bar" style={{ height: `${height}%` }} />
                    </div>
                  );
                })}
              </div>
              <div className="spark-axis">
                <span>{daily[0]?.day}</span>
                <span>{daily[daily.length - 1]?.day}</span>
              </div>
            </Card>
          ) : null}

          <div className="grid grid-2 mb-4">
            <Card className="card-pad">
              <h2 className="card-title mb-3">
                <Icon name="layers" size={16} className="card-title-icon" />
                按任务分布
              </h2>
              {byTask.length === 0 ? (
                <EmptyState
                  icon="bar-chart"
                  title="本月暂无调用"
                  description="使用 AI 问答、摘要或草稿等功能后，这里会显示按任务的 Token 分布。"
                />
              ) : (
                <div className="bar-list">
                  {byTask.map((item) => {
                    const total = Number(item.total_tokens ?? 0);
                    const width = maxTaskTokens > 0 ? Math.max(2, (total / maxTaskTokens) * 100) : 2;
                    return (
                      <div key={String(item.task_type)} className="bar-row">
                        <div className="bar-head">
                          <span className="bar-label">{taskLabel(String(item.task_type))}</span>
                          <span className="bar-value">
                            {formatCompact(total)} tokens · {formatNumber(Number(item.calls ?? 0))} 次
                          </span>
                        </div>
                        <div className="bar-track">
                          <div className="bar-fill" style={{ width: `${width}%` }} />
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </Card>

            <Card className="card-pad">
              <h2 className="card-title mb-3">
                <Icon name="cpu" size={16} className="card-title-icon" />
                按模型分布
              </h2>
              {byModel.length === 0 ? (
                <p className="text-sm text-muted">本月暂无模型调用记录。</p>
              ) : (
                <div className="bar-list">
                  {byModel.map((item, index) => {
                    const total = Number(item.total_tokens ?? 0);
                    const width = maxModelTokens > 0 ? Math.max(2, (total / maxModelTokens) * 100) : 2;
                    return (
                      <div key={index} className="bar-row">
                        <div className="bar-head">
                          <span className="bar-label">
                            {String(item.model ?? "未知模型")}
                            <span className="text-xs text-faint" style={{ marginLeft: 6 }}>
                              {String(item.model_source ?? item.provider ?? "")}
                            </span>
                          </span>
                          <span className="bar-value">
                            {formatCompact(total)} tokens · {formatNumber(Number(item.calls ?? 0))} 次
                          </span>
                        </div>
                        <div className="bar-track">
                          <div className="bar-fill" style={{ width: `${width}%` }} />
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </Card>
          </div>

          <Card className="list-card">
            <div className="card-header">
              <h2 className="card-title">
                <Icon name="file-text" size={16} className="card-title-icon" />
                任务用量明细
              </h2>
              <span className="text-xs text-faint">
                更新于 {formatDateTime(new Date().toISOString())}
              </span>
            </div>
            {byTask.length === 0 ? (
              <EmptyState icon="bar-chart" title="暂无明细数据" />
            ) : (
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th>任务类型</th>
                      <th className="num">{t("calls")}</th>
                      <th className="num">{t("inputTokens")}</th>
                      <th className="num">{t("outputTokens")}</th>
                      <th className="num">{t("totalTokens")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {byTask.map((item) => (
                      <tr key={String(item.task_type)}>
                        <td className="strong">{taskLabel(String(item.task_type))}</td>
                        <td className="num">{formatNumber(Number(item.calls ?? 0))}</td>
                        <td className="num">{formatNumber(Number(item.input_tokens ?? 0))}</td>
                        <td className="num">{formatNumber(Number(item.output_tokens ?? 0))}</td>
                        <td className="num strong">{formatNumber(Number(item.total_tokens ?? 0))}</td>
                      </tr>
                    ))}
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
