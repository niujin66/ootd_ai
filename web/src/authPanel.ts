/**
 * Apple / Google-inspired Account Sign-In & Privacy Security Center UI Controller.
 *
 * Renders into a dedicated <dialog id="accountDialog"> and wires the top-bar
 * account button (#openAccountBtn). Uses strictly escaped HTML and keeps the
 * logged-in session synced with the studio's remote API config.
 */

import {
  AuthDeviceSessionItem,
  AuthPrivacySettings,
  AuthSecurityEventItem,
  StoredAuthSession,
  TotpSetupPayload,
  changeAccountPassword,
  clearStoredAuthSession,
  deleteAccountPermanently,
  disableTotpMfa,
  enableTotpMfa,
  evaluateLocalPasswordStrength,
  exportPersonalDataBundle,
  fetchActiveSessions,
  fetchCurrentUser,
  fetchSecurityEvents,
  loadStoredAuthSession,
  loginAccount,
  logoutAccount,
  normalizeBaseUrl,
  refreshAuthSession,
  registerAccount,
  revokeDeviceSession,
  revokeOtherDevices,
  saveStoredAuthSession,
  setupTotpMfa,
  updateDisplayName,
  updatePrivacyPreferences,
  verifyMfaLogin,
} from "./authApi";
import { escapeHtml } from "./dom";

export interface AuthPanelDeps {
  getBaseUrl: () => string;
  onSessionApplied: (baseUrl: string, accessToken: string, userLabel: string) => void;
  onSessionCleared: () => void;
  onToast: (msg: string) => void;
}

type SignedOutMode = "login" | "register" | "mfa";
type CenterTab = "overview" | "privacy" | "mfa" | "devices";

