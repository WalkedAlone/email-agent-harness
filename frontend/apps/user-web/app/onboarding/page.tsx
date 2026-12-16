"use client";

import { createApiClient } from "@harness/api-client";
import { Button, Callout, Field, Icon, useToast } from "@harness/ui";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { useI18n } from "@/lib/i18n";
import { setTokens } from "@/lib/session";

export default function OnboardingPage() {
  const { t } = useI18n();
  const toast = useToast();
  const router = useRouter();
  const [step, setStep] = useState("");
  const [token, setToken] = useState("");
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [mfaSetupData, setMfaSetupData] = useState<{ secret: string; otpauth_uri: string } | null>(
    null,
  );
  const [mfaCode, setMfaCode] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    const storedToken = window.localStorage.getItem("harness_onboarding_token") ?? "";
    const storedStep = window.localStorage.getItem("harness_onboarding_step") ?? "change_password";
    setToken(storedToken);
    setStep(storedStep);
    if (!storedToken) setError("缺少初始化令牌，请重新登录。");
  }, []);

  useEffect(() => {
    if (step !== "mfa_setup" || !token || mfaSetupData) return;
    createApiClient()
      .mfaSetup(token)
      .then((data) => setMfaSetupData({ secret: data.secret, otpauth_uri: data.otpauth_uri }))
      .catch((caught) => setError(caught instanceof Error ? caught.message : t("loadFailed")));
  }, [step, token, mfaSetupData, t]);

  async function copyText(value: string, label: string) {
    try {
      await navigator.clipboard.writeText(value);
      toast.success(`${label}已复制`);
    } catch {
      toast.error("复制失败", "请手动选择文本后复制。");
    }
  }

  async function handleChangePassword(event: React.FormEvent) {
    event.preventDefault();
    setLoading(true);
    setError("");
    try {
      const result = await createApiClient().changePassword(token, currentPassword, newPassword);
      if (result.next_step === "mfa_setup" && result.onboarding_token) {
        window.localStorage.setItem("harness_onboarding_token", result.onboarding_token);
        window.localStorage.setItem("harness_onboarding_step", "mfa_setup");
        setToken(result.onboarding_token);
        setStep("mfa_setup");
        setCurrentPassword("");
        setNewPassword("");
        toast.success("密码已更新", "接下来绑定两步验证。");
      } else {
        toast.success("密码已修改", "请使用新密码重新登录。");
        router.push("/login");
      }
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : t("loadFailed"));
    } finally {
      setLoading(false);
    }
  }

  async function handleEnableMfa(event: React.FormEvent) {
    event.preventDefault();
    setLoading(true);
    setError("");
    try {
      const result = await createApiClient().mfaEnable(token, mfaCode);
      if (result.authenticated && result.access_token) {
        setTokens(result.access_token, result.refresh_token);
        window.localStorage.removeItem("harness_onboarding_token");
        window.localStorage.removeItem("harness_onboarding_step");
        toast.success("安全初始化完成");
        router.push("/inbox");
      } else {
        setError("MFA 启用失败，请重试。");
      }
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : t("loadFailed"));
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="auth-panel" style={{ minHeight: "100vh" }}>
      <div className="auth-card" style={{ maxWidth: 480 }}>
        <div className="auth-mobile-brand" style={{ display: "flex" }}>
          <span className="brand-mark">
            <Icon name="sparkles" size={18} />
          </span>
          企业邮件智能体
        </div>

        <div className="card card-pad">
          <div className="stepper">
            <div
              className={`step ${step === "change_password" ? "active" : step === "mfa_setup" ? "done" : ""}`}
            >
              <span className="step-dot">
                {step === "mfa_setup" ? <Icon name="check" size={13} /> : "1"}
              </span>
              设置新密码
            </div>
            <div className="step-line" />
            <div className={`step ${step === "mfa_setup" ? "active" : ""}`}>
              <span className="step-dot">2</span>
              绑定验证器
            </div>
          </div>

          {!token ? (
            <>
              <h1 className="auth-card-title" style={{ fontSize: 21 }}>
                安全初始化
              </h1>
              <p className="auth-card-subtitle">当前会话缺少初始化令牌。</p>
              <div className="mt-4">
                <Callout tone="danger">{error || "缺少初始化令牌，请重新登录。"}</Callout>
              </div>
              <Link
                href="/login"
                className="btn btn-primary btn-lg btn-block mt-4"
                style={{ textDecoration: "none" }}
              >
                <Icon name="arrow-left" size={16} />
                返回登录
              </Link>
            </>
          ) : null}

          {token && step === "change_password" ? (
            <>
              <h1 className="auth-card-title" style={{ fontSize: 21 }}>
                设置新密码
              </h1>
              <p className="auth-card-subtitle">
                首次登录需要修改初始密码，以保护你的邮箱与 AI 数据。
              </p>
              <form className="auth-form" onSubmit={handleChangePassword}>
                {error ? <Callout tone="danger">{error}</Callout> : null}
                <Field label={t("currentPassword")} htmlFor="current-password">
                  <input
                    id="current-password"
                    className="input input-lg"
                    type="password"
                    value={currentPassword}
                    onChange={(event) => setCurrentPassword(event.target.value)}
                    autoComplete="current-password"
                    required
                  />
                </Field>
                <Field
                  label={t("newPassword")}
                  htmlFor="new-password"
                  hint="至少 12 位，且包含大小写字母、数字、符号中的三类字符。"
                >
                  <input
                    id="new-password"
                    className="input input-lg"
                    type="password"
                    value={newPassword}
                    onChange={(event) => setNewPassword(event.target.value)}
                    autoComplete="new-password"
                    required
                  />
                </Field>
                <Button type="submit" size="lg" block loading={loading} iconRight="arrow-right">
                  {loading ? "提交中..." : t("changePassword")}
                </Button>
              </form>
            </>
          ) : null}

          {token && step === "mfa_setup" ? (
            <>
              <h1 className="auth-card-title" style={{ fontSize: 21 }}>
                {t("mfaSetup")}
              </h1>
              <p className="auth-card-subtitle">
                在 Google Authenticator 或 Microsoft Authenticator 中添加以下密钥或 URI，然后输入
                6 位验证码。
              </p>
              <form className="auth-form" onSubmit={handleEnableMfa}>
                {error ? <Callout tone="danger">{error}</Callout> : null}
                {mfaSetupData ? (
                  <>
                    <div className="field">
                      <span className="field-label">{t("mfaSecret")}</span>
                      <div className="code-block">
                        <span>{mfaSetupData.secret}</span>
                        <Button
                          variant="secondary"
                          size="sm"
                          icon="copy"
                          onClick={() => void copyText(mfaSetupData.secret, "密钥")}
                        >
                          复制
                        </Button>
                      </div>
                    </div>
                    <div className="field">
                      <span className="field-label">{t("otpauth")}</span>
                      <div className="code-block">
                        <span>{mfaSetupData.otpauth_uri}</span>
                        <Button
                          variant="secondary"
                          size="sm"
                          icon="copy"
                          onClick={() => void copyText(mfaSetupData.otpauth_uri, "URI")}
                        >
                          复制
                        </Button>
                      </div>
                    </div>
                  </>
                ) : (
                  <div className="loading-panel">
                    <span className="spinner" />
                    正在生成密钥…
                  </div>
                )}
                <Field label={t("mfaCode")} htmlFor="onboarding-mfa-code">
                  <input
                    id="onboarding-mfa-code"
                    className="input input-lg"
                    value={mfaCode}
                    onChange={(event) => setMfaCode(event.target.value.replace(/\D/g, "").slice(0, 6))}
                    inputMode="numeric"
                    autoComplete="one-time-code"
                    maxLength={6}
                    placeholder="000000"
                    required
                    style={{
                      letterSpacing: "0.4em",
                      textAlign: "center",
                      fontSize: 18,
                      fontVariantNumeric: "tabular-nums",
                    }}
                  />
                </Field>
                <Button type="submit" size="lg" block loading={loading} disabled={!mfaSetupData}>
                  {loading ? "验证中..." : t("enableMfa")}
                </Button>
              </form>
            </>
          ) : null}
        </div>
      </div>
    </div>
  );
}
