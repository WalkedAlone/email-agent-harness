"use client";

import { createApiClient, type ExtractedEvent, type ExtractedTask } from "@harness/api-client";
import { Button } from "@harness/ui";
import { useEffect, useState } from "react";

import { useI18n } from "@/lib/i18n";
import { getAccessToken, requireAccessToken } from "@/lib/session";

function isoValue(value: string): string | null {
  if (!value) return null;
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return null;
  return date.toISOString();
}

export default function TasksPage() {
  const { t } = useI18n();
  const [status, setStatus] = useState("");
  const [tasks, setTasks] = useState<ExtractedTask[]>([]);
  const [events, setEvents] = useState<ExtractedEvent[]>([]);
  const [dueMap, setDueMap] = useState<Record<string, string>>({});
  const [startMap, setStartMap] = useState<Record<string, string>>({});
  const [endMap, setEndMap] = useState<Record<string, string>>({});
  const [locationMap, setLocationMap] = useState<Record<string, string>>({});
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  async function load(nextStatus = status) {
    const token = requireAccessToken();
    if (!token) return;
    try {
      const data = await createApiClient().extractions(token, nextStatus || undefined);
      setTasks(data.tasks);
      setEvents(data.events);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("loadFailed"));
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
    setMessage("");
    try {
      const body: Record<string, unknown> = { status: nextStatus };
      const due = isoValue(dueMap[task.id] ?? "");
      if (due) body.due_at = due;
      await createApiClient().updateExtractedTask(token, task.id, body);
      await load();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("loadFailed"));
    } finally {
      setBusy(false);
    }
  }

  async function updateEvent(event: ExtractedEvent, nextStatus: string) {
    const token = getAccessToken();
    if (!token) return;
    setBusy(true);
    setMessage("");
    try {
      const body: Record<string, unknown> = { status: nextStatus };
      const startAt = isoValue(startMap[event.id] ?? "");
      const endAt = isoValue(endMap[event.id] ?? "");
      if (startAt) body.start_at = startAt;
      if (endAt) body.end_at = endAt;
      if (locationMap[event.id] !== undefined) body.location = locationMap[event.id];
      await createApiClient().updateExtractedEvent(token, event.id, body);
      await load();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("loadFailed"));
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
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("loadFailed"));
    }
  }

  return (
    <main>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
        <h1>待办与日程</h1>
        <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
          <select value={status} onChange={(e) => setStatus(e.target.value)} style={{ padding: 6 }}>
            <option value="">全部</option>
            <option value="candidate">待确认</option>
            <option value="confirmed">已确认</option>
            <option value="dismissed">已忽略</option>
          </select>
          <Button onClick={() => void load()} disabled={busy}>
            刷新
          </Button>
          <Button className="secondary" onClick={() => void exportIcal()}>
            导出 iCal（已确认）
          </Button>
        </div>
      </div>
      {message ? <p style={{ padding: 12, background: "#eef4ff", borderRadius: 8 }}>{message}</p> : null}

      <div className="harness-card" style={{ marginTop: 16 }}>
        <h2>待办事项</h2>
        {tasks.length === 0 ? <p style={{ opacity: 0.7 }}>暂无待办。可在邮件线程详情页点击“提取待办与日程”。</p> : null}
        <div style={{ display: "grid", gap: 12 }}>
          {tasks.map((task) => (
            <div key={task.id} style={{ border: "1px solid var(--border)", borderRadius: 8, padding: 12 }}>
              <div style={{ display: "flex", justifyContent: "space-between", gap: 12, flexWrap: "wrap" }}>
                <div>
                  <strong>{task.title}</strong> · {task.status}
                  <div style={{ fontSize: 13, opacity: 0.8 }}>{task.description}</div>
                  <div style={{ fontSize: 12, opacity: 0.7 }}>
                    置信度：{task.confidence ?? "-"} · 截止：{task.due_at ?? "未识别"}
                  </div>
                </div>
                <div style={{ display: "flex", gap: 8, alignItems: "end", flexWrap: "wrap" }}>
                  <label>
                    截止时间
                    <input
                      type="datetime-local"
                      value={dueMap[task.id] ?? ""}
                      onChange={(e) => setDueMap({ ...dueMap, [task.id]: e.target.value })}
                      style={{ display: "block", padding: 6, marginTop: 4 }}
                    />
                  </label>
                  <Button onClick={() => void updateTask(task, "confirmed")} disabled={busy}>
                    确认
                  </Button>
                  <Button className="secondary" onClick={() => void updateTask(task, "dismissed")} disabled={busy}>
                    忽略
                  </Button>
                </div>
              </div>
            </div>
          ))}
        </div>
      </div>

      <div className="harness-card" style={{ marginTop: 20 }}>
        <h2>会议与日程</h2>
        {events.length === 0 ? <p style={{ opacity: 0.7 }}>暂无日程候选。</p> : null}
        <div style={{ display: "grid", gap: 12 }}>
          {events.map((event) => (
            <div key={event.id} style={{ border: "1px solid var(--border)", borderRadius: 8, padding: 12 }}>
              <div style={{ display: "flex", justifyContent: "space-between", gap: 12, flexWrap: "wrap" }}>
                <div>
                  <strong>{event.title}</strong> · {event.status}
                  <div style={{ fontSize: 13, opacity: 0.8 }}>{event.description}</div>
                  <div style={{ fontSize: 12, opacity: 0.7 }}>
                    开始：{event.start_at ?? "未识别"} · 地点：{event.location ?? "-"}
                    {event.meeting_url ? ` · 链接：${event.meeting_url}` : ""}
                  </div>
                </div>
                <div style={{ display: "flex", gap: 8, alignItems: "end", flexWrap: "wrap" }}>
                  <label>
                    开始时间
                    <input
                      type="datetime-local"
                      value={startMap[event.id] ?? ""}
                      onChange={(e) => setStartMap({ ...startMap, [event.id]: e.target.value })}
                      style={{ display: "block", padding: 6, marginTop: 4 }}
                    />
                  </label>
                  <label>
                    结束时间
                    <input
                      type="datetime-local"
                      value={endMap[event.id] ?? ""}
                      onChange={(e) => setEndMap({ ...endMap, [event.id]: e.target.value })}
                      style={{ display: "block", padding: 6, marginTop: 4 }}
                    />
                  </label>
                  <label>
                    地点
                    <input
                      value={locationMap[event.id] ?? event.location ?? ""}
                      onChange={(e) => setLocationMap({ ...locationMap, [event.id]: e.target.value })}
                      style={{ display: "block", padding: 6, marginTop: 4 }}
                    />
                  </label>
                  <Button onClick={() => void updateEvent(event, "confirmed")} disabled={busy}>
                    确认
                  </Button>
                  <Button className="secondary" onClick={() => void updateEvent(event, "dismissed")} disabled={busy}>
                    忽略
                  </Button>
                </div>
              </div>
            </div>
          ))}
        </div>
      </div>
    </main>
  );
}
