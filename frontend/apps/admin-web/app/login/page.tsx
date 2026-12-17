"use client";

import { createApiClient, type LoginResponse } from "@harness/api-client";
import { Button, Callout, Field, Icon } from "@harness/ui";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { USER_WEB_URL } from "@/lib/config";
import { setTokens } from "@/lib/session";

const HERO_POINTS = [
  {
    icon: "users",
    title: "用户与邀请",
    description: "生成一次性邀请链接、管理成员角色与启用状态",
  },
  {
    icon: "cpu",
    title: "模型策略与配额",
    description: "配置企业模型、BYOK 开关、PII 脱敏与 Token 配额",
  },
  {
    icon: "zap",
    title: "规则审批",
    description: "审批员工提交的自动化规则，避免未经审核的自动操作",
  },
  {
    icon: "shield",
    title: "审计与合规",
    description: "审计日志检索与导出、保留策略、法律保全与数据墓碑",
  },
] as const;

export default function AdminLoginPage() {
  const router = useRouter();
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [mfaChallenge, setMfaChallenge] = useState<string | null>(null);
  const [mfaCode, setMfaCode] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function completeLogin(accessToken: string, refreshToken?: string) {
    const client = createApiClient();
    try {
      const data = await client.me(accessToken);
      if (data.role !== "admin") {
        setError(
          "该账号不是管理员（admin）角色，无法登录管理控制台。请使用管理员账号，或前往用户端工作台。",
        );
        return;
      }
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "无法验证账号角色，请稍后重试。");
      return;
    }
    setTokens(accessToken, refreshToken);
    router.replace("/");
  }

  async function handleLoginResult(result: LoginResponse) {
    if (result.authenticated && result.access_token) {
      await completeLogin(result.access_token, result.refresh_token);
      return;
    }
    if (result.mfa_required && result.challenge_token) {
      setMfaChallenge(result.challenge_token);
      setMfaCode("");
      setError("");
      return;
    }
    if (result.onboarding_required) {
      setError("该账号尚未完成首次安全初始化，请先前往用户端工作台完成改密与 MFA 绑定。");
      return;
    }
    setError("登录响应异常，请稍后重试。");
  }

  async function handleLogin(event: React.FormEvent) {
    event.preventDefault();
    setLoading(true);
    setError("");
    try {
      const result = await createApiClient().login(identifier, password);
      await handleLoginResult(result);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "登录失败");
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
        await completeLogin(result.access_token, result.refresh_token);
      } else {
        setError("MFA 验证未通过，请检查验证码后重试。");
      }
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "MFA 验证失败");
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
              <Icon name="shield" size={18} />
            </span>
            Harness Admin · 企业管理控制台
          </div>
          <h1 className="auth-hero-title">
            企业邮件智能体
            <br />
            <span className="gradient-text">统一管理与治理中心</span>
          </h1>
          <p className="auth-hero-desc">
            集中管理组织成员与邀请、模型策略与配额、规则审批、审计日志与合规保留，
            让 AI 能力在企业边界内安全可控地运行。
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
          <span>© {new Date().getFullYear()} Harness Admin</span>
          <span>仅限管理员角色访问</span>
        </div>
      </section>

      <section className="auth-panel">
        <div className="auth-card">
          <div className="auth-mobile-brand">
            <span className="brand-mark">
              <Icon name="shield" size={18} />
            </span>
            Harness Admin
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
                <Field label="6 位验证码" htmlFor="admin-mfa-code">
                  <input
                    id="admin-mfa-code"
                    className="input input-lg"
                    value={mfaCode}
                    onChange={(event) =>
                      setMfaCode(event.target.value.replace(/\D/g, "").slice(0, 6))
                    }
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
              <div className="modal-icon modal-icon-primary" style={{ width: 44, height: 44 }}>
                <Icon name="lock" size={21} />
              </div>
              <h1 className="auth-card-title">管理员登录</h1>
              <p className="auth-card-subtitle">
                使用管理员账号登录，账号需已启用 MFA 两步验证。
              </p>
              <form className="auth-form" onSubmit={handleLogin}>
                {error ? <Callout tone="danger">{error}</Callout> : null}
                <Field label="账号" htmlFor="admin-identifier">
                  <div className="input-affix">
                    <Icon name="user" size={16} className="input-icon" />
                    <input
                      id="admin-identifier"
                      className="input input-lg"
                      value={identifier}
                      onChange={(event) => setIdentifier(event.target.value)}
                      placeholder="管理员用户名或邮箱"
                      autoComplete="username"
                      autoFocus
                      required
                    />
                  </div>
                </Field>
                <Field label="密码" htmlFor="admin-password">
                  <div className="input-affix">
                    <Icon name="lock" size={16} className="input-icon" />
                    <input
                      id="admin-password"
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
                  {loading ? "登录中..." : "登录管理控制台"}
                </Button>
              </form>

              <div className="auth-divider">其他入口</div>
              <a
                className="btn btn-secondary btn-lg btn-block"
                href={USER_WEB_URL}
                style={{ textDecoration: "none" }}
              >
                <Icon name="mail" size={16} />
                前往用户端工作台
              </a>
              <div className="auth-footer-link">
                <span>仅 admin 角色可访问；其他角色请使用 API 或用户端。</span>
              </div>
            </>
          )}
        </div>
      </section>
    </div>
  );
}
