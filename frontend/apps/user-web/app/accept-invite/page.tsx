"use client";

import { createApiClient } from "@harness/api-client";
import { Button } from "@harness/ui";
import { useEffect, useState } from "react";

export default function AcceptInvitePage() {
  const [token, setToken] = useState("");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState("");

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const fromUrl = params.get("token");
    if (fromUrl) setToken(fromUrl);
  }, []);

  async function onSubmit(event: React.FormEvent) {
    event.preventDefault();
    setMessage("");
    try {
      const result = await createApiClient().request<{ accepted: boolean; email: string }>(
        "/api/v1/auth/accept-invite",
        {
          method: "POST",
          body: JSON.stringify({ token, full_name: fullName, password, locale: "zh-CN" }),
        },
      );
      setMessage(`邀请已接受：${result.email}，现在可以登录。`);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "接受邀请失败");
    }
  }

  return (
    <main>
      <div className="harness-card" style={{ maxWidth: 460, margin: "48px auto" }}>
        <h1>接受邀请 / Accept Invite</h1>
        <form onSubmit={onSubmit} style={{ display: "grid", gap: 12 }}>
          <label>
            邀请令牌
            <input
              value={token}
              onChange={(event) => setToken(event.target.value)}
              required
              style={{ display: "block", width: "100%", padding: 8, marginTop: 4 }}
            />
          </label>
          <label>
            姓名
            <input
              value={fullName}
              onChange={(event) => setFullName(event.target.value)}
              required
              style={{ display: "block", width: "100%", padding: 8, marginTop: 4 }}
            />
          </label>
          <label>
            密码（至少 12 位，含至少三类字符）
            <input
              type="password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              required
              style={{ display: "block", width: "100%", padding: 8, marginTop: 4 }}
            />
          </label>
          <Button type="submit">提交</Button>
        </form>
        {message ? <p style={{ marginTop: 16 }}>{message}</p> : null}
      </div>
    </main>
  );
}
