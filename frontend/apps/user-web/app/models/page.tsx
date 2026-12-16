"use client";

import { createApiClient, type ModelsInfo } from "@harness/api-client";
import { Button } from "@harness/ui";
import { useEffect, useState } from "react";

import { useI18n } from "@/lib/i18n";
import { getAccessToken, requireAccessToken } from "@/lib/session";

export default function ModelsPage() {
  const { t } = useI18n();
  const [info, setInfo] = useState<ModelsInfo | null>(null);
  const [provider, setProvider] = useState("deepseek");
  const [apiKey, setApiKey] = useState("");
  const [label, setLabel] = useState("");
  const [baseUrl, setBaseUrl] = useState("");
  const [allowlist, setAllowlist] = useState("deepseek-chat");
  const [credentialId, setCredentialId] = useState("");
  const [modelName, setModelName] = useState("");
  const [useByok, setUseByok] = useState(false);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  async function load() {
    const token = requireAccessToken();
    if (!token) return;
    try {
      const data = await createApiClient().models(token);
      setInfo(data);
      setUseByok(Boolean(data.preference.use_byok));
      setCredentialId(data.preference.preferred_credential_id ?? "");
      setModelName(data.preference.preferred_model ?? "");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("loadFailed"));
    }
  }

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function addCredential(event: React.FormEvent) {
    event.preventDefault();
    const token = getAccessToken();
    if (!token) return;
    setBusy(true);
    setMessage("");
    try {
      const models = allowlist
        .split(/[,，\s]+/)
        .map((item) => item.trim())
        .filter(Boolean);
      await createApiClient().createModelCredential(token, {
        provider,
        api_key: apiKey,
        label,
        base_url: baseUrl.trim() || undefined,
        model_allowlist: models,
      });
      setApiKey("");
      setLabel("");
      setMessage("个人模型凭证已加密保存。");
      await load();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("loadFailed"));
    } finally {
      setBusy(false);
    }
  }

  async function removeCredential(id: string) {
    const token = getAccessToken();
    if (!token) return;
    if (!window.confirm("删除这个模型凭证？")) return;
    try {
      await createApiClient().deleteModelCredential(token, id);
      await load();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("loadFailed"));
    }
  }

  async function savePreference() {
    const token = getAccessToken();
    if (!token) return;
    setBusy(true);
    setMessage("");
    try {
      await createApiClient().updateModelPreference(token, {
        use_byok: useByok,
        preferred_credential_id: credentialId || undefined,
        preferred_model: modelName || undefined,
      });
      setMessage("模型偏好已更新。");
      await load();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("loadFailed"));
    } finally {
      setBusy(false);
    }
  }

  const selectedCredential = info?.credentials.find((item) => item.id === credentialId);
  const policy = info?.policy ?? {};

  return (
    <main>
      <h1>模型设置（公司默认模型 / 个人 BYOK）</h1>
      {message ? <p style={{ padding: 12, background: "#eef4ff", borderRadius: 8 }}>{message}</p> : null}

      <div className="harness-card">
        <h2>企业模型策略</h2>
        <p style={{ fontSize: 13, opacity: 0.8 }}>
          BYOK 开关：{String(policy.byok_enabled)} · 允许外部模型：{String(policy.allow_external_models)} · PII 脱敏：
          {String(policy.pii_masking_enabled)} · 允许附件全文发送：{String(policy.allow_attachment_full_text)}
        </p>
        <p style={{ fontSize: 13, opacity: 0.8 }}>
          可用模型：{(info?.models ?? []).map((item) => String(item.label ?? item.model)).join("、")}
        </p>
      </div>

      <div className="harness-card" style={{ marginTop: 20 }}>
        <h2>当前模型偏好</h2>
        <div style={{ display: "grid", gap: 12, maxWidth: 620 }}>
          <label style={{ display: "flex", gap: 8, alignItems: "center" }}>
            <input
              type="checkbox"
              checked={useByok}
              onChange={(event) => {
                setUseByok(event.target.checked);
                if (event.target.checked && info?.credentials.length) {
                  const first = info.credentials[0];
                  if (!credentialId) setCredentialId(first.id);
                  if (!modelName) setModelName(first.model_allowlist[0] ?? "");
                }
              }}
            />
            使用个人 BYOK 模型（关闭时使用公司默认模型）
          </label>
          <label>
            个人凭证
            <select
              value={credentialId}
              onChange={(event) => {
                setCredentialId(event.target.value);
                const credential = info?.credentials.find((item) => item.id === event.target.value);
                setModelName(credential?.model_allowlist[0] ?? "");
              }}
              style={{ display: "block", width: "100%", padding: 8, marginTop: 4 }}
            >
              <option value="">未选择</option>
              {(info?.credentials ?? []).map((credential) => (
                <option key={credential.id} value={credential.id}>
                  {credential.label} ({credential.provider})
                </option>
              ))}
            </select>
          </label>
          <label>
            模型名称
            <input
              value={modelName}
              onChange={(event) => setModelName(event.target.value)}
              list="model-options"
              style={{ display: "block", width: "100%", padding: 8, marginTop: 4 }}
            />
            <datalist id="model-options">
              {(selectedCredential?.model_allowlist ?? []).map((item) => (
                <option key={item} value={item} />
              ))}
            </datalist>
          </label>
          <Button onClick={() => void savePreference()} disabled={busy}>
            保存模型偏好
          </Button>
        </div>
      </div>

      <div className="harness-card" style={{ marginTop: 20 }}>
        <h2>我的模型凭证</h2>
        {(info?.credentials ?? []).length === 0 ? <p style={{ opacity: 0.7 }}>尚未添加个人模型凭证。</p> : null}
        <div style={{ display: "grid", gap: 8 }}>
          {(info?.credentials ?? []).map((credential) => (
            <div key={credential.id} style={{ display: "flex", justifyContent: "space-between", gap: 12, flexWrap: "wrap" }}>
              <div>
                <strong>{credential.label}</strong> · {credential.provider_display_name}
                <div style={{ fontSize: 12, opacity: 0.75 }}>
                  Key：{credential.api_key_masked} · Base URL：{credential.base_url} · 模型：
                  {credential.model_allowlist.join(", ") || "-"}
                </div>
              </div>
              <Button className="secondary" onClick={() => void removeCredential(credential.id)}>
                删除
              </Button>
            </div>
          ))}
        </div>
      </div>

      <div className="harness-card" style={{ marginTop: 20 }}>
        <h2>添加个人 BYOK 凭证</h2>
        <form onSubmit={addCredential} style={{ display: "grid", gap: 12, maxWidth: 620 }}>
          <label>
            服务商
            <select
              value={provider}
              onChange={(event) => {
                setProvider(event.target.value);
                const option = info?.providers.find((item) => item.provider === event.target.value);
                setAllowlist(option?.default_model ?? "");
              }}
              style={{ display: "block", width: "100%", padding: 8, marginTop: 4 }}
            >
              {(info?.providers ?? []).map((item) => (
                <option key={item.provider} value={item.provider} disabled={!item.enabled}>
                  {item.display_name}
                  {item.enabled ? "" : "（管理员未启用）"}
                </option>
              ))}
            </select>
          </label>
          <label>
            显示名称
            <input value={label} onChange={(e) => setLabel(e.target.value)} placeholder="我的 DeepSeek" style={{ display: "block", width: "100%", padding: 8, marginTop: 4 }} />
          </label>
          <label>
            API Key（加密保存，不再明文返回）
            <input type="password" value={apiKey} onChange={(e) => setApiKey(e.target.value)} required style={{ display: "block", width: "100%", padding: 8, marginTop: 4 }} />
          </label>
          <label>
            Base URL（可选，自定义网关时填写）
            <input value={baseUrl} onChange={(e) => setBaseUrl(e.target.value)} style={{ display: "block", width: "100%", padding: 8, marginTop: 4 }} />
          </label>
          <label>
            可用模型（逗号分隔）
            <input value={allowlist} onChange={(e) => setAllowlist(e.target.value)} style={{ display: "block", width: "100%", padding: 8, marginTop: 4 }} />
          </label>
          <Button type="submit" disabled={busy}>
            保存凭证
          </Button>
        </form>
      </div>
    </main>
  );
}
