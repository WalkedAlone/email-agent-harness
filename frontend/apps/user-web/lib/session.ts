export interface StoredSession {
  accessToken: string | null;
  refreshToken: string | null;
}

export function getAccessToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem("harness_access_token");
}

export function getRefreshToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem("harness_refresh_token");
}

export function setTokens(accessToken: string, refreshToken?: string | null): void {
  if (typeof window === "undefined") return;
  window.localStorage.setItem("harness_access_token", accessToken);
  if (refreshToken) window.localStorage.setItem("harness_refresh_token", refreshToken);
}

export function clearTokens(): void {
  if (typeof window === "undefined") return;
  window.localStorage.removeItem("harness_access_token");
  window.localStorage.removeItem("harness_refresh_token");
}

export function requireAccessToken(): string | null {
  const token = getAccessToken();
  if (token) return token;
  if (typeof window !== "undefined") {
    window.location.href = "/login";
  }
  return null;
}

export function readLocale(): string {
  if (typeof window === "undefined") return "zh-CN";
  return window.localStorage.getItem("harness_locale") || "zh-CN";
}

export function saveLocale(locale: string): void {
  if (typeof window === "undefined") return;
  window.localStorage.setItem("harness_locale", locale);
}
