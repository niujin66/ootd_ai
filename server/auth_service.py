"""Apple / Google-grade Account & Privacy Authentication Core for OOTD Atelier.

Implements defense-in-depth account authentication and Privacy-by-Design controls
using Python standard-library cryptography (zero fragile third-party auth bloat):

- Password security (NIST SP 800-63B + OWASP ASVS L2/L3):
  * Memory-hard OpenSSL ``hashlib.scrypt`` (N=32768, r=8, p=1, dklen=32) with
    per-user 16-byte CSPRNG salt + optional server-side HMAC pepper
    (``OOTD_AUTH_PEPPER``) and transparent rehash-on-login upgrade.
  * Constant-time verification + dummy scrypt verification on non-existent or
    disabled accounts to defeat timing-based account enumeration.
  * Strict account normalization (NFKC + lowercase) and password strength /
    leaked-password denylist enforcement.
- Persistent brute-force protection:
  * Dual-dimension sliding-window rate limiting (per-account + salted IP hash)
    with progressive exponential lockout persisted in SQLite.
- RFC 9700 Session & Token Architecture:
  * Short-lived opaque Access Tokens (``ootd_at_...``, default 15 min) +
    rotating Refresh Tokens (``ootd_rt_...``, default 30 days).
  * Zero plaintext tokens in SQLite (SHA-256 hashes only).
  * Refresh Token Reuse Detection: replaying an already-rotated refresh token
    immediately revokes the entire token family and records a critical alert.
  * Multi-device session inventory, single-device kick, and revoke-all-others.
- Optional Two-Factor Authentication (RFC 6238 TOTP + 8 One-Time Recovery Codes):
  * Compatible with Apple Passwords / Google Authenticator.
  * Authenticated encryption at rest when ``OOTD_AUTH_PEPPER`` is set, plus
    30-second step replay prevention.
- Privacy by Design (Apple Privacy & Google Takeout / PIPL / GDPR):
  * Opaque anonymous subject IDs (``usr_<hex>``) decouple login identifiers from
    wardrobe, preferences, adaptation cache, and public share cards.
  * Masked IP & masked account display; granular privacy toggle ledger.
  * Step-up re-authentication for password change, 2FA changes, full personal
    data export, and irreversible atomic account erasure (Right to Erasure).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import ipaddress
import json
import os
import re
import secrets
import sqlite3
import struct
import time
import unicodedata
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

# ---------------- constants & policies ----------------

ACCESS_TOKEN_PREFIX = "ootd_at_"
REFRESH_TOKEN_PREFIX = "ootd_rt_"
MFA_CHALLENGE_PREFIX = "ootd_mfa_"

DEFAULT_SCRYPT_N = 32768  # 2^15 (~32 MiB RAM per hash — strong GPU/ASIC resistance)
DEFAULT_SCRYPT_R = 8
DEFAULT_SCRYPT_P = 1
DEFAULT_SCRYPT_DKLEN = 32
DEFAULT_SCRYPT_MAXMEM = 64 * 1024 * 1024

DEFAULT_ACCESS_TTL_SECONDS = 15 * 60          # 15 minutes
DEFAULT_REFRESH_TTL_SECONDS = 30 * 24 * 3600  # 30 days
DEFAULT_MFA_CHALLENGE_TTL_SECONDS = 5 * 60    # 5 minutes

MIN_PASSWORD_LEN = 10
MAX_PASSWORD_LEN = 128
MIN_MFA_PEPPER_LEN = 16
DEFAULT_MERCHANT_INVITE_CODE = "OOTD_AI_MERCHANT"

ACCOUNT_FAIL_WINDOW_SECONDS = 15 * 60
IP_FAIL_WINDOW_SECONDS = 15 * 60
ACCOUNT_MAX_FAILS_BEFORE_LOCK = 5
IP_MAX_FAILS_WINDOW = 25
MFA_MAX_CHALLENGE_ATTEMPTS = 5
LAST_SEEN_UPDATE_INTERVAL_SECONDS = 60.0

ALLOWED_SELF_REGISTER_ROLES = ("consumer",)
ALLOWED_INVITED_REGISTER_ROLES = ("consumer", "merchant")
ALLOWED_ALL_ROLES = ("consumer", "merchant", "admin")
ALLOWED_CLIENT_TYPES = ("web", "android", "api")

PRIVACY_CONSENT_VERSION = "2026-12-v1"
DEFAULT_PRIVACY_SETTINGS: dict[str, Any] = {
    "allow_ai_preference_memory": True,
    "allow_weather_location": True,
    "allow_tryon_analytics": True,
    "allow_public_share": True,
    "allow_personal_body_in_share": False,  # Strict privacy default
    "consent_version": PRIVACY_CONSENT_VERSION,
}

_EMAIL_RE = re.compile(r"^[a-z0-9.!#$%&'*+/=?^_`{|}~-]{1,64}@[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+$")
_USERNAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{2,31}$")
_SAFE_MERCHANT_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
_RECOVERY_ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"  # Unambiguous characters (no 0/O/1/I/L)

# Curated denylist of ultra-common leaked / keyboard / demo passwords (normalized lowercase)
_BANNED_PASSWORDS = frozenset(
    {
        "1234567890",
        "0123456789",
        "123456789012",
        "123456789a",
        "1234567890a",
        "password123",
        "password1234",
        "password!1",
        "qwerty1234",
        "qwertyuiop",
        "qwertyuiop1",
        "abcd123456",
        "admin12345",
        "admin123456",
        "administrator",
        "letmein123",
        "welcome123",
        "iloveyou123",
        "ootdatelier",
        "ootd123456",
        "abc1234567",
        "a123456789",
        "aa12345678",
        "1q2w3e4r5t",
        "1qaz2wsx3edc",
        "zxcvbnm123",
        "0000000000",
        "1111111111",
        "6666666666",
        "8888888888",
        "9999999999",
    }
)


# ---------------- domain errors ----------------

class AuthError(Exception):
    """Base authentication/privacy error carrying an HTTP status code and machine code."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int = 400,
        error_code: str = "auth_error",
        retry_after: int | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.error_code = error_code
        self.retry_after = retry_after


class InvalidCredentialsError(AuthError):
    def __init__(self, message: str = "账号或密码错误") -> None:
        super().__init__(message, status_code=401, error_code="invalid_credentials")


class RateLimitedError(AuthError):
    def __init__(self, message: str, retry_after: int) -> None:
        super().__init__(message, status_code=429, error_code="rate_limited", retry_after=max(1, int(retry_after)))


class TokenInvalidError(AuthError):
    def __init__(self, message: str = "登录凭证无效或已过期，请重新登录") -> None:
        super().__init__(message, status_code=401, error_code="token_invalid")


class TokenReuseError(AuthError):
    def __init__(
        self,
        message: str = "检测到异常会话重放，已自动断开该设备全部登录以保护账号安全，请重新登录",
    ) -> None:
        super().__init__(message, status_code=401, error_code="token_reuse_detected")


class AccountExistsError(AuthError):
    def __init__(self, message: str = "该账号已被注册，请直接登录或更换账号") -> None:
        super().__init__(message, status_code=409, error_code="account_exists")


class PasswordPolicyError(AuthError):
    def __init__(self, message: str) -> None:
        super().__init__(message, status_code=422, error_code="weak_password")


class MfaInvalidError(AuthError):
    def __init__(self, message: str = "两步验证码或恢复码错误，请核对后重试") -> None:
        super().__init__(message, status_code=401, error_code="mfa_invalid")


@dataclass(frozen=True)
class AuthConfig:
    scrypt_n: int = DEFAULT_SCRYPT_N
    scrypt_r: int = DEFAULT_SCRYPT_R
    scrypt_p: int = DEFAULT_SCRYPT_P
    access_ttl_seconds: int = DEFAULT_ACCESS_TTL_SECONDS
    refresh_ttl_seconds: int = DEFAULT_REFRESH_TTL_SECONDS
    mfa_challenge_ttl_seconds: int = DEFAULT_MFA_CHALLENGE_TTL_SECONDS
    pepper: str = ""
    merchant_invite_code: str = DEFAULT_MERCHANT_INVITE_CODE
    trust_proxy_headers: bool = False

    @classmethod
    def from_env(cls) -> "AuthConfig":
        trust_raw = (os.environ.get("OOTD_TRUST_PROXY_HEADERS") or "").strip().lower()
        invite_env = os.environ.get("OOTD_MERCHANT_INVITE_CODE")
        resolved_invite = DEFAULT_MERCHANT_INVITE_CODE if invite_env is None else invite_env.strip()
        return cls(
            scrypt_n=int(os.environ.get("OOTD_AUTH_SCRYPT_N") or DEFAULT_SCRYPT_N),
            scrypt_r=int(os.environ.get("OOTD_AUTH_SCRYPT_R") or DEFAULT_SCRYPT_R),
            scrypt_p=int(os.environ.get("OOTD_AUTH_SCRYPT_P") or DEFAULT_SCRYPT_P),
            access_ttl_seconds=int(os.environ.get("OOTD_AUTH_ACCESS_TTL") or DEFAULT_ACCESS_TTL_SECONDS),
            refresh_ttl_seconds=int(os.environ.get("OOTD_AUTH_REFRESH_TTL") or DEFAULT_REFRESH_TTL_SECONDS),
            pepper=(os.environ.get("OOTD_AUTH_PEPPER") or "").strip(),
            merchant_invite_code=resolved_invite,
            trust_proxy_headers=trust_raw in ("1", "true", "yes", "on"),
        )


# ---------------- crypto & privacy primitives ----------------

def _utc_now(ts: float | None = None) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() if ts is None else ts))


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _b64url_decode(text: str) -> bytes:
    pad = "=" * ((4 - len(text) % 4) % 4)
    return base64.urlsafe_b64decode((text + pad).encode("ascii"))


def sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _apply_pepper(password: str, pepper: str) -> bytes:
    pw_bytes = unicodedata.normalize("NFKC", password).encode("utf-8")
    if not pepper:
        return pw_bytes
    return hmac.new(pepper.encode("utf-8"), pw_bytes, hashlib.sha256).digest()


