"use client";

import { createApiClient, type ModelPolicy } from "@harness/api-client";
import {
  Badge,
  Button,
  Callout,
  Card,
  Field,
  Icon,
  PageHeader,
  Skeleton,
  useToast,
} from "@harness/ui";
import { useEffect, useState } from "react";

import { requireAdminToken } from "@/lib/session";

const PROVIDERS = [
  { key: "deepseek", label: "DeepSeek", hint: "默认模型 deepseek-chat" },
  { key: "openai", label: "OpenAI", hint: "默认模型 gpt-4o-mini" },
  { key: "gemini", label: "Google Gemini", hint: "默认模型 gemini-2.0-flash" },
  { key: "anthropic", label: "Anthropic Claude", hint: "默认模型 claude-3-5-sonnet-latest" },
  { key: "custom", label: "自定义 OpenAI 兼容网关", hint: "由用户填写 Base URL" },
] as const;

export default function AdminModelsPage() {
  const toast = useToast();
  const [policy, setPolicy] = useState<ModelPolicy | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [allowExternal, setAllowExternal] = useState(true);
  const [byokEnabled, setByokEnabled] = useState(true);
  const [piiMasking, setPiiMasking] = useState(true);
  const [attachmentFullText, setAttachmentFullText] = useState(false);
  const [companyModel, setCompanyModel] = useState("");
  const [allowedProviders, setAllowedProviders] = useState<string[]>([]);

  function applyPolicy(data: ModelPolicy) {
    setPolicy(data);
    setAllowExternal(Boolean(data.allow_external_models));
    setByokEnabled(Boolean(data.byok_enabled));
    setPiiMasking(Boolean(data.pii_masking_enabled));
    setAttachmentFullText(Boolean(data.allow_attachment_full_text));
    setCompanyModel(typeof data.company_model === "string" ? data.company_model : "");
    setAllowedProviders(
      Array.isArray(data.allowed_byok_providers)
        ? data.allowed_byok_providers.map((item) => String(item))
        : [],
    );
  }

  async function load() {
    const token = requireAdminToken();
    if (!token) return;
    setLoading(true);
    try {
      const data = await createApiClient().adminModelPolicy(token);
      applyPolicy(data);
      setError("");
    } catch (caught) {
      const detail = caught instanceof Error ? caught.message : "加载失败";
      setError(detail);
      toast.error("加载模型策略失败", detail);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function toggleProvider(key: string) {
    setAllowedProviders((current) =>
      current.includes(key) ? current.filter((item) => item !== key) : [...current, key],
    );
  }

  async function save() {
    const token = requireAdminToken();
    if (!token) return;
    setSaving(true);
    try {
      const updated = await createApiClient().adminUpdateModelPolicy(token, {
        allow_external_models: allowExternal,
        byok_enabled: byokEnabled,
        pii_masking_enabled: piiMasking,
        allow_attachment_full_text: attachmentFullText,
        company_model: companyModel.trim(),
        allowed_byok_providers: allowedProviders,
      });
      applyPolicy(updated);
      toast.success("模型策略已保存", "策略变更已写入审计日志并立即生效。");
    } catch (caught) {
      toast.error("保存失败", caught instanceof Error ? caught.message : undefined);
    } finally {
      setSaving(false);
    }
  }

  return (
    <main className="page">
      <PageHeader
        icon="cpu"
        title="模型策略"
        description="配置企业默认模型、员工 BYOK 开关、外部模型访问、PII 脱敏与附件全文发送策略。"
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

      {loading && !policy ? (
        <Card className="card-pad">
          <div className="loading-panel">
            <span className="spinner" />
            正在加载模型策略…
          </div>
        </Card>
      ) : null}

      {policy ? (
        <div className="grid grid-2" style={{ alignItems: "start" }}>
          <Card>
            <div className="card-header">
              <h2 className="card-title">
                <Icon name="settings" size={16} className="card-title-icon" />
                策略配置
              </h2>
              <Badge tone="primary">管理员可编辑</Badge>
            </div>
            <div className="card-body stack">
              <label className="check-card">
                <input
                  type="checkbox"
                  checked={allowExternal}
                  onChange={(event) => setAllowExternal(event.target.checked)}
                />
                <span className="check-card-body">
                  <span className="check-card-title">允许外部模型服务</span>
                  <span className="check-card-hint">
                    关闭后仅允许企业内网或自建模型网关，阻断对公网模型 API 的调用。
                  </span>
                </span>
              </label>

              <label className="check-card">
                <input
                  type="checkbox"
                  checked={byokEnabled}
                  onChange={(event) => setByokEnabled(event.target.checked)}
                />
                <span className="check-card-body">
                  <span className="check-card-title">允许员工使用个人 BYOK 凭证</span>
                  <span className="check-card-hint">
                    开启后员工可自行添加模型 API Key，并使用个人额度调用，不计入企业配额。
                  </span>
                </span>
              </label>

              <label className="check-card">
                <input
                  type="checkbox"
                  checked={piiMasking}
                  onChange={(event) => setPiiMasking(event.target.checked)}
                />
                <span className="check-card-body">
                  <span className="check-card-title">PII 脱敏</span>
                  <span className="check-card-hint">
                    发送给模型前自动遮盖手机号、邮箱、身份证与银行卡号等敏感信息。
                  </span>
                </span>
              </label>

              <label className="check-card">
                <input
                  type="checkbox"
                  checked={attachmentFullText}
                  onChange={(event) => setAttachmentFullText(event.target.checked)}
                />
                <span className="check-card-body">
                  <span className="check-card-title">允许附件全文发送给模型</span>
                  <span className="check-card-hint">
                    默认关闭，仅发送附件摘要；开启后将把提取出的附件文本一并发送给模型。
                  </span>
                </span>
              </label>

              <Field
                label="公司默认模型"
                htmlFor="company-model"
                hint="用户未启用 BYOK 时使用该模型；需与企业模型网关配置一致。"
              >
                <input
                  id="company-model"
                  className="input"
                  value={companyModel}
                  onChange={(event) => setCompanyModel(event.target.value)}
                  placeholder="例如 deepseek-chat"
                />
              </Field>

              <div>
                <div className="section-label">允许的 BYOK 服务商</div>
                <div className="grid grid-2" style={{ gap: 10 }}>
                  {PROVIDERS.map((provider) => (
                    <label key={provider.key} className="check-card">
                      <input
                        type="checkbox"
                        checked={allowedProviders.includes(provider.key)}
                        onChange={() => toggleProvider(provider.key)}
                      />
                      <span className="check-card-body">
                        <span className="check-card-title">{provider.label}</span>
                        <span className="check-card-hint">{provider.hint}</span>
                      </span>
                    </label>
                  ))}
                </div>
              </div>

              <div className="form-actions">
                <Button icon="check" loading={saving} onClick={() => void save()}>
                  保存策略
                </Button>
                <Button
                  variant="secondary"
                  icon="rotate-ccw"
                  disabled={saving}
                  onClick={() => applyPolicy(policy)}
                >
                  重置修改
                </Button>
              </div>
            </div>
          </Card>

          <div className="stack">
            <Card className="card-pad">
              <h2 className="card-title mb-3">
                <Icon name="layers" size={16} className="card-title-icon" />
                当前生效策略
              </h2>
              <div className="stack-sm">
                <div className="flex justify-between gap-3 items-center wrap">
                  <span className="text-sm text-muted">公司默认模型</span>
                  <span className="chip mono">{policy.company_model || "未配置"}</span>
                </div>
                {typeof policy.company_provider_mode === "string" ? (
                  <div className="flex justify-between gap-3 items-center wrap">
                    <span className="text-sm text-muted">模型提供方模式</span>
                    <Badge tone="info">{policy.company_provider_mode}</Badge>
                  </div>
                ) : null}
                <div className="flex justify-between gap-3 items-center wrap">
                  <span className="text-sm text-muted">外部模型服务</span>
                  <Badge tone={policy.allow_external_models ? "success" : "neutral"} dot>
                    {policy.allow_external_models ? "已允许" : "已禁止"}
                  </Badge>
                </div>
                <div className="flex justify-between gap-3 items-center wrap">
                  <span className="text-sm text-muted">员工 BYOK</span>
                  <Badge tone={policy.byok_enabled ? "success" : "neutral"} dot>
                    {policy.byok_enabled ? "已开启" : "已关闭"}
                  </Badge>
                </div>
                <div className="flex justify-between gap-3 items-center wrap">
                  <span className="text-sm text-muted">PII 脱敏</span>
                  <Badge tone={policy.pii_masking_enabled ? "success" : "warning"} dot>
                    {policy.pii_masking_enabled ? "已开启" : "未开启"}
                  </Badge>
                </div>
                <div className="flex justify-between gap-3 items-center wrap">
                  <span className="text-sm text-muted">附件全文发送</span>
                  <Badge tone={policy.allow_attachment_full_text ? "warning" : "neutral"} dot>
                    {policy.allow_attachment_full_text ? "已允许" : "默认禁止"}
                  </Badge>
                </div>
                <div className="divider" style={{ margin: "6px 0" }} />
                <div>
                  <div className="section-label" style={{ marginBottom: 6 }}>
                    可用 BYOK 服务商
                  </div>
                  <div className="flex gap-2 wrap">
                    {allowedProviders.length === 0 ? (
                      <span className="text-sm text-muted">未允许任何服务商</span>
                    ) : (
                      allowedProviders.map((key) => {
                        const provider = PROVIDERS.find((item) => item.key === key);
                        return (
                          <span key={key} className="chip chip-outline">
                            <Icon name="key" size={12} />
                            {provider?.label ?? key}
                          </span>
                        );
                      })
                    )}
                  </div>
                </div>
              </div>
            </Card>

            <Callout tone="warning" title="安全提示">
              关闭 PII 脱敏或开启附件全文发送会增加敏感信息外发的风险，请结合企业数据安全要求谨慎调整；
              所有策略变更都会记录到审计日志。
            </Callout>
          </div>
        </div>
      ) : null}
    </main>
  );
}
