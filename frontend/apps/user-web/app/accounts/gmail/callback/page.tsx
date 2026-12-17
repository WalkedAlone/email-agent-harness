"use client";

import { createApiClient, type EmailAccount } from "@harness/api-client";
import { Callout, Card, Icon } from "@harness/ui";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { getAccessToken } from "@/lib/session";

type CallbackStatus = "processing" | "success" | "error";

export default function GmailCallbackPage() {
  const [status, setStatus] = useState<CallbackStatus>("processing");
  const [message, setMessage] = useState("");
  const [account, setAccount] = useState<EmailAccount | null>(null);
  const started = useRef(false);

  useEffect(() => {
    if (started.current) return;
    started.current = true;

    const params = new URLSearchParams(window.location.search);
    const oauthError = params.get("error");
    const code = params.get("code") ?? "";
    const state = params.get("state") ?? "";

    if (oauthError) {
      setStatus("error");
      setMessage(
        oauthError === "access_denied"
          ? "你已取消 Google 授权，未绑定任何账号。"
          : `Google 授权失败：${oauthError}`,
      );
      return;
    }
    if (!code || !state) {
      setStatus("error");
      setMessage("回调缺少必要参数（code / state），请从邮箱账号页重新发起 Gmail 授权。");
      return;
    }
    const token = getAccessToken();
    if (!token) {
      setStatus("error");
      setMessage("登录状态已失效，请重新登录后再从邮箱账号页发起 Gmail 授权。");
      return;
    }

    createApiClient()
      .gmailOAuthCallback(token, { code, state })
      .then((data) => {
        setAccount(data);
        setStatus("success");
      })
      .catch((caught) => {
        setStatus("error");
        setMessage(
          caught instanceof Error
            ? caught.message
            : "绑定 Gmail 失败，请稍后重试。",
        );
      });
  }, []);

  return (
    <main className="page" style={{ maxWidth: 720 }}>
      <div className="auth-panel" style={{ minHeight: "auto", padding: "24px 0" }}>
        <div className="auth-card" style={{ maxWidth: 480 }}>
          <Card className="card-pad">
            {status === "processing" ? (
              <>
                <div className="modal-icon modal-icon-primary" style={{ width: 44, height: 44 }}>
                  <Icon name="globe" size={21} />
                </div>
                <h1 className="auth-card-title" style={{ fontSize: 21 }}>
                  正在绑定 Gmail
                </h1>
                <p className="auth-card-subtitle">
                  正在完成 Google OAuth 授权并验证 Gmail 账号，请稍候…
                </p>
                <div className="loading-panel">
                  <span className="spinner" />
                  <span>正在交换授权令牌…</span>
                </div>
              </>
            ) : null}

            {status === "success" && account ? (
              <>
                <div
                  className="modal-icon"
                  style={{ width: 44, height: 44, background: "var(--success-soft)", color: "var(--success)" }}
                >
                  <Icon name="check-circle" size={21} />
                </div>
                <h1 className="auth-card-title" style={{ fontSize: 21 }}>
                  Gmail 已绑定
                </h1>
                <p className="auth-card-subtitle">
                  <strong style={{ color: "var(--fg)" }}>{account.email_address}</strong>{" "}
                  已绑定为 Gmail 只读账号，可在邮箱账号页点击“同步”拉取最近邮件。
                </p>
                <div className="mt-4">
                  <Callout tone="info" icon="info">
                    当前 Gmail OAuth 仅授予只读权限：支持同步、搜索与 AI 分析，不支持通过 Gmail
                    发信；如需通过 Gmail 发信，请使用“IMAP / SMTP 邮箱”中的 Gmail 应用专用密码预设。
                  </Callout>
                </div>
                <div className="auth-form">
                  <Link
                    href="/accounts"
                    className="btn btn-primary btn-lg btn-block"
                    style={{ textDecoration: "none" }}
                  >
                    <Icon name="arrow-left" size={16} />
                    返回邮箱账号
                  </Link>
                  <Link
                    href="/inbox"
                    className="btn btn-secondary btn-lg btn-block"
                    style={{ textDecoration: "none" }}
                  >
                    <Icon name="inbox" size={16} />
                    进入统一收件箱
                  </Link>
                </div>
              </>
            ) : null}

            {status === "error" ? (
              <>
                <div className="modal-icon modal-icon-danger" style={{ width: 44, height: 44 }}>
                  <Icon name="alert-circle" size={21} />
                </div>
                <h1 className="auth-card-title" style={{ fontSize: 21 }}>
                  Gmail 绑定失败
                </h1>
                <p className="auth-card-subtitle">
                  Google 授权未完成，或授权码已失效。授权码只能使用一次，请返回邮箱账号页重新发起。
                </p>
                <div className="mt-4">
                  <Callout tone="danger">{message || "绑定 Gmail 失败"}</Callout>
                </div>
                <div className="auth-form">
                  <Link
                    href="/accounts"
                    className="btn btn-primary btn-lg btn-block"
                    style={{ textDecoration: "none" }}
                  >
                    <Icon name="arrow-left" size={16} />
                    返回邮箱账号
                  </Link>
                  <Link
                    href="/accounts?tab=gmail"
                    className="btn btn-secondary btn-lg btn-block"
                    style={{ textDecoration: "none" }}
                  >
                    <Icon name="rotate-ccw" size={16} />
                    重新发起 Gmail 授权
                  </Link>
                </div>
              </>
            ) : null}
          </Card>
        </div>
      </div>
    </main>
  );
}