def hash_password(password: str, *, config: AuthConfig | None = None) -> str:
    """Hash a password using memory-hard OpenSSL scrypt with unique random salt."""
    cfg = config or AuthConfig.from_env()
    salt = secrets.token_bytes(16)
    material = _apply_pepper(password, cfg.pepper)
    dk = hashlib.scrypt(
        material,
        salt=salt,
        n=cfg.scrypt_n,
        r=cfg.scrypt_r,
        p=cfg.scrypt_p,
        maxmem=DEFAULT_SCRYPT_MAXMEM,
        dklen=DEFAULT_SCRYPT_DKLEN,
    )
    return f"scrypt${cfg.scrypt_n}${cfg.scrypt_r}${cfg.scrypt_p}${_b64url_encode(salt)}${_b64url_encode(dk)}"


def verify_password(password: str, stored_hash: str, *, config: AuthConfig | None = None) -> bool:
    """Verify password in constant time against a versioned scrypt hash string."""
    cfg = config or AuthConfig.from_env()
    try:
        parts = stored_hash.split("$")
        if len(parts) != 6 or parts[0] != "scrypt":
            return False
        n_val = int(parts[1])
        r_val = int(parts[2])
        p_val = int(parts[3])
        salt = _b64url_decode(parts[4])
        expected = _b64url_decode(parts[5])
        material = _apply_pepper(password, cfg.pepper)
        derived = hashlib.scrypt(
            material,
            salt=salt,
            n=n_val,
            r=r_val,
            p=p_val,
            maxmem=max(DEFAULT_SCRYPT_MAXMEM, 128 * n_val * r_val * 2),
            dklen=len(expected),
        )
        return hmac.compare_digest(derived, expected)
    except Exception:
        return False


def needs_rehash(stored_hash: str, *, config: AuthConfig | None = None) -> bool:
    """Return True if stored scrypt parameters are weaker than current config."""
    cfg = config or AuthConfig.from_env()
    try:
        parts = stored_hash.split("$")
        if len(parts) != 6 or parts[0] != "scrypt":
            return True
        return (int(parts[1]), int(parts[2]), int(parts[3])) != (cfg.scrypt_n, cfg.scrypt_r, cfg.scrypt_p)
    except Exception:
        return True


_DUMMY_HASH_CACHE: dict[tuple[int, int, int, str], str] = {}


def _dummy_verify(password: str, cfg: AuthConfig) -> None:
    """Execute an equivalent-cost scrypt verification to prevent timing enumeration."""
    key = (cfg.scrypt_n, cfg.scrypt_r, cfg.scrypt_p, cfg.pepper)
    dummy = _DUMMY_HASH_CACHE.get(key)
    if dummy is None:
        dummy = hash_password("OotdDummyTimingShield!2026#9", config=cfg)
        _DUMMY_HASH_CACHE[key] = dummy
    verify_password(password, dummy, config=cfg)


def seal_mfa_secret(plain_base32: str, *, pepper: str) -> str:
    """Protect TOTP seed at rest with HMAC-CTR + Encrypt-then-MAC (fail-closed, zero plaintext fallback)."""
    clean_pepper = (pepper or "").strip()
    if len(clean_pepper) < MIN_MFA_PEPPER_LEN:
        raise AuthError(
            f"服务端未配置足够强度的两步验证加密主密钥（OOTD_AUTH_PEPPER 需至少 {MIN_MFA_PEPPER_LEN} 位），已拒绝明文存储两步验证密钥",
            status_code=503,
            error_code="mfa_encryption_key_missing",
        )
    nonce = secrets.token_bytes(16)
    enc_key = hmac.new(clean_pepper.encode("utf-8"), b"ootd-mfa-enc-v1", hashlib.sha256).digest()
    mac_key = hmac.new(clean_pepper.encode("utf-8"), b"ootd-mfa-mac-v1", hashlib.sha256).digest()
    pt = plain_base32.encode("ascii")
    stream = bytearray()
    counter = 0
    while len(stream) < len(pt):
        block = hmac.new(enc_key, nonce + struct.pack(">I", counter), hashlib.sha256).digest()
        stream.extend(block)
        counter += 1
    ct = bytes(a ^ b for a, b in zip(pt, stream))
    tag = hmac.new(mac_key, nonce + ct, hashlib.sha256).digest()
    return f"sealed1${_b64url_encode(nonce)}${_b64url_encode(ct)}${_b64url_encode(tag)}"


def unseal_mfa_secret(stored: str, *, pepper: str) -> str:
    """Decode stored TOTP seed; fails closed on plaintext records, missing pepper, or MAC mismatch."""
    if not stored:
        return ""
    if stored.startswith("plain$") or not stored.startswith("sealed1$"):
        raise AuthError(
            "服务端拒绝读取未加密的两步验证密钥，请联系管理员重置两步验证",
            status_code=500,
            error_code="mfa_plaintext_rejected",
        )
    clean_pepper = (pepper or "").strip()
    parts = stored.split("$")
    if len(parts) != 4 or len(clean_pepper) < MIN_MFA_PEPPER_LEN:
        raise AuthError("服务端两步验证加密密钥配置异常", status_code=500, error_code="mfa_key_error")
    nonce = _b64url_decode(parts[1])
    ct = _b64url_decode(parts[2])
    tag = _b64url_decode(parts[3])
    enc_key = hmac.new(clean_pepper.encode("utf-8"), b"ootd-mfa-enc-v1", hashlib.sha256).digest()
    mac_key = hmac.new(clean_pepper.encode("utf-8"), b"ootd-mfa-mac-v1", hashlib.sha256).digest()
    expected_tag = hmac.new(mac_key, nonce + ct, hashlib.sha256).digest()
    if not hmac.compare_digest(tag, expected_tag):
        raise AuthError("两步验证密钥完整性校验失败", status_code=500, error_code="mfa_tampered")
    stream = bytearray()
    counter = 0
    while len(stream) < len(ct):
        stream.extend(hmac.new(enc_key, nonce + struct.pack(">I", counter), hashlib.sha256).digest())
        counter += 1
    pt = bytes(a ^ b for a, b in zip(ct, stream))
    return pt.decode("ascii")


# ---------------- account, password & privacy helpers ----------------

def normalize_account(raw_account: str) -> tuple[str, str, str]:
    """Validate and normalize email or username.

    Returns ``(account_norm, account_display, account_type)``.
    """
    display = unicodedata.normalize("NFKC", raw_account or "").strip()
    norm = display.lower()
    if not norm:
        raise AuthError("请输入账号（邮箱或 3–32 位用户名）", status_code=422, error_code="invalid_account")
    if "@" in norm:
        if len(norm) > 120 or not _EMAIL_RE.fullmatch(norm):
            raise AuthError("邮箱格式不正确，请检查后重试", status_code=422, error_code="invalid_account")
        return norm, display, "email"
    if not _USERNAME_RE.fullmatch(norm):
        raise AuthError(
            "用户名须为 3–32 位字母、数字、点、下划线或短横线，且以字母或数字开头",
            status_code=422,
            error_code="invalid_account",
        )
    return norm, display, "username"


def mask_account(account_display: str, account_type: str = "username") -> str:
    """Mask email or username for privacy-safe UI display (Apple/Google style)."""
    text = (account_display or "").strip()
    if not text:
        return "***"
    if account_type == "email" or "@" in text:
        local, _, domain = text.partition("@")
        if len(local) <= 2:
            masked_local = local[:1] + "***"
        else:
            masked_local = local[:2] + "***" + (local[-1] if len(local) >= 5 else "")
        return f"{masked_local}@{domain}"
    if len(text) <= 2:
        return text[:1] + "***"
    if len(text) <= 4:
        return text[:1] + "***" + text[-1:]
    return text[:2] + "***" + text[-2:]


def mask_ip(raw_ip: str | None) -> str:
    """Store only privacy-masked IP prefix (never retain exact home IP for tracking)."""
    ip_str = (raw_ip or "").strip()
    if not ip_str:
        return "未知网络"
    if ip_str.lower() == "testclient":
        return "本地测试"
    try:
        addr = ipaddress.ip_address(ip_str)
        if isinstance(addr, ipaddress.IPv4Address):
            octets = str(addr).split(".")
            return f"{octets[0]}.{octets[1]}.*.*"
        exploded = addr.exploded.split(":")
        return f"{exploded[0]}:{exploded[1]}:*:*"
    except ValueError:
        return "脱敏网络"


def hash_ip_for_rate_limit(raw_ip: str | None, *, pepper: str = "") -> str:
    """Salted one-way hash of IP used strictly for short-term brute-force rate limiting."""
    clean = (raw_ip or "unknown").strip() or "unknown"
    return hmac.new((pepper or "ootd-ip-rl-v1").encode("utf-8"), clean.encode("utf-8"), hashlib.sha256).hexdigest()[:32]


def sanitize_device_label(raw_device: str | None, user_agent: str | None = None, client_type: str = "web") -> str:
    """Build a concise, human-friendly device label without storing raw fingerprinting UAs."""
    cleaned = unicodedata.normalize("NFKC", raw_device or "").strip()
    if cleaned:
        return re.sub(r"[\r\n\t]+", " ", cleaned)[:64]
    ua = (user_agent or "").lower()
    if client_type == "android" or "android" in ua or "okhttp" in ua:
        return "Android · 衣序 App"
    browser = "浏览器"
    if "edg/" in ua:
        browser = "Edge"
    elif "chrome/" in ua and "safari/" in ua:
        browser = "Chrome"
    elif "firefox/" in ua:
        browser = "Firefox"
    elif "safari/" in ua:
        browser = "Safari"
    os_name = "桌面端"
    if "windows" in ua:
        os_name = "Windows"
    elif "mac os" in ua or "macintosh" in ua:
        os_name = "macOS"
    elif "iphone" in ua or "ipad" in ua:
        os_name = "iOS"
    elif "linux" in ua:
        os_name = "Linux"
    return f"{browser} · {os_name}"


