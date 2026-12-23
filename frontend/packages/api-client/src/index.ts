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
  page_count?: number;
  extracted_text?: string | null;
  extraction_error?: string | null;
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
  attachments_extracted?: number;
  auto_triaged?: number;
  auto_summarized?: number;
  tasks_created?: number;
  events_created?: number;
  notifications_created?: number;
  vectors_indexed?: number;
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

export interface SearchHistoryItem {
  id: string;
  query: string;
  kind: string;
  scope: string;
  account_ids: string[];
  result_count: number;
  meta: Record<string, unknown>;
  created_at: string;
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

export interface TriageExample {
  id: string;
  scope: string;
  subject: string;
  body_excerpt: string;
  model_category: string | null;
  category: string;
  reason: string;
  note: string;
  enabled: boolean;
  message_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface TriageFeedbackResult {
  message_id: string;
  category: string;
  reason: string;
  confidence: number | null;
  example: TriageExample | null;
}

export interface ThreadSummaryResult {
  thread_id: string;
  summary: string;
  model: string | null;
  usage: ModelUsage | null;
  updated_at: string | null;
}

export interface ChatConversation {
  id: string;
  title: string;
  kind: string;
  scope: string;
  account_ids: string[];
  thread_id: string | null;
  message_id: string | null;
  message_count: number;
  last_message_preview: string;
  created_at: string;
  updated_at: string;
}

export interface ChatFile {
  id: string;
  filename: string;
  mime_type: string;
  size_bytes: number;
  sha256: string;
  source: string;
  extraction_status: string;
  extraction_error: string | null;
  page_count: number;
  text_chars: number;
  created_at: string;
  updated_at: string;
}

export interface ChatFileReference {
  id: string;
  filename: string;
  mime_type: string;
  size_bytes: number;
  source: string;
  extraction_status: string;
  page_count: number;
  text_chars: number;
}

export interface ChatToolCall {
  name: string;
  label?: string;
  arguments: Record<string, unknown>;
  status: string;
  summary: string;
  result_count: number;
  message_ids: string[];
  file_ids: string[];
}

export interface ChatMessage {
  id: string;
  conversation_id: string;
  role: string;
  content: string;
  citations: Citation[];
  referenced_message_ids: string[];
  referenced_messages: Citation[];
  referenced_file_ids: string[];
  referenced_files: ChatFileReference[];
  intent?: string | null;
  tool_calls?: ChatToolCall[];
  model: string | null;
  usage: ModelUsage | null;
  created_at: string;
}

export interface ChatConversationDetail extends ChatConversation {
  messages: ChatMessage[];
}

export interface ChatMemory {
  id: string;
  content: string;
  kind: string;
  enabled: boolean;
  scope: string;
  source_conversation_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface ChatContextUsage {
  window_tokens: number;
  input_budget_tokens: number;
  output_reserve_tokens: number;
  estimated_input_tokens: number;
  remaining_tokens?: number;
  system_tokens: number;
  tool_schema_tokens?: number;
  tool_context_tokens?: number;
  memory_tokens: number;
  email_context_tokens: number;
  file_context_tokens?: number;
  conversation_summary_tokens?: number;
  history_tokens: number;
  history_messages_included: number;
  history_messages_total: number;
  history_truncated: boolean;
  history_compressed?: boolean;
  compressed_messages?: number;
  compression_threshold_tokens?: number;
  compression_triggered?: boolean;
  context_policy?: string;
  context_sections?: string[];
  intent?: string;
  tool_calls?: number;
  tool_rounds?: number;
  referenced_email_count: number;
  referenced_file_count?: number;
}

export interface ChatSendResult {
  conversation: ChatConversation;
  user_message: ChatMessage;
  assistant_message: ChatMessage;
  citations: Citation[];
  referenced_messages: Citation[];
  referenced_files: ChatFileReference[];
  context_usage: ChatContextUsage | null;
  intent?: string | null;
  tool_calls?: ChatToolCall[];
  model: string | null;
  usage: ModelUsage | null;
}

export interface DigestResult {
  date: string;
  digest: string;
  message_count: number;
  model: string | null;
  usage: ModelUsage | null;
}

export interface NotificationItem {
  id: string;
  title: string;
  body: string;
  resource_type: string | null;
  resource_id: string | null;
  read_at: string | null;
  created_at: string;
}

export interface TriageAnalytics {
  total_triaged: number;
  by_category: Record<string, number>;
  reviewed: number;
  corrections: number;
  model_accuracy_pct: number | null;
  calibration_examples: number;
}

export interface OcrAnalytics {
  total_attachments: number;
  by_status: Record<string, number>;
  success_rate_pct: number | null;
}

export interface ChatAnalytics {
  conversations: number;
  messages: number;
  assistant_messages: number;
  context_window_tokens: number;
  context_samples: number;
  avg_estimated_input_tokens: number;
  max_estimated_input_tokens: number;
  avg_context_utilization_pct: number;
  truncated_contexts: number;
  input_tokens: number;
  output_tokens: number;
}

export interface AnalyticsOverview {
  generated_at: string;
  triage: TriageAnalytics;
  ocr: OcrAnalytics;
  chat: ChatAnalytics;
  usage: UsageSummary;
}

export interface UsageSummary {
  month: string;
  input_tokens: number;
  output_tokens: number;
  cached_tokens: number;
  total_tokens: number;
  calls: number;
  cost_usd: number;
  ocr_pages?: number;
  input_token_limit: number;
  output_token_limit: number;
  input_quota_level?: string;
  output_quota_level?: string;
  by_task: Array<Record<string, unknown>>;
  by_model: Array<Record<string, unknown>>;
  by_source?: Array<Record<string, unknown>>;
}

export interface DraftAttachment {
  id: string;
  filename: string;
  mime_type: string;
  size_bytes: number;
  sha256: string;
  created_at: string;
}

export interface EmailDraft {
  id: string;
  account_id: string;
  thread_id: string | null;
  source_message_id: string | null;
  mode: string;
  send_mode: string;
  to_addresses: string[];
  cc_addresses: string[];
  bcc_addresses: string[];
  subject: string;
  body_text: string;
  body_html: string;
  status: string;
  generated_by_ai: boolean;
  model: string | null;
  attachments: DraftAttachment[];
  created_at: string;
  updated_at: string;
}

export interface OutboxItem {
  id: string;
  draft_id: string | null;
  message_id: string | null;
  thread_id: string | null;
  account_id: string;
  recipient_address: string | null;
  idempotency_key: string;
  status: string;
  attempts: number;
  max_attempts: number;
  last_error: string | null;
  warnings: string[];
  sent_at: string | null;
  provider_message_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface DraftSubmitResult {
  draft: EmailDraft;
  outbox: OutboxItem;
  outbox_items: OutboxItem[];
  warnings: string[];
}

export interface ContactGroupBrief {
  id: string;
  name: string;
}

export interface ContactGroup {
  id: string;
  name: string;
  description: string;
  member_count: number;
  created_at: string;
  updated_at: string;
}

export interface EmailContact {
  id: string;
  email_address: string;
  display_name: string;
  note: string;
  source: string;
  groups: ContactGroupBrief[];
  created_at: string;
  updated_at: string;
}

export interface SaveSenderResult {
  contact: EmailContact;
  created: boolean;
}

export interface AutomationRule {
  id: string;
  name: string;
  description: string;
  trigger: string;
  conditions: Record<string, unknown>;
  actions: Array<Record<string, unknown>>;
  enabled: boolean;
  status: string;
  approved_by: string | null;
  approved_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface RulePreview {
  rule_id: string;
  message_id: string;
  matched: boolean;
  conditions_result: Record<string, unknown>;
  actions: Array<Record<string, unknown>>;
}

export interface ExtractedTask {
  id: string;
  message_id: string | null;
  account_id: string | null;
  title: string;
  description: string;
  assignee: string | null;
  due_at: string | null;
  confidence: number | null;
  status: string;
  source: string;
  created_at: string;
  updated_at: string;
  deleted_at?: string | null;
}

export interface ExtractedEvent {
  id: string;
  message_id: string | null;
  account_id: string | null;
  title: string;
  description: string;
  start_at: string | null;
  end_at: string | null;
  location: string | null;
  attendees: string[];
  meeting_url: string | null;
  google_calendar_url?: string | null;
  confidence: number | null;
  status: string;
  source: string;
  created_at: string;
  updated_at: string;
  deleted_at?: string | null;
}

export interface ReminderItem {
  kind: string;
  id: string;
  title: string;
  description: string;
  when: string | null;
  urgency: string;
  hours_until: number | null;
  message_id: string | null;
  account_id: string | null;
  google_calendar_url?: string | null;
}

export interface ReminderList {
  within_hours: number;
  overdue: number;
  due_soon: number;
  items: ReminderItem[];
}

export interface ModelCredential {
  id: string;
  provider: string;
  provider_display_name: string;
  label: string;
  base_url: string;
  api_key_masked: string;
  model_allowlist: string[];
  enabled: boolean;
  created_at: string;
  updated_at: string;
}

export interface ModelProviderOption {
  provider: string;
  display_name: string;
  default_base_url: string;
  default_model: string;
  enabled: boolean;
}

export interface ModelsInfo {
  policy: Record<string, unknown>;
  providers: ModelProviderOption[];
  models: Array<Record<string, unknown>>;
  credentials: ModelCredential[];
  preference: {
    use_byok: boolean;
    preferred_credential_id: string | null;
    preferred_model: string | null;
  };
}

export interface TrashMessage {
  id: string;
  account_id: string;
  account_email: string | null;
  thread_id: string | null;
  subject: string;
  from_address: string;
  sent_at: string | null;
  snippet: string;
  deleted_at: string | null;
  deleted_by: string | null;
}

export interface AttachmentExtraction {
  id: string;
  filename: string;
  mime_type: string;
  size_bytes: number;
  scan_status: string;
  extraction_status: string;
  page_count: number;
  extracted_text: string | null;
  extraction_error: string | null;
}

export interface ProviderInfo {
  provider: string;
  display_name: string;
  auth_type: string;
  profiles: Array<Record<string, unknown>>;
  configured?: boolean;
}

export interface AdminUser {
  id: string;
  email: string;
  username: string;
  full_name: string;
  role: string;
  is_active: boolean;
  locale: string;
  mfa_enabled: boolean;
  must_change_password: boolean;
  bootstrap_credential: boolean;
  locked_until: string | null;
  last_login_at: string | null;
  created_at: string;
}

export interface AdminInvite {
  id: string;
  email: string;
  role: string;
  expires_at: string;
  accepted_at: string | null;
  revoked_at: string | null;
  created_at: string;
}

export interface AdminInviteCreated extends AdminInvite {
  token: string;
  invite_url: string;
}

export interface AdminAuditLog {
  id: string;
  actor_user_id: string | null;
  actor_email: string | null;
  action: string;
  resource_type: string;
  resource_id: string;
  details: Record<string, unknown> | null;
  ip_address: string | null;
  request_id: string | null;
  created_at: string;
}

export interface AdminSystemStatus {
  app_name: string;
  app_env: string;
  version: string;
  bootstrap_completed: boolean;
  database_ok: boolean;
  user_count: number;
}

export interface ModelPolicy {
  allow_external_models: boolean;
  byok_enabled: boolean;
  pii_masking_enabled: boolean;
  allow_attachment_full_text: boolean;
  allowed_byok_providers: string[];
  company_model: string;
  company_provider_mode?: string;
  [key: string]: unknown;
}

export interface AdminUsageUserRow {
  user_id: string;
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
  ocr_pages: number;
  calls: number;
}

export interface AdminUsageReport {
  month: string;
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
  ocr_pages: number;
  calls: number;
  input_token_limit: number;
  output_token_limit: number;
  input_quota_level: string;
  output_quota_level: string;
  by_user: AdminUsageUserRow[];
}

export interface RetentionPolicy {
  trash_days: number;
  attachment_temp_days: number;
  email_cache_days: number;
  email_metadata_days: number;
  audit_log_days: number;
  backup_days: number;
}

export interface RetentionRunResult {
  dry_run: boolean;
  ran_at: string;
  policy: RetentionPolicy;
  trash_deleted: number;
  trash_blocked: number;
  metadata_deleted: number;
  metadata_blocked: number;
  attachment_content_expired: number;
  message_cache_cleared: number;
  audit_logs_deleted: number;
}

export interface SecurityPolicy {
  require_mfa_for_employees: boolean;
  session_idle_minutes: number;
  admin_session_idle_minutes: number;
  max_session_hours: number;
  password_min_length: number;
}

export interface LegalHold {
  id: string;
  target_type: string;
  target_id: string;
  scope: Record<string, unknown>;
  reason: string;
  basis: string;
  status: string;
  requested_by_user_id: string | null;
  approved_by_user_id: string | null;
  approved_at: string | null;
  release_requested_by_user_id: string | null;
  release_approved_by_user_id: string | null;
  release_approved_at: string | null;
  release_reason: string | null;
  created_at: string;
  updated_at: string;
}

export interface DeletionJob {
  id: string;
  requested_by_user_id: string | null;
  target_type: string;
  target_id: string;
  mode: string;
  status: string;
  reason: string;
  details: Record<string, unknown>;
  attempts: number;
  error: string | null;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
  updated_at: string;
}

export interface DataTombstone {
  id: string;
  target_type: string;
  target_id: string;
  reason: string;
  deleted_at: string;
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
    const isFormData = typeof FormData !== "undefined" && init.body instanceof FormData;
    const response = await fetch(`${this.baseUrl}${path}`, {
      ...init,
      headers: {
        ...(isFormData ? {} : { "Content-Type": "application/json" }),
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

  gmailOAuthStart(token: string): Promise<{ auth_url: string; state: string }> {
    return this.post("/api/v1/email/accounts/oauth/gmail/start", undefined, token);
  }

  gmailOAuthCallback(
    token: string,
    body: { code: string; state: string },
  ): Promise<EmailAccount> {
    return this.post("/api/v1/email/accounts/oauth/gmail/callback", body, token);
  }

  folders(token: string, accountIds?: string[]): Promise<EmailFolder[]> {
    return this.get(`/api/v1/email/folders${queryString({ account_ids: accountIds })}`, token);
  }

  messages(
    token: string,
    params?: { limit?: number; unread?: boolean; has_attachments?: boolean },
  ): Promise<MessageSummary[]> {
    return this.get(`/api/v1/email/messages${queryString(params)}`, token);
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

  markThreadRead(
    token: string,
    threadId: string,
  ): Promise<{ thread_id: string; marked_read: number; unread_count: number }> {
    return this.post(`/api/v1/email/threads/${threadId}/read`, undefined, token);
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

  searchHistory(
    token: string,
    params: { limit?: number; kind?: string } = {},
  ): Promise<SearchHistoryItem[]> {
    return this.get(`/api/v1/email/search-history${queryString(params)}`, token);
  }

  clearSearchHistory(token: string): Promise<{ message: string }> {
    return this.delete("/api/v1/email/search-history", token);
  }

  triage(token: string, messageId: string): Promise<TriageResult> {
    return this.post(`/api/v1/email/messages/${messageId}/triage`, undefined, token);
  }

  submitTriageFeedback(
    token: string,
    messageId: string,
    body: {
      category: "urgent" | "normal" | "ignore";
      reason?: string;
      note?: string;
      save_as_example?: boolean;
      scope?: "user" | "team";
    },
  ): Promise<TriageFeedbackResult> {
    return this.request(`/api/v1/email/messages/${messageId}/triage`, {
      method: "PUT",
      headers: this.authHeaders(token),
      body: JSON.stringify(body),
    });
  }

  triageExamples(token: string): Promise<TriageExample[]> {
    return this.get("/api/v1/email/triage/examples", token);
  }

  deleteTriageExample(token: string, exampleId: string): Promise<{ message: string }> {
    return this.delete(`/api/v1/email/triage/examples/${exampleId}`, token);
  }

  summarizeThread(token: string, threadId: string): Promise<ThreadSummaryResult> {
    return this.post(`/api/v1/email/threads/${threadId}/summary`, undefined, token);
  }

  digest(token: string, body: Record<string, unknown> = {}): Promise<DigestResult> {
    return this.post("/api/v1/email/digest", body, token);
  }

  chatConversations(token: string, q?: string): Promise<ChatConversation[]> {
    return this.get(`/api/v1/chat/conversations${queryString({ q })}`, token);
  }

  createChatConversation(
    token: string,
    body: {
      title?: string;
      kind?: "search" | "email";
      scope?: string;
      account_ids?: string[];
      thread_id?: string;
      message_id?: string;
    },
  ): Promise<ChatConversation> {
    return this.post("/api/v1/chat/conversations", body, token);
  }

  chatConversation(token: string, conversationId: string): Promise<ChatConversationDetail> {
    return this.get(`/api/v1/chat/conversations/${conversationId}`, token);
  }

  updateChatConversation(
    token: string,
    conversationId: string,
    body: { title: string },
  ): Promise<ChatConversation> {
    return this.patch(`/api/v1/chat/conversations/${conversationId}`, body, token);
  }

  deleteChatConversation(token: string, conversationId: string): Promise<{ message: string }> {
    return this.delete(`/api/v1/chat/conversations/${conversationId}`, token);
  }

  async exportChatConversation(
    token: string,
    conversationId: string,
    format: "markdown" | "json" = "markdown",
  ): Promise<string> {
    const response = await fetch(
      `${this.baseUrl}/api/v1/chat/conversations/${conversationId}/export?format=${format}`,
      { headers: { Authorization: `Bearer ${token}` } },
    );
    if (!response.ok) throw new Error(`Request failed: ${response.status}`);
    return response.text();
  }

  sendChatMessage(
    token: string,
    conversationId: string,
    body: {
      content: string;
      reference_message_ids?: string[];
      reference_file_ids?: string[];
      scope?: string;
      account_ids?: string[];
      save_to_long_term_memory?: boolean;
    },
  ): Promise<ChatSendResult> {
    return this.post(`/api/v1/chat/conversations/${conversationId}/messages`, body, token);
  }

  chatFiles(token: string, q?: string): Promise<ChatFile[]> {
    return this.get(`/api/v1/chat/files${queryString({ q })}`, token);
  }

  uploadChatFile(token: string, file: File): Promise<ChatFile> {
    const form = new FormData();
    form.append("file", file, file.name);
    return this.request<ChatFile>("/api/v1/chat/files", {
      method: "POST",
      headers: { Authorization: `Bearer ${token}` },
      body: form,
    });
  }

  deleteChatFile(token: string, fileId: string): Promise<{ message: string }> {
    return this.delete(`/api/v1/chat/files/${fileId}`, token);
  }

  async downloadChatFile(token: string, fileId: string): Promise<Blob> {
    const response = await fetch(`${this.baseUrl}/api/v1/chat/files/${fileId}/download`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    if (!response.ok) {
      throw new Error(`Download failed: ${response.status}`);
    }
    return response.blob();
  }

  chatMemories(token: string): Promise<ChatMemory[]> {
    return this.get("/api/v1/chat/memories", token);
  }

  createChatMemory(
    token: string,
    body: {
      content: string;
      kind?: string;
      enabled?: boolean;
      scope?: string;
      source_conversation_id?: string;
    },
  ): Promise<ChatMemory> {
    return this.post("/api/v1/chat/memories", body, token);
  }

  updateChatMemory(
    token: string,
    memoryId: string,
    body: { content?: string; kind?: string; enabled?: boolean; scope?: string },
  ): Promise<ChatMemory> {
    return this.patch(`/api/v1/chat/memories/${memoryId}`, body, token);
  }

  deleteChatMemory(token: string, memoryId: string): Promise<{ message: string }> {
    return this.delete(`/api/v1/chat/memories/${memoryId}`, token);
  }

  usage(token: string): Promise<UsageSummary> {
    return this.get("/api/v1/usage", token);
  }

  usageReport(token: string): Promise<Record<string, unknown>> {
    return this.get("/api/v1/usage/report", token);
  }

  analyticsOverview(token: string): Promise<AnalyticsOverview> {
    return this.get("/api/v1/analytics/overview", token);
  }

  notifications(token: string, limit = 30): Promise<NotificationItem[]> {
    return this.get(`/api/v1/notifications${queryString({ limit })}`, token);
  }

  markNotificationRead(token: string, notificationId: string): Promise<NotificationItem> {
    return this.post(`/api/v1/notifications/${notificationId}/read`, undefined, token);
  }

  extractionReminders(token: string, withinHours = 48): Promise<ReminderList> {
    return this.get(`/api/v1/extractions/reminders${queryString({ within_hours: withinHours })}`, token);
  }

  configureGmailWatch(
    token: string,
    accountId: string,
  ): Promise<{ account_id: string; topic: string; history_id: string; expiration: string }> {
    return this.post(`/api/v1/email/accounts/${accountId}/watch`, undefined, token);
  }

  drafts(
    token: string,
    params?: { limit?: number },
  ): Promise<EmailDraft[]> {
    return this.get(`/api/v1/email/drafts${queryString(params)}`, token);
  }

  createDraft(token: string, body: Record<string, unknown>): Promise<EmailDraft> {
    return this.post("/api/v1/email/drafts", body, token);
  }

  updateDraft(token: string, draftId: string, body: Record<string, unknown>): Promise<EmailDraft> {
    return this.patch(`/api/v1/email/drafts/${draftId}`, body, token);
  }

  deleteDraft(token: string, draftId: string): Promise<{ message: string }> {
    return this.delete(`/api/v1/email/drafts/${draftId}`, token);
  }

  uploadDraftAttachment(
    token: string,
    draftId: string,
    file: File,
  ): Promise<DraftAttachment> {
    const form = new FormData();
    form.append("file", file, file.name);
    return this.request<DraftAttachment>(
      `/api/v1/email/drafts/${draftId}/attachments`,
      {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
        body: form,
      },
    );
  }

  deleteDraftAttachment(
    token: string,
    draftId: string,
    attachmentId: string,
  ): Promise<{ message: string }> {
    return this.delete(
      `/api/v1/email/drafts/${draftId}/attachments/${attachmentId}`,
      token,
    );
  }

  preflightDraft(token: string, draftId: string): Promise<{ warnings: string[] }> {
    return this.get(`/api/v1/email/drafts/${draftId}/preflight`, token);
  }

  submitDraft(
    token: string,
    draftId: string,
    body: Record<string, unknown> = { confirm_warnings: true },
  ): Promise<DraftSubmitResult> {
    return this.post(`/api/v1/email/drafts/${draftId}/submit`, body, token);
  }

  contacts(
    token: string,
    params?: { q?: string; group_id?: string },
  ): Promise<EmailContact[]> {
    return this.get(`/api/v1/contacts${queryString(params)}`, token);
  }

  createContact(token: string, body: Record<string, unknown>): Promise<EmailContact> {
    return this.post("/api/v1/contacts", body, token);
  }

  updateContact(
    token: string,
    contactId: string,
    body: Record<string, unknown>,
  ): Promise<EmailContact> {
    return this.patch(`/api/v1/contacts/${contactId}`, body, token);
  }

  deleteContact(token: string, contactId: string): Promise<{ message: string }> {
    return this.delete(`/api/v1/contacts/${contactId}`, token);
  }

  saveSenderFromMessage(
    token: string,
    messageId: string,
    body: { group_ids?: string[] } = {},
  ): Promise<SaveSenderResult> {
    return this.post(`/api/v1/contacts/from-message/${messageId}`, body, token);
  }

  contactGroups(token: string): Promise<ContactGroup[]> {
    return this.get("/api/v1/contact-groups", token);
  }

  createContactGroup(
    token: string,
    body: { name: string; description?: string },
  ): Promise<ContactGroup> {
    return this.post("/api/v1/contact-groups", body, token);
  }

  updateContactGroup(
    token: string,
    groupId: string,
    body: { name?: string; description?: string },
  ): Promise<ContactGroup> {
    return this.patch(`/api/v1/contact-groups/${groupId}`, body, token);
  }

  deleteContactGroup(token: string, groupId: string): Promise<{ message: string }> {
    return this.delete(`/api/v1/contact-groups/${groupId}`, token);
  }

  addContactGroupMembers(
    token: string,
    groupId: string,
    contactIds: string[],
  ): Promise<ContactGroup> {
    return this.post(
      `/api/v1/contact-groups/${groupId}/members`,
      { contact_ids: contactIds },
      token,
    );
  }

  removeContactGroupMember(
    token: string,
    groupId: string,
    contactId: string,
  ): Promise<{ message: string }> {
    return this.delete(`/api/v1/contact-groups/${groupId}/members/${contactId}`, token);
  }

  outbox(token: string): Promise<OutboxItem[]> {
    return this.get("/api/v1/email/outbox", token);
  }

  retryOutbox(token: string, outboxId: string): Promise<OutboxItem> {
    return this.post(`/api/v1/email/outbox/${outboxId}/retry`, undefined, token);
  }

  rules(token: string): Promise<AutomationRule[]> {
    return this.get("/api/v1/rules", token);
  }

  createRule(token: string, body: Record<string, unknown>): Promise<AutomationRule> {
    return this.post("/api/v1/rules", body, token);
  }

  updateRule(token: string, ruleId: string, body: Record<string, unknown>): Promise<AutomationRule> {
    return this.patch(`/api/v1/rules/${ruleId}`, body, token);
  }

  deleteRule(token: string, ruleId: string): Promise<{ message: string }> {
    return this.delete(`/api/v1/rules/${ruleId}`, token);
  }

  previewRule(token: string, ruleId: string, messageId: string): Promise<RulePreview> {
    return this.post(`/api/v1/rules/${ruleId}/preview`, { message_id: messageId }, token);
  }

  extractMessage(token: string, messageId: string): Promise<{ tasks: ExtractedTask[]; events: ExtractedEvent[] }> {
    return this.post(`/api/v1/email/messages/${messageId}/extract`, undefined, token);
  }

  extractions(token: string, status?: string): Promise<{ tasks: ExtractedTask[]; events: ExtractedEvent[] }> {
    return this.get(`/api/v1/extractions${status ? `?status=${encodeURIComponent(status)}` : ""}`, token);
  }

  updateExtractedTask(token: string, taskId: string, body: Record<string, unknown>): Promise<ExtractedTask> {
    return this.patch(`/api/v1/extractions/tasks/${taskId}`, body, token);
  }

  updateExtractedEvent(token: string, eventId: string, body: Record<string, unknown>): Promise<ExtractedEvent> {
    return this.patch(`/api/v1/extractions/events/${eventId}`, body, token);
  }

  deleteExtractedTask(token: string, taskId: string): Promise<{ message: string }> {
    return this.delete(`/api/v1/extractions/tasks/${taskId}`, token);
  }

  restoreExtractedTask(token: string, taskId: string): Promise<ExtractedTask> {
    return this.post(`/api/v1/extractions/tasks/${taskId}/restore`, undefined, token);
  }

  purgeExtractedTask(token: string, taskId: string): Promise<{ message: string }> {
    return this.delete(`/api/v1/extractions/tasks/${taskId}/purge`, token);
  }

  deleteExtractedEvent(token: string, eventId: string): Promise<{ message: string }> {
    return this.delete(`/api/v1/extractions/events/${eventId}`, token);
  }

  restoreExtractedEvent(token: string, eventId: string): Promise<ExtractedEvent> {
    return this.post(`/api/v1/extractions/events/${eventId}/restore`, undefined, token);
  }

  purgeExtractedEvent(token: string, eventId: string): Promise<{ message: string }> {
    return this.delete(`/api/v1/extractions/events/${eventId}/purge`, token);
  }

  deletedExtractions(token: string): Promise<{ tasks: ExtractedTask[]; events: ExtractedEvent[] }> {
    return this.get("/api/v1/extractions/deleted", token);
  }

  async extractionIcal(token: string, status = "confirmed"): Promise<string> {
    const response = await fetch(
      `${this.baseUrl}/api/v1/extractions/export.ics?status=${encodeURIComponent(status)}`,
      { headers: { Authorization: `Bearer ${token}` } },
    );
    if (!response.ok) throw new Error(`Request failed: ${response.status}`);
    return response.text();
  }

  extractAttachment(token: string, attachmentId: string): Promise<AttachmentExtraction> {
    return this.post(`/api/v1/email/attachments/${attachmentId}/extract`, undefined, token);
  }

  async downloadAttachment(token: string, attachmentId: string): Promise<Blob> {
    const path = `/api/v1/email/attachments/${attachmentId}/download`;
    let response = await fetch(`${this.baseUrl}${path}`, {
      headers: { Authorization: `Bearer ${token}` },
    });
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
            response = await fetch(`${this.baseUrl}${path}`, {
              headers: { Authorization: `Bearer ${accessToken}` },
            });
          }
        } catch {
          // Fall through to the original response handling below.
        }
      }
    }
    if (!response.ok) {
      let message = `Download failed: ${response.status}`;
      try {
        const body = (await response.json()) as { error?: ApiError };
        if (body.error?.message) message = body.error.message;
      } catch {
        // Ignore non-JSON error bodies.
      }
      const error = new Error(message) as Error & { status?: number };
      error.status = response.status;
      throw error;
    }
    return response.blob();
  }

  attachmentText(token: string, attachmentId: string): Promise<AttachmentExtraction> {
    return this.get(`/api/v1/email/attachments/${attachmentId}/text`, token);
  }

  models(token: string): Promise<ModelsInfo> {
    return this.get("/api/v1/models", token);
  }

  createModelCredential(token: string, body: Record<string, unknown>): Promise<ModelCredential> {
    return this.post("/api/v1/me/model-credentials", body, token);
  }

  deleteModelCredential(token: string, credentialId: string): Promise<{ message: string }> {
    return this.delete(`/api/v1/me/model-credentials/${credentialId}`, token);
  }

  updateModelPreference(token: string, body: Record<string, unknown>): Promise<Record<string, unknown>> {
    return this.patch("/api/v1/me/model-preferences", body, token);
  }

  trash(token: string): Promise<TrashMessage[]> {
    return this.get("/api/v1/trash", token);
  }

  trashMessage(token: string, messageId: string): Promise<{ message: string }> {
    return this.delete(`/api/v1/email/messages/${messageId}`, token);
  }

  restoreMessage(token: string, messageId: string): Promise<{ message: string }> {
    return this.post(`/api/v1/trash/${messageId}/restore`, undefined, token);
  }

  permanentlyDeleteMessage(token: string, messageId: string): Promise<{ message: string }> {
    return this.delete(`/api/v1/trash/${messageId}?confirm=true`, token);
  }

  emptyTrash(token: string): Promise<Record<string, unknown>> {
    return this.post("/api/v1/trash/empty?confirm=true", undefined, token);
  }

  exportMyData(token: string): Promise<Record<string, unknown>> {
    return this.get("/api/v1/me/export", token);
  }

  /* ---------------------------------------------------------------- admin */

  adminUsers(token: string): Promise<AdminUser[]> {
    return this.get("/api/v1/admin/users", token);
  }

  adminUpdateUser(token: string, userId: string, body: Record<string, unknown>): Promise<AdminUser> {
    return this.patch(`/api/v1/admin/users/${userId}`, body, token);
  }

  adminInvites(token: string): Promise<AdminInvite[]> {
    return this.get("/api/v1/admin/invites", token);
  }

  adminCreateInvite(
    token: string,
    body: { email: string; role: string },
  ): Promise<AdminInviteCreated> {
    return this.post("/api/v1/admin/invites", body, token);
  }

  adminRevokeInvite(token: string, inviteId: string): Promise<AdminInvite> {
    return this.delete(`/api/v1/admin/invites/${inviteId}`, token);
  }

  adminAuditLogs(token: string, params?: { limit?: number }): Promise<AdminAuditLog[]> {
    return this.get(`/api/v1/admin/audit-logs${queryString(params)}`, token);
  }

  adminSystemStatus(token: string): Promise<AdminSystemStatus> {
    return this.get("/api/v1/admin/system/status", token);
  }

  adminModelPolicy(token: string): Promise<ModelPolicy> {
    return this.get("/api/v1/admin/model-policy", token);
  }

  adminUpdateModelPolicy(token: string, body: Record<string, unknown>): Promise<ModelPolicy> {
    return this.patch("/api/v1/admin/model-policy", body, token);
  }

  adminRules(token: string, status?: string): Promise<AutomationRule[]> {
    return this.get(
      `/api/v1/admin/rules${status ? `?status=${encodeURIComponent(status)}` : ""}`,
      token,
    );
  }

  adminDecideRule(token: string, ruleId: string, approve: boolean): Promise<AutomationRule> {
    return this.post(`/api/v1/admin/rules/${ruleId}/decision`, { approve }, token);
  }

  adminUsageReport(token: string): Promise<AdminUsageReport> {
    return this.get("/api/v1/admin/usage-report", token);
  }

  adminRetentionPolicy(token: string): Promise<RetentionPolicy> {
    return this.get("/api/v1/admin/retention-policy", token);
  }

  adminUpdateRetentionPolicy(
    token: string,
    body: Record<string, unknown>,
  ): Promise<RetentionPolicy> {
    return this.patch("/api/v1/admin/retention-policy", body, token);
  }

  adminRunRetention(token: string, dryRun: boolean): Promise<RetentionRunResult> {
    return this.post("/api/v1/admin/retention/run", { dry_run: dryRun }, token);
  }

  adminDeletionJobs(token: string, limit = 100): Promise<DeletionJob[]> {
    return this.get(`/api/v1/admin/deletion-jobs${queryString({ limit })}`, token);
  }

  adminLegalHolds(token: string, status?: string): Promise<LegalHold[]> {
    return this.get(
      `/api/v1/admin/legal-holds${status ? `?status=${encodeURIComponent(status)}` : ""}`,
      token,
    );
  }

  adminCreateLegalHold(token: string, body: Record<string, unknown>): Promise<LegalHold> {
    return this.post("/api/v1/admin/legal-holds", body, token);
  }

  adminDecideLegalHold(
    token: string,
    holdId: string,
    body: { approve: boolean; note?: string },
  ): Promise<LegalHold> {
    return this.post(`/api/v1/admin/legal-holds/${holdId}/decision`, body, token);
  }

  adminRequestHoldRelease(token: string, holdId: string, reason: string): Promise<LegalHold> {
    return this.post(`/api/v1/admin/legal-holds/${holdId}/release-request`, { reason }, token);
  }

  adminDecideHoldRelease(
    token: string,
    holdId: string,
    approve: boolean,
  ): Promise<LegalHold> {
    return this.post(`/api/v1/admin/legal-holds/${holdId}/release-decision`, { approve }, token);
  }

  adminSecurityPolicy(token: string): Promise<SecurityPolicy> {
    return this.get("/api/v1/admin/security-policy", token);
  }

  adminUpdateSecurityPolicy(
    token: string,
    body: Record<string, unknown>,
  ): Promise<SecurityPolicy> {
    return this.patch("/api/v1/admin/security-policy", body, token);
  }

  adminTombstones(token: string, limit = 200): Promise<DataTombstone[]> {
    return this.get(`/api/v1/admin/tombstones${queryString({ limit })}`, token);
  }

  async adminAuditExport(
    token: string,
    params: {
      fmt?: "jsonl" | "csv";
      action?: string;
      date_from?: string;
      date_to?: string;
      limit?: number;
    },
  ): Promise<{ blob: Blob; filename: string }> {
    const response = await fetch(
      `${this.baseUrl}/api/v1/admin/audit-logs/export${queryString(params)}`,
      { headers: { Authorization: `Bearer ${token}` } },
    );
    if (!response.ok) throw new Error(`Request failed: ${response.status}`);
    const disposition = response.headers.get("Content-Disposition") ?? "";
    const match = /filename="?([^";]+)"?/.exec(disposition);
    return {
      blob: await response.blob(),
      filename: match?.[1] ?? `audit-logs.${params.fmt ?? "jsonl"}`,
    };
  }
}

export function createApiClient(): ApiClient {
  const baseUrl = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";
  return new ApiClient(baseUrl);
}
