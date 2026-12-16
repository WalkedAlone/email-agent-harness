"use client";

import { createApiClient, type ModelsInfo } from "@harness/api-client";
import {
  Badge,
  Button,
  Callout,
  Card,
  EmptyState,
  Field,
  Icon,
  PageHeader,
  formatDateTime,
  useConfirm,
  useToast,
  type IconName,
} from "@harness/ui";
import { useEffect, useState } from "react";

import { useI18n } from "@/lib/i18n";
import { getAccessToken, requireAccessToken } from "@/lib/session";

function policyValue(policy: Record<string, unknown>, key: string, fallback = true): boolean {
  const value = policy[key];
  if (typeof value === "boolean") return value;
  return fallback;
}

export default function ModelsPage() {
  const { t } = useI18n();
  const toast = useToast();
  const confirm = useConfirm();
  const [info, setInfo] = useState<ModelsInfo | null>(null);
  const [loading, setLoading] = useState(true);
  const [provider, setProvider] = useState("deepseek");
  const [apiKey, setApiKey] = useState("");
  const [label, setLabel] = useState("");
  const [baseUrl, setBaseUrl] = useState("");
  const [allowlist, setAllowlist] = useState("deepseek-chat");
  const [credentialId, setCredentialId] = useState("");
  const [modelName, setModelName] = useState("");
  const [useByok, setUseByok] = useState(false);
  const [busy, setBusy] = useState(false);

  async function load() {
    const token = requireAccessToken();
    if (!token) return;
    setLoading(true);
    try {
      const data = await createApiClient().models(token);
      setInfo(data);
      setUseByok(Boolean(data.preference.use_byok));
      setCredentialId(data.preference.preferred_credential_id ?? "");
      setModelName(data.preference.preferred_model ?? "");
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

  async function addCredential(event: React.FormEvent) {
    event.preventDefault();
    const token = getAccessToken();
    if (!token) return;
    setBusy(true);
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
      toast.success("个人模型凭证已加密保存");
      await load();
    } catch (caught) {
      toast.error("保存凭证失败", caught instanceof Error ? caught.message : t("loadFailed"));
    } finally {
      setBusy(false);
    }
  }

  async function removeCredential(id: string) {
    const token = getAccessToken();
    if (!token) return;
    const ok = await confirm({
      title: "删除这个模型凭证？",
      description: "删除后使用该凭证的模型偏好将失效，API Key 无法找回。",
      confirmLabel: "删除",
      danger: true,
    });
    if (!ok) return;
    try {
      await createApiClient().deleteModelCredential(token, id);
      toast.success("模型凭证已删除");
      await load();
    } catch (caught) {
      toast.error("删除失败", caught instanceof Error ? caught.message : t("loadFailed"));
    }
  }

  async function savePreference() {
    const token = getAccessToken();
    if (!token) return;
    setBusy(true);
    try {
      await createApiClient().updateModelPreference(token, {
        use_byok: useByok,
        preferred_credential_id: credentialId || undefined,
        preferred_model: modelName || undefined,
      });
      toast.success("模型偏好已更新");
      await load();
    } catch (caught) {
      toast.error("保存失败", caught instanceof Error ? caught.message : t("loadFailed"));
    } finally {
      setBusy(false);
    }
  }

  const selectedCredential = info?.credentials.find((item) => item.id === credentialId);
  const policy = info?.policy ?? {};
  const policyTiles: Array<{ label: string; icon: IconName; enabled: boolean; hint: string }> = [
    {
      label: "BYOK 开关",
      icon: "key",
      enabled: policyValue(policy, "byok_enabled"),
      hint: "允许员工使用自己的模型凭证",
    },
    {
      label: "允许外部模型",
      icon: "globe",
      enabled: policyValue(policy, "allow_external_models"),
      hint: "允许调用企业外部模型服务",
    },
    {
      label: "PII 脱敏",
      icon: "shield",
      enabled: policyValue(policy, "pii_masking_enabled"),
      hint: "发送模型前自动遮盖敏感信息",
    },
    {
      label: "附件全文发送",
      icon: "paperclip",
      enabled: policyValue(policy, "allow_attachment_full_text", false),
      hint: "是否允许将附件全文发送给模型",
    },
  ];

  return (
    <main className="page">
      <PageHeader
        icon="cpu"
        title="模型设置"
        description="查看企业模型策略，配置个人模型偏好与 BYOK 凭证。API Key 加密存储，仅展示掩码。"
        actions={
          <Button variant="secondary" icon="refresh" loading={loading} onClick={() => void load()}>
            刷新
          </Button>
        }
      />

      {loading && !info ? (
        <Card className="card-pad">
          <div className="loading-panel">
            <span className="spinner" />
            正在加载模型策略…
          </div>
        </Card>
      ) : null}

      {info ? (
        <>
          <Card className="card-pad mb-4">
            <div className="flex justify-between items-center wrap gap-2 mb-3">
              <h2 className="card-title">
                <Icon name="shield" size={16} className="card-title-icon" />
                企业模型策略
              </h2>
              <span className="text-xs text-faint">由管理员统一配置，只读</span>
            </div>
            <div className="grid grid-stats">
              {policyTiles.map((tile) => (
                <div key={tile.label} className="item-card">
                  <div className="flex gap-2 items-center">
                    <span className="stat-icon" style={{ width: 28, height: 28 }}>
                      <Icon name={tile.icon} size={14} />
                    </span>
                    <span className="text-sm font-semibold" style={{ color: "var(--fg)" }}>
                      {tile.label}
                    </span>
                  </div>
                  <div className="flex gap-2 items-center wrap">
                    <Badge tone={tile.enabled ? "success" : "neutral"} dot>
                      {tile.enabled ? "已开启" : "未开启"}
                    </Badge>
                    <span className="text-xs text-faint">{tile.hint}</span>
                  </div>
                </div>
              ))}
            </div>
            <div className="mt-4">
              <div className="section-label">可用模型</div>
              <div className="flex gap-2 wrap">
                {(info.models ?? []).length === 0 ? (
                  <span className="text-sm text-muted">暂无可用模型</span>
                ) : (
                  (info.models ?? []).map((item, index) => (
                    <span key={index} className="chip chip-outline">
                      <Icon name="cpu" size={12} />
                      {String(item.label ?? item.model ?? item.id ?? "模型")}
                    </span>
                  ))
                )}
              </div>
            </div>
          </Card>

          <div className="grid grid-2 mb-4">
            <Card>
              <div className="card-header">
                <h2 className="card-title">
                  <Icon name="settings" size={16} className="card-title-icon" />
                  当前模型偏好
                </h2>
                <Badge tone={useByok ? "primary" : "neutral"}>
                  {useByok ? "个人 BYOK" : "公司默认模型"}
                </Badge>
              </div>
              <div className="card-body stack">
                <label className="check-card">
                  <input
                    type="checkbox"
                    checked={useByok}
                    onChange={(event) => {
                      setUseByok(event.target.checked);
                      if (event.target.checked && info.credentials.length > 0) {
                        const first = info.credentials[0];
                        if (!credentialId) setCredentialId(first.id);
                        if (!modelName) setModelName(first.model_allowlist[0] ?? "");
                      }
                    }}
                  />
                  <span className="check-card-body">
                    <span className="check-card-title">使用个人 BYOK 模型</span>
                    <span className="check-card-hint">
                      关闭时使用公司默认模型；开启后使用下方选择的个人凭证与模型。
                    </span>
                  </span>
                </label>
                <Field label="个人凭证" htmlFor="model-credential">
                  <select
                    id="model-credential"
                    className="select"
                    value={credentialId}
                    onChange={(event) => {
                      setCredentialId(event.target.value);
                      const credential = info.credentials.find(
                        (item) => item.id === event.target.value,
                      );
                      setModelName(credential?.model_allowlist[0] ?? "");
                    }}
                  >
                    <option value="">未选择</option>
                    {info.credentials.map((credential) => (
                      <option key={credential.id} value={credential.id}>
                        {credential.label} ({credential.provider})
                      </option>
                    ))}
                  </select>
                </Field>
                <Field
                  label="模型名称"
                  htmlFor="model-name"
                  hint={
                    (selectedCredential?.model_allowlist ?? []).length > 0
                      ? `该凭证允许的模型：${selectedCredential?.model_allowlist.join(", ")}`
                      : "选择凭证后可从允许列表中选择模型"
                  }
                >
                  <input
                    id="model-name"
                    className="input"
                    value={modelName}
                    onChange={(event) => setModelName(event.target.value)}
                    list="model-options"
                    placeholder="例如 deepseek-chat"
                  />
                  <datalist id="model-options">
                    {(selectedCredential?.model_allowlist ?? []).map((item) => (
                      <option key={item} value={item} />
                    ))}
                  </datalist>
                </Field>
                <div className="form-actions">
                  <Button icon="check" loading={busy} onClick={() => void savePreference()}>
                    保存模型偏好
                  </Button>
                </div>
              </div>
            </Card>

            <Card className="list-card">
              <div className="card-header">
                <h2 className="card-title">
                  <Icon name="key" size={16} className="card-title-icon" />
                  我的模型凭证
                </h2>
                <Badge>{info.credentials.length}</Badge>
              </div>
              {info.credentials.length === 0 ? (
                <EmptyState
                  icon="key"
                  title="尚未添加个人模型凭证"
                  description="在下方添加自己的模型 API Key，即可在个人偏好中切换使用 BYOK 模型。"
                />
              ) : (
                <div className="card-body stack">
                  {info.credentials.map((credential) => (
                    <div key={credential.id} className="item-card">
                      <div className="item-title">
                        <span className="grow">{credential.label}</span>
                        <Badge tone="primary">{credential.provider_display_name}</Badge>
                        <Badge tone={credential.enabled ? "success" : "neutral"} dot>
                          {credential.enabled ? "已启用" : "已停用"}
                        </Badge>
                      </div>
                      <div className="item-meta-row">
                        <span className="chip mono">{credential.api_key_masked}</span>
                        <span className="chip">
                          <Icon name="globe" size={12} />
                          {credential.base_url}
                        </span>
                      </div>
                      <div className="item-meta-row">
                        {credential.model_allowlist.length > 0 ? (
                          credential.model_allowlist.map((model) => (
                            <span key={model} className="chip chip-outline">
                              <Icon name="cpu" size={12} />
                              {model}
                            </span>
                          ))
                        ) : (
                          <span className="text-xs text-faint">未限制模型</span>
                        )}
                      </div>
                      <div className="item-actions">
                        <span className="text-xs text-faint grow">
                          创建于 {formatDateTime(credential.created_at)}
                        </span>
                        <Button
                          size="sm"
                          variant="danger-soft"
                          icon="trash"
                          onClick={() => void removeCredential(credential.id)}
                        >
                          删除
                        </Button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </Card>
          </div>

          <Card>
            <div className="card-header">
              <h2 className="card-title">
                <Icon name="plus" size={16} className="card-title-icon" />
                添加个人 BYOK 凭证
              </h2>
            </div>
            <div className="card-body">
              <Callout tone="info" title="凭证安全说明">
                API Key 会使用服务端密钥加密存储，接口与页面仅返回掩码，不会回显明文。
              </Callout>
              <form className="stack mt-4" onSubmit={addCredential} style={{ maxWidth: 720 }}>
                <div className="form-grid">
                  <Field label="服务商" htmlFor="credential-provider">
                    <select
                      id="credential-provider"
                      className="select"
                      value={provider}
                      onChange={(event) => {
                        setProvider(event.target.value);
                        const option = info.providers.find(
                          (item) => item.provider === event.target.value,
                        );
                        setAllowlist(option?.default_model ?? "");
                      }}
                    >
                      {info.providers.map((item) => (
                        <option key={item.provider} value={item.provider} disabled={!item.enabled}>
                          {item.display_name}
                          {item.enabled ? "" : "（管理员未启用）"}
                        </option>
                      ))}
                    </select>
                  </Field>
                  <Field label="显示名称" htmlFor="credential-label">
                    <input
                      id="credential-label"
                      className="input"
                      value={label}
                      onChange={(event) => setLabel(event.target.value)}
                      placeholder="例如：我的 DeepSeek"
                    />
                  </Field>
                </div>
                <div className="form-grid">
                  <Field label="API Key" htmlFor="credential-key">
                    <input
                      id="credential-key"
                      className="input mono"
                      type="password"
                      value={apiKey}
                      onChange={(event) => setApiKey(event.target.value)}
                      placeholder="sk-..."
                      autoComplete="new-password"
                      required
                    />
                  </Field>
                  <Field
                    label="Base URL"
                    htmlFor="credential-base"
                    optional
                    hint="自定义网关或代理时填写，留空使用服务商默认地址"
                  >
                    <input
                      id="credential-base"
                      className="input"
                      value={baseUrl}
                      onChange={(event) => setBaseUrl(event.target.value)}
                      placeholder="https://api.deepseek.com"
                    />
                  </Field>
                </div>
                <Field label="可用模型" htmlFor="credential-models" hint="多个模型用逗号分隔">
                  <input
                    id="credential-models"
                    className="input"
                    value={allowlist}
                    onChange={(event) => setAllowlist(event.target.value)}
                    placeholder="deepseek-chat, deepseek-reasoner"
                  />
                </Field>
                <div className="form-actions">
                  <Button type="submit" icon="key" loading={busy}>
                    保存凭证
                  </Button>
                </div>
              </form>
            </div>
          </Card>
        </>
      ) : null}
    </main>
  );
}