def evaluate_password_strength(password: str, account: str = "") -> dict[str, Any]:
    """Evaluate password strength (0–100) and return policy compliance + Chinese advice."""
    pw = unicodedata.normalize("NFKC", password or "")
    pw_lower = pw.lower()
    issues: list[str] = []
    suggestions: list[str] = []

    if len(pw) < MIN_PASSWORD_LEN:
        issues.append(f"密码长度至少需要 {MIN_PASSWORD_LEN} 位")
    if len(pw) > MAX_PASSWORD_LEN:
        issues.append(f"密码长度不能超过 {MAX_PASSWORD_LEN} 位")
    if pw.strip() != pw:
        issues.append("密码首尾不能包含空格")

    has_lower = any("a" <= ch <= "z" for ch in pw)
    has_upper = any("A" <= ch <= "Z" for ch in pw)
    has_digit = any(ch.isdigit() for ch in pw)
    has_symbol = any(not ch.isalnum() for ch in pw)
    classes = sum([has_lower, has_upper, has_digit, has_symbol])

    if pw_lower in _BANNED_PASSWORDS or (len(set(pw_lower)) <= 2 and len(pw) > 0):
        issues.append("该密码属于常见易猜弱口令，请更换更独特的组合")

    acct_clean = unicodedata.normalize("NFKC", account or "").strip().lower()
    acct_local = acct_clean.split("@")[0] if "@" in acct_clean else acct_clean
    if len(acct_local) >= 3 and acct_local in pw_lower:
        issues.append("密码中不能包含你的账号或邮箱前缀")

    # NIST-aligned: allow long memorable passphrases (>=14 chars with >=2 classes),
    # or >=10 chars with at least 3 character classes (upper/lower/digit/symbol).
    if len(pw) >= MIN_PASSWORD_LEN:
        if len(pw) < 14 and classes < 3:
            issues.append("10–13 位密码需同时包含大写字母、小写字母、数字、符号中的至少 3 种（或使用 14 位以上混合短语）")
        elif len(pw) >= 14 and classes < 2:
            issues.append("长短语密码需至少包含 2 种字符类型（如字母 + 数字或符号）")

    # Score calculation (0-100)
    score = 0
    score += min(40, len(pw) * 3)
    score += classes * 12
    unique_ratio = len(set(pw)) / max(1, len(pw))
    score += int(unique_ratio * 12)
    if issues:
        score = min(score, 45)
    score = max(0, min(100, score))

    if not has_upper:
        suggestions.append("加入大写字母可明显提升抗破解能力")
    if not has_digit:
        suggestions.append("加入数字组合")
    if not has_symbol:
        suggestions.append("加入特殊符号（如 ! @ # _）")
    if len(pw) < 14:
        suggestions.append("推荐使用 14 位以上的易记短语（如 3 个词 + 数字/符号）")

    if score >= 80 and not issues:
        level, label = "strong", "很强"
    elif score >= 60 and not issues:
        level, label = "good", "良好"
    elif score >= 40:
        level, label = "fair", "一般"
    else:
        level, label = "weak", "较弱"

    return {
        "valid": len(issues) == 0,
        "score": score,
        "level": level,
        "label": label,
        "issues": issues,
        "suggestions": suggestions[:3],
    }


def _merge_privacy_settings(raw_json: str | None) -> dict[str, Any]:
    merged = dict(DEFAULT_PRIVACY_SETTINGS)
    if raw_json:
        try:
            loaded = json.loads(raw_json)
            if isinstance(loaded, dict):
                for k in DEFAULT_PRIVACY_SETTINGS:
                    if k in loaded:
                        merged[k] = loaded[k]
                if "privacy_updated_at" in loaded:
                    merged["privacy_updated_at"] = loaded["privacy_updated_at"]
        except Exception:
            pass
    return merged


# ---------------- RFC 6238 TOTP & recovery codes ----------------

def generate_totp_secret() -> str:
    """Generate a 160-bit Base32 TOTP secret (RFC 6238 / Google Authenticator standard)."""
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def compute_totp_code(secret_b32: str, *, for_time: float | None = None, step_seconds: int = 30, digits: int = 6) -> tuple[str, int]:
    """Compute RFC 6238 HMAC-SHA1 TOTP code and time-step counter."""
    clean = secret_b32.strip().replace(" ", "").upper()
    pad = "=" * ((8 - len(clean) % 8) % 8)
    key = base64.b32decode(clean + pad)
    ts = time.time() if for_time is None else float(for_time)
    step = int(ts // step_seconds)
    msg = struct.pack(">Q", step)
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code_int = (struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF) % (10**digits)
    return f"{code_int:0{digits}d}", step


def verify_totp_code(
    secret_b32: str,
    code: str,
    *,
    last_used_step: int = 0,
    for_time: float | None = None,
    window: int = 1,
) -> int | None:
    """Verify 6-digit TOTP code with +/-1 step skew tolerance and replay guard.

    Returns the matched time step (> last_used_step) on success, or ``None``.
    """
    cleaned = re.sub(r"[\s-]+", "", code or "")
    if not cleaned.isdigit() or len(cleaned) != 6:
        return None
    ts = time.time() if for_time is None else float(for_time)
    for delta in range(-window, window + 1):
        expected, step = compute_totp_code(secret_b32, for_time=ts + delta * 30)
        if hmac.compare_digest(cleaned, expected):
            if step <= int(last_used_step):
                return None  # Replay blocked inside same 30s window
            return step
    return None


def build_otpauth_uri(secret_b32: str, account_label: str, issuer: str = "OOTD Atelier") -> str:
    label = quote(f"{issuer}:{account_label}")
    iss = quote(issuer)
    return f"otpauth://totp/{label}?secret={secret_b32}&issuer={iss}&algorithm=SHA1&digits=6&period=30"


def _generate_recovery_codes(count: int = 8) -> list[str]:
    codes: list[str] = []
    for _ in range(count):
        part1 = "".join(secrets.choice(_RECOVERY_ALPHABET) for _ in range(4))
        part2 = "".join(secrets.choice(_RECOVERY_ALPHABET) for _ in range(4))
        codes.append(f"{part1}-{part2}")
    return codes


def _hash_recovery_code(user_id: str, code: str) -> str:
    normalized = re.sub(r"[^A-Za-z0-9]", "", code or "").upper()
    return sha256_hex(f"ootd-rc-v1:{user_id}:{normalized}")


# ---------------- security audit helper ----------------

def record_security_event(
    conn: sqlite3.Connection,
    *,
    user_id: str | None,
    event_type: str,
    summary: str,
    severity: str = "info",
    device_label: str = "",
    ip_masked: str = "",
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    event_id = f"evt_{secrets.token_hex(8)}"
    now = _utc_now()
    meta = dict(metadata) if isinstance(metadata, dict) else {}
    # Never allow secrets/tokens into audit metadata
    for forbidden in ("password", "token", "access_token", "refresh_token", "secret", "code"):
        meta.pop(forbidden, None)
    conn.execute(
        "INSERT INTO auth_security_events ("
        "  event_id, user_id, event_type, severity, summary, device_label, ip_masked, metadata_json, created_at"
        ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            event_id,
            user_id,
            event_type,
            severity,
            summary,
            device_label,
            ip_masked,
            json.dumps(meta, ensure_ascii=False),
            now,
        ),
    )
    return {
        "event_id": event_id,
        "event_type": event_type,
        "severity": severity,
        "summary": summary,
        "device_label": device_label,
        "ip_masked": ip_masked,
        "created_at": now,
    }


def _public_user_profile(row: sqlite3.Row, *, remaining_recovery_codes: int | None = None) -> dict[str, Any]:
    privacy = _merge_privacy_settings(row["privacy_json"])
    out: dict[str, Any] = {
        "user_id": row["user_id"],
        "account_masked": mask_account(row["account_display"], row["account_type"]),
        "account_type": row["account_type"],
        "display_name": row["display_name"] or mask_account(row["account_display"], row["account_type"]),
        "role": row["role"],
        "merchant_id": row["merchant_id"],
        "mfa_enabled": bool(row["mfa_enabled"]),
        "status": row["status"],
        "privacy": privacy,
        "created_at": row["created_at"],
        "password_updated_at": row["password_updated_at"],
        "last_login_at": row["last_login_at"],
    }
    if remaining_recovery_codes is not None:
        out["remaining_recovery_codes"] = remaining_recovery_codes
    return out


def _count_remaining_recovery_codes(conn: sqlite3.Connection, user_id: str) -> int:
    row = conn.execute(
        "SELECT COUNT(*) AS cnt FROM auth_recovery_codes WHERE user_id=? AND used_at IS NULL",
        (user_id,),
    ).fetchone()
    return int(row["cnt"]) if row else 0


# ---------------- rate limiting & lockout ----------------

def _check_login_rate_limits(
    conn: sqlite3.Connection,
    *,
    account_norm: str,
    ip_hash: str,
    now_ts: float,
) -> None:
    # 1. Global IP brute-force protection
    ip_cutoff = now_ts - IP_FAIL_WINDOW_SECONDS
    ip_row = conn.execute(
        "SELECT COUNT(*) AS cnt, MIN(created_ts) AS oldest FROM auth_login_attempts "
        "WHERE ip_hash=? AND succeeded=0 AND created_ts>=?",
        (ip_hash, ip_cutoff),
    ).fetchone()
    if ip_row and int(ip_row["cnt"]) >= IP_MAX_FAILS_WINDOW:
        retry = int(max(10, IP_FAIL_WINDOW_SECONDS - (now_ts - float(ip_row["oldest"] or now_ts))))
        raise RateLimitedError(f"当前网络尝试次数过多，请 {retry} 秒后再试", retry_after=retry)

    # 2. Per-account progressive lockout
    user_row = conn.execute(
        "SELECT lockout_until FROM auth_users WHERE account_norm=?",
        (account_norm,),
    ).fetchone()
    if user_row and float(user_row["lockout_until"] or 0.0) > now_ts:
        retry = int(max(1, float(user_row["lockout_until"]) - now_ts))
        raise RateLimitedError(f"密码连续错误次数过多，账号已临时保护锁定，请 {retry} 秒后再试", retry_after=retry)


def _record_login_failure(
    conn: sqlite3.Connection,
    *,
    account_norm: str,
    ip_hash: str,
    user_row: sqlite3.Row | None,
    device_label: str,
    ip_masked: str,
    now_ts: float,
) -> None:
    conn.execute(
        "INSERT INTO auth_login_attempts (account_norm, ip_hash, succeeded, created_ts) VALUES (?, ?, 0, ?)",
        (account_norm, ip_hash, now_ts),
    )
    # Opportunistic cleanup of stale attempts (>24h)
    conn.execute("DELETE FROM auth_login_attempts WHERE created_ts < ?", (now_ts - 86400,))

    if user_row is not None:
        fails = int(user_row["failed_login_count"] or 0) + 1
        lockout_until = float(user_row["lockout_until"] or 0.0)
        if fails >= ACCOUNT_MAX_FAILS_BEFORE_LOCK:
            # Exponential backoff: 60s -> 300s -> 900s
            tier = min(2, fails - ACCOUNT_MAX_FAILS_BEFORE_LOCK)
            duration = (60, 300, 900)[tier]
            lockout_until = now_ts + duration
            record_security_event(
                conn,
                user_id=user_row["user_id"],
                event_type="account_lockout",
                severity="warning",
                summary=f"连续登录失败 {fails} 次，已自动开启 {duration} 秒安全冷却保护",
                device_label=device_label,
                ip_masked=ip_masked,
            )
        else:
            record_security_event(
                conn,
                user_id=user_row["user_id"],
                event_type="login_failed",
                severity="warning",
                summary="密码验证未通过（如非本人操作请及时修改密码）",
                device_label=device_label,
                ip_masked=ip_masked,
            )
        conn.execute(
            "UPDATE auth_users SET failed_login_count=?, lockout_until=?, updated_at=? WHERE user_id=?",
            (fails, lockout_until, _utc_now(now_ts), user_row["user_id"]),
        )


def _clear_login_failures(conn: sqlite3.Connection, *, user_id: str, account_norm: str, ip_hash: str, now_ts: float) -> None:
    conn.execute(
        "INSERT INTO auth_login_attempts (account_norm, ip_hash, succeeded, created_ts) VALUES (?, ?, 1, ?)",
        (account_norm, ip_hash, now_ts),
    )
    conn.execute(
        "UPDATE auth_users SET failed_login_count=0, lockout_until=0.0, last_login_at=?, updated_at=? WHERE user_id=?",
        (_utc_now(now_ts), _utc_now(now_ts), user_id),
    )


# ---------------- session issuance & rotation ----------------

def _issue_session(
    conn: sqlite3.Connection,
    *,
    user_row: sqlite3.Row,
    device_label: str,
    client_type: str,
    ip_masked: str,
    config: AuthConfig,
    family_id: str | None = None,
    now_ts: float | None = None,
) -> dict[str, Any]:
    ts = time.time() if now_ts is None else now_ts
    now_iso = _utc_now(ts)
    session_id = f"ses_{secrets.token_hex(8)}"
    fam_id = family_id or f"fam_{secrets.token_hex(8)}"
    access_token = f"{ACCESS_TOKEN_PREFIX}{secrets.token_urlsafe(32)}"
    refresh_token = f"{REFRESH_TOKEN_PREFIX}{secrets.token_urlsafe(32)}"
    access_exp = ts + max(60, int(config.access_ttl_seconds))
    refresh_exp = ts + max(300, int(config.refresh_ttl_seconds))

    conn.execute(
        "INSERT INTO auth_sessions ("
        "  session_id, family_id, user_id, access_token_hash, refresh_token_hash,"
        "  device_label, client_type, ip_masked, created_at, last_seen_at, last_seen_ts,"
        "  access_expires_at, refresh_expires_at, revoked_at, revoke_reason"
        ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, '')",
        (
            session_id,
            fam_id,
            user_row["user_id"],
            sha256_hex(access_token),
            sha256_hex(refresh_token),
            device_label,
            client_type if client_type in ALLOWED_CLIENT_TYPES else "web",
            ip_masked,
            now_iso,
            now_iso,
            ts,
            access_exp,
            refresh_exp,
        ),
    )
    return {
        "session_id": session_id,
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "Bearer",
        "expires_in": max(60, int(config.access_ttl_seconds)),
        "refresh_expires_in": max(300, int(config.refresh_ttl_seconds)),
        "access_expires_at": _utc_now(access_exp),
        "refresh_expires_at": _utc_now(refresh_exp),
        "device_label": device_label,
        "ip_masked": ip_masked,
    }


