"use client";

import { createApiClient } from "@harness/api-client";
import { Button, Callout, Field, Icon } from "@harness/ui";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { useI18n } from "@/lib/i18n";
import { setTokens } from "@/lib/session";

const HERO_POINTS = [
  {
    icon: "inbox",
    title: "统一收件箱",
    description: "企业邮箱、QQ / 163 与自定义 IMAP 邮箱在一处管理",
  },
  {
    icon: "sparkles",
    title: "可溯源 AI 问答",
    description: "每个回答都附带引用邮件，关键结论随时可核对",
  },
  {
    icon: "zap",
    title: "草稿、规则与待办",
    description: "AI 草稿需人工确认发送，规则先预览再生效",
  },
  {
    icon: "shield",
    title: "安全与合规",
    description: "MFA、PII 脱敏、回收站、法律保全与完整审计",
  },
] as const;

export default function LoginPage() {
  const { t } = useI18n();
  const router = useRouter();
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [mfaChallenge, setMfaChallenge] = useState<string | null>(null);
  const [mfaCode, setMfaCode] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function handleLogin(event: React.FormEvent) {
    event.preventDefault();
    setLoading(true);
    setError("");
    try {
      const result = await createApiClient().login(identifier, password);
      if (result.authenticated && result.access_token) {
        setTokens(result.access_token, result.refresh_token);
        router.push("/inbox");
      } else if (result.onboarding_required && result.onboarding_token) {
        window.localStorage.setItem("harness_onboarding_token", result.onboarding_token);
        window.localStorage.setItem("harness_onboarding_step", result.next_step ?? "change_password");
        router.push("/onboarding");
      } else if (result.mfa_required && result.challenge_token) {
        setMfaChallenge(result.challenge_token);
        setMfaCode("");
        setError("");
      } else {
        setError("登录响应异常，请稍后重试。");
      }
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : t("loadFailed"));
    } finally {
      setLoading(false);
    }
  }

  async function handleMfaVerify(event: React.FormEvent) {
    event.preventDefault();
    if (!mfaChallenge) return;
    setLoading(true);
    setError("");
    try {
      const result = await createApiClient().mfaVerify(mfaChallenge, mfaCode);
      if (result.authenticated && result.access_token) {
        setTokens(result.access_token, result.refresh_token);
        router.push("/inbox");
      } else {
        setError("MFA 验证未通过，请检查验证码后重试。");
      }
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : t("loadFailed"));
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="auth-layout">
      <section className="auth-hero">
        <div className="auth-hero-content">
          <div className="auth-hero-brand">
            <span className="brand-mark">
              <Icon name="sparkles" size={18} />
            </span>
            Harness · 企业邮件智能体
          </div>
          <h1 className="auth-hero-title">
            让企业邮件处理
            <br />
            <span className="gradient-text">从收件箱开始自动化</span>
          </h1>
          <p className="auth-hero-desc">
            聚合多个企业邮箱与私人邮箱，用可溯源的 AI 问答、摘要、草稿与自动化规则，
            把时间还给真正重要的工作。
          </p>
          <div className="auth-hero-points">
            {HERO_POINTS.map((point) => (
              <div key={point.title} className="auth-hero-point">
                <span className="auth-hero-point-icon">
                  <Icon name={point.icon} size={15} />
                </span>
                <div>
                  <strong>{point.title}</strong>
                  <span>{point.description}</span>
                </div>
              </div>
            ))}
          </div>
        </div>
        <div className="auth-hero-footer">
          <span>© {new Date().getFullYear()} Harness</span>
          <span>企业级邮件智能体工作台</span>
        </div>
      </section>

      <section className="auth-panel">
        <div className="auth-card">
          <div className="auth-mobile-brand">
            <span className="brand-mark">
              <Icon name="sparkles" size={18} />
            </span>
            企业邮件智能体
          </div>

          {mfaChallenge ? (
            <>
              <div className="modal-icon modal-icon-primary" style={{ width: 44, height: 44 }}>
                <Icon name="shield" size={21} />
              </div>
              <h1 className="auth-card-title">两步验证</h1>
              <p className="auth-card-subtitle">
                输入身份验证器（Google / Microsoft Authenticator）中的 6 位动态验证码。
              </p>
              <form className="auth-form" onSubmit={handleMfaVerify}>
                {error ? <Callout tone="danger">{error}</Callout> : null}
                <Field label={t("mfaCode")} htmlFor="mfa-code">
                  <input
                    id="mfa-code"
                    className="input input-lg"
                    value={mfaCode}
                    onChange={(event) => setMfaCode(event.target.value.replace(/\D/g, "").slice(0, 6))}
                    inputMode="numeric"
                    autoComplete="one-time-code"
                    maxLength={6}
                    placeholder="000000"
                    required
                    autoFocus
                    style={{
                      letterSpacing: "0.4em",
                      textAlign: "center",
                      fontSize: 18,
                      fontVariantNumeric: "tabular-nums",
                    }}
                  />
                </Field>
                <Button type="submit" size="lg" block loading={loading}>
                  {loading ? "验证中..." : "验证并登录"}
                </Button>
                <Button
                  variant="ghost"
                  block
                  icon="arrow-left"
                  onClick={() => {
                    setMfaChallenge(null);
                    setMfaCode("");
                    setError("");
                  }}
                >
                  返回上一步
                </Button>
              </form>
            </>
          ) : (
            <>
              <h1 className="auth-card-title">欢迎回来</h1>
              <p className="auth-card-subtitle">登录你的工作区，继续处理邮件与 AI 待办。</p>
              <form className="auth-form" onSubmit={handleLogin}>
                {error ? <Callout tone="danger">{error}</Callout> : null}
                <Field label="账号" htmlFor="login-identifier">
                  <div className="input-affix">
                    <Icon name="user" size={16} className="input-icon" />
                    <input
                      id="login-identifier"
                      className="input input-lg"
                      value={identifier}
                      onChange={(event) => setIdentifier(event.target.value)}
                      placeholder="用户名或邮箱地址"
                      autoComplete="username"
                      autoFocus
                      required
                    />
                  </div>
                </Field>
                <Field label="密码" htmlFor="login-password">
                  <div className="input-affix">
                    <Icon name="lock" size={16} className="input-icon" />
                    <input
                      id="login-password"
                      className="input input-lg"
                      type={showPassword ? "text" : "password"}
                      value={password}
                      onChange={(event) => setPassword(event.target.value)}
                      placeholder="请输入密码"
                      autoComplete="current-password"
                      required
                      style={{ paddingRight: 44 }}
                    />
                    <span className="input-suffix">
                      <Button
                        variant="ghost"
                        size="sm"
                        className="btn-icon"
                        onClick={() => setShowPassword((value) => !value)}
                        aria-label={showPassword ? "隐藏密码" : "显示密码"}
                        type="button"
                      >
                        <Icon name={showPassword ? "eye-off" : "eye"} size={16} />
                      </Button>
                    </span>
                  </div>
                </Field>
                <Button
                  type="submit"
                  size="lg"
                  block
                  loading={loading}
                  iconRight="arrow-right"
                  style={{ marginTop: 4 }}
                >
                  {loading ? "登录中..." : t("login")}
                </Button>
              </form>

              <div className="auth-divider">团队成员</div>
              <Link
                href="/accept-invite"
                className="btn btn-secondary btn-lg btn-block"
                style={{ textDecoration: "none" }}
              >
                <Icon name="key" size={16} />
                接受邀请并加入团队
              </Link>
              <div className="auth-footer-link">
                <span>首次登录？</span>
                <span>请使用管理员发送的邀请链接完成初始化。</span>
              </div>
            </>
          )}
        </div>
      </section>
    </div>
  );
}
