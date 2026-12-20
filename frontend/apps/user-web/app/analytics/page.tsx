"use client";

import { createApiClient, type AnalyticsOverview } from "@harness/api-client";
import {
  Badge,
  Button,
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

import { requireAccessToken } from "@/lib/session";

function taskLabel(taskType: string): string {
  switch (taskType) {
    case "email_qa":
      return "邮件问答";
    case "summary":
      return "摘要/标题";
    case "priority":
      return "优先级分诊";
    case "draft":
      return "草稿生成";
    case "extraction":
      return "待办/日程提取";
    case "chat":
      return "多轮对话";
    case "ocr":
      return "附件 OCR";
    default:
      return taskType;
  }
}

const OCR_STATUS_LABELS: Record<string, string> = {
  extracted: "已提取/OCR",
  pending: "待处理",
  needs_ocr: "需 OCR",
  failed: "失败",
  empty: "无文本",
  no_content: "无内容",
  rejected: "已拒绝",
};

const TRIAGE_LABELS: Record<string, string> = {
  urgent: "紧急 urgent",
  normal: "普通 normal",
  ignore: "忽略 ignore",
};

export default function AnalyticsPage() {
  const toast = useToast();
  const [data, setData] = useState<AnalyticsOverview | null>(null);
  const [loading, setLoading] = useState(true);

  async function load() {
    const token = requireAccessToken();
    if (!token) return;
    setLoading(true);
    try {
      const result = await createApiClient().analyticsOverview(token);
      setData(result);
    } catch (caught) {
      toast.error("加载评测看板失败", caught instanceof Error ? caught.message : undefined);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const triage = data?.triage;
  const ocr = data?.ocr;
  const chat = data?.chat;
  const usage = data?.usage;
  const triageEntries = triage
    ? ["urgent", "normal", "ignore"].map((key) => ({
        key,
        count: triage.by_category[key] ?? 0,
      }))
    : [];
  const maxTriage = triageEntries.reduce((max, item) => Math.max(max, item.count), 0);
  const ocrEntries = ocr
    ? Object.entries(ocr.by_status).map(([key, count]) => ({ key, count }))
    : [];
  const maxOcr = ocrEntries.reduce((max, item) => Math.max(max, item.count), 0);

  return (
    <main className="page">
      <PageHeader
        icon="sparkles"
        title="评测与用量看板"
        description="集中查看分诊校准准确率、OCR 成功率、对话上下文 Token 使用以及本月模型调用与费用。"
        actions={
          <Button variant="secondary" icon="refresh" loading={loading} onClick={() => void load()}>
            刷新
          </Button>
        }
      />

      {loading && !data ? (
        <div className="grid grid-stats">
          {[0, 1, 2, 3].map((index) => (
            <Card key={index} className="stat-card">
              <Skeleton className="skeleton-line" style={{ width: "55%" }} />
              <Skeleton className="skeleton-line" style={{ width: "45%", height: 26, marginTop: 8 }} />
            </Card>
          ))}
        </div>
      ) : null}

      {data && triage && ocr && chat && usage ? (
        <>
          <div className="grid grid-stats mb-4">
            <Card className="stat-card">
              <div className="stat-top">
                <span className="stat-label">
                  <span className="stat-icon">
                    <Icon name="check-circle" size={15} />
                  </span>
                  分诊校准准确率
                </span>
              </div>
              <div className="stat-value">
                {triage.model_accuracy_pct === null ? "—" : `${triage.model_accuracy_pct}%`}
              </div>
              <div className="stat-meta">
                已复核 {formatNumber(triage.reviewed)} 封 · 纠正 {formatNumber(triage.corrections)} 封 · 校准样本{" "}
                {formatNumber(triage.calibration_examples)} 条
              </div>
            </Card>

            <Card className="stat-card">
              <div className="stat-top">
                <span className="stat-label">
                  <span className="stat-icon">
                    <Icon name="file-text" size={15} />
                  </span>
                  OCR 成功率
                </span>
              </div>
              <div className="stat-value">
                {ocr.success_rate_pct === null ? "—" : `${ocr.success_rate_pct}%`}
              </div>
              <div className="stat-meta">
                附件 {formatNumber(ocr.total_attachments)} 个 · 已提取{" "}
                {formatNumber(ocr.by_status.extracted ?? 0)} · 需 OCR {formatNumber(ocr.by_status.needs_ocr ?? 0)}
              </div>
            </Card>

            <Card className="stat-card">
              <div className="stat-top">
                <span className="stat-label">
                  <span className="stat-icon">
                    <Icon name="database" size={15} />
                  </span>
                  对话平均上下文
                </span>
              </div>
              <div className="stat-value">
                {formatCompact(chat.avg_estimated_input_tokens)} / {formatCompact(chat.context_window_tokens)}
              </div>
              <div
                className={cn(
                  "progress",
                  chat.avg_context_utilization_pct >= 80 && "progress-danger",
                  chat.avg_context_utilization_pct >= 50 &&
                    chat.avg_context_utilization_pct < 80 &&
                    "progress-warning",
                )}
              >
                <div
                  className="progress-bar"
                  style={{ width: `${Math.min(100, Math.max(1, chat.avg_context_utilization_pct))}%` }}
                />
              </div>
              <div className="stat-meta">
                利用率 {chat.avg_context_utilization_pct}% · 样本 {chat.context_samples} · 截断{" "}
                {chat.truncated_contexts} 次
              </div>
            </Card>

            <Card className="stat-card">
              <div className="stat-top">
                <span className="stat-label">
                  <span className="stat-icon">
                    <Icon name="zap" size={15} />
                  </span>
                  本月用量与费用
                </span>
              </div>
              <div className="stat-value">{formatCompact(usage.total_tokens)} tokens</div>
              <div className="stat-meta">
                调用 {formatNumber(usage.calls)} 次 · 预估 ${usage.cost_usd.toFixed(4)} · OCR {" "}
                {formatNumber(usage.ocr_pages ?? 0)} 页
              </div>
            </Card>
          </div>

          <div className="grid grid-2 mb-4">
            <Card className="card-pad">
              <h2 className="card-title mb-3">
                <Icon name="layers" size={16} className="card-title-icon" />
                分诊分类分布与校准
              </h2>
              {triage.total_triaged === 0 ? (
                <EmptyState
                  icon="zap"
                  title="暂无分诊数据"
                  description="同步邮件并开启自动分诊后，这里会展示分类分布和校准准确率。"
                />
              ) : (
                <div className="bar-list">
                  {triageEntries.map((entry) => {
                    const width = maxTriage > 0 ? Math.max(2, (entry.count / maxTriage) * 100) : 2;
                    const percent =
                      triage.total_triaged > 0
                        ? Math.round((entry.count / triage.total_triaged) * 100)
                        : 0;
                    return (
                      <div key={entry.key} className="bar-row">
                        <div className="bar-head">
                          <span className="bar-label">{TRIAGE_LABELS[entry.key] ?? entry.key}</span>
                          <span className="bar-value">
                            {formatNumber(entry.count)} 封 · {percent}%
                          </span>
                        </div>
                        <div className="bar-track">
                          <div className="bar-fill" style={{ width: `${width}%` }} />
                        </div>
                      </div>
                    );
                  })}
                  <div className="flex gap-2 wrap mt-2">
                    <Badge tone="neutral">共分诊 {formatNumber(triage.total_triaged)} 封</Badge>
                    <Badge tone={triage.corrections > 0 ? "warning" : "success"}>
                      人工纠正 {formatNumber(triage.corrections)} 次
                    </Badge>
                    <Badge tone="info">校准样本 {formatNumber(triage.calibration_examples)} 条</Badge>
                  </div>
                </div>
              )}
            </Card>

            <Card className="card-pad">
              <h2 className="card-title mb-3">
                <Icon name="paperclip" size={16} className="card-title-icon" />
                OCR 与附件解析状态
              </h2>
              {ocrEntries.length === 0 ? (
                <EmptyState
                  icon="file-text"
                  title="暂无附件数据"
                  description="收到带附件的邮件并同步后，这里会展示 OCR 成功率与状态分布。"
                />
              ) : (
                <div className="bar-list">
                  {ocrEntries.map((entry) => {
                    const width = maxOcr > 0 ? Math.max(2, (entry.count / maxOcr) * 100) : 2;
                    return (
                      <div key={entry.key} className="bar-row">
                        <div className="bar-head">
                          <span className="bar-label">{OCR_STATUS_LABELS[entry.key] ?? entry.key}</span>
                          <span className="bar-value">{formatNumber(entry.count)} 个</span>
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

          <div className="grid grid-2 mb-4">
            <Card className="card-pad">
              <h2 className="card-title mb-3">
                <Icon name="message-square" size={16} className="card-title-icon" />
                对话与上下文指标
              </h2>
              <div className="metric-list">
                <div className="metric-row">
                  <span>会话数 / 消息数</span>
                  <strong>
                    {formatNumber(chat.conversations)} / {formatNumber(chat.messages)}
                  </strong>
                </div>
                <div className="metric-row">
                  <span>平均估算输入上下文</span>
                  <strong>{formatNumber(chat.avg_estimated_input_tokens)} tokens</strong>
                </div>
                <div className="metric-row">
                  <span>最大估算输入上下文</span>
                  <strong>{formatNumber(chat.max_estimated_input_tokens)} tokens</strong>
                </div>
                <div className="metric-row">
                  <span>上下文窗口预算</span>
                  <strong>{formatNumber(chat.context_window_tokens)} tokens</strong>
                </div>
                <div className="metric-row">
                  <span>上下文截断次数</span>
                  <strong>{formatNumber(chat.truncated_contexts)}</strong>
                </div>
                <div className="metric-row">
                  <span>对话 Token（输入 / 输出）</span>
                  <strong>
                    {formatCompact(chat.input_tokens)} / {formatCompact(chat.output_tokens)}
                  </strong>
                </div>
              </div>
            </Card>

            <Card className="card-pad">
              <h2 className="card-title mb-3">
                <Icon name="cpu" size={16} className="card-title-icon" />
                本月模型与费用
              </h2>
              <div className="metric-list">
                <div className="metric-row">
                  <span>总 Token</span>
                  <strong>{formatNumber(usage.total_tokens)}</strong>
                </div>
                <div className="metric-row">
                  <span>输入 / 输出</span>
                  <strong>
                    {formatCompact(usage.input_tokens)} / {formatCompact(usage.output_tokens)}
                  </strong>
                </div>
                <div className="metric-row">
                  <span>缓存命中</span>
                  <strong>{formatNumber(usage.cached_tokens)}</strong>
                </div>
                <div className="metric-row">
                  <span>预估费用</span>
                  <strong>${usage.cost_usd.toFixed(4)}</strong>
                </div>
                <div className="metric-row">
                  <span>统计月份</span>
                  <strong>{usage.month}</strong>
                </div>
              </div>
            </Card>
          </div>

          <Card className="list-card">
            <div className="card-header">
              <h2 className="card-title">
                <Icon name="bar-chart" size={16} className="card-title-icon" />
                按任务与模型用量明细
              </h2>
              <span className="text-xs text-faint">生成于 {formatDateTime(data.generated_at)}</span>
            </div>
            <div className="card-body stack">
              {usage.by_task.length === 0 ? (
                <EmptyState icon="bar-chart" title="本月暂无模型调用" />
              ) : (
                <>
                  <div className="table-wrap">
                    <table className="table">
                      <thead>
                        <tr>
                          <th>任务类型</th>
                          <th className="num">调用次数</th>
                          <th className="num">输入 Token</th>
                          <th className="num">输出 Token</th>
                          <th className="num">总 Token</th>
                        </tr>
                      </thead>
                      <tbody>
                        {usage.by_task.map((item) => (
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
                  {usage.by_model.length > 0 ? (
                    <div className="table-wrap">
                      <table className="table">
                        <thead>
                          <tr>
                            <th>模型</th>
                            <th>来源</th>
                            <th className="num">调用次数</th>
                            <th className="num">总 Token</th>
                          </tr>
                        </thead>
                        <tbody>
                          {usage.by_model.map((item, index) => (
                            <tr key={index}>
                              <td className="strong">{String(item.model ?? "未知模型")}</td>
                              <td>
                                {String(item.model_source ?? "")} {String(item.provider ?? "")}
                              </td>
                              <td className="num">{formatNumber(Number(item.calls ?? 0))}</td>
                              <td className="num strong">{formatNumber(Number(item.total_tokens ?? 0))}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  ) : null}
                </>
              )}
            </div>
          </Card>
        </>
      ) : null}
    </main>
  );
}
