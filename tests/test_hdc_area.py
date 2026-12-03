"""HDC: แคชผูกกับจังหวัด/อำเภอที่ตั้งไว้ + บันทึกสาเหตุเมื่อดึงไม่ได้ (ไล่ปัญหา รพ. อื่นที่ติดตั้งแล้วข้อมูล HDC ว่าง)

เหตุการณ์จริง: ติดตั้งแล้วแก้ NCD_HDC_PROVINCE/DISTRICT ทีหลัง · เซิร์ฟเวอร์ออกอินเทอร์เน็ตไป HDC ไม่ได้ · ผู้ใช้ของ service เขียน data/ ไม่ได้
ทุกกรณีหน้าเว็บเห็นแค่ "ดึงข้อมูล HDC ไม่ได้" — ต้องมีที่ให้เห็นสาเหตุจริง (journal และหน้า /check)
"""
import json
import logging
import urllib.error
from datetime import datetime, timedelta

import pytest

import hdc
from hdc import probe_area as real_probe_area      # conftest แทน hdc.probe_area ด้วยตัวออฟไลน์ — เก็บตัวจริงไว้ทดสอบ


@pytest.fixture
def cache_path(tmp_path, monkeypatch):
    p = tmp_path / "hdc_cache.json"
    monkeypatch.setattr(hdc, "CACHE_PATH", str(p))
    monkeypatch.setattr(hdc, "PROVINCE", "30")
    monkeypatch.setattr(hdc, "DISTRICT", "3025")
    monkeypatch.setattr(hdc.time, "sleep", lambda s: None)
    hdc._FAILED.clear()
    hdc.LAST_ERROR.clear()
    yield p
    hdc._FAILED.clear()
    hdc.LAST_ERROR.clear()


def row(areacode="302501", target=60, result=20):
    return {"hospcode": "07001", "areacode": areacode, "target": target, "result": result, "date_com": "202611120300",
            "age_group": None, "groupcode": None, "groupname": None, "yymm": None}


def serve(rows):
    return lambda body, tries=5, **kw: {"data": rows, "total": len(rows)}


def put(path, key="s_dm_control|2569", area=None, hours_old=1, result=40.0):
    cache = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    when = (datetime.now() - timedelta(hours=hours_old)).isoformat(timespec="seconds")
    entry = {"fetched_at": when, "totals": {"target": 100.0, "result": result}, "by_unit": {"07001": {"target": 100.0, "result": result}}}
    if area:
        entry["area"] = area
    cache[key] = entry
    path.write_text(json.dumps(cache), encoding="utf-8")


# --- แคชผูกกับจังหวัด/อำเภอ -------------------------------------------------------------

def test_new_cache_entries_record_province_and_district(cache_path, monkeypatch):
    monkeypatch.setattr(hdc, "_post", serve([row()]))
    assert hdc.fetch_table("s_dm_control", 2569, patient=True).error is None
    assert json.loads(cache_path.read_text(encoding="utf-8"))["s_dm_control|2569"]["area"] == "30/3025"


def test_get_ignores_cache_of_another_district(cache_path):
    put(cache_path, area="30/3025")
    assert hdc.get("s_dm_control", 2569).totals["result"] == 40.0
    hdc.PROVINCE, hdc.DISTRICT = "51", "5104"             # แก้ .env ทีหลังติดตั้ง (fixture คืนค่าเอง)
    r = hdc.get("s_dm_control", 2569)
    assert r.error and r.totals == {}                     # ไม่แสดงตัวเลขของจังหวัดอื่นเป็นของ รพ. นี้


def test_get_fallback_year_also_ignores_other_district(cache_path):
    put(cache_path, key="s_dm_control|2568", area="30/3025")
    hdc.PROVINCE, hdc.DISTRICT = "51", "5104"
    assert hdc.get("s_dm_control", 2569).error


def test_cache_from_older_version_without_area_is_still_used(cache_path):
    put(cache_path, area=None)                            # แคชรุ่นก่อนมี area — ห้ามทิ้ง ไม่งั้นหน้า HDC ว่างจนกว่าจะดึงใหม่
    hdc.PROVINCE, hdc.DISTRICT = "51", "5104"
    assert hdc.get("s_dm_control", 2569).totals["result"] == 40.0


def test_fetch_table_refetches_instead_of_serving_other_district_cache(cache_path, monkeypatch):
    put(cache_path, area="30/3025", hours_old=1)          # ใหม่พอจะข้ามการดึงถ้าเป็นของอำเภอเดียวกัน
    hdc.PROVINCE, hdc.DISTRICT = "51", "5104"
    monkeypatch.setattr(hdc, "_post", serve([row(areacode="510401", result=7)]))
    r = hdc.fetch_table("s_dm_control", 2569, patient=True)
    assert r.error is None and r.totals["result"] == 7.0
    assert json.loads(cache_path.read_text(encoding="utf-8"))["s_dm_control|2569"]["area"] == "51/5104"


