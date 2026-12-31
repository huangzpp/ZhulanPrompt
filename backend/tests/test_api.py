"""后端 API 端到端集成测试（独立临时 SQLite，无外部网络依赖）。

覆盖：
- 自动生成 .secret_key 静态加密 + 旧明文 Key 兼容解密
- sessions?q=...&starred=true 组合查询 SQL 优先级修复
- 内网 Provider 放行内网 IP、公网 Provider 默认拦截 + allow_internal 二次确认放行、凭据永远硬拦截
- preview_token 防篡改（切换模型或 allow_internal 后 409）
- Provider / Model 编辑更新
- manual-save 手动微调保存版本
- 整库 JSON 备份导出（不含 API Key）与增量导入
- 对外 /api/v1/clarify 接口

运行：``python backend/tests/test_api.py``
"""
from __future__ import annotations

import os
import sqlite3
import sys
import tempfile
from pathlib import Path

_TMPDIR = tempfile.TemporaryDirectory(prefix="clarify_api_test_")
_DB_PATH = Path(_TMPDIR.name) / "test.db"
os.environ["DATA_DIR"] = _TMPDIR.name
os.environ["DB_PATH"] = str(_DB_PATH)
os.environ["SECRET_KEY"] = ""
os.environ["ACCESS_PASSWORD"] = ""

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.services import crypto  # noqa: E402

PASSED = 0
FAILED: list[str] = []


def verify(ok: bool, message: str) -> None:
    global PASSED
    if ok:
        PASSED += 1
    else:
        FAILED.append(message)
        print("FAIL", message)


