"use client";

import { createApiClient } from "@harness/api-client";
import { Button, t } from "@harness/ui";
import { useState } from "react";

export default function LoginPage() {
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(false);

  async function onSubmit(event: React.FormEvent) {
    event.preventDefault();
    setLoading(true);
    setMessage("");
    try {
      const result = await createApiClient().login(identifier, password);
      if (result.authenticated && result.access_token) {
        window.localStorage.setItem("harness_access_token", result.access_token);
        setMessage("登录成功，P1 邮箱工作台将在此展示。 / Signed in. Workspace UI arrives in P1.");
      } else if (result.onboarding_required) {
        setMessage(`需要完成初始化步骤：${result.next_step ?? "unknown"}`);
      } else if (result.mfa_required) {
        setMessage("请输入验证器动态验证码（MFA 验证界面将在后续阶段完善）。");
      }
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "登录失败");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main>
      <div className="harness-card" style={{ maxWidth: 420, margin: "48px auto" }}>
        <h1>{t("zh-CN", "login")}</h1>
        <form onSubmit={onSubmit} style={{ display: "grid", gap: 12 }}>
          <label>
            {t("zh-CN", "email")} / {t("zh-CN", "email")}
            <input
              value={identifier}
              onChange={(event) => setIdentifier(event.target.value)}
              placeholder="username or email"
              required
              style={{ display: "block", width: "100%", padding: 8, marginTop: 4 }}
            />
          </label>
          <label>
            {t("zh-CN", "password")}
            <input
              type="password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              required
              style={{ display: "block", width: "100%", padding: 8, marginTop: 4 }}
            />
          </label>
          <Button type="submit" disabled={loading}>
            {loading ? "..." : t("zh-CN", "login")}
          </Button>
        </form>
        {message ? <p style={{ marginTop: 16 }}>{message}</p> : null}
      </div>
    </main>
  );
}
