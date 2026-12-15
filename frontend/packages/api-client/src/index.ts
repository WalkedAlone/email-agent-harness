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

export class ApiClient {
  constructor(private readonly baseUrl: string) {}

  async request<T>(path: string, init: RequestInit = {}): Promise<T> {
    const response = await fetch(`${this.baseUrl}${path}`, {
      ...init,
      headers: {
        "Content-Type": "application/json",
        ...(init.headers ?? {}),
      },
    });
    const body = await response.json().catch(() => ({}));
    if (!response.ok) {
      const error = body?.error as ApiError | undefined;
      throw new Error(error?.message ?? `Request failed: ${response.status}`);
    }
    return body as T;
  }

  login(identifier: string, password: string): Promise<LoginResponse> {
    return this.request<LoginResponse>("/api/v1/auth/login", {
      method: "POST",
      body: JSON.stringify({ identifier, password }),
    });
  }

  me(accessToken: string): Promise<Record<string, unknown>> {
    return this.request<Record<string, unknown>>("/api/v1/auth/me", {
      headers: { Authorization: `Bearer ${accessToken}` },
    });
  }
}

export function createApiClient(): ApiClient {
  const baseUrl = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";
  return new ApiClient(baseUrl);
}