def test_other_district_cache_is_not_returned_when_fetch_fails(cache_path, monkeypatch):
    put(cache_path, area="30/3025")
    hdc.PROVINCE, hdc.DISTRICT = "51", "5104"
    monkeypatch.setattr(hdc, "_post", lambda *a, **k: (_ for _ in ()).throw(urllib.error.URLError("unreachable")))
    r = hdc.fetch_table("s_dm_control", 2569, patient=True)
    assert r.error and r.totals == {}


def test_sync_does_not_treat_other_district_cache_as_fresh(cache_path, monkeypatch):
    put(cache_path, area="30/3025", hours_old=1)
    hdc.PROVINCE, hdc.DISTRICT = "51", "5104"
    monkeypatch.setattr(hdc, "_post", serve([row(areacode="510401")]))
    out = hdc.sync(2569, tables=["s_dm_control"])
    assert out["ok"] == ["s_dm_control"] and out["fresh"] == []


# --- สาเหตุที่ดึงไม่ได้ ---------------------------------------------------------------------

def test_failure_cause_is_recorded_and_logged(cache_path, monkeypatch, caplog):
    monkeypatch.setattr(hdc, "_post", lambda *a, **k: (_ for _ in ()).throw(urllib.error.URLError("[Errno 101] Network is unreachable")))
    with caplog.at_level(logging.WARNING, logger="ncd.hdc"):
        r = hdc.fetch_table("s_dm_control", 2569, patient=True)
    assert r.error and "URLError" in r.error                  # หน้าเว็บเห็นเฉพาะชนิดข้อผิดพลาด
    assert "Network is unreachable" in hdc.LAST_ERROR["s_dm_control|2569"]
    assert any("Network is unreachable" in m and "s_dm_control" in m for m in caplog.messages)


def test_cache_write_permission_error_is_reported_not_swallowed(cache_path, monkeypatch, caplog):
    monkeypatch.setattr(hdc, "_post", serve([row()]))
    monkeypatch.setattr(hdc, "_save", lambda c: (_ for _ in ()).throw(PermissionError(13, "Permission denied", "/opt/app/data/x.tmp")))
    with caplog.at_level(logging.WARNING, logger="ncd.hdc"):
        out = hdc.sync(2569, tables=["s_dm_control"])
    assert out["failed"] == ["s_dm_control"] and out["ok"] == []        # ไม่บันทึกลงแคช = ไม่นับว่าดึงสำเร็จ
    assert "Permission denied" in hdc.LAST_ERROR["s_dm_control|2569"]
    assert any("PermissionError" in m for m in caplog.messages)
    assert hdc.get("s_dm_control", 2569).error                          # หน้าเว็บยังว่าง — แต่ตอนนี้รู้สาเหตุจาก journal และ /check


def test_no_rows_for_district_is_recorded(cache_path, monkeypatch):
    monkeypatch.setattr(hdc, "_post", serve([row(areacode="999901")]))      # มีแถวแต่ไม่ใช่อำเภอที่ตั้ง
    assert hdc.fetch_table("s_dm_control", 2569, patient=True).error
    assert "3025" in hdc.LAST_ERROR["s_dm_control|2569"]


def test_success_clears_last_error_and_throttle_message_does_not_overwrite(cache_path, monkeypatch):
    key = "s_dm_control|2569"
    monkeypatch.setattr(hdc, "_post", lambda *a, **k: (_ for _ in ()).throw(urllib.error.URLError("boom")))
    hdc.fetch_table("s_dm_control", 2569, patient=True)
    assert "boom" in hdc.LAST_ERROR[key]
    hdc.fetch_table("s_dm_control", 2569)                    # โหมดเปิดหน้าเว็บ: ถูกพักการลอง ไม่ควรทับสาเหตุจริง
    assert "boom" in hdc.LAST_ERROR[key]
    hdc._FAILED.clear()
    monkeypatch.setattr(hdc, "_post", serve([row()]))
    hdc.fetch_table("s_dm_control", 2569, patient=True)
    assert key not in hdc.LAST_ERROR


# --- probe_area (ใช้ใน setup_check) ----------------------------------------------------------

def test_probe_area_counts_district_rows_and_lists_districts(cache_path, monkeypatch):
    rows = [row("302501"), row("302502"), row("301001"), row("301002"), row("301003")]
    monkeypatch.setattr(hdc, "_post", serve(rows))
    r = real_probe_area("s_ht_screen_risk", 2569)
    assert r["district_rows"] == 2 and r["page_rows"] == 5 and r["total"] == 5
    assert r["districts"][0] == ("3010", 3) and ("3025", 2) in r["districts"]


def test_probe_area_raises_the_real_network_error(cache_path, monkeypatch):
    monkeypatch.setattr(hdc, "_post", lambda *a, **k: (_ for _ in ()).throw(urllib.error.URLError("no route")))
    with pytest.raises(urllib.error.URLError):
        real_probe_area("s_ht_screen_risk", 2569)


def test_probe_area_rejects_malformed_response(cache_path, monkeypatch):
    monkeypatch.setattr(hdc, "_post", lambda *a, **k: {"unexpected": True})
    with pytest.raises(ValueError):
        real_probe_area("s_ht_screen_risk", 2569)
