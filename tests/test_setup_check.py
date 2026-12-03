import urllib.error

import pytest

import db
import hdc
import setup_check


# --- ตรวจ HDC: เซิร์ฟเวอร์ออกอินเทอร์เน็ตได้ · เขียนโฟลเดอร์แคชได้ · พบแถวของอำเภอที่ตั้ง -------------------

@pytest.fixture
def hdc_env(tmp_path, monkeypatch):
    monkeypatch.setattr(hdc, "CACHE_PATH", str(tmp_path / "data" / "hdc_cache.json"))
    monkeypatch.setattr(hdc, "PROVINCE", "51")
    monkeypatch.setattr(hdc, "DISTRICT", "5104")
    setup_check.results.clear()
    return tmp_path


def lines(level):
    return [m for lv, m in setup_check.results if lv == level]


def test_hdc_ok_when_district_rows_found(hdc_env, monkeypatch):
    monkeypatch.setattr(hdc, "probe_area", lambda *a, **k: {"total": 633, "page_rows": 633, "district_rows": 99, "districts": [("5101", 206), ("5104", 99)]})
    setup_check.check_hdc()
    assert any("พบแถวของอำเภอ 5104" in m and "99" in m for m in lines("ok"))
    assert not lines("fail")


def test_hdc_network_failure_is_a_failure_with_proxy_hint(hdc_env, monkeypatch):
    def boom(*a, **k):
        raise urllib.error.URLError("[Errno 101] Network is unreachable")
    monkeypatch.setattr(hdc, "probe_area", boom)
    setup_check.check_hdc()
    msg = " ".join(lines("fail"))
    assert "ต่อ HDC ไม่ได้" in msg and "URLError" in msg and "HTTPS_PROXY" in msg and "443" in msg


def test_hdc_rate_limit_is_only_a_warning(hdc_env, monkeypatch):
    def boom(*a, **k):
        raise urllib.error.HTTPError("https://x", 429, "Too Many Requests", {}, None)
    monkeypatch.setattr(hdc, "probe_area", boom)
    setup_check.check_hdc()
    assert not lines("fail") and any("429" in m for m in lines("warn"))


def test_hdc_wrong_district_code_lists_the_districts_found(hdc_env, monkeypatch):
    monkeypatch.setattr(hdc, "probe_area", lambda *a, **k: {"total": 633, "page_rows": 633, "district_rows": 0,
                                                            "districts": [("5101", 206), ("5102", 76)]})
    setup_check.check_hdc()
    msg = " ".join(lines("fail"))
    assert "ไม่พบแถวของอำเภอ 5104" in msg and "5101" in msg and "NCD_HDC_DISTRICT" in msg


def test_hdc_cache_folder_not_writable_is_a_failure(tmp_path, monkeypatch):
    blocker = tmp_path / "afile"
    blocker.write_text("x")                                           # ไฟล์ธรรมดา → สร้างโฟลเดอร์ใต้ไฟล์ไม่ได้
    monkeypatch.setattr(hdc, "CACHE_PATH", str(blocker / "data" / "hdc_cache.json"))
    monkeypatch.setattr(hdc, "probe_area", lambda *a, **k: {"total": 1, "page_rows": 1, "district_rows": 1, "districts": []})
    setup_check.results.clear()
    setup_check.check_hdc()
    assert any("เขียนโฟลเดอร์แคชไม่ได้" in m for m in lines("fail"))


def test_main_exit_1_when_hdc_unreachable_and_skippable(fake_db, monkeypatch, capsys, tmp_path):
    fake_db.add("show grants", [{"g": "GRANT SELECT ON `hos`.* TO `ncd`@`%`"}])
    fake_db.add("regexp", [{"name": "โรคเบาหวาน"}])
    fake_db.add("max(vstdate)", [{"d": __import__("datetime").date.today()}])
    monkeypatch.setattr(hdc, "CACHE_PATH", str(tmp_path / "d" / "c.json"))
    monkeypatch.setattr(hdc, "probe_area", lambda *a, **k: (_ for _ in ()).throw(OSError("no route")))
    assert setup_check.main(["--no-audit"]) == 1
    assert "ต่อ HDC ไม่ได้" in capsys.readouterr().out
    assert setup_check.main(["--no-audit", "--no-hdc"]) == 0


