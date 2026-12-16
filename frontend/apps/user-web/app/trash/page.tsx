"use client";

import { createApiClient, type TrashMessage } from "@harness/api-client";
import { Button } from "@harness/ui";
import { useEffect, useState } from "react";

import { useI18n } from "@/lib/i18n";
import { getAccessToken, requireAccessToken } from "@/lib/session";

export default function TrashPage() {
  const { t } = useI18n();
  const [items, setItems] = useState<TrashMessage[]>([]);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  async function load() {
    const token = requireAccessToken();
    if (!token) return;
    try {
      setItems(await createApiClient().trash(token));
      setMessage("");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("loadFailed"));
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
      await load();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("loadFailed"));
    } finally {
      setBusy(false);
    }
  }

  async function purge(id: string) {
    const token = getAccessToken();
    if (!token) return;
    if (!window.confirm("永久删除后不可恢复，且会级联清理附件与派生日程/待办，确认继续？")) return;
    setBusy(true);
    try {
      await createApiClient().permanentlyDeleteMessage(token, id);
      await load();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("loadFailed"));
    } finally {
      setBusy(false);
    }
  }

  async function emptyAll() {
    const token = getAccessToken();
    if (!token) return;
    if (!window.confirm("清空回收站？处于法律保全的数据会被阻止删除。")) return;
    setBusy(true);
    try {
      const result = await createApiClient().emptyTrash(token);
      setMessage(JSON.stringify(result));
      await load();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("loadFailed"));
    } finally {
      setBusy(false);
    }
  }

  async function exportData() {
    const token = getAccessToken();
    if (!token) return;
    try {
      const data = await createApiClient().exportMyData(token);
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = "my-harness-data.json";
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
        <h1>回收站</h1>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <Button className="secondary" onClick={() => void exportData()}>
            导出我的数据
          </Button>
          <Button className="secondary" onClick={() => void emptyAll()} disabled={busy || items.length === 0}>
            清空回收站
          </Button>
          <Button onClick={() => void load()} disabled={busy}>
            刷新
          </Button>
        </div>
      </div>
      <p style={{ fontSize: 13, opacity: 0.75 }}>
        普通删除进入回收站，超过保留期或手动永久删除后会级联清理附件和派生日程/待办；法律保全期间禁止删除。
      </p>
      {message ? <p style={{ padding: 12, background: "#eef4ff", borderRadius: 8 }}>{message}</p> : null}
      {items.length === 0 ? (
        <div className="harness-card" style={{ opacity: 0.75 }}>
          回收站为空。
        </div>
      ) : (
        <div style={{ display: "grid", gap: 12 }}>
          {items.map((item) => (
            <div key={item.id} className="harness-card">
              <div style={{ display: "flex", justifyContent: "space-between", gap: 12, flexWrap: "wrap" }}>
                <div>
                  <strong>{item.subject || "(无主题)"}</strong>
                  <div style={{ fontSize: 13, opacity: 0.75 }}>
                    {item.from_address} · {item.account_email} · 删除时间：{item.deleted_at ?? "-"}
                  </div>
                  <p style={{ marginBottom: 0, fontSize: 13, opacity: 0.85 }}>{item.snippet}</p>
                </div>
                <div style={{ display: "flex", gap: 8, alignItems: "start" }}>
                  <Button onClick={() => void restore(item.id)} disabled={busy}>
                    恢复
                  </Button>
                  <Button className="secondary" onClick={() => void purge(item.id)} disabled={busy}>
                    永久删除
                  </Button>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </main>
  );
}
