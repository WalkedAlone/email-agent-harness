"use client";

import { createApiClient, type TrashMessage } from "@harness/api-client";
import {
  Avatar,
  Button,
  Callout,
  Card,
  EmptyState,
  Icon,
  PageHeader,
  Skeleton,
  formatDateTime,
  useConfirm,
  useToast,
} from "@harness/ui";
import { useEffect, useState } from "react";

import { useI18n } from "@/lib/i18n";
import { getAccessToken, requireAccessToken } from "@/lib/session";

export default function TrashPage() {
  const { t } = useI18n();
  const toast = useToast();
  const confirm = useConfirm();
  const [items, setItems] = useState<TrashMessage[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);

  async function load() {
    const token = requireAccessToken();
    if (!token) return;
    setLoading(true);
    try {
      setItems(await createApiClient().trash(token));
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

  async function restore(id: string) {
    const token = getAccessToken();
    if (!token) return;
    setBusy(true);
    try {
      await createApiClient().restoreMessage(token, id);
      toast.success("邮件已恢复");
      await load();
    } catch (caught) {
      toast.error("恢复失败", caught instanceof Error ? caught.message : t("loadFailed"));
    } finally {
      setBusy(false);
    }
  }

  async function purge(id: string) {
    const token = getAccessToken();
    if (!token) return;
    const ok = await confirm({
      title: "永久删除这封邮件？",
      description: "永久删除后不可恢复，并会级联清理附件与派生的待办/日程。",
      confirmLabel: "永久删除",
      danger: true,
    });
    if (!ok) return;
    setBusy(true);
    try {
      await createApiClient().permanentlyDeleteMessage(token, id);
      toast.success("邮件已永久删除");
      await load();
    } catch (caught) {
      toast.error("删除失败", caught instanceof Error ? caught.message : t("loadFailed"));
    } finally {
      setBusy(false);
    }
  }

  async function emptyAll() {
    const token = getAccessToken();
    if (!token) return;
    const ok = await confirm({
      title: "清空回收站？",
      description: "回收站中的所有邮件将被永久删除且不可恢复。处于法律保全中的数据会被阻止删除。",
      confirmLabel: "清空回收站",
      danger: true,
    });
    if (!ok) return;
    setBusy(true);
    try {
      const result = await createApiClient().emptyTrash(token);
      const summary = Object.entries(result)
        .map(([key, value]) =>
          `${key}: ${typeof value === "object" ? JSON.stringify(value) : String(value)}`,
        )
        .join(" · ");
      toast.success("回收站已清空", summary || undefined);
      await load();
    } catch (caught) {
      toast.error("清空失败", caught instanceof Error ? caught.message : t("loadFailed"));
    } finally {
      setBusy(false);
    }
  }

  async function exportData() {
    const token = getAccessToken();
    if (!token) return;
    try {
      const data = await createApiClient().exportMyData(token);
      const blob = new Blob([JSON.stringify(data, null, 2)], {
        type: "application/json;charset=utf-8",
      });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = "my-harness-data.json";
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
      toast.success("已导出我的数据", "JSON 文件已开始下载。");
    } catch (caught) {
      toast.error("导出失败", caught instanceof Error ? caught.message : t("loadFailed"));
    }
  }

  return (
    <main className="page">
      <PageHeader
        icon="trash"
        title="回收站"
        description="普通删除的邮件会进入回收站，超过保留期或手动永久删除后会级联清理附件和派生待办/日程。"
        actions={
          <>
            <Button variant="secondary" icon="download" onClick={() => void exportData()}>
              导出我的数据
            </Button>
            <Button
              variant="danger-soft"
              icon="trash"
              disabled={busy || items.length === 0}
              onClick={() => void emptyAll()}
            >
              清空回收站
            </Button>
            <Button variant="secondary" icon="refresh" loading={loading} onClick={() => void load()}>
              刷新
            </Button>
          </>
        }
      />

      <div className="mb-4">
        <Callout tone="info" icon="shield" title="保留与法律保全">
          回收站中的邮件受保留策略保护；处于法律保全（Legal Hold）期间的邮件禁止永久删除。
        </Callout>
      </div>

      {loading && items.length === 0 ? (
        <Card className="card-pad stack">
          {[0, 1, 2].map((index) => (
            <div key={index} className="flex gap-3 items-center">
              <Skeleton style={{ width: 36, height: 36, borderRadius: 10 }} />
              <div className="grow stack-sm">
                <Skeleton className="skeleton-line" style={{ width: "35%" }} />
                <Skeleton className="skeleton-line" style={{ width: "65%" }} />
              </div>
            </div>
          ))}
        </Card>
      ) : items.length === 0 ? (
        <Card>
          <EmptyState
            icon="trash"
            title="回收站为空"
            description="被移入回收站的邮件会显示在这里，可在保留期内恢复。"
          />
        </Card>
      ) : (
        <Card className="card-pad stack">
          {items.map((item) => (
            <div key={item.id} className="item-card">
              <div className="flex justify-between gap-3 wrap items-start">
                <div className="flex gap-3 items-start grow">
                  <Avatar name={item.from_address} />
                  <div className="grow">
                    <div className="item-title">{item.subject || "(无主题)"}</div>
                    <div className="item-desc">
                      {item.from_address}
                      {item.account_email ? ` · ${item.account_email}` : ""} · 删除于{" "}
                      {formatDateTime(item.deleted_at)}
                      {item.deleted_by ? ` · 操作人 ${item.deleted_by}` : ""}
                    </div>
                    <div className="text-sm text-secondary mt-2" style={{ lineHeight: 1.6 }}>
                      {item.snippet}
                    </div>
                  </div>
                </div>
                <div className="item-actions">
                  <Button
                    size="sm"
                    variant="secondary"
                    icon="rotate-ccw"
                    disabled={busy}
                    onClick={() => void restore(item.id)}
                  >
                    恢复
                  </Button>
                  <Button
                    size="sm"
                    variant="danger-soft"
                    icon="trash"
                    disabled={busy}
                    onClick={() => void purge(item.id)}
                  >
                    永久删除
                  </Button>
                </div>
              </div>
            </div>
          ))}
        </Card>
      )}
    </main>
  );
}