def test_risky_privs_detects_write_rights():
    grants = ["GRANT SELECT ON `hos`.* TO `ncd`@`%`", "GRANT INSERT, UPDATE ON `hos`.* TO `ncd`@`%`"]
    assert setup_check.risky_privs(grants, "hos") == ["INSERT", "UPDATE"]


def test_risky_privs_ignores_other_databases_and_select_only():
    assert setup_check.risky_privs(["GRANT ALL PRIVILEGES ON `test`.* TO `u`@`%`"], "hos") == []
    assert setup_check.risky_privs(["GRANT SELECT, USAGE ON *.* TO `u`@`%`"], "hos") == []
    assert setup_check.risky_privs(["GRANT SELECT (a, b) ON `hos`.`t` TO `u`@`%`"], "hos") == []


def test_risky_privs_global_all_and_grant_option():
    out = setup_check.risky_privs(["GRANT ALL PRIVILEGES ON *.* TO `u`@`%` WITH GRANT OPTION"], "hos")
    assert "ALL PRIVILEGES" in out and "GRANT OPTION" in out


def test_main_fails_with_exit_1_when_db_unreachable(monkeypatch, capsys):
    def boom(*a, **k):
        raise RuntimeError("cannot connect")

    monkeypatch.setattr(db, "fetch", boom)
    monkeypatch.setattr(db, "fetch_one", boom)
    assert setup_check.main(["--no-audit"]) == 1
    assert "✘" in capsys.readouterr().out


def test_main_ok_with_read_only_grants(fake_db, monkeypatch, capsys):
    fake_db.add("show grants", [{"Grants for ncd@%": "GRANT SELECT ON `hos`.* TO `ncd`@`%`"}])
    fake_db.add("regexp", [{"name": "โรคเบาหวาน"}])
    fake_db.add("max(vstdate)", [{"d": __import__("datetime").date.today()}])
    assert setup_check.main(["--no-audit"]) == 0
    out = capsys.readouterr().out
    assert "  ✔ " in out and "  ✘ " not in out          # สรุปท้ายรายงานมีสัญลักษณ์ ✘ เสมอ จึงเช็คเฉพาะบรรทัดผลตรวจ


def test_main_fails_when_account_can_write(fake_db, capsys):
    fake_db.add("show grants", [{"Grants for ncd@%": "GRANT ALL PRIVILEGES ON `hos`.* TO `ncd`@`%`"}])
    fake_db.add("regexp", [{"name": "โรคเบาหวาน"}])
    assert setup_check.main(["--no-audit"]) == 1
    assert "ALL PRIVILEGES" in capsys.readouterr().out


def test_main_fails_when_thai_text_is_garbled(fake_db, capsys):
    fake_db.add("show grants", [{"Grants for ncd@%": "GRANT SELECT ON `hos`.* TO `ncd`@`%`"}])
    fake_db.add("regexp", [])                                        # ไม่พบชื่อที่เป็นภาษาไทยอ่านได้
    assert setup_check.main(["--no-audit"]) == 1


def test_missing_table_is_failure(fake_db, monkeypatch, capsys):
    fake_db.add("show grants", [{"Grants for ncd@%": "GRANT SELECT ON `hos`.* TO `ncd`@`%`"}])
    fake_db.add("regexp", [{"name": "โรคเบาหวาน"}])
    fake_db.add("from lab_order ", RuntimeError("Table 'hos.lab_order' doesn't exist"))
    assert setup_check.main(["--no-audit"]) == 1
    assert "lab_order" in capsys.readouterr().out


def test_audit_errors_become_failures(fake_db, monkeypatch, capsys):
    import check
    fake_db.add("show grants", [{"Grants for ncd@%": "GRANT SELECT ON `hos`.* TO `ncd`@`%`"}])
    fake_db.add("regexp", [{"name": "โรคเบาหวาน"}])
    monkeypatch.setattr(check, "audit", lambda p: [
        {"item": "คลินิก HT", "app_uses": "002", "found": "ไม่พบ", "status": "error", "env_hint": "NCD_CLINIC_HT"},
        {"item": "lab LDL", "app_uses": "270", "found": "0 ราย", "status": "warn", "env_hint": "NCD_LAB_LDL"}])
    assert setup_check.main([]) == 1
    out = capsys.readouterr().out
    assert "NCD_CLINIC_HT" in out and "⚠" in out
