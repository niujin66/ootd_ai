/**
 * Apple / Google-grade Account & Privacy Center API client for OOTD Atelier Web.
 *
 * - Keeps unsubmitted passwords strictly local during strength evaluation.
 * - Supports short-lived Access Token + rotating Refresh Token (RFC 9700).
 * - Uses sessionStorage by default for shared-computer safety; persists to
 *   localStorage only when the user explicitly trusts the current device.
 */

export interface AuthPrivacySettings {
  allow_ai_preference_memory: boolean;
  allow_weather_location: boolean;
  allow_tryon_analytics: boolean;
  allow_public_share: boolean;
  allow_personal_body_in_share: boolean;
  consent_version: string;
  privacy_updated_at?: string;
}

export interface AuthUserProfile {
  user_id: string;
  account_masked: string;
  account_type: "email" | "username" | string;
  display_name: string;
  role: "consumer" | "merchant" | "admin" | string;
  merchant_id: string | null;
  mfa_enabled: boolean;
  status: string;
  privacy: AuthPrivacySettings;
  created_at: string;
  password_updated_at: string;
  last_login_at: string | null;
  remaining_recovery_codes?: number;
}

export interface AuthSessionTokens {
  session_id: string;
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  refresh_expires_in: number;
  access_expires_at: string;
  refresh_expires_at: string;
  device_label: string;
  ip_masked: string;
}

export interface StoredAuthSession {
  baseUrl: string;
  trustedDevice: boolean;
  user: AuthUserProfile;
  session: AuthSessionTokens;
}

export interface AuthDeviceSessionItem {
  session_id: string;
  device_label: string;
  client_type: string;
  ip_masked: string;
  created_at: string;
  last_seen_at: string;
  refresh_expires_at: string;
  is_current: boolean;
}

export interface AuthSecurityEventItem {
  event_id: string;
  event_type: string;
  severity: "info" | "warning" | "critical" | string;
  summary: string;
  device_label: string;
  ip_masked: string;
  created_at: string;
}

export interface LocalPasswordStrength {
  valid: boolean;
  score: number;
  level: "weak" | "fair" | "good" | "strong";
  label: string;
  issues: string[];
  checks: {
    lengthOk: boolean;
    classesOk: boolean;
    notCommonOk: boolean;
    noAccountOk: boolean;
  };
}

export type LoginResult =
  | {
      status: "authenticated";
      user: AuthUserProfile;
      session: AuthSessionTokens;
    }
  | {
      status: "mfa_required";
      mfa_challenge_token: string;
      mfa_methods: string[];
      expires_in: number;
      account_masked: string;
    };

export interface TotpSetupPayload {
  secret: string;
  manual_entry_key: string;
  otpauth_uri: string;
  issuer: string;
  digits: number;
  period_seconds: number;
  note: string;
}

const AUTH_STORAGE_KEY = "ootd_atelier_auth_session_v1";

const COMMON_WEAK_PASSWORDS = new Set([
  "1234567890",
  "0123456789",
  "123456789012",
  "password123",
  "password1234",
  "qwerty1234",
  "qwertyuiop",
  "abcd123456",
  "admin12345",
  "admin123456",
  "letmein123",
  "welcome123",
  "ootd123456",
  "1q2w3e4r5t",
  "0000000000",
  "1111111111",
  "8888888888",
]);

export function normalizeBaseUrl(raw: string): string {
  const trimmed = (raw || "").trim().replace(/\/+$/, "");
  return trimmed || "/api";
}