# ---------------- core account workflows ----------------

def register_user(
    conn: sqlite3.Connection,
    *,
    account: str,
    password: str,
    display_name: str = "",
    role: str = "consumer",
    merchant_id: str | None = None,
    merchant_invite_code: str | None = None,
    device_label: str = "",
    client_type: str = "web",
    raw_ip: str | None = None,
    user_agent: str | None = None,
    accept_privacy: bool = True,
    config: AuthConfig | None = None,
) -> dict[str, Any]:
    """Create a new account with scrypt password hashing, privacy ledger, and first session.

    Public self-registration is strictly limited to ``consumer`` accounts. Registering a
    ``merchant`` account requires a valid server-configured ``merchant_invite_code`` (verified
    in constant time) and can NEVER claim or bind an already-existing ``merchant_id``.
    """
    cfg = config or AuthConfig.from_env()
    if not accept_privacy:
        raise AuthError("请先阅读并同意隐私保护声明后再完成注册", status_code=422, error_code="privacy_consent_required")

    account_norm, account_display, account_type = normalize_account(account)
    strength = evaluate_password_strength(password, account_display)
    if not strength["valid"]:
        raise PasswordPolicyError("；".join(strength["issues"]))

    clean_role = (role or "consumer").strip().lower()
    if clean_role not in ALLOWED_INVITED_REGISTER_ROLES:
        raise AuthError("注册角色仅支持普通用户（consumer）或受邀商家（merchant）", status_code=422, error_code="invalid_role")

    if clean_role != "merchant" and merchant_id is not None and merchant_id.strip():
        raise AuthError(
            "普通用户注册不可绑定店铺编号，如需入驻商家请联系管理员获取邀请码",
            status_code=403,
            error_code="merchant_privilege_forbidden",
        )

    clean_merchant_id: str | None = None
    if clean_role == "merchant":
        expected_invite = (cfg.merchant_invite_code or "").strip()
        provided_invite = (merchant_invite_code or "").strip()
        if not expected_invite or not provided_invite or not hmac.compare_digest(provided_invite, expected_invite):
            raise AuthError(
                "公开注册不可直接声明商家身份，请输入平台审核发放的商家入驻邀请码",
                status_code=403,
                error_code="merchant_invite_required",
            )
        if merchant_id:
            clean_merchant_id = merchant_id.strip()
            if not _SAFE_MERCHANT_ID_RE.fullmatch(clean_merchant_id):
                raise AuthError("店铺 ID 格式不正确（1–64 位字母数字短横线）", status_code=422, error_code="invalid_merchant_id")
        else:
            clean_merchant_id = f"shop-{secrets.token_hex(4)}"

    clean_display = unicodedata.normalize("NFKC", display_name or "").strip()[:48]
    if not clean_display:
        clean_display = mask_account(account_display, account_type)

    dev_label = sanitize_device_label(device_label, user_agent, client_type)
    ip_m = mask_ip(raw_ip)
    now_ts = time.time()
    now_iso = _utc_now(now_ts)
    user_id = f"usr_{secrets.token_hex(8)}"
    pw_hash = hash_password(password, config=cfg)

    privacy_doc = dict(DEFAULT_PRIVACY_SETTINGS)
    privacy_doc["privacy_updated_at"] = now_iso

    conn.execute("BEGIN IMMEDIATE")
    try:
        exists = conn.execute("SELECT 1 FROM auth_users WHERE account_norm=?", (account_norm,)).fetchone()
        if exists is not None:
            conn.execute("ROLLBACK")
            raise AccountExistsError()

        if clean_role == "merchant" and clean_merchant_id:
            # 严禁通过公开注册认领/越权绑定任何既有店铺或已被其他账号绑定的 merchant_id
            existing_shop = conn.execute("SELECT 1 FROM merchants WHERE merchant_id=?", (clean_merchant_id,)).fetchone()
            existing_owner = conn.execute("SELECT 1 FROM auth_users WHERE merchant_id=?", (clean_merchant_id,)).fetchone()
            if existing_shop is not None or existing_owner is not None:
                conn.execute("ROLLBACK")
                raise AuthError(
                    "该店铺编号已存在，禁止通过公开注册绑定既有店铺，请联系平台管理员授权",
                    status_code=403,
                    error_code="merchant_id_already_claimed",
                )
            conn.execute(
                "INSERT INTO merchants (merchant_id, shop_name, contact_hint, status, created_at) "
                "VALUES (?, ?, ?, 'active', ?)",
                (clean_merchant_id, f"{clean_display} 的店铺", "受邀商家注册开通", now_iso),
            )

        conn.execute(
            "INSERT INTO auth_users ("
            "  user_id, account_norm, account_display, account_type, display_name, role, merchant_id,"
            "  password_hash, password_updated_at, mfa_enabled, mfa_totp_secret, mfa_pending_secret,"
            "  mfa_last_totp_step, status, failed_login_count, lockout_until, privacy_json,"
            "  created_at, updated_at, last_login_at"
            ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, '', '', 0, 'active', 0, 0.0, ?, ?, ?, ?)",
            (
                user_id,
                account_norm,
                account_display,
                account_type,
                clean_display,
                clean_role,
                clean_merchant_id,
                pw_hash,
                now_iso,
                json.dumps(privacy_doc, ensure_ascii=False),
                now_iso,
                now_iso,
                now_iso,
            ),
        )
        user_row = conn.execute("SELECT * FROM auth_users WHERE user_id=?", (user_id,)).fetchone()
        assert user_row is not None
        session_info = _issue_session(
            conn,
            user_row=user_row,
            device_label=dev_label,
            client_type=client_type,
            ip_masked=ip_m,
            config=cfg,
            now_ts=now_ts,
        )
        record_security_event(
            conn,
            user_id=user_id,
            event_type="account_registered",
            severity="info",
            summary=f"完成账号注册并登录（{dev_label}）",
            device_label=dev_label,
            ip_masked=ip_m,
            metadata={"role": clean_role, "consent_version": PRIVACY_CONSENT_VERSION},
        )
        conn.execute("COMMIT")
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise

    return {
        "status": "authenticated",
        "user": _public_user_profile(user_row, remaining_recovery_codes=0),
        "session": session_info,
        "password_strength": {
            "score": strength["score"],
            "level": strength["level"],
            "label": strength["label"],
        },
    }


