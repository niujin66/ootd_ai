"""Comprehensive security & privacy tests for Apple/Google-grade Account Auth System."""

from __future__ import annotations

import shutil
import sqlite3
import sys
import tempfile
import time
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

SERVER_DIR = Path(__file__).resolve().parents[1]
REPO_DIR = SERVER_DIR.parent
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

import app as app_module  # noqa: E402
import auth_service  # noqa: E402
import db  # noqa: E402
from importer import import_package  # noqa: E402
from seed_v2_catalog import seed_v2_catalog  # noqa: E402

EIGHT_SKU_DIR = REPO_DIR / "shared-models" / "fullbody-2dgs-v5-ecommerce-8sku"


class TestAppleGoogleGradeAuthAndPrivacy(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._seed_tmp = tempfile.TemporaryDirectory(prefix="ootd_auth_seed_")
        seed_root = Path(cls._seed_tmp.name)
        cls._seed_db = seed_root / "seed.db"
        cls._seed_assets = seed_root / "assets"
        conn = db.connect(cls._seed_db)
        db.init_db(conn)
        import_package(conn, EIGHT_SKU_DIR, cls._seed_assets, expected_garments=8)
        seed_v2_catalog(conn)
        conn.close()

    @classmethod
    def tearDownClass(cls) -> None:
        cls._seed_tmp.cleanup()

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="ootd_auth_privacy_")
        root = Path(self._tmp.name)
        self.db_path = root / "test.db"
        self.assets_root = self._seed_assets
        self.jobs_root = root / "jobs"
        shutil.copy2(self._seed_db, self.db_path)

        # Fast scrypt N=1024 strictly in unit tests; production defaults to N=32768
        self.auth_cfg = auth_service.AuthConfig(
            scrypt_n=1024,
            scrypt_r=8,
            scrypt_p=1,
            access_ttl_seconds=600,
            refresh_ttl_seconds=3600,
            pepper="unit-test-pepper-secret",
            merchant_invite_code="unit-test-merchant-invite-2027",
            trust_proxy_headers=True,
        )
        self.app = app_module.create_app(
            db_path=self.db_path,
            assets_root=self.assets_root,
            jobs_root=self.jobs_root,
            auth_config=self.auth_cfg,
        )
        self.client = TestClient(self.app)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _bearer(self, token: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {token}"}

    def _register(
        self,
        account: str = "alice@example.com",
        password: str = "Atelier!2026#Safe",
        *,
        display_name: str = "爱丽丝",
        role: str = "consumer",
        merchant_id: str | None = None,
        merchant_invite_code: str | None = None,
        device_label: str = "MacBook Pro · Safari",
        use_cookie: bool = False,
    ) -> dict:
        payload = {
            "account": account,
            "password": password,
            "display_name": display_name,
            "role": role,
            "device_label": device_label,
            "use_cookie": use_cookie,
            "accept_privacy": True,
        }
        if merchant_id is not None:
            payload["merchant_id"] = merchant_id
        if merchant_invite_code is not None:
            payload["merchant_invite_code"] = merchant_invite_code
        r = self.client.post(
            "/v1/auth/register",
            json=payload,
            headers={"X-Forwarded-For": "10.20.30.40"},
        )
        self.assertEqual(r.status_code, 201, r.text)
        self.assertEqual(r.headers.get("cache-control"), "no-store")
        self.assertEqual(r.headers.get("x-content-type-options"), "nosniff")
        self.assertEqual(r.headers.get("x-frame-options"), "DENY")
        return r.json()

    def test_01_password_policy_scrypt_storage_and_no_plaintext_secrets(self):
        # Policy metadata publicly readable
        r_pol = self.client.get("/v1/auth/policy")
        self.assertEqual(r_pol.status_code, 200)
        self.assertTrue(r_pol.json()["account_auth_enabled"])

        # Reject weak / banned / account-containing / no-consent registrations
        for bad_pw in ("short1!", "password123", "1234567890", "alice!2026#Safe", "abcdefghijkl"):
            r_bad = self.client.post(
                "/v1/auth/register",
                json={"account": "alice@example.com", "password": bad_pw, "accept_privacy": True},
            )
            self.assertEqual(r_bad.status_code, 422, f"Expected 422 for {bad_pw!r}: {r_bad.text}")

        r_noconsent = self.client.post(
            "/v1/auth/register",
            json={"account": "alice@example.com", "password": "Atelier!2026#Safe", "accept_privacy": False},
        )
        self.assertEqual(r_noconsent.status_code, 422)

        # Register strong account
        reg = self._register()
        self.assertEqual(reg["status"], "authenticated")
        self.assertTrue(reg["user"]["user_id"].startswith("usr_"))
        self.assertEqual(reg["user"]["account_masked"], "al***e@example.com")
        at = reg["session"]["access_token"]
        rt = reg["session"]["refresh_token"]
        self.assertTrue(at.startswith("ootd_at_"))
        self.assertTrue(rt.startswith("ootd_rt_"))

        # Duplicate account (different case / fullwidth NFKC) rejected with 409
        r_dup = self.client.post(
            "/v1/auth/register",
            json={"account": "ALICE@EXAMPLE.COM", "password": "Another!2026#Safe", "accept_privacy": True},
        )
        self.assertEqual(r_dup.status_code, 409)

        # Inspect raw SQLite DB: zero plaintext password, zero plaintext tokens, IP masked!
        raw_conn = sqlite3.connect(str(self.db_path))
        user_row = raw_conn.execute("SELECT password_hash FROM auth_users").fetchone()
        sess_row = raw_conn.execute(
            "SELECT access_token_hash, refresh_token_hash, ip_masked FROM auth_sessions"
        ).fetchone()
        raw_conn.close()

        self.assertTrue(user_row[0].startswith("scrypt$1024$8$1$"))
        self.assertNotIn("Atelier!2026#Safe", user_row[0])
        self.assertNotEqual(sess_row[0], at)
        self.assertNotEqual(sess_row[1], rt)
        self.assertEqual(sess_row[2], "10.20.*.*")  # Raw .30.40 NEVER stored!

    def test_02_anti_enumeration_and_progressive_lockout(self):
        self._register("bob_user", "StrongPass!2026#")

        # Non-existent account and wrong password return identical 401 message
        r_missing = self.client.post(
            "/v1/auth/login",
            json={"account": "nobody_exists", "password": "WrongPassword!99"},
        )
        r_wrong = self.client.post(
            "/v1/auth/login",
            json={"account": "bob_user", "password": "WrongPassword!99"},
        )
        self.assertEqual(r_missing.status_code, 401)
        self.assertEqual(r_wrong.status_code, 401)
        self.assertEqual(r_missing.json()["error"]["message"], r_wrong.json()["error"]["message"])

        # Trigger 5 failures -> progressive lockout (429 + Retry-After)
        for _ in range(4):
            r_f = self.client.post(
                "/v1/auth/login",
                json={"account": "bob_user", "password": "WrongPassword!99"},
            )
            self.assertEqual(r_f.status_code, 401)

        r_locked = self.client.post(
            "/v1/auth/login",
            json={"account": "bob_user", "password": "StrongPass!2026#"},
        )
        self.assertEqual(r_locked.status_code, 429)
        self.assertIn("retry-after", r_locked.headers)

    def test_03_refresh_token_rotation_and_reuse_detection_circuit_breaker(self):
        reg = self._register("carol@example.com", "Velvet!2026#Vault")
        at1 = reg["session"]["access_token"]
        rt1 = reg["session"]["refresh_token"]

        # Normal refresh rotates both tokens
        r_ref = self.client.post("/v1/auth/refresh", json={"refresh_token": rt1})
        self.assertEqual(r_ref.status_code, 200, r_ref.text)
        at2 = r_ref.json()["session"]["access_token"]
        rt2 = r_ref.json()["session"]["refresh_token"]
        self.assertNotEqual(at1, at2)
        self.assertNotEqual(rt1, rt2)

        # Old access token is immediately dead; new access token works
        self.assertEqual(self.client.get("/v1/auth/me", headers=self._bearer(at1)).status_code, 401)
        self.assertEqual(self.client.get("/v1/auth/me", headers=self._bearer(at2)).status_code, 200)

        # ATTACK SIMULATION: attacker replays already-rotated rt1 -> entire family immediately revoked!
        r_replay = self.client.post("/v1/auth/refresh", json={"refresh_token": rt1})
        self.assertEqual(r_replay.status_code, 401)
        self.assertEqual(r_replay.json()["error"]["code"], "token_reuse_detected")

        # Legitimate newest access token at2 & refresh token rt2 are NOW BOTH REVOKED!
        self.assertEqual(self.client.get("/v1/auth/me", headers=self._bearer(at2)).status_code, 401)
        self.assertEqual(self.client.post("/v1/auth/refresh", json={"refresh_token": rt2}).status_code, 401)

        # Re-login and verify critical security event was recorded
        r_relogin = self.client.post(
            "/v1/auth/login",
            json={"account": "carol@example.com", "password": "Velvet!2026#Vault"},
        )
        self.assertEqual(r_relogin.status_code, 200)
        at3 = r_relogin.json()["session"]["access_token"]
        events = self.client.get("/v1/auth/security-events", headers=self._bearer(at3)).json()["events"]
        self.assertTrue(
            any(e["event_type"] == "refresh_token_reuse_detected" and e["severity"] == "critical" for e in events),
            events,
        )

    def test_04_multi_device_sessions_and_step_up_password_change(self):
        reg_a = self._register("dave@example.com", "Nordic!2026#PassA", device_label="iPhone 16 · App")
        at_a = reg_a["session"]["access_token"]

        r_b = self.client.post(
            "/v1/auth/login",
            json={"account": "dave@example.com", "password": "Nordic!2026#PassA", "device_label": "Chrome · Windows"},
        )
        self.assertEqual(r_b.status_code, 200)
        at_b = r_b.json()["session"]["access_token"]
        sid_b = r_b.json()["session"]["session_id"]

        r_c = self.client.post(
            "/v1/auth/login",
            json={"account": "dave@example.com", "password": "Nordic!2026#PassA", "device_label": "iPad · Safari"},
        )
        at_c = r_c.json()["session"]["access_token"]

        # List sessions from Device A
        sess_resp = self.client.get("/v1/auth/sessions", headers=self._bearer(at_a)).json()
        self.assertEqual(sess_resp["total"], 3)
        current_flags = [s["is_current"] for s in sess_resp["sessions"]]
        self.assertEqual(current_flags.count(True), 1)

        # Remotely kick Device B
        r_kick = self.client.delete(f"/v1/auth/sessions/{sid_b}", headers=self._bearer(at_a))
        self.assertEqual(r_kick.status_code, 200)
        self.assertEqual(self.client.get("/v1/auth/me", headers=self._bearer(at_b)).status_code, 401)
        self.assertEqual(self.client.get("/v1/auth/me", headers=self._bearer(at_c)).status_code, 200)

        # Step-up password change requires correct current password and revokes remaining other device C
        r_chg_bad = self.client.post(
            "/v1/auth/password/change",
            headers=self._bearer(at_a),
            json={"current_password": "WrongOld!2026#", "new_password": "NordicNew!2026#B"},
        )
        self.assertEqual(r_chg_bad.status_code, 401)

        r_chg_ok = self.client.post(
            "/v1/auth/password/change",
            headers=self._bearer(at_a),
            json={"current_password": "Nordic!2026#PassA", "new_password": "NordicNew!2026#B"},
        )
        self.assertEqual(r_chg_ok.status_code, 200, r_chg_ok.text)
        self.assertEqual(r_chg_ok.json()["revoked_other_sessions"], 1)
        # Device C revoked, Device A stays active!
        self.assertEqual(self.client.get("/v1/auth/me", headers=self._bearer(at_c)).status_code, 401)
        self.assertEqual(self.client.get("/v1/auth/me", headers=self._bearer(at_a)).status_code, 200)

    def test_05_totp_2fa_replay_guard_and_recovery_codes(self):
        reg = self._register("eve@example.com", "Studio!2026#Shield9")
        at = reg["session"]["access_token"]

        # Step 1: setup requires current password
        r_setup = self.client.post(
            "/v1/auth/mfa/totp/setup",
            headers=self._bearer(at),
            json={"current_password": "Studio!2026#Shield9"},
        )
        self.assertEqual(r_setup.status_code, 200, r_setup.text)
        secret = r_setup.json()["secret"]
        self.assertTrue(r_setup.json()["otpauth_uri"].startswith("otpauth://totp/"))

        # Verify sealed TOTP secret in DB (not plaintext because pepper is set!)
        raw_conn = sqlite3.connect(str(self.db_path))
        pending_stored = raw_conn.execute("SELECT mfa_pending_secret FROM auth_users").fetchone()[0]
        raw_conn.close()
        self.assertTrue(pending_stored.startswith("sealed1$"))
        self.assertNotIn(secret, pending_stored)

        # Step 2: confirm enable with valid TOTP code -> get 8 one-time recovery codes
        code_init, _ = auth_service.compute_totp_code(secret, for_time=time.time() - 30)
        r_enable = self.client.post(
            "/v1/auth/mfa/totp/enable",
            headers=self._bearer(at),
            json={"code": code_init},
        )
        self.assertEqual(r_enable.status_code, 200, r_enable.text)
        recovery_codes = r_enable.json()["recovery_codes"]
        self.assertEqual(len(recovery_codes), 8)

        # Step 3: login now returns mfa_required challenge
        r_login1 = self.client.post(
            "/v1/auth/login",
            json={"account": "eve@example.com", "password": "Studio!2026#Shield9"},
        )
        self.assertEqual(r_login1.status_code, 200)
        self.assertEqual(r_login1.json()["status"], "mfa_required")
        ch1 = r_login1.json()["mfa_challenge_token"]

        # Complete with current TOTP code
        code_now, _ = auth_service.compute_totp_code(secret, for_time=time.time())
        r_mfa1 = self.client.post(
            "/v1/auth/login/mfa",
            json={"mfa_challenge_token": ch1, "code": code_now},
        )
        self.assertEqual(r_mfa1.status_code, 200, r_mfa1.text)
        self.assertEqual(r_mfa1.json()["mfa_method"], "totp")

        # Replaying the exact same 6-digit TOTP code in the same 30s step MUST BE REJECTED!
        r_login2 = self.client.post(
            "/v1/auth/login",
            json={"account": "eve@example.com", "password": "Studio!2026#Shield9"},
        )
        ch2 = r_login2.json()["mfa_challenge_token"]
        r_replay_totp = self.client.post(
            "/v1/auth/login/mfa",
            json={"mfa_challenge_token": ch2, "code": code_now},
        )
        self.assertEqual(r_replay_totp.status_code, 401)

        # Complete using a one-time recovery code -> works once, then burned!
        rc0 = recovery_codes[0]
        r_rc_ok = self.client.post(
            "/v1/auth/login/mfa",
            json={"mfa_challenge_token": ch2, "code": rc0},
        )
        self.assertEqual(r_rc_ok.status_code, 200, r_rc_ok.text)
        self.assertEqual(r_rc_ok.json()["mfa_method"], "recovery_code")
        self.assertEqual(r_rc_ok.json()["user"]["remaining_recovery_codes"], 7)

        # Reusing burned recovery code fails
        r_login3 = self.client.post(
            "/v1/auth/login",
            json={"account": "eve@example.com", "password": "Studio!2026#Shield9"},
        )
        ch3 = r_login3.json()["mfa_challenge_token"]
        r_rc_reuse = self.client.post(
            "/v1/auth/login/mfa",
            json={"mfa_challenge_token": ch3, "code": rc0},
        )
        self.assertEqual(r_rc_reuse.status_code, 401)

        # Disable 2FA using another recovery code + current password
        r_dis = self.client.post(
            "/v1/auth/mfa/totp/disable",
            headers=self._bearer(at),
            json={"current_password": "Studio!2026#Shield9", "code": recovery_codes[1]},
        )
        self.assertEqual(r_dis.status_code, 200)
        self.assertFalse(r_dis.json()["mfa_enabled"])

    def test_06_privacy_controls_rbac_isolation_export_and_right_to_erasure(self):
        c1 = self._register("frank@example.com", "Aurora!2026#Safe1")
        c2 = self._register("grace@example.com", "Quartz!2026#Safe2")
        m1 = self._register(
            "shopowner@example.com",
            "Merchant!2026#Safe3",
            role="merchant",
            merchant_id="merchant-fresh-atelier",
            merchant_invite_code="unit-test-merchant-invite-2027",
        )
        at1 = c1["session"]["access_token"]
        uid1 = c1["user"]["user_id"]
        at2 = c2["session"]["access_token"]
        atm = m1["session"]["access_token"]

        # 1. Per-user preference isolation + 'me' alias
        r_put_pref = self.client.put(
            "/v1/preferences/me",
            headers=self._bearer(at1),
            json={"preferred_colors": ["深蓝"], "warm_sensitivity": "cold"},
        )
        self.assertEqual(r_put_pref.status_code, 200)
        self.assertEqual(r_put_pref.json()["preferences"]["user_key"], uid1)
        # Consumer 2 CANNOT read or write Consumer 1's preferences
        self.assertEqual(self.client.get(f"/v1/preferences/{uid1}", headers=self._bearer(at2)).status_code, 403)
        self.assertEqual(
            self.client.put(
                f"/v1/preferences/{uid1}",
                headers=self._bearer(at2),
                json={"preferred_colors": ["红"]},
            ).status_code,
            403,
        )

        # 2. Consumer vs Merchant RBAC
        self.assertEqual(self.client.get("/v1/merchant/overview", headers=self._bearer(at1)).status_code, 403)
        self.assertEqual(self.client.get("/v1/merchant/products", headers=self._bearer(at1)).status_code, 403)
        r_m_over = self.client.get("/v1/merchant/overview", headers=self._bearer(atm))
        self.assertEqual(r_m_over.status_code, 200)
        self.assertEqual(r_m_over.json()["merchant_id"], "merchant-fresh-atelier")
        # Merchant cannot inspect or edit another shop's overview or SKU
        self.assertEqual(
            self.client.get(
                "/v1/merchant/overview?merchant_id=merchant-csu-atelier",
                headers=self._bearer(atm),
            ).status_code,
            403,
        )
        # Merchant cannot edit another shop's SKU
        self.assertEqual(
            self.client.patch(
                "/v1/merchant/products/sku-top-003",
                headers=self._bearer(atm),
                json={"price_cents": 1},
            ).status_code,
            403,
        )

        # 3. Create share as Consumer 1 -> verify public share has ZERO account/email/user_id leak
        r_share = self.client.post(
            "/v1/share/outfits",
            headers=self._bearer(at1),
            json={
                "person_id": "person-001",
                "catalog_version": "ecommerce-v2-8sku",
                "garment_ids": ["top-001", "bottom-001"],
                "title": "隐私安全穿搭",
            },
        )
        self.assertEqual(r_share.status_code, 201, r_share.text)
        sid = r_share.json()["share_id"]
        pub_text = self.client.get(f"/v1/share/{sid}").text.lower()
        self.assertNotIn("frank", pub_text)
        self.assertNotIn(uid1.lower(), pub_text)

        # Consumer 1 disables privacy switches -> AI memory, tryon analytics, and public share all enforced!
        r_priv = self.client.put(
            "/v1/auth/privacy",
            headers=self._bearer(at1),
            json={
                "allow_ai_preference_memory": False,
                "allow_tryon_analytics": False,
                "allow_public_share": False,
            },
        )
        self.assertEqual(r_priv.status_code, 200)

        r_rec = self.client.post(
            "/v1/recommendations",
            headers=self._bearer(at1),
            json={
                "request_id": "req-priv-1",
                "person_id": "person-001",
                "catalog_version": "ecommerce-v2-8sku",
                "scene": "通勤",
                "preference": "简约",
            },
        )
        self.assertEqual(r_rec.status_code, 200)
        self.assertFalse(r_rec.json()["preferences_applied"])

        r_tryon = self.client.post("/v1/store/products/sku-top-001/tryon", headers=self._bearer(at1))
        self.assertEqual(r_tryon.status_code, 200)
        self.assertTrue(r_tryon.json().get("analytics_opted_out"))

        r_share_blocked = self.client.post(
            "/v1/share/outfits",
            headers=self._bearer(at1),
            json={
                "person_id": "person-001",
                "catalog_version": "ecommerce-v2-8sku",
                "garment_ids": ["top-001"],
            },
        )
        self.assertEqual(r_share_blocked.status_code, 403)

        # 4. Step-up personal data export (Google Takeout / Apple Data Copy)
        r_exp = self.client.post(
            "/v1/auth/privacy/export",
            headers=self._bearer(at1),
            json={"current_password": "Aurora!2026#Safe1"},
        )
        self.assertEqual(r_exp.status_code, 200, r_exp.text)
        exp_json = r_exp.json()
        exp_text = r_exp.text
        self.assertEqual(exp_json["export_schema"], "ootd-privacy-export-v1")
        self.assertEqual(len(exp_json["outfit_shares"]), 1)
        self.assertIsNotNone(exp_json["preferences"])
        self.assertNotIn("scrypt$", exp_text)
        self.assertNotIn("Aurora!2026#Safe1", exp_text)
        self.assertNotIn(at1, exp_text)

        # 5. Irreversible atomic account deletion (Right to Erasure)
        r_del_bad = self.client.post(
            "/v1/auth/account/delete",
            headers=self._bearer(at1),
            json={"current_password": "Aurora!2026#Safe1", "confirm_phrase": "NO"},
        )
        self.assertEqual(r_del_bad.status_code, 422)

        r_del = self.client.post(
            "/v1/auth/account/delete",
            headers=self._bearer(at1),
            json={"current_password": "Aurora!2026#Safe1", "confirm_phrase": "DELETE"},
        )
        self.assertEqual(r_del.status_code, 200, r_del.text)
        self.assertTrue(r_del.json()["deleted"])
        self.assertEqual(r_del.json()["erased_preferences"], 1)
        self.assertEqual(r_del.json()["erased_shares"], 1)

        # Token dead, public share immediately 404, login fails!
        self.assertEqual(self.client.get("/v1/auth/me", headers=self._bearer(at1)).status_code, 401)
        self.assertEqual(self.client.get(f"/v1/share/{sid}").status_code, 404)
        self.assertEqual(
            self.client.post(
                "/v1/auth/login",
                json={"account": "frank@example.com", "password": "Aurora!2026#Safe1"},
            ).status_code,
            401,
        )

    def test_07_httponly_cookie_session_flow(self):
        c = TestClient(self.app)
        r_reg = c.post(
            "/v1/auth/register",
            json={
                "account": "heidi@example.com",
                "password": "MarbleCookie!2026#",
                "use_cookie": True,
                "accept_privacy": True,
            },
        )
        self.assertEqual(r_reg.status_code, 201)
        self.assertIn("ootd_access_token", r_reg.cookies)

        # Authenticate purely via HttpOnly cookie (no Authorization header)
        r_me = c.get("/v1/auth/me")
        self.assertEqual(r_me.status_code, 200)
        self.assertEqual(r_me.json()["user"]["account_masked"], "he***i@example.com")

        # Refresh purely via HttpOnly refresh cookie
        r_ref = c.post("/v1/auth/refresh", json={})
        self.assertEqual(r_ref.status_code, 200)

        # Logout clears cookies and invalidates session
        r_out = c.post("/v1/auth/logout")
        self.assertEqual(r_out.status_code, 200)
        self.assertEqual(c.get("/v1/auth/me").status_code, 401)

    def test_08_mfa_fail_closed_without_strong_pepper_and_rejects_plaintext_records(self):
        # Direct crypto helper: empty or short (<16 chars) pepper MUST fail closed (never write plain$)
        for bad_pepper in ("", "   ", "too-short-15chr"):
            with self.assertRaises(auth_service.AuthError) as ctx:
                auth_service.seal_mfa_secret("JBSWY3DPEHPK3PXP", pepper=bad_pepper)
            self.assertEqual(ctx.exception.status_code, 503)
            self.assertEqual(ctx.exception.error_code, "mfa_encryption_key_missing")

        # Legacy/tampered plaintext stored secret MUST be rejected on unseal
        with self.assertRaises(auth_service.AuthError) as ctx_plain:
            auth_service.unseal_mfa_secret("plain$JBSWY3DPEHPK3PXP", pepper="unit-test-pepper-secret")
        self.assertEqual(ctx_plain.exception.error_code, "mfa_plaintext_rejected")

        # End-to-end HTTP: server booted with empty pepper refuses /v1/auth/mfa/totp/setup with 503
        no_pepper_app = app_module.create_app(
            db_path=self.db_path,
            assets_root=self.assets_root,
            jobs_root=self.jobs_root,
            auth_config=auth_service.AuthConfig(scrypt_n=1024, scrypt_r=8, scrypt_p=1, pepper=""),
        )
        c = TestClient(no_pepper_app)
        pol = c.get("/v1/auth/policy").json()
        self.assertFalse(pol["session_policy"]["mfa_configured"])

        r_reg = c.post(
            "/v1/auth/register",
            json={
                "account": "nopepper@example.com",
                "password": "CobaltVault!2026#9",
                "accept_privacy": True,
            },
        )
        self.assertEqual(r_reg.status_code, 201, r_reg.text)
        at = r_reg.json()["session"]["access_token"]

        r_setup = c.post(
            "/v1/auth/mfa/totp/setup",
            headers=self._bearer(at),
            json={"current_password": "CobaltVault!2026#9"},
        )
        self.assertEqual(r_setup.status_code, 503, r_setup.text)
        self.assertEqual(r_setup.json()["error"]["code"], "mfa_encryption_key_missing")

        # Verify DB still contains zero plain$ secrets
        raw_conn = sqlite3.connect(str(self.db_path))
        rows = raw_conn.execute(
            "SELECT mfa_totp_secret, mfa_pending_secret FROM auth_users WHERE account_norm='nopepper@example.com'"
        ).fetchall()
        raw_conn.close()
        for s1, s2 in rows:
            self.assertFalse((s1 or "").startswith("plain$"))
            self.assertFalse((s2 or "").startswith("plain$"))

    def test_09_public_register_blocks_merchant_escalation_and_existing_shop_hijack(self):
        # Discover an existing seeded merchant_id from merchants table
        raw_conn = sqlite3.connect(str(self.db_path))
        existing_shop_row = raw_conn.execute("SELECT merchant_id FROM merchants LIMIT 1").fetchone()
        raw_conn.close()
        self.assertIsNotNone(existing_shop_row)
        seeded_shop_id = existing_shop_row[0]

        # 1. Attempting role="merchant" with NO invite code -> 403
        r_no_invite = self.client.post(
            "/v1/auth/register",
            json={
                "account": "attacker1@example.com",
                "password": "Attacker!2026#Safe1",
                "role": "merchant",
                "accept_privacy": True,
            },
        )
        self.assertEqual(r_no_invite.status_code, 403, r_no_invite.text)
        self.assertEqual(r_no_invite.json()["error"]["code"], "merchant_invite_required")

        # 2. Attempting role="merchant" with WRONG invite code -> 403
        r_bad_invite = self.client.post(
            "/v1/auth/register",
            json={
                "account": "attacker2@example.com",
                "password": "Attacker!2026#Safe2",
                "role": "merchant",
                "merchant_invite_code": "wrong-invite-code",
                "accept_privacy": True,
            },
        )
        self.assertEqual(r_bad_invite.status_code, 403, r_bad_invite.text)
        self.assertEqual(r_bad_invite.json()["error"]["code"], "merchant_invite_required")

        # 3. Attempting consumer registration while smuggling a merchant_id -> 403
        r_smuggle = self.client.post(
            "/v1/auth/register",
            json={
                "account": "attacker3@example.com",
                "password": "Attacker!2026#Safe3",
                "role": "consumer",
                "merchant_id": seeded_shop_id,
                "accept_privacy": True,
            },
        )
        self.assertEqual(r_smuggle.status_code, 403, r_smuggle.text)
        self.assertEqual(r_smuggle.json()["error"]["code"], "merchant_privilege_forbidden")

        # 4. Even WITH the valid invite code, claiming an ALREADY-EXISTING seeded merchant_id MUST be blocked (403)!
        r_hijack = self.client.post(
            "/v1/auth/register",
            json={
                "account": "attacker4@example.com",
                "password": "Attacker!2026#Safe4",
                "role": "merchant",
                "merchant_id": seeded_shop_id,
                "merchant_invite_code": "unit-test-merchant-invite-2027",
                "accept_privacy": True,
            },
        )
        self.assertEqual(r_hijack.status_code, 403, r_hijack.text)
        self.assertEqual(r_hijack.json()["error"]["code"], "merchant_id_already_claimed")

        # 5. Server with empty OOTD_MERCHANT_INVITE_CODE blocks ALL merchant self-registrations
        strict_app = app_module.create_app(
            db_path=self.db_path,
            assets_root=self.assets_root,
            jobs_root=self.jobs_root,
            auth_config=auth_service.AuthConfig(
                scrypt_n=1024,
                scrypt_r=8,
                scrypt_p=1,
                pepper="unit-test-pepper-secret",
                merchant_invite_code="",
            ),
        )
        c_strict = TestClient(strict_app)
        r_closed = c_strict.post(
            "/v1/auth/register",
            json={
                "account": "attacker5@example.com",
                "password": "Attacker!2026#Safe5",
                "role": "merchant",
                "merchant_invite_code": "anything",
                "accept_privacy": True,
            },
        )
        self.assertEqual(r_closed.status_code, 403)

        # 6. Default merchant invite code is OOTD_AI_MERCHANT (accepts new shop, still blocks existing shop hijack)
        self.assertEqual(auth_service.DEFAULT_MERCHANT_INVITE_CODE, "OOTD_AI_MERCHANT")
        default_app = app_module.create_app(
            db_path=self.db_path,
            assets_root=self.assets_root,
            jobs_root=self.jobs_root,
            auth_config=auth_service.AuthConfig(
                scrypt_n=1024,
                scrypt_r=8,
                scrypt_p=1,
                pepper="unit-test-pepper-secret",
            ),
        )
        c_def = TestClient(default_app)
        r_def_ok = c_def.post(
            "/v1/auth/register",
            json={
                "account": "invitedbrand@example.com",
                "password": "BrandVault!2026#9",
                "role": "merchant",
                "merchant_id": "shop-invited-demo-01",
                "merchant_invite_code": "OOTD_AI_MERCHANT",
                "accept_privacy": True,
            },
        )
        self.assertEqual(r_def_ok.status_code, 201, r_def_ok.text)
        self.assertEqual(r_def_ok.json()["user"]["merchant_id"], "shop-invited-demo-01")
        r_def_hijack = c_def.post(
            "/v1/auth/register",
            json={
                "account": "invitedhijack@example.com",
                "password": "BrandVault!2026#8",
                "role": "merchant",
                "merchant_id": seeded_shop_id,
                "merchant_invite_code": "OOTD_AI_MERCHANT",
                "accept_privacy": True,
            },
        )
        self.assertEqual(r_def_hijack.status_code, 403, r_def_hijack.text)
        self.assertEqual(r_def_hijack.json()["error"]["code"], "merchant_id_already_claimed")

    def test_10_cookie_csrf_blocks_cross_origin_and_cross_site_requests(self):
        c = TestClient(self.app)
        r_reg = c.post(
            "/v1/auth/register",
            json={
                "account": "csrfuser@example.com",
                "password": "CsrfGuard!2026#Safe",
                "use_cookie": True,
                "accept_privacy": True,
            },
        )
        self.assertEqual(r_reg.status_code, 201)

        # Cross-origin Origin header on cookie-authenticated refresh/logout -> 403
        r_bad_origin = c.post("/v1/auth/refresh", json={}, headers={"Origin": "https://evil.example"})
        self.assertEqual(r_bad_origin.status_code, 403, r_bad_origin.text)

        r_null_origin = c.post("/v1/auth/logout", headers={"Origin": "null"})
        self.assertEqual(r_null_origin.status_code, 403, r_null_origin.text)

        # Cross-site Sec-Fetch-Site header -> 403
        r_cross_site = c.post("/v1/auth/logout", headers={"Sec-Fetch-Site": "cross-site"})
        self.assertEqual(r_cross_site.status_code, 403, r_cross_site.text)

        # Same-origin cookie refresh & logout succeed cleanly
        r_ok_ref = c.post(
            "/v1/auth/refresh",
            json={},
            headers={"Origin": "http://testserver", "Sec-Fetch-Site": "same-origin"},
        )
        self.assertEqual(r_ok_ref.status_code, 200, r_ok_ref.text)

        r_ok_out = c.post(
            "/v1/auth/logout",
            headers={"Origin": "http://testserver", "Sec-Fetch-Site": "same-origin"},
        )
        self.assertEqual(r_ok_out.status_code, 200, r_ok_out.text)

    def test_11_proxy_headers_ignored_by_default_and_honored_only_when_trusted(self):
        # Default trust_proxy_headers=False: spoofed X-Forwarded-Proto: https MUST NOT set Secure cookie,
        # and spoofed X-Forwarded-For MUST NOT override peer IP.
        untrusted_app = app_module.create_app(
            db_path=self.db_path,
            assets_root=self.assets_root,
            jobs_root=self.jobs_root,
            auth_config=auth_service.AuthConfig(
                scrypt_n=1024,
                scrypt_r=8,
                scrypt_p=1,
                pepper="unit-test-pepper-secret",
                trust_proxy_headers=False,
            ),
        )
        c_untrusted = TestClient(untrusted_app)
        r1 = c_untrusted.post(
            "/v1/auth/register",
            json={
                "account": "proxy1@example.com",
                "password": "ProxyGuard!2026#Safe1",
                "use_cookie": True,
                "accept_privacy": True,
            },
            headers={"X-Forwarded-Proto": "https", "X-Forwarded-For": "203.0.113.99"},
        )
        self.assertEqual(r1.status_code, 201, r1.text)
        set_cookie_untrusted = " ".join(r1.headers.get_list("set-cookie"))
        self.assertNotIn("; Secure", set_cookie_untrusted)

        raw_conn = sqlite3.connect(str(self.db_path))
        ip1 = raw_conn.execute(
            "SELECT ip_masked FROM auth_sessions WHERE user_id=?",
            (r1.json()["user"]["user_id"],),
        ).fetchone()[0]
        raw_conn.close()
        self.assertNotEqual(ip1, "203.0.*.*")

        # When trust_proxy_headers=True from loopback/trusted peer: X-Forwarded-Proto: https sets Secure cookie
        r2 = self.client.post(
            "/v1/auth/register",
            json={
                "account": "proxy2@example.com",
                "password": "ProxyGuard!2026#Safe2",
                "use_cookie": True,
                "accept_privacy": True,
            },
            headers={"X-Forwarded-Proto": "https", "X-Forwarded-For": "198.51.100.42"},
        )
        self.assertEqual(r2.status_code, 201, r2.text)
        set_cookie_trusted = " ".join(r2.headers.get_list("set-cookie"))
        self.assertIn("; Secure", set_cookie_trusted)

    def test_12_no_hardcoded_private_tunnel_batch_in_repo(self):
        self.assertFalse((REPO_DIR / "启动小队公网链接.bat").exists())


if __name__ == "__main__":
    unittest.main()
