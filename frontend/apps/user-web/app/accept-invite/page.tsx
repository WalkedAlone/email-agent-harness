"use client";

import { createApiClient } from "@harness/api-client";
import { Button, Callout, Field, Icon } from "@harness/ui";
import Link from "next/link";
import { useEffect, useState } from "react";

export default function AcceptInvitePage() {
  const [token, setToken] = useState("");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [acceptedEmail, setAcceptedEmail] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const fromUrl = params.get("token");
    if (fromUrl) setToken(fromUrl);
  }, []);

  async function onSubmit(event: React.FormEvent) {
    event.preventDefault();
    setError("");
    setLoading(true);
    try {
      const result = await createApiClient().acceptInvite({
        token,
        full_name: fullName,
        password,
        locale: "zh-CN",
      });
      setAcceptedEmail(result.email);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "接受邀请失败");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="auth-panel" style={{ minHeight: "100vh" }}>
      <div className="auth-card">
        <div className="auth-mobile-brand" style={{ display: "flex" }}>
          <span className="brand-mark">
            <Icon name="sparkles" size={18} />
          </span>
          企业邮件智能体
        </div>

        {acceptedEmail ? (
          <div className="card card-pad">
            <div className="modal-icon" style={{ background: "var(--success-soft)", color: "var(--success)" }}>
              <Icon name="check-circle" size={20} />
            </div>
            <h1 className="auth-card-title" style={{ fontSize: 21 }}>
              邀请已接受
            </h1>
            <p className="auth-card-subtitle">
              账号 <strong style={{ color: "var(--fg)" }}>{acceptedEmail}</strong>{" "}
              已激活，现在可以使用密码登录。
            </p>
            <Link
              href="/login"
              className="btn btn-primary btn-lg btn-block mt-5"
              style={{ textDecoration: "none" }}
            >
              <Icon name="arrow-right" size={16} />
              前往登录
            </Link>
          </div>
        ) : (
          <>
            <div className="modal-icon modal-icon-primary" style={{ width: 44, height: 44 }}>
              <Icon name="users" size={21} />
            </div>
            <h1 className="auth-card-title">接受邀请</h1>
            <p className="auth-card-subtitle">
              填写邀请令牌与个人信息，创建你的企业邮件智能体账号。
            </p>
            <form className="auth-form" onSubmit={onSubmit}>
              {error ? <Callout tone="danger">{error}</Callout> : null}
              <Field label="邀请令牌" htmlFor="invite-token">
                <input
                  id="invite-token"
                  className="input input-lg mono"
                  value={token}
                  onChange={(event) => setToken(event.target.value)}
                  placeholder="粘贴邀请链接中的 token"
                  required
                />
              </Field>
              <Field label="姓名" htmlFor="invite-name">
                <input
                  id="invite-name"
                  className="input input-lg"
                  value={fullName}
                  onChange={(event) => setFullName(event.target.value)}
                  placeholder="你的姓名"
                  autoComplete="name"
                  required
                />
              </Field>
              <Field
                label="设置密码"
                htmlFor="invite-password"
                hint="至少 12 位，且包含大小写字母、数字、符号中的三类字符。"
              >
                <input
                  id="invite-password"
                  className="input input-lg"
                  type="password"
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  autoComplete="new-password"
                  required
                />
              </Field>
              <Button type="submit" size="lg" block loading={loading} iconRight="arrow-right">
                {loading ? "提交中..." : "接受邀请"}
              </Button>
            </form>
            <div className="auth-footer-link">
              <Link href="/login">已有账号？返回登录</Link>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