def login_with_password(
    conn: sqlite3.Connection,
    *,
    account: str,
    password: str,
    device_label: str = "",
    client_type: str = "web",
    raw_ip: str | None = None,
    user_agent: str | None = None,
    use_cookie: bool = False,
    config: AuthConfig | None = None,
) -> dict[str, Any]:
    """Authenticate account + password with anti-enumeration timing shield & brute-force lockout."""
    cfg = config or AuthConfig.from_env()
    now_ts = time.time()
    dev_label = sanitize_device_label(device_label, user_agent, client_type)
    ip_m = mask_ip(raw_ip)
    ip_h = hash_ip_for_rate_limit(raw_ip, pepper=cfg.pepper)

    raw_clean = unicodedata.normalize("NFKC", account or "").strip().lower()
    if not raw_clean or not password:
        raise InvalidCredentialsError("请输入账号和密码")

    _check_login_rate_limits(conn, account_norm=raw_clean, ip_hash=ip_h, now_ts=now_ts)

    user_row = conn.execute("SELECT * FROM auth_users WHERE account_norm=?", (raw_clean,)).fetchone()
    if user_row is None or user_row["status"] != "active":
        # Equivalent-time dummy scrypt prevents timing-based account discovery
        _dummy_verify(password, cfg)
        conn.execute("BEGIN IMMEDIATE")
        try:
            _record_login_failure(
                conn,
                account_norm=raw_clean,
                ip_hash=ip_h,
                user_row=user_row,
                device_label=dev_label,
                ip_masked=ip_m,
                now_ts=now_ts,
            )
            conn.execute("COMMIT")
        except Exception:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise
        raise InvalidCredentialsError()

    if not verify_password(password, user_row["password_hash"], config=cfg):
        conn.execute("BEGIN IMMEDIATE")
        try:
            _record_login_failure(
                conn,
                account_norm=raw_clean,
                ip_hash=ip_h,
                user_row=user_row,
                device_label=dev_label,
                ip_masked=ip_m,
                now_ts=now_ts,
            )
            conn.execute("COMMIT")
        except Exception:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise
        raise InvalidCredentialsError()

    # Password verified! Transparently upgrade scrypt parameters if needed.
    rehashed = hash_password(password, config=cfg) if needs_rehash(user_row["password_hash"], config=cfg) else None

    # If 2FA is enabled, issue a short-lived single-use MFA challenge instead of session tokens
    if bool(user_row["mfa_enabled"]):
        challenge_token = f"{MFA_CHALLENGE_PREFIX}{secrets.token_urlsafe(24)}"
        exp_ts = now_ts + max(60, int(cfg.mfa_challenge_ttl_seconds))
        conn.execute("BEGIN IMMEDIATE")
        try:
            if rehashed:
                conn.execute("UPDATE auth_users SET password_hash=? WHERE user_id=?", (rehashed, user_row["user_id"]))
            conn.execute("DELETE FROM auth_mfa_challenges WHERE expires_at < ?", (now_ts,))
            conn.execute(
                "INSERT INTO auth_mfa_challenges ("
                "  challenge_hash, user_id, device_label, client_type, ip_masked, use_cookie, attempts, expires_at, created_at"
                ") VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?)",
                (
                    sha256_hex(challenge_token),
                    user_row["user_id"],
                    dev_label,
                    client_type if client_type in ALLOWED_CLIENT_TYPES else "web",
                    ip_m,
                    1 if use_cookie else 0,
                    exp_ts,
                    _utc_now(now_ts),
                ),
            )
            record_security_event(
                conn,
                user_id=user_row["user_id"],
                event_type="mfa_challenge_issued",
                severity="info",
                summary=f"密码验证通过，正在等待两步验证确认（{dev_label}）",
                device_label=dev_label,
                ip_masked=ip_m,
            )
            conn.execute("COMMIT")
        except Exception:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise
        return {
            "status": "mfa_required",
            "mfa_challenge_token": challenge_token,
            "mfa_methods": ["totp", "recovery_code"],
            "expires_in": max(60, int(cfg.mfa_challenge_ttl_seconds)),
            "account_masked": mask_account(user_row["account_display"], user_row["account_type"]),
        }

    # Standard sign-in without 2FA
    conn.execute("BEGIN IMMEDIATE")
    try:
        if rehashed:
            conn.execute("UPDATE auth_users SET password_hash=? WHERE user_id=?", (rehashed, user_row["user_id"]))
        _clear_login_failures(conn, user_id=user_row["user_id"], account_norm=raw_clean, ip_hash=ip_h, now_ts=now_ts)
        session_info = _issue_session(
            conn,
            user_row=user_row,
            device_label=dev_label,
            client_type=client_type,
            ip_masked=ip_m,
            config=cfg,
            now_ts=now_ts,
        )
        record_security_event(
            conn,
            user_id=user_row["user_id"],
            event_type="login_succeeded",
            severity="info",
            summary=f"新设备登录成功（{dev_label}）",
            device_label=dev_label,
            ip_masked=ip_m,
        )
        refreshed_user = conn.execute("SELECT * FROM auth_users WHERE user_id=?", (user_row["user_id"],)).fetchone()
        rem_codes = _count_remaining_recovery_codes(conn, user_row["user_id"])
        conn.execute("COMMIT")
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise

    assert refreshed_user is not None
    return {
        "status": "authenticated",
        "user": _public_user_profile(refreshed_user, remaining_recovery_codes=rem_codes),
        "session": session_info,
    }


def _verify_user_second_factor(
    conn: sqlite3.Connection,
    *,
    user_row: sqlite3.Row,
    code: str,
    pepper: str,
    now_ts: float,
) -> tuple[bool, str]:
    """Verify either 6-digit TOTP or an unused 8-char recovery code. Returns ``(ok, method)``."""
    secret_b32 = unseal_mfa_secret(user_row["mfa_totp_secret"], pepper=pepper)
    if secret_b32:
        matched_step = verify_totp_code(
            secret_b32,
            code,
            last_used_step=int(user_row["mfa_last_totp_step"] or 0),
            for_time=now_ts,
        )
        if matched_step is not None:
            conn.execute(
                "UPDATE auth_users SET mfa_last_totp_step=? WHERE user_id=?",
                (matched_step, user_row["user_id"]),
            )
            return True, "totp"

    # Fallback: check one-time recovery codes
    rc_hash = _hash_recovery_code(user_row["user_id"], code)
    rc_row = conn.execute(
        "SELECT code_id FROM auth_recovery_codes WHERE user_id=? AND code_hash=? AND used_at IS NULL",
        (user_row["user_id"], rc_hash),
    ).fetchone()
    if rc_row is not None:
        conn.execute(
            "UPDATE auth_recovery_codes SET used_at=? WHERE code_id=?",
            (_utc_now(now_ts), rc_row["code_id"]),
        )
        return True, "recovery_code"

    return False, ""


