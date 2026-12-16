export interface ApiError {
  code: string;
  message: string;
  details?: Record<string, unknown>;
}

export interface LoginResponse {
  authenticated: boolean;
  access_token?: string;
  refresh_token?: string;
  token_type?: string;
  expires_in?: number;
  onboarding_required?: boolean;
  next_step?: string;
  onboarding_token?: string;
  mfa_required?: boolean;
  challenge_token?: string;
}

export interface EmailAccount {
  id: string;
  provider: string;
  account_type: string;
  email_address: string;
  display_name: string;
  color: string;
  auth_type: string;
  status: string;
  capabilities: Record<string, unknown>;
  scopes: string[];
  sync_enabled: boolean;
  is_primary: boolean;
  is_default_send: boolean;
  provider_config: Record<string, unknown>;
  last_sync_at: string | null;
  sync_error: string | null;
  created_at: string;
}

export interface EmailFolder {
  id: string;
  account_id: string;
  provider_folder_id: string;
  name: string;
  role: string;
  unread_count: number;
  is_selectable: boolean;
}

export interface MessageSummary {
  id: string;
  account_id: string;
  account_email: string | null;
  thread_id: string | null;
  folder_id: string | null;
  provider_message_id: string;
  from_address: string;
  from_name: string;
  to_addresses: string[];
  subject: string;
  snippet: string;
  sent_at: string | null;
  is_read: boolean;
  is_important: boolean;
  has_attachments: boolean;
  labels: string[];
  triage_category: string | null;
  triage_reason: string | null;
  triage_confidence: number | null;
  created_at: string;
}

export interface AttachmentInfo {
  id: string;
  filename: string;
  mime_type: string;
  size_bytes: number;
  scan_status: string;
  extraction_status: string;
}

export interface MessageDetail extends MessageSummary {
  cc_addresses: string[];
  bcc_addresses: string[];
  body_text: string;
  body_html: string;
  rfc_message_id: string | null;
  in_reply_to: string | null;
  references: string[];
  flags: string[];
  attachments: AttachmentInfo[];
}

export interface ThreadItem {
  id: string;
  account_id: string;
  account_email: string | null;
  provider_thread_id: string;
  subject: string;
  message_count: number;
  unread_count: number;
  has_attachments: boolean;
  last_message_at: string | null;
  summary: string | null;
  summary_updated_at: string | null;
  latest_message: MessageSummary | null;
}

export interface ThreadDetail {
  id: string;
  account_id: string;
  account_email: string | null;
  provider_thread_id: string;
  subject: string;
  message_count: number;
  last_message_at: string | null;
  summary: string | null;
  summary_updated_at: string | null;
  messages: MessageDetail[];
}

export interface SyncResult {
  account_id: string;
  folders_synced: number;
  messages_created: number;
  messages_updated: number;
  threads_created: number;
  attachments_created: number;
  status: string;
  last_sync_at: string | null;
}

export interface SearchResultItem {
  message_id: string;
  thread_id: string | null;
  account_id: string;
  account_email: string | null;
  subject: string;
  from_address: string;
  sent_at: string | null;
  snippet: string;
  score: number;
  citation: string;
}

export interface SearchResponse {
  query: string;
  scope: string;
  results: SearchResultItem[];
  total: number;
}

export interface Citation {
  message_id: string;
  thread_id: string | null;
  account_id: string;
  subject: string;
  from_address: string;
  sent_at: string | null;
  snippet: string;
}

export interface ModelUsage {
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
  cached_tokens: number;
}

export interface AskResponse {
  question: string;
  answer: string;
  citations: Citation[];
  model: string | null;
  usage: ModelUsage | null;
}

export interface TriageResult {
  message_id: string;
  category: string;
  reason: string;
  confidence: number | null;
  model: string | null;
  usage: ModelUsage | null;
}

export interface ThreadSummaryResult {
  thread_id: string;
  summary: string;
  model: string | null;
  usage: ModelUsage | null;
  updated_at: string | null;
}

export interface DigestResult {
  date: string;
  digest: string;
  message_count: number;
  model: string | null;
  usage: ModelUsage | null;
}

