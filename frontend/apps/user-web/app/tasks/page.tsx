"use client";

import { createApiClient, type ExtractedEvent, type ExtractedTask } from "@harness/api-client";
import {
  Badge,
  Button,
  Card,
  EmptyState,
  Field,
  Icon,
  PageHeader,
  cn,
  formatDateTime,
  useConfirm,
  useToast,
} from "@harness/ui";
import { useEffect, useState } from "react";

import { useI18n } from "@/lib/i18n";
import { getAccessToken, requireAccessToken } from "@/lib/session";

function isoValue(value: string): string | null {
  if (!value) return null;
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return null;
  return date.toISOString();
}

function statusMeta(status: string): {
  tone: "warning" | "success" | "neutral" | "danger";
  label: string;
} {
  switch (status) {
    case "candidate":
      return { tone: "warning", label: "待确认" };
    case "confirmed":
      return { tone: "success", label: "已确认" };
    case "dismissed":
      return { tone: "neutral", label: "已忽略" };
    default:
      return { tone: "neutral", label: status };
  }
}

export default function TasksPage() {
  const { t } = useI18n();
  const toast = useToast();
  const confirm = useConfirm();
  const [status, setStatus] = useState("");
  const [tasks, setTasks] = useState<ExtractedTask[]>([]);
  const [events, setEvents] = useState<ExtractedEvent[]>([]);
  const [dueMap, setDueMap] = useState<Record<string, string>>({});
  const [startMap, setStartMap] = useState<Record<string, string>>({});
  const [endMap, setEndMap] = useState<Record<string, string>>({});
  const [locationMap, setLocationMap] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);

  async function load(nextStatus = status) {
    const token = requireAccessToken();
    if (!token) return;
    setLoading(true);
    try {
      const data = await createApiClient().extractions(token, nextStatus || undefined);
      setTasks(data.tasks);
      setEvents(data.events);
    } catch (caught) {
      toast.error("加载失败", caught instanceof Error ? caught.message : t("loadFailed"));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [status]);

  async function updateTask(task: ExtractedTask, nextStatus: string) {
    const token = getAccessToken();
    if (!token) return;
    setBusy(true);
    try {
      const body: Record<string, unknown> = { status: nextStatus };
      const due = isoValue(dueMap[task.id] ?? "");
      if (due) body.due_at = due;
      await createApiClient().updateExtractedTask(token, task.id, body);
      toast.success(nextStatus === "confirmed" ? "待办已确认" : "待办已忽略");
      await load();
    } catch (caught) {
      toast.error("更新失败", caught instanceof Error ? caught.message : t("loadFailed"));
    } finally {
      setBusy(false);
    }
  }

  async function updateEvent(event: ExtractedEvent, nextStatus: string) {
    const token = getAccessToken();
    if (!token) return;
    setBusy(true);
    try {
      const body: Record<string, unknown> = { status: nextStatus };
      const startAt = isoValue(startMap[event.id] ?? "");
      const endAt = isoValue(endMap[event.id] ?? "");
      if (startAt) body.start_at = startAt;
      if (endAt) body.end_at = endAt;
      if (locationMap[event.id] !== undefined) body.location = locationMap[event.id];
      await createApiClient().updateExtractedEvent(token, event.id, body);
      toast.success(nextStatus === "confirmed" ? "日程已确认" : "日程已忽略");
      await load();
    } catch (caught) {
      toast.error("更新失败", caught instanceof Error ? caught.message : t("loadFailed"));
    } finally {
      setBusy(false);
    }
  }

  async function deleteTask(task: ExtractedTask) {
    const token = getAccessToken();
    if (!token) return;
    const ok = await confirm({
      title: `删除待办“${task.title}”？`,
      description: "删除后该待办将从列表中永久移除，不可恢复；已导出的 iCal 文件不受影响。",
      confirmLabel: "删除",
      danger: true,
    });
    if (!ok) return;
    setBusy(true);
    try {
      await createApiClient().deleteExtractedTask(token, task.id);
      toast.success("待办已删除");
      await load();
    } catch (caught) {
      toast.error("删除失败", caught instanceof Error ? caught.message : t("loadFailed"));
    } finally {
      setBusy(false);
    }
  }

  async function deleteEvent(event: ExtractedEvent) {
    const token = getAccessToken();
    if (!token) return;
    const ok = await confirm({
      title: `删除日程“${event.title}”？`,
      description: "删除后该日程将从列表中永久移除，不可恢复；已导出的 iCal 文件不受影响。",
      confirmLabel: "删除",
      danger: true,
    });
    if (!ok) return;
    setBusy(true);
    try {
      await createApiClient().deleteExtractedEvent(token, event.id);
      toast.success("日程已删除");
      await load();
    } catch (caught) {
      toast.error("删除失败", caught instanceof Error ? caught.message : t("loadFailed"));
    } finally {
      setBusy(false);
    }
  }

  async function exportIcal() {
    const token = getAccessToken();
    if (!token) return;
    try {
      const text = await createApiClient().extractionIcal(token, "confirmed");
      const blob = new Blob([text], { type: "text/calendar;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = "harness-extractions.ics";
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
      toast.success("iCal 文件已导出", "包含所有已确认的待办与日程。");
    } catch (caught) {
      toast.error("导出失败", caught instanceof Error ? caught.message : t("loadFailed"));
    }
  }

  return (
    <main className="page">
      <PageHeader
        icon="check-square"
        title="待办与日程"
        description="从邮件中提取的待办事项与会议日程，确认后可导出为 iCal 文件。"
        actions={
          <>
            <Button variant="secondary" icon="refresh" loading={loading} onClick={() => void load()}>
              刷新
            </Button>
            <Button variant="secondary" icon="download" onClick={() => void exportIcal()}>
              导出 iCal（已确认）
            </Button>
          </>
        }
      />

      <Card className="card-pad mb-4">
        <div className="flex gap-3 items-center wrap">
          <span className="text-sm text-muted">状态筛选</span>
          <div className="segmented">
            {(
              [
                ["", "全部"],
                ["candidate", "待确认"],
                ["confirmed", "已确认"],
                ["dismissed", "已忽略"],
              ] as const
            ).map(([value, label]) => (
              <button
                key={value || "all"}
                type="button"
                className={cn("segmented-btn", status === value && "active")}
                onClick={() => setStatus(value)}
              >
                {label}
              </button>
            ))}
          </div>
          <span className="grow" />
          <span className="text-sm text-muted">
            {tasks.length} 个待办 · {events.length} 个日程
          </span>
        </div>
      </Card>

      <div className="grid grid-2">
        <Card className="list-card">
          <div className="card-header">
            <h2 className="card-title">
              <Icon name="check-square" size={16} className="card-title-icon" />
              待办事项
            </h2>
            <Badge>{tasks.length}</Badge>
          </div>
          <div className="card-body stack">
            {loading && tasks.length === 0 ? (
              <p className="text-sm text-muted">加载中…</p>
            ) : tasks.length === 0 ? (
              <EmptyState
                icon="check-square"
                title="暂无待办事项"
                description="可在邮件线程详情页点击“提取待办与日程”，AI 会从正文中识别行动项。"
              />
            ) : (
              tasks.map((task) => {
                const meta = statusMeta(task.status);
                return (
                  <div key={task.id} className="item-card">
                    <div className="item-title">
                      <span className="grow">{task.title}</span>
                      <Badge tone={meta.tone} dot>
                        {meta.label}
                      </Badge>
                    </div>
                    {task.description ? <div className="item-desc">{task.description}</div> : null}
                    <div className="item-meta-row">
                      <span className="chip">
                        <Icon name="clock" size={12} />
                        截止：{task.due_at ? formatDateTime(task.due_at) : "未识别"}
                      </span>
                      {task.confidence !== null ? (
                        <span className="chip">
                          <Icon name="sparkles" size={12} />
                          置信度 {Math.round(task.confidence * 100)}%
                        </span>
                      ) : null}
                      {task.assignee ? (
                        <span className="chip">
                          <Icon name="user" size={12} />
                          {task.assignee}
                        </span>
                      ) : null}
                    </div>
                    <div className="item-inline-form">
                      <Field label="调整截止时间" htmlFor={`due-${task.id}`}>
                        <input
                          id={`due-${task.id}`}
                          type="datetime-local"
                          className="input input-sm"
                          value={dueMap[task.id] ?? ""}
                          onChange={(event) =>
                            setDueMap({ ...dueMap, [task.id]: event.target.value })
                          }
                        />
                      </Field>
                      <Button
                        size="sm"
                        icon="check"
                        disabled={busy}
                        onClick={() => void updateTask(task, "confirmed")}
                      >
                        确认
                      </Button>
                      <Button
                        size="sm"
                        variant="secondary"
                        icon="x"
                        disabled={busy}
                        onClick={() => void updateTask(task, "dismissed")}
                      >
                        忽略
                      </Button>
                      <Button
                        size="sm"
                        variant="danger-soft"
                        icon="trash"
                        disabled={busy}
                        onClick={() => void deleteTask(task)}
                      >
                        删除
                      </Button>
                    </div>
                  </div>
                );
              })
            )}
          </div>
        </Card>

        <Card className="list-card">
          <div className="card-header">
            <h2 className="card-title">
              <Icon name="calendar" size={16} className="card-title-icon" />
              会议与日程
            </h2>
            <Badge>{events.length}</Badge>
          </div>
          <div className="card-body stack">
            {loading && events.length === 0 ? (
              <p className="text-sm text-muted">加载中…</p>
            ) : events.length === 0 ? (
              <EmptyState
                icon="calendar"
                title="暂无日程候选"
                description="从邮件中提取会议邀请或活动安排后，会在这里等待你确认。"
              />
            ) : (
              events.map((event) => {
                const meta = statusMeta(event.status);
                return (
                  <div key={event.id} className="item-card">
                    <div className="item-title">
                      <span className="grow">{event.title}</span>
                      <Badge tone={meta.tone} dot>
                        {meta.label}
                      </Badge>
                    </div>
                    {event.description ? <div className="item-desc">{event.description}</div> : null}
                    <div className="item-meta-row">
                      <span className="chip">
                        <Icon name="clock" size={12} />
                        开始：{event.start_at ? formatDateTime(event.start_at) : "未识别"}
                      </span>
                      <span className="chip">
                        <Icon name="folder" size={12} />
                        {event.location || "地点待定"}
                      </span>
                      {event.meeting_url ? (
                        <span className="chip">
                          <Icon name="external-link" size={12} />
                          <span className="truncate" style={{ maxWidth: 180 }}>
                            {event.meeting_url}
                          </span>
                        </span>
                      ) : null}
                    </div>
                    <div className="item-inline-form">
                      <Field label="开始时间" htmlFor={`start-${event.id}`}>
                        <input
                          id={`start-${event.id}`}
                          type="datetime-local"
                          className="input input-sm"
                          value={startMap[event.id] ?? ""}
                          onChange={(e) =>
                            setStartMap({ ...startMap, [event.id]: e.target.value })
                          }
                        />
                      </Field>
                      <Field label="结束时间" htmlFor={`end-${event.id}`}>
                        <input
                          id={`end-${event.id}`}
                          type="datetime-local"
                          className="input input-sm"
                          value={endMap[event.id] ?? ""}
                          onChange={(e) => setEndMap({ ...endMap, [event.id]: e.target.value })}
                        />
                      </Field>
                      <Field label="地点" htmlFor={`location-${event.id}`}>
                        <input
                          id={`location-${event.id}`}
                          className="input input-sm"
                          value={locationMap[event.id] ?? event.location ?? ""}
                          onChange={(e) =>
                            setLocationMap({ ...locationMap, [event.id]: e.target.value })
                          }
                        />
                      </Field>
                    </div>
                    <div className="item-actions">
                      <Button
                        size="sm"
                        icon="check"
                        disabled={busy}
                        onClick={() => void updateEvent(event, "confirmed")}
                      >
                        确认
                      </Button>
                      <Button
                        size="sm"
                        variant="secondary"
                        icon="x"
                        disabled={busy}
                        onClick={() => void updateEvent(event, "dismissed")}
                      >
                        忽略
                      </Button>
                      <Button
                        size="sm"
                        variant="danger-soft"
                        icon="trash"
                        disabled={busy}
                        onClick={() => void deleteEvent(event)}
                      >
                        删除
                      </Button>
                    </div>
                  </div>
                );
              })
            )}
          </div>
        </Card>
      </div>
    </main>
  );
}