def complete_mfa_login(
    conn: sqlite3.Connection,
    *,
    challenge_token: str,
    code: str,
    raw_ip: str | None = None,
    config: AuthConfig | None = None,
) -> dict[str, Any]:
    """Complete a two-factor login challenge with a 6-digit TOTP or recovery code."""
    cfg = config or AuthConfig.from_env()
    now_ts = time.time()
    ch_hash = sha256_hex((challenge_token or "").strip())

    ch = conn.execute("SELECT * FROM auth_mfa_challenges WHERE challenge_hash=?", (ch_hash,)).fetchone()
    if ch is None or float(ch["expires_at"]) <= now_ts:
        if ch is not None:
            conn.execute("DELETE FROM auth_mfa_challenges WHERE challenge_hash=?", (ch_hash,))
        raise TokenInvalidError("两步验证会话已过期，请重新输入账号密码登录")

    if int(ch["attempts"] or 0) >= MFA_MAX_CHALLENGE_ATTEMPTS:
        conn.execute("DELETE FROM auth_mfa_challenges WHERE challenge_hash=?", (ch_hash,))
        raise RateLimitedError("两步验证码连续错误过多，请重新登录", retry_after=60)

    user_row = conn.execute("SELECT * FROM auth_users WHERE user_id=?", (ch["user_id"],)).fetchone()
    if user_row is None or user_row["status"] != "active":
        conn.execute("DELETE FROM auth_mfa_challenges WHERE challenge_hash=?", (ch_hash,))
        raise InvalidCredentialsError()

    conn.execute("BEGIN IMMEDIATE")
    try:
        ok, method = _verify_user_second_factor(conn, user_row=user_row, code=code, pepper=cfg.pepper, now_ts=now_ts)
        if not ok:
            next_attempts = int(ch["attempts"] or 0) + 1
            if next_attempts >= MFA_MAX_CHALLENGE_ATTEMPTS:
                conn.execute("DELETE FROM auth_mfa_challenges WHERE challenge_hash=?", (ch_hash,))
            else:
                conn.execute(
                    "UPDATE auth_mfa_challenges SET attempts=? WHERE challenge_hash=?",
                    (next_attempts, ch_hash),
                )
            record_security_event(
                conn,
                user_id=user_row["user_id"],
                event_type="mfa_failed",
                severity="warning",
                summary=f"两步验证未通过（第 {next_attempts} 次尝试）",
                device_label=ch["device_label"],
                ip_masked=ch["ip_masked"],
            )
            conn.execute("COMMIT")
            raise MfaInvalidError()

        conn.execute("DELETE FROM auth_mfa_challenges WHERE challenge_hash=?", (ch_hash,))
        ip_h = hash_ip_for_rate_limit(raw_ip, pepper=cfg.pepper)
        _clear_login_failures(
            conn,
            user_id=user_row["user_id"],
            account_norm=user_row["account_norm"],
            ip_hash=ip_h,
            now_ts=now_ts,
        )
        session_info = _issue_session(
            conn,
            user_row=user_row,
            device_label=ch["device_label"],
            client_type=ch["client_type"],
            ip_masked=ch["ip_masked"],
            config=cfg,
            now_ts=now_ts,
        )
        method_label = "一次性恢复码" if method == "recovery_code" else "验证器动态码"
        record_security_event(
            conn,
            user_id=user_row["user_id"],
            event_type="login_succeeded_mfa",
            severity="warning" if method == "recovery_code" else "info",
            summary=f"通过两步验证（{method_label}）登录成功（{ch['device_label']}）",
            device_label=ch["device_label"],
            ip_masked=ch["ip_masked"],
        )
        refreshed_user = conn.execute("SELECT * FROM auth_users WHERE user_id=?", (user_row["user_id"],)).fetchone()
        rem_codes = _count_remaining_recovery_codes(conn, user_row["user_id"])
        conn.execute("COMMIT")
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise

    assert refreshed_user is not None
    return {
        "status": "authenticated",
        "mfa_method": method,
        "use_cookie": bool(ch["use_cookie"]),
        "user": _public_user_profile(refreshed_user, remaining_recovery_codes=rem_codes),
        "session": session_info,
    }


def verify_access_token(
    conn: sqlite3.Connection,
    access_token: str,
) -> dict[str, Any] | None:
    """Resolve an opaque ``ootd_at_...`` token to active user, session, and privacy settings."""
    tok = (access_token or "").strip()
    if not tok.startswith(ACCESS_TOKEN_PREFIX):
        return None
    now_ts = time.time()
    row = conn.execute(
        "SELECT s.*, u.account_display, u.account_type, u.display_name, u.role, u.merchant_id,"
        "       u.mfa_enabled, u.status AS user_status, u.privacy_json, u.created_at AS user_created_at,"
        "       u.password_updated_at, u.last_login_at "
        "FROM auth_sessions s "
        "JOIN auth_users u ON u.user_id = s.user_id "
        "WHERE s.access_token_hash=?",
        (sha256_hex(tok),),
    ).fetchone()
    if row is None:
        return None
    if row["revoked_at"] is not None:
        return None
    if float(row["access_expires_at"]) <= now_ts:
        return None
    if row["user_status"] != "active":
        return None

    # Throttled last_seen_at refresh so read-heavy endpoints stay fast
    if now_ts - float(row["last_seen_ts"] or 0.0) >= LAST_SEEN_UPDATE_INTERVAL_SECONDS:
        try:
            conn.execute(
                "UPDATE auth_sessions SET last_seen_at=?, last_seen_ts=? WHERE session_id=?",
                (_utc_now(now_ts), now_ts, row["session_id"]),
            )
        except Exception:
            pass

    return {
        "user_id": row["user_id"],
        "session_id": row["session_id"],
        "family_id": row["family_id"],
        "role": row["role"],
        "merchant_id": row["merchant_id"],
        "account_masked": mask_account(row["account_display"], row["account_type"]),
        "display_name": row["display_name"],
        "mfa_enabled": bool(row["mfa_enabled"]),
        "privacy": _merge_privacy_settings(row["privacy_json"]),
        "device_label": row["device_label"],
    }


def refresh_session(
    conn: sqlite3.Connection,
    *,
    refresh_token: str,
    raw_ip: str | None = None,
    config: AuthConfig | None = None,
) -> dict[str, Any]:
    """Rotate refresh & access tokens; detect and neutralize refresh-token replay attacks."""
    cfg = config or AuthConfig.from_env()
    tok = (refresh_token or "").strip()
    if not tok.startswith(REFRESH_TOKEN_PREFIX):
        raise TokenInvalidError()

    rt_hash = sha256_hex(tok)
    now_ts = time.time()
    now_iso = _utc_now(now_ts)
    ip_m = mask_ip(raw_ip)

    conn.execute("BEGIN IMMEDIATE")
    try:
        sess = conn.execute(
            "SELECT * FROM auth_sessions WHERE refresh_token_hash=?",
            (rt_hash,),
        ).fetchone()
        if sess is None:
            # RFC 9700 Reuse Detection: check if this refresh token was already rotated earlier!
            hist = conn.execute(
                "SELECT * FROM auth_refresh_history WHERE refresh_token_hash=?",
                (rt_hash,),
            ).fetchone()
            if hist is not None:
                conn.execute(
                    "UPDATE auth_sessions SET revoked_at=?, revoke_reason='refresh_token_reuse_detected' "
                    "WHERE family_id=? AND revoked_at IS NULL",
                    (now_iso, hist["family_id"]),
                )
                record_security_event(
                    conn,
                    user_id=hist["user_id"],
                    event_type="refresh_token_reuse_detected",
                    severity="critical",
                    summary="检测到已失效刷新令牌被重复使用，已自动断开该设备整条会话链以防盗号",
                    ip_masked=ip_m,
                    metadata={"family_id": hist["family_id"]},
                )
                conn.execute("COMMIT")
                raise TokenReuseError()
            conn.execute("ROLLBACK")
            raise TokenInvalidError()

        if sess["revoked_at"] is not None or float(sess["refresh_expires_at"]) <= now_ts:
            conn.execute("ROLLBACK")
            raise TokenInvalidError()

        user_row = conn.execute("SELECT * FROM auth_users WHERE user_id=?", (sess["user_id"],)).fetchone()
        if user_row is None or user_row["status"] != "active":
            conn.execute("ROLLBACK")
            raise TokenInvalidError()

        # Archive old refresh token hash for replay detection
        conn.execute(
            "INSERT OR IGNORE INTO auth_refresh_history ("
            "  refresh_token_hash, session_id, family_id, user_id, rotated_at"
            ") VALUES (?, ?, ?, ?, ?)",
            (rt_hash, sess["session_id"], sess["family_id"], sess["user_id"], now_iso),
        )

        new_access = f"{ACCESS_TOKEN_PREFIX}{secrets.token_urlsafe(32)}"
        new_refresh = f"{REFRESH_TOKEN_PREFIX}{secrets.token_urlsafe(32)}"
        new_access_exp = now_ts + max(60, int(cfg.access_ttl_seconds))
        new_refresh_exp = now_ts + max(300, int(cfg.refresh_ttl_seconds))

        conn.execute(
            "UPDATE auth_sessions SET "
            "  access_token_hash=?, refresh_token_hash=?, last_seen_at=?, last_seen_ts=?,"
            "  access_expires_at=?, refresh_expires_at=?, ip_masked=? "
            "WHERE session_id=?",
            (
                sha256_hex(new_access),
                sha256_hex(new_refresh),
                now_iso,
                now_ts,
                new_access_exp,
                new_refresh_exp,
                ip_m if raw_ip else sess["ip_masked"],
                sess["session_id"],
            ),
        )
        rem_codes = _count_remaining_recovery_codes(conn, user_row["user_id"])
        conn.execute("COMMIT")
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise

    return {
        "status": "authenticated",
        "user": _public_user_profile(user_row, remaining_recovery_codes=rem_codes),
        "session": {
            "session_id": sess["session_id"],
            "access_token": new_access,
            "refresh_token": new_refresh,
            "token_type": "Bearer",
            "expires_in": max(60, int(cfg.access_ttl_seconds)),
            "refresh_expires_in": max(300, int(cfg.refresh_ttl_seconds)),
            "access_expires_at": _utc_now(new_access_exp),
            "refresh_expires_at": _utc_now(new_refresh_exp),
            "device_label": sess["device_label"],
            "ip_masked": ip_m if raw_ip else sess["ip_masked"],
        },
    }


def logout_session(
    conn: sqlite3.Connection,
    *,
    user_id: str,
    session_id: str,
    device_label: str = "",
    raw_ip: str | None = None,
) -> bool:
    now_iso = _utc_now()
    conn.execute("BEGIN IMMEDIATE")
    try:
        cur = conn.execute(
            "UPDATE auth_sessions SET revoked_at=?, revoke_reason='user_logout' "
            "WHERE session_id=? AND user_id=? AND revoked_at IS NULL",
            (now_iso, session_id, user_id),
        )
        if cur.rowcount > 0:
            record_security_event(
                conn,
                user_id=user_id,
                event_type="logout",
                severity="info",
                summary=f"主动退出登录（{device_label or '当前设备'}）",
                device_label=device_label,
                ip_masked=mask_ip(raw_ip),
            )
        conn.execute("COMMIT")
        return cur.rowcount > 0
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise


def list_user_sessions(conn: sqlite3.Connection, *, user_id: str, current_session_id: str | None) -> list[dict[str, Any]]:
    now_ts = time.time()
    rows = conn.execute(
        "SELECT session_id, device_label, client_type, ip_masked, created_at, last_seen_at,"
        "       access_expires_at, refresh_expires_at, revoked_at, revoke_reason "
        "FROM auth_sessions WHERE user_id=? AND revoked_at IS NULL AND refresh_expires_at > ? "
        "ORDER BY last_seen_ts DESC",
        (user_id, now_ts),
    ).fetchall()
    return [
        {
            "session_id": r["session_id"],
            "device_label": r["device_label"],
            "client_type": r["client_type"],
            "ip_masked": r["ip_masked"],
            "created_at": r["created_at"],
            "last_seen_at": r["last_seen_at"],
            "refresh_expires_at": _utc_now(float(r["refresh_expires_at"])),
            "is_current": bool(current_session_id and r["session_id"] == current_session_id),
        }
        for r in rows
    ]