export interface UsageSummary {
  month: string;
  input_tokens: number;
  output_tokens: number;
  cached_tokens: number;
  total_tokens: number;
  calls: number;
  cost_usd: number;
  input_token_limit: number;
  output_token_limit: number;
  by_task: Array<Record<string, unknown>>;
  by_model: Array<Record<string, unknown>>;
}

export interface ProviderInfo {
  provider: string;
  display_name: string;
  auth_type: string;
  profiles: Array<Record<string, unknown>>;
}

function queryString(params?: Record<string, unknown>): string {
  if (!params) return "";
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === "") continue;
    if (Array.isArray(value)) {
      for (const item of value) search.append(key, String(item));
    } else {
      search.append(key, String(value));
    }
  }
  const text = search.toString();
  return text ? `?${text}` : "";
}

export class ApiClient {
  constructor(private readonly baseUrl: string) {}

  private async fetchJson(path: string, init: RequestInit): Promise<{ response: Response; body: Record<string, unknown> }> {
    const response = await fetch(`${this.baseUrl}${path}`, {
      ...init,
      headers: {
        "Content-Type": "application/json",
        ...(init.headers ?? {}),
      },
    });
    const text = await response.text();
    let body: Record<string, unknown> = {};
    if (text) {
      try {
        body = JSON.parse(text) as Record<string, unknown>;
      } catch {
        body = { message: text };
      }
    }
    return { response, body };
  }