export function detectBrowserDeviceLabel(): string {
  const ua = navigator.userAgent || "";
  let browser = "浏览器";
  if (/Edg\//i.test(ua)) browser = "Edge";
  else if (/Chrome\//i.test(ua) && /Safari\//i.test(ua)) browser = "Chrome";
  else if (/Firefox\//i.test(ua)) browser = "Firefox";
  else if (/Safari\//i.test(ua)) browser = "Safari";

  let os = "桌面端";
  if (/Windows/i.test(ua)) os = "Windows";
  else if (/Mac OS|Macintosh/i.test(ua)) os = "macOS";
  else if (/iPhone|iPad/i.test(ua)) os = "iOS";
  else if (/Android/i.test(ua)) os = "Android";
  else if (/Linux/i.test(ua)) os = "Linux";
  return `${browser} · ${os}`;
}

/**
 * Local zero-latency password strength meter matching server NIST SP 800-63B rules.
 * Never transmits keystrokes over the network.
 */
export function evaluateLocalPasswordStrength(password: string, account = ""): LocalPasswordStrength {
  const pw = (password || "").normalize("NFKC");
  const lower = pw.toLowerCase();
  const hasLower = /[a-z]/.test(pw);
  const hasUpper = /[A-Z]/.test(pw);
  const hasDigit = /\d/.test(pw);
  const hasSymbol = /[^a-zA-Z0-9]/.test(pw);
  const classes = [hasLower, hasUpper, hasDigit, hasSymbol].filter(Boolean).length;

  const lengthOk = pw.length >= 10 && pw.length <= 128 && pw.trim() === pw;
  const classesOk = pw.length >= 14 ? classes >= 2 : classes >= 3;
  const uniqueChars = new Set(lower).size;
  const notCommonOk = pw.length > 0 && !COMMON_WEAK_PASSWORDS.has(lower) && uniqueChars > 2;
  const acctNorm = (account || "").normalize("NFKC").trim().toLowerCase();
  const acctLocal = acctNorm.includes("@") ? acctNorm.split("@")[0] : acctNorm;
  const noAccountOk = acctLocal.length < 3 || !lower.includes(acctLocal);

  const issues: string[] = [];
  if (pw.length < 10) issues.push("至少 10 位字符");
  if (pw.trim() !== pw) issues.push("首尾不要包含空格");
  if (!notCommonOk && pw.length > 0) issues.push("不能使用常见弱口令或重复字符");
  if (!noAccountOk) issues.push("密码不能包含账号名");
  if (pw.length >= 10 && !classesOk) {
    issues.push(pw.length >= 14 ? "至少包含 2 种字符类型" : "10–13 位需包含大小写/数字/符号至少 3 种（或 14 位以上短语）");
  }

  let score = Math.min(40, pw.length * 3) + classes * 12 + Math.round((uniqueChars / Math.max(1, pw.length)) * 12);
  if (issues.length > 0) score = Math.min(score, 45);
  score = Math.max(0, Math.min(100, score));

  let level: LocalPasswordStrength["level"] = "weak";
  let label = "较弱";
  if (score >= 80 && issues.length === 0) {
    level = "strong";
    label = "很强";
  } else if (score >= 60 && issues.length === 0) {
    level = "good";
    label = "良好";
  } else if (score >= 40) {
    level = "fair";
    label = "一般";
  }

  return {
    valid: issues.length === 0 && lengthOk && classesOk && notCommonOk && noAccountOk,
    score,
    level,
    label,
    issues,
    checks: { lengthOk, classesOk, notCommonOk, noAccountOk },
  };
}

export function loadStoredAuthSession(): StoredAuthSession | null {
  for (const store of [sessionStorage, localStorage]) {
    try {
      const raw = store.getItem(AUTH_STORAGE_KEY);
      if (!raw) continue;
      const parsed = JSON.parse(raw) as StoredAuthSession;
      if (parsed?.session?.access_token && parsed?.user?.user_id) {
        return parsed;
      }
    } catch {
      // ignore corrupted storage
    }
  }
  return null;
}

export function saveStoredAuthSession(data: StoredAuthSession): void {
  const raw = JSON.stringify(data);
  if (data.trustedDevice) {
    localStorage.setItem(AUTH_STORAGE_KEY, raw);
    sessionStorage.removeItem(AUTH_STORAGE_KEY);
  } else {
    sessionStorage.setItem(AUTH_STORAGE_KEY, raw);
    localStorage.removeItem(AUTH_STORAGE_KEY);
  }
}

export function clearStoredAuthSession(): void {
  sessionStorage.removeItem(AUTH_STORAGE_KEY);
  localStorage.removeItem(AUTH_STORAGE_KEY);
}

async function authFetch<T>(
  baseUrl: string,
  path: string,
  options: {
    method?: string;
    token?: string;
    body?: unknown;
  } = {}
): Promise<T> {
  const url = `${normalizeBaseUrl(baseUrl)}${path}`;
  const headers: Record<string, string> = {
    "ngrok-skip-browser-warning": "true",
  };
  if (options.token) {
    headers["Authorization"] = `Bearer ${options.token}`;
  }
  if (options.body !== undefined) {
    headers["Content-Type"] = "application/json";
  }
  const resp = await fetch(url, {
    method: options.method || "GET",
    headers,
    body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
  });
  const text = await resp.text();
  let data: any = null;
  try {
    data = text ? JSON.parse(text) : {};
  } catch {
    data = { message: text };
  }
  if (!resp.ok) {
    const msg = data?.error?.message || data?.detail || `请求失败（HTTP ${resp.status}）`;
    const err = new Error(msg) as Error & { status?: number; code?: string };
    err.status = resp.status;
    err.code = data?.error?.code;
    throw err;
  }
  return data as T;
}

export async function registerAccount(
  baseUrl: string,
  payload: {
    account: string;
    password: string;
    display_name?: string;
    role: "consumer" | "merchant";
    merchant_id?: string;
    merchant_invite_code?: string;
    accept_privacy: boolean;
  }
): Promise<{ status: "authenticated"; user: AuthUserProfile; session: AuthSessionTokens }> {
  return authFetch(baseUrl, "/v1/auth/register", {
    method: "POST",
    body: {
      ...payload,
      device_label: detectBrowserDeviceLabel(),
      client_type: "web",
      use_cookie: false,
    },
  });
}

export async function loginAccount(
  baseUrl: string,
  payload: { account: string; password: string }
): Promise<LoginResult> {
  return authFetch(baseUrl, "/v1/auth/login", {
    method: "POST",
    body: {
      ...payload,
      device_label: detectBrowserDeviceLabel(),
      client_type: "web",
      use_cookie: false,
    },
  });
}

export async function verifyMfaLogin(
  baseUrl: string,
  challengeToken: string,
  code: string
): Promise<{ status: "authenticated"; mfa_method: string; user: AuthUserProfile; session: AuthSessionTokens }> {
  return authFetch(baseUrl, "/v1/auth/login/mfa", {
    method: "POST",
    body: { mfa_challenge_token: challengeToken, code },
  });
}

export async function refreshAuthSession(
  baseUrl: string,
  refreshToken: string
): Promise<{ status: "authenticated"; user: AuthUserProfile; session: AuthSessionTokens }> {
  return authFetch(baseUrl, "/v1/auth/refresh", {
    method: "POST",
    body: { refresh_token: refreshToken, use_cookie: false },
  });
}

export async function logoutAccount(baseUrl: string, accessToken: string): Promise<void> {
  await authFetch(baseUrl, "/v1/auth/logout", { method: "POST", token: accessToken });
}

export async function fetchCurrentUser(
  baseUrl: string,
  accessToken: string
): Promise<{ user: AuthUserProfile; current_session_id: string; device_label: string }> {
  return authFetch(baseUrl, "/v1/auth/me", { token: accessToken });
}

export async function updateDisplayName(
  baseUrl: string,
  accessToken: string,
  displayName: string
): Promise<{ user: AuthUserProfile }> {
  return authFetch(baseUrl, "/v1/auth/me", {
    method: "PATCH",
    token: accessToken,
    body: { display_name: displayName },
  });
}

export async function changeAccountPassword(
  baseUrl: string,
  accessToken: string,
  currentPassword: string,
  newPassword: string
): Promise<{ changed: boolean; revoked_other_sessions: number }> {
  return authFetch(baseUrl, "/v1/auth/password/change", {
    method: "POST",
    token: accessToken,
    body: { current_password: currentPassword, new_password: newPassword },
  });
}

export async function fetchActiveSessions(
  baseUrl: string,
  accessToken: string
): Promise<{ total: number; sessions: AuthDeviceSessionItem[] }> {
  return authFetch(baseUrl, "/v1/auth/sessions", { token: accessToken });
}

export async function revokeDeviceSession(
  baseUrl: string,
  accessToken: string,
  sessionId: string
): Promise<{ revoked: boolean }> {
  return authFetch(baseUrl, `/v1/auth/sessions/${encodeURIComponent(sessionId)}`, {
    method: "DELETE",
    token: accessToken,
  });
}

export async function revokeOtherDevices(
  baseUrl: string,
  accessToken: string
): Promise<{ revoked_count: number }> {
  return authFetch(baseUrl, "/v1/auth/sessions/revoke-others", {
    method: "POST",
    token: accessToken,
  });
}

export async function setupTotpMfa(
  baseUrl: string,
  accessToken: string,
  currentPassword: string
): Promise<TotpSetupPayload> {
  return authFetch(baseUrl, "/v1/auth/mfa/totp/setup", {
    method: "POST",
    token: accessToken,
    body: { current_password: currentPassword },
  });
}

export async function enableTotpMfa(
  baseUrl: string,
  accessToken: string,
  code: string
): Promise<{ mfa_enabled: boolean; recovery_codes: string[]; recovery_notice: string }> {
  return authFetch(baseUrl, "/v1/auth/mfa/totp/enable", {
    method: "POST",
    token: accessToken,
    body: { code },
  });
}

export async function disableTotpMfa(
  baseUrl: string,
  accessToken: string,
  currentPassword: string,
  code: string
): Promise<{ mfa_enabled: boolean }> {
  return authFetch(baseUrl, "/v1/auth/mfa/totp/disable", {
    method: "POST",
    token: accessToken,
    body: { current_password: currentPassword, code },
  });
}

export async function updatePrivacyPreferences(
  baseUrl: string,
  accessToken: string,
  updates: Partial<AuthPrivacySettings>
): Promise<{ privacy: AuthPrivacySettings }> {
  return authFetch(baseUrl, "/v1/auth/privacy", {
    method: "PUT",
    token: accessToken,
    body: updates,
  });
}

export async function exportPersonalDataBundle(
  baseUrl: string,
  accessToken: string,
  currentPassword: string
): Promise<Record<string, unknown>> {
  return authFetch(baseUrl, "/v1/auth/privacy/export", {
    method: "POST",
    token: accessToken,
    body: { current_password: currentPassword },
  });
}

export async function fetchSecurityEvents(
  baseUrl: string,
  accessToken: string
): Promise<{ total: number; events: AuthSecurityEventItem[] }> {
  return authFetch(baseUrl, "/v1/auth/security-events?limit=30", { token: accessToken });
}

export async function deleteAccountPermanently(
  baseUrl: string,
  accessToken: string,
  payload: { current_password: string; confirm_phrase: string; mfa_code?: string }
): Promise<{ deleted: boolean; erased_preferences: number; erased_shares: number }> {
  return authFetch(baseUrl, "/v1/auth/account/delete", {
    method: "POST",
    token: accessToken,
    body: payload,
  });
}
