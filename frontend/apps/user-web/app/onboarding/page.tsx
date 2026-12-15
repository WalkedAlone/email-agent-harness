"use client";

import { createApiClient } from "@harness/api-client";
import { Button } from "@harness/ui";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { useI18n } from "@/lib/i18n";
import { setTokens } from "@/lib/session";

export default function OnboardingPage() {
  const { t } = useI18n();
  const router = useRouter();
  const [step, setStep] = useState("");
  const [token, setToken] = useState("");
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [mfaSetupData, setMfaSetupData] = useState<{ secret: string; otpauth_uri: string } | null>(
    null,
  );
  const [mfaCode, setMfaCode] = useState("");
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    const storedToken = window.localStorage.getItem("harness_onboarding_token") ?? "";
    const storedStep = window.localStorage.getItem("harness_onboarding_step") ?? "change_password";
    setToken(storedToken);
    setStep(storedStep);
    if (!storedToken) setMessage("缺少初始化令牌，请重新登录。");
  }, []);

  useEffect(() => {
    if (step !== "mfa_setup" || !token || mfaSetupData) return;
    createApiClient()
      .mfaSetup(token)
      .then((data) => setMfaSetupData({ secret: data.secret, otpauth_uri: data.otpauth_uri }))
      .catch((error) => setMessage(error instanceof Error ? error.message : t("loadFailed")));
  }, [step, token, mfaSetupData, t]);

  async function handleChangePassword(event: React.FormEvent) {
    event.preventDefault();
    setLoading(true);
    setMessage("");
    try {
      const result = await createApiClient().changePassword(token, currentPassword, newPassword);
      if (result.next_step === "mfa_setup" && result.onboarding_token) {
        window.localStorage.setItem("harness_onboarding_token", result.onboarding_token);
        window.localStorage.setItem("harness_onboarding_step", "mfa_setup");
        setToken(result.onboarding_token);
        setStep("mfa_setup");
        setMessage(t("operationSuccess"));
      } else {
        setMessage("Password changed. Please sign in again.");
      }
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("loadFailed"));
    } finally {
      setLoading(false);
    }
  }

  async function handleEnableMfa(event: React.FormEvent) {
    event.preventDefault();
    setLoading(true);
    setMessage("");
    try {
      const result = await createApiClient().mfaEnable(token, mfaCode);
      if (result.authenticated && result.access_token) {
        setTokens(result.access_token, result.refresh_token);
        window.localStorage.removeItem("harness_onboarding_token");
        window.localStorage.removeItem("harness_onboarding_step");
        router.push("/inbox");
      } else {
        setMessage("MFA enable failed.");
      }
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("loadFailed"));
    } finally {
      setLoading(false);
    }
  }

  return (
    <main>
      <div className="harness-card" style={{ maxWidth: 620, margin: "48px auto" }}>
        <h1>首次安全初始化 / Initial security setup</h1>
        {message ? <p style={{ marginBottom: 16 }}>{message}</p> : null}
        {step === "change_password" ? (
          <form onSubmit={handleChangePassword} style={{ display: "grid", gap: 12 }}>
            <h2>{t("changePassword")}</h2>
            <label>
              {t("currentPassword")}
              <input
                type="password"
                value={currentPassword}
                onChange={(event) => setCurrentPassword(event.target.value)}
                required
                style={{ display: "block", width: "100%", padding: 8, marginTop: 4 }}
              />
            </label>
            <label>
              {t("newPassword")}
              <input
                type="password"
                value={newPassword}
                onChange={(event) => setNewPassword(event.target.value)}
                required
                style={{ display: "block", width: "100%", padding: 8, marginTop: 4 }}
              />
            </label>
            <Button type="submit" disabled={loading}>
              {loading ? "..." : t("changePassword")}
            </Button>
          </form>
        ) : null}
        {step === "mfa_setup" ? (
          <form onSubmit={handleEnableMfa} style={{ display: "grid", gap: 12 }}>
            <h2>{t("mfaSetup")}</h2>
            {mfaSetupData ? (
              <>
                <div>
                  <strong>{t("mfaSecret")}:</strong>{" "}
                  <code style={{ userSelect: "all" }}>{mfaSetupData.secret}</code>
                </div>
                <div>
                  <strong>{t("otpauth")}:</strong>{" "}
                  <code style={{ wordBreak: "break-all" }}>{mfaSetupData.otpauth_uri}</code>
                </div>
                <p style={{ opacity: 0.75 }}>
                  在 Google Authenticator / Microsoft Authenticator 中添加密钥或 URI，然后输入验证码。
                </p>
              </>
            ) : (
              <p>{t("loadFailed")} / Loading MFA setup...</p>
            )}
            <label>
              {t("mfaCode")}
              <input
                value={mfaCode}
                onChange={(event) => setMfaCode(event.target.value)}
                required
                style={{ display: "block", width: "100%", padding: 8, marginTop: 4 }}
              />
            </label>
            <Button type="submit" disabled={loading || !mfaSetupData}>
              {loading ? "..." : t("enableMfa")}
            </Button>
          </form>
        ) : null}
      </div>
    </main>
  );
}