  async request<T>(path: string, init: RequestInit = {}): Promise<T> {
    let { response, body } = await this.fetchJson(path, init);
    // Access tokens are short lived. Use the stored refresh token once so an
    // expired session does not silently break page data loads.
    if (response.status === 401 && typeof window !== "undefined") {
      const refreshToken = window.localStorage.getItem("harness_refresh_token");
      if (refreshToken) {
        try {
          const refreshed = await this.fetchJson("/api/v1/auth/refresh", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ refresh_token: refreshToken }),
          });
          const accessToken = refreshed.body.access_token;
          if (refreshed.response.ok && typeof accessToken === "string") {
            window.localStorage.setItem("harness_access_token", accessToken);
            const rotated = refreshed.body.refresh_token;
            if (typeof rotated === "string") {
              window.localStorage.setItem("harness_refresh_token", rotated);
            }
            const retryInit: RequestInit = {
              ...init,
              headers: {
                ...(init.headers ?? {}),
                Authorization: `Bearer ${accessToken}`,
              },
            };
            ({ response, body } = await this.fetchJson(path, retryInit));
          }
        } catch {
          // Fall through to the original error handling below.
        }
      }
    }
    if (!response.ok) {
      const error = body?.error as ApiError | undefined;
      const apiError = new Error(error?.message ?? `Request failed: ${response.status}`) as Error & {
        status?: number;
        code?: string;
      };
      apiError.status = response.status;
      apiError.code = error?.code;
      throw apiError;
    }
    return body as T;
  }

  private authHeaders(token?: string | null, withJson = true): Record<string, string> {
    const headers: Record<string, string> = {};
    if (withJson) headers["Content-Type"] = "application/json";
    if (token) headers.Authorization = `Bearer ${token}`;
    return headers;
  }

  private get<T>(path: string, token?: string | null): Promise<T> {
    return this.request<T>(path, { headers: this.authHeaders(token, false) });
  }

  private post<T>(path: string, body?: unknown, token?: string | null): Promise<T> {
    return this.request<T>(path, {
      method: "POST",
      headers: this.authHeaders(token),
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  }

  private patch<T>(path: string, body: unknown, token?: string | null): Promise<T> {
    return this.request<T>(path, {
      method: "PATCH",
      headers: this.authHeaders(token),
      body: JSON.stringify(body),
    });
  }

  private delete<T>(path: string, token?: string | null): Promise<T> {
    return this.request<T>(path, { method: "DELETE", headers: this.authHeaders(token, false) });
  }

  login(identifier: string, password: string): Promise<LoginResponse> {
    return this.post<LoginResponse>("/api/v1/auth/login", { identifier, password });
  }

  mfaVerify(challengeToken: string, code: string): Promise<LoginResponse> {
    return this.post<LoginResponse>("/api/v1/auth/mfa/verify", {
      challenge_token: challengeToken,
      code,
    });
  }

  changePassword(
    onboardingToken: string,
    currentPassword: string,
    newPassword: string,
  ): Promise<{ changed: boolean; next_step?: string; onboarding_token?: string }> {
    return this.post(
      "/api/v1/auth/change-password",
      { current_password: currentPassword, new_password: newPassword },
      onboardingToken,
    );
  }

  mfaSetup(onboardingToken: string): Promise<{ secret: string; otpauth_uri: string; issuer: string }> {
    return this.post("/api/v1/auth/mfa/setup", undefined, onboardingToken);
  }

  mfaEnable(onboardingToken: string, code: string): Promise<LoginResponse> {
    return this.post("/api/v1/auth/mfa/enable", { code }, onboardingToken);
  }

  acceptInvite(body: {
    token: string;
    full_name: string;
    password: string;
    locale?: string;
  }): Promise<{ accepted: boolean; email: string; username: string }> {
    return this.post("/api/v1/auth/accept-invite", body);
  }

  me(token: string): Promise<Record<string, unknown>> {
    return this.get("/api/v1/auth/me", token);
  }

  accounts(token: string): Promise<EmailAccount[]> {
    return this.get("/api/v1/email/accounts", token);
  }

  createAccount(token: string, body: Record<string, unknown>): Promise<EmailAccount> {
    return this.post("/api/v1/email/accounts", body, token);
  }

  updateAccount(
    token: string,
    accountId: string,
    body: Record<string, unknown>,
  ): Promise<EmailAccount> {
    return this.patch(`/api/v1/email/accounts/${accountId}`, body, token);
  }

  deleteAccount(token: string, accountId: string): Promise<{ message: string }> {
    return this.delete(`/api/v1/email/accounts/${accountId}`, token);
  }

  syncAccount(token: string, accountId: string, body: Record<string, unknown> = {}): Promise<SyncResult> {
    return this.post(`/api/v1/email/accounts/${accountId}/sync`, body, token);
  }

  providers(token: string): Promise<ProviderInfo[]> {
    return this.get("/api/v1/email/providers", token);
  }

  folders(token: string, accountIds?: string[]): Promise<EmailFolder[]> {
    return this.get(`/api/v1/email/folders${queryString({ account_ids: accountIds })}`, token);
  }

  threads(
    token: string,
    params?: {
      account_ids?: string[];
      unread?: boolean;
      important?: boolean;
      has_attachments?: boolean;
      label?: string;
      limit?: number;
      offset?: number;
    },
  ): Promise<ThreadItem[]> {
    return this.get(`/api/v1/email/threads${queryString(params)}`, token);
  }

  threadDetail(token: string, threadId: string): Promise<ThreadDetail> {
    return this.get(`/api/v1/email/threads/${threadId}`, token);
  }

  search(
    token: string,
    body: {
      query: string;
      scope: string;
      account_ids?: string[];
      limit?: number;
    },
  ): Promise<SearchResponse> {
    return this.post("/api/v1/email/search", body, token);
  }

  ask(
    token: string,
    body: {
      question: string;
      scope: string;
      account_ids?: string[];
      limit?: number;
    },
  ): Promise<AskResponse> {
    return this.post("/api/v1/email/ask", body, token);
  }

  triage(token: string, messageId: string): Promise<TriageResult> {
    return this.post(`/api/v1/email/messages/${messageId}/triage`, undefined, token);
  }

  summarizeThread(token: string, threadId: string): Promise<ThreadSummaryResult> {
    return this.post(`/api/v1/email/threads/${threadId}/summary`, undefined, token);
  }

  digest(token: string, body: Record<string, unknown> = {}): Promise<DigestResult> {
    return this.post("/api/v1/email/digest", body, token);
  }

  usage(token: string): Promise<UsageSummary> {
    return this.get("/api/v1/usage", token);
  }
}

export function createApiClient(): ApiClient {
  const baseUrl = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";
  return new ApiClient(baseUrl);
}