export function createAuthPanelController(deps: AuthPanelDeps) {
  const triggerBtn = document.getElementById("openAccountBtn") as HTMLButtonElement | null;
  const triggerLabel = document.getElementById("accountBtnLabel");
  const triggerAvatar = document.getElementById("accountBtnAvatar");

  let dialog = document.getElementById("accountDialog") as HTMLDialogElement | null;
  if (!dialog) {
    dialog = document.createElement("dialog");
    dialog.id = "accountDialog";
    dialog.className = "account-dialog";
    dialog.setAttribute("closedby", "any");
    dialog.setAttribute("aria-labelledby", "accountDialogTitle");
    document.body.appendChild(dialog);
  }

  let stored: StoredAuthSession | null = loadStoredAuthSession();
  let signedOutMode: SignedOutMode = "login";
  let centerTab: CenterTab = "overview";
  let pendingMfaChallenge = "";
  let pendingMfaAccountMasked = "";
  let pendingTrustedDevice = false;
  let pendingBaseUrl = "";
  let totpSetupData: TotpSetupPayload | null = null;
  let latestRecoveryCodes: string[] = [];
  let cachedSessions: AuthDeviceSessionItem[] = [];
  let cachedEvents: AuthSecurityEventItem[] = [];
  let bannerMsg = "";
  let bannerKind: "error" | "success" | "" = "";
  let busy = false;

  function activeBaseUrl(): string {
    return normalizeBaseUrl(stored?.baseUrl || pendingBaseUrl || deps.getBaseUrl());
  }

  function updateTriggerButton(): void {
    if (!triggerBtn || !triggerLabel || !triggerAvatar) return;
    if (stored) {
      const name = stored.user.display_name || stored.user.account_masked;
      triggerLabel.textContent = name.length > 10 ? `${name.slice(0, 10)}…` : name;
      triggerAvatar.textContent = (name.trim()[0] || "衣").toUpperCase();
      triggerBtn.classList.add("is-signed-in");
      triggerBtn.title = `衣序账号：${stored.user.account_masked}（点击管理隐私与设备）`;
    } else {
      triggerLabel.textContent = "登录 / 隐私";
      triggerAvatar.textContent = "ID";
      triggerBtn.classList.remove("is-signed-in");
      triggerBtn.title = "登录或注册衣序账号";
    }
  }

  function setBanner(kind: "error" | "success" | "", msg: string): void {
    bannerKind = kind;
    bannerMsg = msg;
  }

  async function withAutoRefresh<T>(fn: (baseUrl: string, token: string) => Promise<T>): Promise<T> {
    if (!stored) throw new Error("请先登录账号");
    try {
      return await fn(stored.baseUrl, stored.session.access_token);
    } catch (err: any) {
      if (err?.status === 401 && stored.session.refresh_token) {
        try {
          const refreshed = await refreshAuthSession(stored.baseUrl, stored.session.refresh_token);
          stored = {
            ...stored,
            user: refreshed.user,
            session: refreshed.session,
          };
          saveStoredAuthSession(stored);
          deps.onSessionApplied(stored.baseUrl, stored.session.access_token, stored.user.display_name);
          updateTriggerButton();
          return await fn(stored.baseUrl, stored.session.access_token);
        } catch (refErr: any) {
          clearStoredAuthSession();
          stored = null;
          deps.onSessionCleared();
          updateTriggerButton();
          throw new Error(refErr?.message || "登录已失效，请重新登录");
        }
      }
      throw err;
    }
  }

  async function syncCenterData(): Promise<void> {
    if (!stored) return;
    try {
      const me = await withAutoRefresh((b, t) => fetchCurrentUser(b, t));
      if (stored) {
        stored = { ...stored, user: me.user };
        saveStoredAuthSession(stored);
      }
      if (centerTab === "devices") {
        const [sessRes, evtRes] = await Promise.all([
          withAutoRefresh((b, t) => fetchActiveSessions(b, t)),
          withAutoRefresh((b, t) => fetchSecurityEvents(b, t)),
        ]);
        cachedSessions = sessRes.sessions;
        cachedEvents = evtRes.events;
      }
      updateTriggerButton();
      render();
    } catch (err: any) {
      setBanner("error", err?.message || "同步账号信息失败");
      render();
    }
  }

  function renderStrengthMeterHtml(pw: string, acct: string): string {
    const st = evaluateLocalPasswordStrength(pw, acct);
    const activeBars = pw.length === 0 ? 0 : st.level === "strong" ? 4 : st.level === "good" ? 3 : st.level === "fair" ? 2 : 1;
    const bars = [1, 2, 3, 4]
      .map(
        (idx) =>
          `<span class="pw-bar ${idx <= activeBars ? `is-${st.level}` : ""}"></span>`
      )
      .join("");
    const check = (ok: boolean, text: string) =>
      `<span class="pw-rule ${ok ? "is-pass" : ""}">${ok ? "✓" : "○"} ${escapeHtml(text)}</span>`;
    return `
      <div class="pw-meter-row">
        <div class="pw-bars">${bars}</div>
        <span class="pw-label is-${st.level}">${pw.length ? `${escapeHtml(st.label)} (${st.score})` : "请输入 10 位以上密码"}</span>
      </div>
      <div class="pw-rules">
        ${check(st.checks.lengthOk, "10 位以上且首尾无空格")}
        ${check(st.checks.classesOk, "大小写/数字/符号 ≥ 3 类（或 14 位短语）")}
        ${check(st.checks.notCommonOk, "非常见弱口令")}
        ${check(st.checks.noAccountOk, "不含账号名")}
      </div>
    `;
  }

  function renderSignedOut(): string {
    const baseVal = escapeHtml(activeBaseUrl());
    const bannerHtml = bannerMsg
      ? `<div class="auth-banner is-${bannerKind}">${escapeHtml(bannerMsg)}</div>`
      : "";

    if (signedOutMode === "mfa") {
      return `
        <div class="dialog-box auth-dialog-box">
          <div class="dialog-header">
            <div>
              <h2 id="accountDialogTitle">两步验证确认</h2>
              <p class="auth-sub">正在保护账号 ${escapeHtml(pendingMfaAccountMasked)}</p>
            </div>
            <button type="button" class="icon-close-btn" data-auth-close aria-label="关闭">✕</button>
          </div>
          ${bannerHtml}
          <form id="authMfaForm" class="auth-form">
            <label class="field">
              <span>6 位验证器动态码，或 8 位一次性恢复码</span>
              <input id="authMfaCodeInput" type="text" inputmode="text" autocomplete="one-time-code"
                     placeholder="例如 123456 或 ABCD-EFGH" required />
            </label>
            <div class="dialog-actions">
              <button type="button" id="authMfaBackBtn" class="btn btn-outline">返回密码登录</button>
              <button type="submit" class="btn btn-ink" ${busy ? "disabled" : ""}>验证并登录</button>
            </div>
          </form>
        </div>
      `;
    }

    const isReg = signedOutMode === "register";
    return `
      <div class="dialog-box auth-dialog-box">
        <div class="dialog-header">
          <div>
            <h2 id="accountDialogTitle">${isReg ? "创建衣序 ID" : "登录衣序 ID"}</h2>
            <p class="auth-sub">零明文口令 · 端到端隐私保护 · 令牌防盗熔断</p>
          </div>
          <button type="button" class="icon-close-btn" data-auth-close aria-label="关闭">✕</button>
        </div>

        <div class="auth-mode-switch" role="tablist">
          <button type="button" class="auth-mode-tab ${!isReg ? "is-active" : ""}" data-auth-mode="login">账密登录</button>
          <button type="button" class="auth-mode-tab ${isReg ? "is-active" : ""}" data-auth-mode="register">注册新账号</button>
        </div>

        ${bannerHtml}

        <form id="authCredentialsForm" class="auth-form">
          <label class="field">
            <span>账号（邮箱或 3–32 位用户名）</span>
            <input id="authAccountInput" type="text" autocomplete="username" maxlength="120"
                   placeholder="例如 name@example.com 或 studio_user" required />
          </label>

          ${
            isReg
              ? `
            <div class="input-row">
              <label class="field">
                <span>昵称（可选）</span>
                <input id="authDisplayNameInput" type="text" maxlength="48" placeholder="对外显示称呼" />
              </label>
              <label class="field">
                <span>账号身份</span>
                <select id="authRoleSelect">
                  <option value="consumer">个人穿搭用户</option>
                  <option value="merchant">品牌商家账号（需邀请码）</option>
                </select>
              </label>
            </div>
            <label id="authMerchantInviteRow" class="field" hidden>
              <span>商家入驻邀请码</span>
              <input id="authMerchantInviteInput" type="password" autocomplete="off" maxlength="128"
                     placeholder="请输入平台发放的商家审核邀请码" />
            </label>
          `
              : ""
          }

          <label class="field">
            <span>密码</span>
            <div class="auth-pw-wrap">
              <input id="authPasswordInput" type="password" autocomplete="${isReg ? "new-password" : "current-password"}"
                     maxlength="128" placeholder="${isReg ? "至少 10 位，建议大小写+数字+符号" : "请输入密码"}" required />
              <button type="button" class="auth-eye-btn" data-toggle-pw="authPasswordInput">显示</button>
            </div>
          </label>

          ${isReg ? `<div id="authRegStrengthBox" class="pw-meter-box">${renderStrengthMeterHtml("", "")}</div>` : ""}

          <label class="sync-checkbox">
            <input id="authTrustDeviceChk" type="checkbox" />
            <span>在此受信任设备上保持登录（不勾选则在关闭浏览器标签后自动清除会话）</span>
          </label>

          ${
            isReg
              ? `
            <div class="auth-privacy-pledge">
              <strong>衣序隐私保护承诺</strong>
              <ul>
                <li>密码采用高强度 scrypt 独立加盐存储，登录不暴露账号是否存在</li>
                <li>账号与身材/偏好数据匿名隔离，公开分享绝不泄露邮箱、身高体重或个人人台</li>
                <li>随时可在隐私中心一键关闭偏好记忆、导出个人数据或永久注销擦除</li>
              </ul>
              <label class="sync-checkbox">
                <input id="authAcceptPrivacyChk" type="checkbox" checked />
                <span>我已阅读并同意衣序隐私保护与数据最小化原则</span>
              </label>
            </div>
          `
              : ""
          }

          <details class="auth-server-details">
            <summary>连接服务端地址（当前：${baseVal}）</summary>
            <label class="field" style="margin-top:8px">
              <span>后端 API Base URL</span>
              <input id="authBaseUrlInput" type="text" value="${baseVal}" placeholder="http://127.0.0.1:8000 或 /api" />
            </label>
          </details>

          <div class="dialog-actions">
            <button type="submit" class="btn btn-ink btn-block" ${busy ? "disabled" : ""}>
              ${busy ? "正在安全验证…" : isReg ? "创建账号并登录" : "安全登录"}
            </button>
          </div>
        </form>
      </div>
    `;
  }

  function renderSignedIn(): string {
    if (!stored) return renderSignedOut();
    const u = stored.user;
    const p = u.privacy;
    const bannerHtml = bannerMsg
      ? `<div class="auth-banner is-${bannerKind}">${escapeHtml(bannerMsg)}</div>`
      : "";

    const roleLabel = u.role === "merchant" ? "品牌商家" : u.role === "admin" ? "管理员" : "个人用户";
    let bodyHtml = "";

    if (centerTab === "overview") {
      bodyHtml = `
        <div class="auth-profile-card">
          <div class="auth-avatar-lg">${escapeHtml((u.display_name || "衣").trim()[0].toUpperCase())}</div>
          <div class="auth-profile-meta">
            <strong>${escapeHtml(u.display_name)}</strong>
            <span>${escapeHtml(u.account_masked)} · ${escapeHtml(roleLabel)}</span>
            <span class="auth-meta-sub">匿名主体编号：${escapeHtml(u.user_id)} · 两步验证：${u.mfa_enabled ? "已开启" : "未开启"}</span>
          </div>
        </div>

        <form id="authProfileForm" class="auth-card-section">
          <div class="auth-section-title">基础资料</div>
          <div class="merchant-shop-edit-row">
            <label class="field" style="flex:1">
              <span>显示昵称</span>
              <input id="authEditNameInput" type="text" maxlength="48" value="${escapeHtml(u.display_name)}" required />
            </label>
            <button type="submit" class="btn btn-outline" ${busy ? "disabled" : ""}>保存昵称</button>
          </div>
        </form>

        <form id="authChangePwForm" class="auth-card-section">
          <div class="auth-section-title">修改密码（改密后自动下线其他全部设备）</div>
          <label class="field">
            <span>当前密码</span>
            <input id="authCurPwInput" type="password" autocomplete="current-password" required />
          </label>
          <label class="field">
            <span>新密码</span>
            <input id="authNewPwInput" type="password" autocomplete="new-password" required />
          </label>
          <div id="authChgStrengthBox" class="pw-meter-box">${renderStrengthMeterHtml("", u.account_masked)}</div>
          <button type="submit" class="btn btn-ink" ${busy ? "disabled" : ""}>确认修改密码</button>
        </form>

        <div class="auth-footer-row">
          <button type="button" id="authLogoutBtn" class="btn btn-outline" ${busy ? "disabled" : ""}>退出当前设备登录</button>
        </div>
      `;
    } else if (centerTab === "privacy") {
      const toggleRow = (key: keyof AuthPrivacySettings, title: string, desc: string, checked: boolean) => `
        <label class="auth-toggle-row">
          <div class="auth-toggle-copy">
            <strong>${escapeHtml(title)}</strong>
            <span>${escapeHtml(desc)}</span>
          </div>
          <input type="checkbox" data-privacy-key="${key}" ${checked ? "checked" : ""} />
        </label>
      `;
      bodyHtml = `
        <div class="auth-card-section">
          <div class="auth-section-title">细粒度隐私控制（即时生效，同意版本 ${escapeHtml(p.consent_version)}）</div>
          ${toggleRow("allow_ai_preference_memory", "允许 AI 记住我的穿衣偏好", "关闭后，AI 搭配师仅按本次输入推荐，不读取历史色系与风格偏好", p.allow_ai_preference_memory)}
          ${toggleRow("allow_weather_location", "允许按城市查询实时天气", "关闭后，搭配推荐不对外发起城市天气查询，改用默认舒适气温", p.allow_weather_location)}
          ${toggleRow("allow_tryon_analytics", "允许计入匿名商品试穿热度", "关闭后，你在商城试穿商品不会被计入商家热度统计", p.allow_tryon_analytics)}
          ${toggleRow("allow_public_share", "允许生成只读穿搭分享卡", "关闭后，任何人都无法以你的账号创建新的公开分享链接", p.allow_public_share)}
          ${toggleRow("allow_personal_body_in_share", "允许在公开分享中附带个人人台（默认关闭）", "为了保护身材隐私，强烈建议保持关闭；公开分享始终只用标准人台", p.allow_personal_body_in_share)}
        </div>

        <form id="authExportForm" class="auth-card-section">
          <div class="auth-section-title">个人数据副本导出</div>
          <p class="auth-help-text">核验当前密码后，一键下载账号名下的资料、隐私设置、偏好、分享与安全日志 JSON（不含任何密码或令牌）。</p>
          <div class="merchant-shop-edit-row">
            <input id="authExportPwInput" type="password" placeholder="输入当前密码以验证身份" required style="flex:1" />
            <button type="submit" class="btn btn-outline" ${busy ? "disabled" : ""}>导出 JSON 副本</button>
          </div>
        </form>

        <form id="authDeleteForm" class="auth-card-section is-danger">
          <div class="auth-section-title">永久注销并擦除账号（不可恢复）</div>
          <p class="auth-help-text">执行后将立刻清除账号、全部在线会话、穿衣偏好与名下公开分享链接，并匿名化历史安全日志。</p>
          <div class="input-row">
            <input id="authDeletePwInput" type="password" placeholder="输入当前密码" required />
            <input id="authDeletePhraseInput" type="text" placeholder="输入 DELETE 确认" required />
          </div>
          ${u.mfa_enabled ? `<input id="authDeleteMfaInput" type="text" placeholder="输入 6 位两步验证码或恢复码" required />` : ""}
          <button type="submit" class="btn btn-danger" ${busy ? "disabled" : ""}>永久注销并擦除全部数据</button>
        </form>
      `;
    } else if (centerTab === "mfa") {
      if (!u.mfa_enabled) {
        bodyHtml = `
          <div class="auth-card-section">
            <div class="auth-section-title">两步验证（兼容 Apple 密码 & Google Authenticator）</div>
            <p class="auth-help-text">开启后，即使密码意外泄露，没有你手机上的 6 位动态验证码也无法登录账号。</p>
            ${
              !totpSetupData
                ? `
              <form id="authTotpSetupForm" class="merchant-shop-edit-row">
                <input id="authTotpSetupPwInput" type="password" placeholder="验证当前密码以生成密钥" required style="flex:1" />
                <button type="submit" class="btn btn-ink" ${busy ? "disabled" : ""}>开始配置</button>
              </form>
            `
                : `
              <div class="auth-mfa-box">
                <p class="auth-help-text">${escapeHtml(totpSetupData.note)}</p>
                <div class="auth-secret-pill">
                  <code>${escapeHtml(totpSetupData.manual_entry_key)}</code>
                  <button type="button" id="copyTotpSecretBtn" class="text-action">复制密钥</button>
                </div>
                <form id="authTotpEnableForm" class="merchant-shop-edit-row" style="margin-top:10px">
                  <input id="authTotpEnableCodeInput" type="text" inputmode="numeric" maxlength="10" placeholder="输入验证器生成的 6 位数字" required style="flex:1" />
                  <button type="submit" class="btn btn-ink" ${busy ? "disabled" : ""}>确认激活</button>
                </form>
              </div>
            `
            }
          </div>
        `;
      } else {
        bodyHtml = `
          <div class="auth-card-section">
            <div class="auth-section-title">两步验证已开启（高安全等级）</div>
            <p class="auth-help-text">当前剩余可用一次性恢复码：<strong>${u.remaining_recovery_codes ?? 0} 组</strong>。</p>
            ${
              latestRecoveryCodes.length
                ? `
              <div class="auth-recovery-box">
                <strong>请立刻离线保存这 8 组一次性恢复码（关闭后不再显示）</strong>
                <div class="auth-recovery-grid">
                  ${latestRecoveryCodes.map((c) => `<code>${escapeHtml(c)}</code>`).join("")}
                </div>
                <button type="button" id="copyRecoveryBtn" class="btn btn-outline" style="margin-top:8px">一键复制全部恢复码</button>
              </div>
            `
                : ""
            }
          </div>
          <form id="authTotpDisableForm" class="auth-card-section">
            <div class="auth-section-title">关闭两步验证</div>
            <div class="input-row">
              <input id="authTotpDisablePwInput" type="password" placeholder="当前密码" required />
              <input id="authTotpDisableCodeInput" type="text" placeholder="6 位动态码或恢复码" required />
            </div>
            <button type="submit" class="btn btn-outline" ${busy ? "disabled" : ""}>验证并关闭两步验证</button>
          </form>
        `;
      }
    } else {
      const sessHtml = cachedSessions.length
        ? cachedSessions
            .map(
              (s) => `
            <div class="auth-session-item">
              <div>
                <strong>${escapeHtml(s.device_label)} ${s.is_current ? '<span class="auth-badge-cur">当前设备</span>' : ""}</strong>
                <div class="auth-meta-sub">网络：${escapeHtml(s.ip_masked)} · 最近活跃：${escapeHtml(s.last_seen_at.replace("T", " ").replace("Z", ""))}</div>
              </div>
              ${
                s.is_current
                  ? ""
                  : `<button type="button" class="text-action" data-kick-session="${escapeHtml(s.session_id)}">下线</button>`
              }
            </div>
          `
            )
            .join("")
        : `<p class="auth-help-text">正在读取在线设备…</p>`;

      const evtHtml = cachedEvents.length
        ? cachedEvents
            .slice(0, 12)
            .map(
              (e) => `
            <div class="auth-event-item is-${escapeHtml(e.severity)}">
              <span class="auth-event-dot"></span>
              <div class="auth-event-body">
                <strong>${escapeHtml(e.summary)}</strong>
                <span>${escapeHtml(e.created_at.replace("T", " ").replace("Z", ""))} · ${escapeHtml(e.ip_masked || "脱敏网络")}</span>
              </div>
            </div>
          `
            )
            .join("")
        : `<p class="auth-help-text">暂无安全事件记录</p>`;

      bodyHtml = `
        <div class="auth-card-section">
          <div class="auth-section-head">
            <span class="auth-section-title">已登录设备（${cachedSessions.length}）</span>
            <button type="button" id="authRevokeOthersBtn" class="text-action">一键下线其他设备</button>
          </div>
          <div class="auth-session-list">${sessHtml}</div>
        </div>
        <div class="auth-card-section">
          <div class="auth-section-title">近期安全活动</div>
          <div class="auth-event-list">${evtHtml}</div>
        </div>
      `;
    }

    return `
      <div class="dialog-box auth-dialog-box">
        <div class="dialog-header">
          <div>
            <h2 id="accountDialogTitle">衣序账号与隐私中心</h2>
            <p class="auth-sub">${escapeHtml(u.account_masked)} · 受 scrypt 与令牌防重放保护</p>
          </div>
          <button type="button" class="icon-close-btn" data-auth-close aria-label="关闭">✕</button>
        </div>

        <div class="auth-center-tabs" role="tablist">
          <button type="button" class="auth-center-tab ${centerTab === "overview" ? "is-active" : ""}" data-center-tab="overview">账号概览</button>
          <button type="button" class="auth-center-tab ${centerTab === "privacy" ? "is-active" : ""}" data-center-tab="privacy">隐私中心</button>
          <button type="button" class="auth-center-tab ${centerTab === "mfa" ? "is-active" : ""}" data-center-tab="mfa">两步验证</button>
          <button type="button" class="auth-center-tab ${centerTab === "devices" ? "is-active" : ""}" data-center-tab="devices">设备与日志</button>
        </div>

        ${bannerHtml}
        <div class="auth-center-body">${bodyHtml}</div>
      </div>
    `;
  }

  function wireEvents(): void {
    if (!dialog) return;
    dialog.querySelectorAll("[data-auth-close]").forEach((btn) => {
      btn.addEventListener("click", () => dialog?.close());
    });
    dialog.querySelectorAll<HTMLButtonElement>("[data-auth-mode]").forEach((btn) => {
      btn.addEventListener("click", () => {
        signedOutMode = (btn.dataset.authMode as SignedOutMode) || "login";
        setBanner("", "");
        render();
      });
    });
    dialog.querySelectorAll<HTMLButtonElement>("[data-center-tab]").forEach((btn) => {
      btn.addEventListener("click", () => {
        centerTab = (btn.dataset.centerTab as CenterTab) || "overview";
        setBanner("", "");
        render();
        if (centerTab === "devices") void syncCenterData();
      });
    });
    dialog.querySelectorAll<HTMLButtonElement>("[data-toggle-pw]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const target = document.getElementById(btn.dataset.togglePw || "") as HTMLInputElement | null;
        if (!target) return;
        const show = target.type === "password";
        target.type = show ? "text" : "password";
        btn.textContent = show ? "隐藏" : "显示";
      });
    });

    // Real-time local password strength meter
    const pwInput = document.getElementById("authPasswordInput") as HTMLInputElement | null;
    const acctInput = document.getElementById("authAccountInput") as HTMLInputElement | null;
    const regStrengthBox = document.getElementById("authRegStrengthBox");
    if (pwInput && regStrengthBox) {
      const updateMeter = () => {
        regStrengthBox.innerHTML = renderStrengthMeterHtml(pwInput.value, acctInput?.value || "");
      };
      pwInput.addEventListener("input", updateMeter);
      acctInput?.addEventListener("input", updateMeter);
    }

    const newPwInput = document.getElementById("authNewPwInput") as HTMLInputElement | null;
    const chgStrengthBox = document.getElementById("authChgStrengthBox");
    if (newPwInput && chgStrengthBox && stored) {
      newPwInput.addEventListener("input", () => {
        chgStrengthBox.innerHTML = renderStrengthMeterHtml(newPwInput.value, stored?.user.account_masked || "");
      });
    }

    const roleSelect = document.getElementById("authRoleSelect") as HTMLSelectElement | null;
    const merchantInviteRow = document.getElementById("authMerchantInviteRow");
    if (roleSelect && merchantInviteRow) {
      const syncInviteRow = () => {
        merchantInviteRow.hidden = roleSelect.value !== "merchant";
      };
      syncInviteRow();
      roleSelect.addEventListener("change", syncInviteRow);
    }

    // Login / Register form
    const credForm = document.getElementById("authCredentialsForm") as HTMLFormElement | null;
    credForm?.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (busy) return;
      const account = (document.getElementById("authAccountInput") as HTMLInputElement)?.value.trim() || "";
      const password = (document.getElementById("authPasswordInput") as HTMLInputElement)?.value || "";
      const trustDevice = Boolean((document.getElementById("authTrustDeviceChk") as HTMLInputElement)?.checked);
      const baseUrlInput = (document.getElementById("authBaseUrlInput") as HTMLInputElement)?.value || deps.getBaseUrl();
      const baseUrl = normalizeBaseUrl(baseUrlInput);
      pendingBaseUrl = baseUrl;
      pendingTrustedDevice = trustDevice;

      busy = true;
      setBanner("", "");
      render();
      try {
        if (signedOutMode === "register") {
          const displayName = (document.getElementById("authDisplayNameInput") as HTMLInputElement)?.value.trim() || "";
          const role = ((document.getElementById("authRoleSelect") as HTMLSelectElement)?.value || "consumer") as
            | "consumer"
            | "merchant";
          const merchantInviteCode = (document.getElementById("authMerchantInviteInput") as HTMLInputElement)?.value.trim() || "";
          const acceptPrivacy = Boolean((document.getElementById("authAcceptPrivacyChk") as HTMLInputElement)?.checked);
          const res = await registerAccount(baseUrl, {
            account,
            password,
            display_name: displayName,
            role,
            ...(role === "merchant" && merchantInviteCode ? { merchant_invite_code: merchantInviteCode } : {}),
            accept_privacy: acceptPrivacy,
          });
          stored = { baseUrl, trustedDevice: trustDevice, user: res.user, session: res.session };
          saveStoredAuthSession(stored);
          deps.onSessionApplied(baseUrl, res.session.access_token, res.user.display_name);
          updateTriggerButton();
          centerTab = "overview";
          setBanner("success", "账号创建成功，隐私保护已默认开启");
          deps.onToast(`欢迎，${res.user.display_name}`);
        } else {
          const res = await loginAccount(baseUrl, { account, password });
          if (res.status === "mfa_required") {
            pendingMfaChallenge = res.mfa_challenge_token;
            pendingMfaAccountMasked = res.account_masked;
            signedOutMode = "mfa";
            setBanner("success", "密码校验通过，请输入两步验证码");
          } else {
            stored = { baseUrl, trustedDevice: trustDevice, user: res.user, session: res.session };
            saveStoredAuthSession(stored);
            deps.onSessionApplied(baseUrl, res.session.access_token, res.user.display_name);
            updateTriggerButton();
            centerTab = "overview";
            setBanner("success", "已安全登录衣序账号");
            deps.onToast(`已登录：${res.user.display_name}`);
          }
        }
      } catch (err: any) {
        setBanner("error", err?.message || "操作失败，请检查服务端是否已启动");
      } finally {
        busy = false;
        render();
      }
    });

    // MFA challenge form
    const mfaForm = document.getElementById("authMfaForm") as HTMLFormElement | null;
    mfaForm?.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (busy) return;
      const code = (document.getElementById("authMfaCodeInput") as HTMLInputElement)?.value.trim() || "";
      busy = true;
      setBanner("", "");
      render();
      try {
        const res = await verifyMfaLogin(activeBaseUrl(), pendingMfaChallenge, code);
        stored = {
          baseUrl: activeBaseUrl(),
          trustedDevice: pendingTrustedDevice,
          user: res.user,
          session: res.session,
        };
        pendingMfaChallenge = "";
        saveStoredAuthSession(stored);
        deps.onSessionApplied(stored.baseUrl, res.session.access_token, res.user.display_name);
        updateTriggerButton();
        centerTab = "overview";
        setBanner("success", "两步验证通过，欢迎回来");
      } catch (err: any) {
        setBanner("error", err?.message || "验证码错误");
      } finally {
        busy = false;
        render();
      }
    });

    document.getElementById("authMfaBackBtn")?.addEventListener("click", () => {
      signedOutMode = "login";
      pendingMfaChallenge = "";
      setBanner("", "");
      render();
    });

    // Profile name update
    document.getElementById("authProfileForm")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (!stored || busy) return;
      const name = (document.getElementById("authEditNameInput") as HTMLInputElement)?.value.trim() || "";
      busy = true;
      render();
      try {
        const res = await withAutoRefresh((b, t) => updateDisplayName(b, t, name));
        if (stored) {
          stored = { ...stored, user: res.user };
          saveStoredAuthSession(stored);
        }
        updateTriggerButton();
        setBanner("success", "昵称已更新");
      } catch (err: any) {
        setBanner("error", err?.message || "更新失败");
      } finally {
        busy = false;
        render();
      }
    });

    // Password change
    document.getElementById("authChangePwForm")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (!stored || busy) return;
      const curPw = (document.getElementById("authCurPwInput") as HTMLInputElement)?.value || "";
      const newPw = (document.getElementById("authNewPwInput") as HTMLInputElement)?.value || "";
      busy = true;
      render();
      try {
        const res = await withAutoRefresh((b, t) => changeAccountPassword(b, t, curPw, newPw));
        setBanner("success", `密码已修改，并自动下线其他 ${res.revoked_other_sessions} 台设备`);
      } catch (err: any) {
        setBanner("error", err?.message || "修改密码失败");
      } finally {
        busy = false;
        render();
      }
    });

    // Logout
    document.getElementById("authLogoutBtn")?.addEventListener("click", async () => {
      if (!stored || busy) return;
      busy = true;
      render();
      try {
        await logoutAccount(stored.baseUrl, stored.session.access_token).catch(() => {});
      } finally {
        clearStoredAuthSession();
        stored = null;
        totpSetupData = null;
        latestRecoveryCodes = [];
        signedOutMode = "login";
        deps.onSessionCleared();
        updateTriggerButton();
        busy = false;
        setBanner("success", "已安全退出当前设备");
        render();
      }
    });

    // Privacy toggles (instant sync)
    dialog.querySelectorAll<HTMLInputElement>("[data-privacy-key]").forEach((chk) => {
      chk.addEventListener("change", async () => {
        if (!stored) return;
        const key = chk.dataset.privacyKey as keyof AuthPrivacySettings;
        try {
          const res = await withAutoRefresh((b, t) =>
            updatePrivacyPreferences(b, t, { [key]: chk.checked } as Partial<AuthPrivacySettings>)
          );
          if (stored) {
            stored = { ...stored, user: { ...stored.user, privacy: res.privacy } };
            saveStoredAuthSession(stored);
          }
          setBanner("success", "隐私设置已即时生效");
          render();
        } catch (err: any) {
          setBanner("error", err?.message || "保存隐私设置失败");
          render();
        }
      });
    });

    // Export personal data
    document.getElementById("authExportForm")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (!stored || busy) return;
      const pw = (document.getElementById("authExportPwInput") as HTMLInputElement)?.value || "";
      busy = true;
      render();
      try {
        const bundle = await withAutoRefresh((b, t) => exportPersonalDataBundle(b, t, pw));
        const blob = new Blob([JSON.stringify(bundle, null, 2)], { type: "application/json;charset=utf-8" });
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = `ootd-privacy-export-${new Date().toISOString().slice(0, 10)}.json`;
        a.click();
        URL.revokeObjectURL(url);
        setBanner("success", "个人数据副本已导出并下载到本地");
      } catch (err: any) {
        setBanner("error", err?.message || "导出失败");
      } finally {
        busy = false;
        render();
      }
    });

    // Account permanent delete
    document.getElementById("authDeleteForm")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (!stored || busy) return;
      const pw = (document.getElementById("authDeletePwInput") as HTMLInputElement)?.value || "";
      const phrase = (document.getElementById("authDeletePhraseInput") as HTMLInputElement)?.value.trim() || "";
      const mfaCode = (document.getElementById("authDeleteMfaInput") as HTMLInputElement)?.value.trim() || "";
      busy = true;
      render();
      try {
        await withAutoRefresh((b, t) =>
          deleteAccountPermanently(b, t, {
            current_password: pw,
            confirm_phrase: phrase,
            mfa_code: mfaCode,
          })
        );
        clearStoredAuthSession();
        stored = null;
        signedOutMode = "login";
        deps.onSessionCleared();
        updateTriggerButton();
        setBanner("success", "账号及关联的个人偏好、分享数据已永久擦除");
        deps.onToast("账号已永久注销");
      } catch (err: any) {
        setBanner("error", err?.message || "注销失败");
      } finally {
        busy = false;
        render();
      }
    });

    // TOTP 2FA setup / enable / disable
    document.getElementById("authTotpSetupForm")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (!stored || busy) return;
      const pw = (document.getElementById("authTotpSetupPwInput") as HTMLInputElement)?.value || "";
      busy = true;
      render();
      try {
        totpSetupData = await withAutoRefresh((b, t) => setupTotpMfa(b, t, pw));
        setBanner("success", "密钥已生成，请录入验证器并提交 6 位动态码");
      } catch (err: any) {
        setBanner("error", err?.message || "初始化两步验证失败");
      } finally {
        busy = false;
        render();
      }
    });

    document.getElementById("copyTotpSecretBtn")?.addEventListener("click", () => {
      if (!totpSetupData) return;
      void navigator.clipboard?.writeText(totpSetupData.secret);
      deps.onToast("两步验证密钥已复制");
    });

    document.getElementById("authTotpEnableForm")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (!stored || busy) return;
      const code = (document.getElementById("authTotpEnableCodeInput") as HTMLInputElement)?.value.trim() || "";
      busy = true;
      render();
      try {
        const res = await withAutoRefresh((b, t) => enableTotpMfa(b, t, code));
        latestRecoveryCodes = res.recovery_codes;
        totpSetupData = null;
        if (stored) {
          stored = {
            ...stored,
            user: { ...stored.user, mfa_enabled: true, remaining_recovery_codes: res.recovery_codes.length },
          };
          saveStoredAuthSession(stored);
        }
        setBanner("success", "两步验证已开启，请立即妥善保存下方 8 组一次性恢复码");
      } catch (err: any) {
        setBanner("error", err?.message || "动态码校验失败");
      } finally {
        busy = false;
        render();
      }
    });

    document.getElementById("copyRecoveryBtn")?.addEventListener("click", () => {
      if (!latestRecoveryCodes.length) return;
      void navigator.clipboard?.writeText(latestRecoveryCodes.join("\n"));
      deps.onToast("8 组恢复码已复制到剪贴板");
    });

    document.getElementById("authTotpDisableForm")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (!stored || busy) return;
      const pw = (document.getElementById("authTotpDisablePwInput") as HTMLInputElement)?.value || "";
      const code = (document.getElementById("authTotpDisableCodeInput") as HTMLInputElement)?.value.trim() || "";
      busy = true;
      render();
      try {
        await withAutoRefresh((b, t) => disableTotpMfa(b, t, pw, code));
        latestRecoveryCodes = [];
        if (stored) {
          stored = { ...stored, user: { ...stored.user, mfa_enabled: false, remaining_recovery_codes: 0 } };
          saveStoredAuthSession(stored);
        }
        setBanner("success", "两步验证已关闭");
      } catch (err: any) {
        setBanner("error", err?.message || "关闭失败");
      } finally {
        busy = false;
        render();
      }
    });

    // Session kicks
    dialog.querySelectorAll<HTMLButtonElement>("[data-kick-session]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const sid = btn.dataset.kickSession || "";
        if (!sid || !stored) return;
        try {
          await withAutoRefresh((b, t) => revokeDeviceSession(b, t, sid));
          setBanner("success", "已将该设备移出登录列表");
          await syncCenterData();
        } catch (err: any) {
          setBanner("error", err?.message || "下线设备失败");
          render();
        }
      });
    });

    document.getElementById("authRevokeOthersBtn")?.addEventListener("click", async () => {
      if (!stored) return;
      try {
        const res = await withAutoRefresh((b, t) => revokeOtherDevices(b, t));
        setBanner("success", `已一键下线其他 ${res.revoked_count} 台设备`);
        await syncCenterData();
      } catch (err: any) {
        setBanner("error", err?.message || "操作失败");
        render();
      }
    });
  }

  function render(): void {
    if (!dialog) return;
    dialog.innerHTML = stored ? renderSignedIn() : renderSignedOut();
    wireEvents();
  }

  function open(): void {
    if (!dialog) return;
    setBanner("", "");
    render();
    dialog.showModal();
    if (stored) void syncCenterData();
  }

  triggerBtn?.addEventListener("click", open);
  updateTriggerButton();

  // If a stored session exists at startup, apply its token cleanly
  if (stored) {
    deps.onSessionApplied(stored.baseUrl, stored.session.access_token, stored.user.display_name);
  }

  return {
    open,
    getCurrentSession: () => stored,
  };
}
