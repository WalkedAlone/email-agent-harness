"use client";

import { createApiClient } from "@harness/api-client";
import { Button } from "@harness/ui";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { useI18n } from "@/lib/i18n";
import { setTokens } from "@/lib/session";

export default function LoginPage() {
  const { t } = useI18n();
  const router = useRouter();
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [mfaChallenge, setMfaChallenge] = useState<string | null>(null);
  const [mfaCode, setMfaCode] = useState("");
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(false);

  async function handleLogin(event: React.FormEvent) {
    event.preventDefault();
    setLoading(true);
    setMessage("");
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
        setMessage(t("mfaRequired"));
      } else {
        setMessage("Unexpected login response.");
      }
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("loadFailed"));
    } finally {
      setLoading(false);
    }
  }

  async function handleMfaVerify(event: React.FormEvent) {
    event.preventDefault();
    if (!mfaChallenge) return;
    setLoading(true);
    setMessage("");
    try {
      const result = await createApiClient().mfaVerify(mfaChallenge, mfaCode);
      if (result.authenticated && result.access_token) {
        setTokens(result.access_token, result.refresh_token);
        router.push("/inbox");
      } else {
        setMessage("MFA verification failed.");
      }
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("loadFailed"));
    } finally {
      setLoading(false);
    }
  }

  return (
    <main>
      <div className="harness-card" style={{ maxWidth: 440, margin: "48px auto" }}>
        <h1>{t("login")}</h1>
        {mfaChallenge ? (
          <form onSubmit={handleMfaVerify} style={{ display: "grid", gap: 12 }}>
            <p>{t("mfaRequired")}</p>
            <label>
              {t("mfaCode")}
              <input
                value={mfaCode}
                onChange={(event) => setMfaCode(event.target.value)}
                required
                style={{ display: "block", width: "100%", padding: 8, marginTop: 4 }}
              />
            </label>
            <Button type="submit" disabled={loading}>
              {loading ? "..." : t("login")}
            </Button>
          </form>
        ) : (
          <form onSubmit={handleLogin} style={{ display: "grid", gap: 12 }}>
            <label>
              {t("email")} / {t("username")}
              <input
                value={identifier}
                onChange={(event) => setIdentifier(event.target.value)}
                placeholder="username or email"
                required
                style={{ display: "block", width: "100%", padding: 8, marginTop: 4 }}
              />
            </label>
            <label>
              {t("password")}
              <input
                type="password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                required
                style={{ display: "block", width: "100%", padding: 8, marginTop: 4 }}
              />
            </label>
            <Button type="submit" disabled={loading}>
              {loading ? "..." : t("login")}
            </Button>
          </form>
        )}
        {message ? <p style={{ marginTop: 16 }}>{message}</p> : null}
        <p style={{ marginTop: 20, opacity: 0.75 }}>
          <Link href="/accept-invite">接受邀请 / Accept invite</Link>
        </p>
      </div>
    </main>
  );
}