def run() -> None:
    crypto.reset_cache()
    with TestClient(app) as client:
        # 1. 健康检查 + 自动密钥生成
        r = client.get("/api/v1/health")
        verify(r.status_code == 200 and r.json().get("ok") is True, "health ok")
        key_file = _DB_PATH.parent / ".secret_key"
        verify(key_file.exists() and len(key_file.read_text(encoding="utf-8").strip()) >= 20, "auto .secret_key created")

        pr = client.get("/api/v1/providers")
        verify(pr.status_code == 200 and pr.json().get("encryption_source") == "auto_file", "encryption_source is auto_file")

        # 2. 创建内网 Provider 与公网 Provider + 静态加密落盘验证
        local_p = client.post(
            "/api/v1/providers",
            json={
                "name": "Local-LAN",
                "protocol": "openai_compatible",
                "base_url": "http://192.168.2.252:7863",
                "api_key": "sk-local-secret-123456",
            },
        )
        verify(local_p.status_code == 201, "create local provider")
        local_pid = local_p.json()["id"]

        # 检查数据库里确为 enc:v1: 密文
        conn = sqlite3.connect(str(_DB_PATH))
        raw_stored = conn.execute("SELECT api_key FROM providers WHERE id = ?", (local_pid,)).fetchone()[0]
        conn.close()
        verify(raw_stored.startswith("enc:v1:") and "sk-local-secret" not in raw_stored, "api_key encrypted at rest")

        # 模拟旧库明文 Key 兼容解密
        conn = sqlite3.connect(str(_DB_PATH))
        conn.execute(
            "INSERT INTO providers (id, name, protocol, base_url, api_key, extra_headers_json, timeout_sec, is_enabled, created_at, updated_at)"
            " VALUES ('legacy-p', 'Legacy', 'openai_compatible', 'https://api.openai.com/v1', 'sk-legacy-plain-9999', '{}', 60, 1, '2026-01-01', '2026-01-01')"
        )
        conn.commit()
        conn.close()
        plist = client.get("/api/v1/providers").json()["items"]
        legacy_item = next(p for p in plist if p["id"] == "legacy-p")
        verify(legacy_item["has_api_key"] and legacy_item["api_key_masked"] == "sk-l****9999", "legacy plaintext key decrypts cleanly")

        # 编辑 Provider（不传 api_key 保持原 key）
        upd = client.put(f"/api/v1/providers/{local_pid}", json={"name": "Local-LAN-Updated", "timeout_sec": 90})
        verify(upd.status_code == 200 and upd.json()["name"] == "Local-LAN-Updated" and upd.json()["has_api_key"], "update provider keeps key")

        # 创建内网模型与公网模型
        local_m = client.post(
            "/api/v1/models",
            json={"provider_id": local_pid, "model_id": "local-fast", "display_name": "内网快模型", "is_default": True},
        )
        cloud_m = client.post(
            "/api/v1/models",
            json={"provider_id": "legacy-p", "model_id": "gpt-4o-mini", "display_name": "云端模型"},
        )
        local_mid = local_m.json()["id"]
        cloud_mid = cloud_m.json()["id"]
        upd_m = client.put(f"/api/v1/models/{local_mid}", json={"display_name": "内网主力"})
        verify(upd_m.status_code == 200 and upd_m.json()["display_name"] == "内网主力", "update model ok")

        # 3. 隐私策略矩阵：内网 IP 在内网模型自动放行，在公网模型需二次确认
        s = client.post("/api/v1/sessions", json={"title": "IP排查"}).json()
        sid = s["id"]
        ip_state = {"input": "帮我检查 192.168.2.252 的 Docker 端口占用，只列清单"}

        pc_local = client.post("/api/v1/privacy-check", json={**ip_state, "model_record_id": local_mid}).json()
        verify(pc_local["can_send"] is True and pc_local["is_local_provider"] is True, "privacy-check allows private IP for local model")

        pc_cloud = client.post("/api/v1/privacy-check", json={**ip_state, "model_record_id": cloud_mid}).json()
        verify(pc_cloud["can_send"] is False and pc_cloud["can_override_internal"] is True, "privacy-check blocks private IP for cloud model with override flag")

        pv_local = client.post(f"/api/v1/sessions/{sid}/preview", json={**ip_state, "model_record_id": local_mid}).json()
        verify(pv_local["can_send"] is True and bool(pv_local["token"]), "preview allows private IP for local model")

        pv_cloud_no = client.post(f"/api/v1/sessions/{sid}/preview", json={**ip_state, "model_record_id": cloud_mid, "allow_internal": False}).json()
        verify(pv_cloud_no["can_send"] is False and not pv_cloud_no["token"], "preview blocks private IP for cloud model without confirm")

        pv_cloud_yes = client.post(f"/api/v1/sessions/{sid}/preview", json={**ip_state, "model_record_id": cloud_mid, "allow_internal": True}).json()
        verify(pv_cloud_yes["can_send"] is True and bool(pv_cloud_yes["token"]), "preview allows private IP for cloud model after confirm")

        # 凭据永远硬拦截
        cred_state = {"input": "我的 key 是 api_key=sk-1234567890abcdef 请帮忙"}
        pv_cred = client.post(f"/api/v1/sessions/{sid}/preview", json={**cred_state, "model_record_id": local_mid, "allow_internal": True}).json()
        verify(pv_cred["can_send"] is False and pv_cred["can_override_internal"] is False, "credential hard-blocked even with allow_internal")

        # 令牌防篡改：用 local_mid 的 token 调 cloud_mid 必须 409
        tamper = client.post(
            f"/api/v1/sessions/{sid}/refine",
            json={**ip_state, "model_record_id": cloud_mid, "allow_internal": True, "preview_token": pv_local["token"]},
        )
        verify(tamper.status_code == 409, "mismatched model preview_token returns 409")

        # 4. SQL 组合查询：q + starred 优先级修复
        s1 = client.post("/api/v1/sessions", json={"title": "周报Alpha"}).json()
        s2 = client.post("/api/v1/sessions", json={"title": "周报Beta"}).json()
        client.patch(f"/api/v1/sessions/{s1['id']}", json={"is_starred": True})
        res_star = client.get("/api/v1/sessions", params={"q": "周报", "starred": "true"}).json()["items"]
        verify([x["id"] for x in res_star] == [s1["id"]], "starred filter not broken by OR search")
        verify(s2["id"] not in [x["id"] for x in res_star], "unstarred matching item excluded")

        # 5. manual-save 手动微调版本 + 导出
        ms = client.post(
            f"/api/v1/sessions/{sid}/manual-save",
            json={**ip_state, "body": "手动微调后的正文：只检查 192.168.2.252。"},
        )
        verify(ms.status_code == 200 and ms.json()["version_seq"] is not None, "manual-save creates version")

        # 6. 整库 JSON 备份导出（不含 API Key）与增量导入
        bk = client.get("/api/v1/backup/export")
        verify(bk.status_code == 200, "backup export ok")
        bk_json = bk.json()
        verify(all("api_key" not in p for p in bk_json["providers"]), "backup export strips api_key")
        imp = client.post("/api/v1/backup/import", json=bk_json)
        verify(imp.status_code == 200 and imp.json()["ok"] is True, "backup import idempotent ok")

        # 7. 对外 /api/v1/clarify 接口（local 模式）
        cl = client.post("/api/v1/clarify", json={"input": "帮我把这周工作整理成周报", "mode": "local"})
        verify(cl.status_code == 200 and cl.json()["scenario"] == "office", "public clarify API local mode ok")

    _TMPDIR.cleanup()


if __name__ == "__main__":
    run()
    print(f"API 集成检查：{PASSED} 通过，{len(FAILED)} 失败")
    if FAILED:
        sys.exit(1)