def revoke_session_by_id(
    conn: sqlite3.Connection,
    *,
    user_id: str,
    target_session_id: str,
    raw_ip: str | None = None,
) -> bool:
    now_iso = _utc_now()
    conn.execute("BEGIN IMMEDIATE")
    try:
        target = conn.execute(
            "SELECT device_label FROM auth_sessions WHERE session_id=? AND user_id=? AND revoked_at IS NULL",
            (target_session_id, user_id),
        ).fetchone()
        if target is None:
            conn.execute("ROLLBACK")
            return False
        conn.execute(
            "UPDATE auth_sessions SET revoked_at=?, revoke_reason='revoked_by_user' WHERE session_id=?",
            (now_iso, target_session_id),
        )
        record_security_event(
            conn,
            user_id=user_id,
            event_type="session_revoked",
            severity="info",
            summary=f"已将设备移出登录列表（{target['device_label']}）",
            device_label=target["device_label"],
            ip_masked=mask_ip(raw_ip),
        )
        conn.execute("COMMIT")
        return True
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise


def revoke_other_sessions(
    conn: sqlite3.Connection,
    *,
    user_id: str,
    keep_session_id: str | None,
    raw_ip: str | None = None,
) -> int:
    now_iso = _utc_now()
    conn.execute("BEGIN IMMEDIATE")
    try:
        if keep_session_id:
            cur = conn.execute(
                "UPDATE auth_sessions SET revoked_at=?, revoke_reason='revoke_others' "
                "WHERE user_id=? AND session_id!=? AND revoked_at IS NULL",
                (now_iso, user_id, keep_session_id),
            )
        else:
            cur = conn.execute(
                "UPDATE auth_sessions SET revoked_at=?, revoke_reason='revoke_all' "
                "WHERE user_id=? AND revoked_at IS NULL",
                (now_iso, user_id),
            )
        count = int(cur.rowcount)
        record_security_event(
            conn,
            user_id=user_id,
            event_type="sessions_revoked_bulk",
            severity="warning" if count > 0 else "info",
            summary=f"已一键下线其他 {count} 台设备",
            ip_masked=mask_ip(raw_ip),
        )
        conn.execute("COMMIT")
        return count
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise


# ---------------- profile, password change, MFA setup & privacy center ----------------

def get_user_profile(conn: sqlite3.Connection, user_id: str) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM auth_users WHERE user_id=?", (user_id,)).fetchone()
    if row is None:
        return None
    return _public_user_profile(row, remaining_recovery_codes=_count_remaining_recovery_codes(conn, user_id))


def update_user_profile(conn: sqlite3.Connection, *, user_id: str, display_name: str) -> dict[str, Any]:
    clean_name = unicodedata.normalize("NFKC", display_name or "").strip()[:48]
    if not clean_name:
        raise AuthError("昵称不能为空", status_code=422, error_code="invalid_display_name")
    conn.execute(
        "UPDATE auth_users SET display_name=?, updated_at=? WHERE user_id=?",
        (clean_name, _utc_now(), user_id),
    )
    prof = get_user_profile(conn, user_id)
    if prof is None:
        raise TokenInvalidError()
    return prof


def change_password(
    conn: sqlite3.Connection,
    *,
    user_id: str,
    current_session_id: str | None,
    current_password: str,
    new_password: str,
    raw_ip: str | None = None,
    device_label: str = "",
    config: AuthConfig | None = None,
) -> dict[str, Any]:
    """Step-up password change: verifies current password, enforces policy, revokes all other devices."""
    cfg = config or AuthConfig.from_env()
    user_row = conn.execute("SELECT * FROM auth_users WHERE user_id=?", (user_id,)).fetchone()
    if user_row is None or user_row["status"] != "active":
        raise TokenInvalidError()
    if not verify_password(current_password, user_row["password_hash"], config=cfg):
        record_security_event(
            conn,
            user_id=user_id,
            event_type="password_change_denied",
            severity="warning",
            summary="修改密码失败：当前密码核验未通过",
            device_label=device_label,
            ip_masked=mask_ip(raw_ip),
        )
        raise InvalidCredentialsError("当前密码不正确")
    if current_password == new_password:
        raise PasswordPolicyError("新密码不能与当前密码相同")

    strength = evaluate_password_strength(new_password, user_row["account_display"])
    if not strength["valid"]:
        raise PasswordPolicyError("；".join(strength["issues"]))

    new_hash = hash_password(new_password, config=cfg)
    now_iso = _utc_now()
    conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute(
            "UPDATE auth_users SET password_hash=?, password_updated_at=?, updated_at=? WHERE user_id=?",
            (new_hash, now_iso, now_iso, user_id),
        )
        if current_session_id:
            cur = conn.execute(
                "UPDATE auth_sessions SET revoked_at=?, revoke_reason='password_changed' "
                "WHERE user_id=? AND session_id!=? AND revoked_at IS NULL",
                (now_iso, user_id, current_session_id),
            )
        else:
            cur = conn.execute(
                "UPDATE auth_sessions SET revoked_at=?, revoke_reason='password_changed' "
                "WHERE user_id=? AND revoked_at IS NULL",
                (now_iso, user_id),
            )
        revoked_others = int(cur.rowcount)
        record_security_event(
            conn,
            user_id=user_id,
            event_type="password_changed",
            severity="warning",
            summary=f"密码已更新，并自动下线其他 {revoked_others} 台设备",
            device_label=device_label,
            ip_masked=mask_ip(raw_ip),
        )
        conn.execute("COMMIT")
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise

    return {
        "changed": True,
        "password_updated_at": now_iso,
        "revoked_other_sessions": revoked_others,
        "password_strength": {
            "score": strength["score"],
            "level": strength["level"],
            "label": strength["label"],
        },
    }


def begin_totp_setup(
    conn: sqlite3.Connection,
    *,
    user_id: str,
    current_password: str,
    config: AuthConfig | None = None,
) -> dict[str, Any]:
    """Step-up auth to prepare a new TOTP 2FA secret (not active until confirmed)."""
    cfg = config or AuthConfig.from_env()
    user_row = conn.execute("SELECT * FROM auth_users WHERE user_id=?", (user_id,)).fetchone()
    if user_row is None or user_row["status"] != "active":
        raise TokenInvalidError()
    if not verify_password(current_password, user_row["password_hash"], config=cfg):
        raise InvalidCredentialsError("当前密码不正确，无法开启两步验证")

    secret = generate_totp_secret()
    sealed = seal_mfa_secret(secret, pepper=cfg.pepper)
    conn.execute(
        "UPDATE auth_users SET mfa_pending_secret=?, updated_at=? WHERE user_id=?",
        (sealed, _utc_now(), user_id),
    )
    masked = mask_account(user_row["account_display"], user_row["account_type"])
    grouped_key = " ".join(secret[i : i + 4] for i in range(0, len(secret), 4))
    return {
        "secret": secret,
        "manual_entry_key": grouped_key,
        "otpauth_uri": build_otpauth_uri(secret, masked),
        "issuer": "OOTD Atelier",
        "digits": 6,
        "period_seconds": 30,
        "note": "请在 Apple 密码或 Google Authenticator 中录入此密钥，然后提交 6 位动态码完成激活。",
    }


def enable_totp(
    conn: sqlite3.Connection,
    *,
    user_id: str,
    code: str,
    device_label: str = "",
    raw_ip: str | None = None,
    config: AuthConfig | None = None,
) -> dict[str, Any]:
    """Confirm TOTP setup with a valid 6-digit code and issue 8 one-time recovery codes."""
    cfg = config or AuthConfig.from_env()
    user_row = conn.execute("SELECT * FROM auth_users WHERE user_id=?", (user_id,)).fetchone()
    if user_row is None or user_row["status"] != "active":
        raise TokenInvalidError()
    pending_raw = user_row["mfa_pending_secret"]
    if not pending_raw:
        raise AuthError("请先发起两步验证初始化（setup）", status_code=400, error_code="mfa_setup_required")

    secret_b32 = unseal_mfa_secret(pending_raw, pepper=cfg.pepper)
    now_ts = time.time()
    step = verify_totp_code(secret_b32, code, last_used_step=0, for_time=now_ts)
    if step is None:
        raise MfaInvalidError("6 位动态验证码不正确，请确认验证器时间同步后重试")

    recovery_codes = _generate_recovery_codes(8)
    now_iso = _utc_now(now_ts)
    conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute(
            "UPDATE auth_users SET mfa_enabled=1, mfa_totp_secret=?, mfa_pending_secret='', "
            "mfa_last_totp_step=?, updated_at=? WHERE user_id=?",
            (pending_raw, step, now_iso, user_id),
        )
        conn.execute("DELETE FROM auth_recovery_codes WHERE user_id=?", (user_id,))
        for rc in recovery_codes:
            conn.execute(
                "INSERT INTO auth_recovery_codes (user_id, code_hash, used_at, created_at) VALUES (?, ?, NULL, ?)",
                (user_id, _hash_recovery_code(user_id, rc), now_iso),
            )
        record_security_event(
            conn,
            user_id=user_id,
            event_type="mfa_enabled",
            severity="info",
            summary="已开启两步验证（验证器动态码 + 8 组一次性恢复码）",
            device_label=device_label,
            ip_masked=mask_ip(raw_ip),
        )
        conn.execute("COMMIT")
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise

    return {
        "mfa_enabled": True,
        "recovery_codes": recovery_codes,
        "recovery_notice": "以下 8 组一次性恢复码仅展示这一次，服务器只保存不可逆摘要，请妥善离线保存。",
    }


def disable_totp(
    conn: sqlite3.Connection,
    *,
    user_id: str,
    current_password: str,
    code: str,
    device_label: str = "",
    raw_ip: str | None = None,
    config: AuthConfig | None = None,
) -> dict[str, Any]:
    """Step-up auth + second factor verification to disable TOTP 2FA."""
    cfg = config or AuthConfig.from_env()
    user_row = conn.execute("SELECT * FROM auth_users WHERE user_id=?", (user_id,)).fetchone()
    if user_row is None or user_row["status"] != "active":
        raise TokenInvalidError()
    if not verify_password(current_password, user_row["password_hash"], config=cfg):
        raise InvalidCredentialsError("当前密码不正确")
    if not bool(user_row["mfa_enabled"]):
        return {"mfa_enabled": False}

    now_ts = time.time()
    conn.execute("BEGIN IMMEDIATE")
    try:
        ok, _ = _verify_user_second_factor(conn, user_row=user_row, code=code, pepper=cfg.pepper, now_ts=now_ts)
        if not ok:
            conn.execute("ROLLBACK")
            raise MfaInvalidError()
        conn.execute(
            "UPDATE auth_users SET mfa_enabled=0, mfa_totp_secret='', mfa_pending_secret='', "
            "mfa_last_totp_step=0, updated_at=? WHERE user_id=?",
            (_utc_now(now_ts), user_id),
        )
        conn.execute("DELETE FROM auth_recovery_codes WHERE user_id=?", (user_id,))
        record_security_event(
            conn,
            user_id=user_id,
            event_type="mfa_disabled",
            severity="warning",
            summary="已关闭两步验证并清除旧恢复码",
            device_label=device_label,
            ip_masked=mask_ip(raw_ip),
        )
        conn.execute("COMMIT")
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise
    return {"mfa_enabled": False}


def update_privacy_settings(
    conn: sqlite3.Connection,
    *,
    user_id: str,
    updates: dict[str, Any],
    device_label: str = "",
    raw_ip: str | None = None,
) -> dict[str, Any]:
    row = conn.execute("SELECT privacy_json FROM auth_users WHERE user_id=?", (user_id,)).fetchone()
    if row is None:
        raise TokenInvalidError()
    merged = _merge_privacy_settings(row["privacy_json"])
    boolean_keys = (
        "allow_ai_preference_memory",
        "allow_weather_location",
        "allow_tryon_analytics",
        "allow_public_share",
        "allow_personal_body_in_share",
    )
    changed_keys: list[str] = []
    for key in boolean_keys:
        if key in updates and updates[key] is not None:
            new_val = bool(updates[key])
            if merged.get(key) != new_val:
                changed_keys.append(key)
            merged[key] = new_val
    now_iso = _utc_now()
    merged["consent_version"] = PRIVACY_CONSENT_VERSION
    merged["privacy_updated_at"] = now_iso

    conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute(
            "UPDATE auth_users SET privacy_json=?, updated_at=? WHERE user_id=?",
            (json.dumps(merged, ensure_ascii=False), now_iso, user_id),
        )
        record_security_event(
            conn,
            user_id=user_id,
            event_type="privacy_updated",
            severity="info",
            summary="已更新个人隐私偏好设置",
            device_label=device_label,
            ip_masked=mask_ip(raw_ip),
            metadata={"changed_keys": changed_keys},
        )
        conn.execute("COMMIT")
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise
    return merged


def list_security_events(conn: sqlite3.Connection, *, user_id: str, limit: int = 30) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT event_id, event_type, severity, summary, device_label, ip_masked, created_at "
        "FROM auth_security_events WHERE user_id=? ORDER BY created_at DESC LIMIT ?",
        (user_id, max(1, min(100, int(limit)))),
    ).fetchall()
    return [dict(r) for r in rows]


def export_user_data(
    conn: sqlite3.Connection,
    *,
    user_id: str,
    current_password: str,
    device_label: str = "",
    raw_ip: str | None = None,
    config: AuthConfig | None = None,
) -> dict[str, Any]:
    """Google Takeout / Apple Data Copy equivalent (requires step-up password verification)."""
    cfg = config or AuthConfig.from_env()
    user_row = conn.execute("SELECT * FROM auth_users WHERE user_id=?", (user_id,)).fetchone()
    if user_row is None or user_row["status"] != "active":
        raise TokenInvalidError()
    if not verify_password(current_password, user_row["password_hash"], config=cfg):
        raise InvalidCredentialsError("密码校验未通过，无法导出个人数据副本")

    pref_row = conn.execute("SELECT * FROM user_preferences WHERE user_key=?", (user_id,)).fetchone()
    preferences = None
    if pref_row is not None:
        preferences = {
            "preferred_colors": json.loads(pref_row["preferred_colors"] or "[]"),
            "avoid_colors": json.loads(pref_row["avoid_colors"] or "[]"),
            "preferred_styles": json.loads(pref_row["preferred_styles"] or "[]"),
            "warm_sensitivity": pref_row["warm_sensitivity"],
            "liked_outfits": json.loads(pref_row["liked_outfits"] or "[]"),
            "updated_at": pref_row["updated_at"],
        }

    # Collect outfit shares owned by this user_id
    share_rows = conn.execute(
        "SELECT share_id, person_id, catalog_version, garment_ids_json, title, reason, weather_json, created_at, expires_at "
        "FROM outfit_shares ORDER BY created_at DESC"
    ).fetchall()
    owned_shares: list[dict[str, Any]] = []
    for sr in share_rows:
        meta = json.loads(sr["weather_json"] or "{}")
        if isinstance(meta, dict) and meta.get("_owner_principal_id") == user_id:
            owned_shares.append(
                {
                    "share_id": sr["share_id"],
                    "title": sr["title"],
                    "garment_ids": json.loads(sr["garment_ids_json"] or "[]"),
                    "created_at": sr["created_at"],
                    "expires_at": sr["expires_at"],
                }
            )

    sessions_rows = conn.execute(
        "SELECT session_id, device_label, client_type, ip_masked, created_at, last_seen_at, revoked_at, revoke_reason "
        "FROM auth_sessions WHERE user_id=? ORDER BY created_at DESC LIMIT 50",
        (user_id,),
    ).fetchall()
    events = list_security_events(conn, user_id=user_id, limit=100)

    record_security_event(
        conn,
        user_id=user_id,
        event_type="data_exported",
        severity="warning",
        summary="已生成并下载个人数据副本",
        device_label=device_label,
        ip_masked=mask_ip(raw_ip),
    )

    return {
        "export_schema": "ootd-privacy-export-v1",
        "exported_at": _utc_now(),
        "privacy_notice": "本数据副本不包含密码哈希、会话令牌、两步验证密钥或恢复码等敏感凭证。",
        "account": _public_user_profile(user_row, remaining_recovery_codes=_count_remaining_recovery_codes(conn, user_id)),
        "preferences": preferences,
        "outfit_shares": owned_shares,
        "sessions": [dict(r) for r in sessions_rows],
        "security_events": events,
    }


def delete_user_account(
    conn: sqlite3.Connection,
    *,
    user_id: str,
    current_password: str,
    confirm_phrase: str,
    mfa_code: str = "",
    raw_ip: str | None = None,
    config: AuthConfig | None = None,
) -> dict[str, Any]:
    """Irreversible atomic account erasure (Right to Erasure — Apple/Google standard)."""
    cfg = config or AuthConfig.from_env()
    if (confirm_phrase or "").strip() != "DELETE":
        raise AuthError("请准确输入确认口令 DELETE 以执行永久注销", status_code=422, error_code="confirm_phrase_required")

    user_row = conn.execute("SELECT * FROM auth_users WHERE user_id=?", (user_id,)).fetchone()
    if user_row is None:
        raise TokenInvalidError()
    if not verify_password(current_password, user_row["password_hash"], config=cfg):
        raise InvalidCredentialsError("当前密码不正确，已中止账号注销")

    now_ts = time.time()
    conn.execute("BEGIN IMMEDIATE")
    try:
        if bool(user_row["mfa_enabled"]):
            ok, _ = _verify_user_second_factor(conn, user_row=user_row, code=mfa_code, pepper=cfg.pepper, now_ts=now_ts)
            if not ok:
                conn.execute("ROLLBACK")
                raise MfaInvalidError("已开启两步验证，请同时提供正确的动态码或恢复码以确认注销")

        # 1. Remove user preferences
        pref_deleted = conn.execute("DELETE FROM user_preferences WHERE user_key=?", (user_id,)).rowcount

        # 2. Revoke and delete every outfit share owned by this user
        share_rows = conn.execute("SELECT share_id, weather_json FROM outfit_shares").fetchall()
        deleted_shares = 0
        for sr in share_rows:
            meta = json.loads(sr["weather_json"] or "{}")
            if isinstance(meta, dict) and meta.get("_owner_principal_id") == user_id:
                conn.execute("DELETE FROM outfit_shares WHERE share_id=?", (sr["share_id"],))
                deleted_shares += 1

        # 3. Clean login attempts for this account
        conn.execute("DELETE FROM auth_login_attempts WHERE account_norm=?", (user_row["account_norm"],))

        # 4. Anonymize security audit trail so zero personal identifier remains
        conn.execute(
            "UPDATE auth_security_events SET user_id='deleted_user', ip_masked='', device_label='' WHERE user_id=?",
            (user_id,),
        )
        record_security_event(
            conn,
            user_id="deleted_user",
            event_type="account_deleted",
            severity="warning",
            summary="用户已完成账号永久注销与个人数据擦除",
            ip_masked=mask_ip(raw_ip),
        )

        # 5. Cascade-delete user, sessions, refresh history, MFA challenges, and recovery codes
        conn.execute("DELETE FROM auth_users WHERE user_id=?", (user_id,))
        conn.execute("COMMIT")
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise

    return {
        "deleted": True,
        "erased_preferences": int(pref_deleted),
        "erased_shares": int(deleted_shares),
        "erased_at": _utc_now(now_ts),
    }
