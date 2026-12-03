"""HDC: เมื่อโดนจำกัดความถี่ (429) ต้องรอตาม Retry-After ที่ต้นทางส่งมา และหยุดรอบ sync แทนการไล่ดึงทุกตารางต่อ

เหตุการณ์จริง (3 ธ.ค. 2569): เซิร์ฟเวอร์ รพ.อื่นได้ 429 + retry-after: 48 แต่แอปรอแค่ 20 วินาทีแล้วลองซ้ำ
และรอบ sync ยังไล่ขอตารางถัดไปทั้งที่ IP กำลังถูกจำกัด → โดนจำกัดนานขึ้น แคชไม่เคยถูกเติม
"""
import io
import json
import urllib.error

import pytest

import hdc


@pytest.fixture
def cache_path(tmp_path, monkeypatch):
    p = tmp_path / "hdc_cache.json"
    monkeypatch.setattr(hdc, "CACHE_PATH", str(p))
    monkeypatch.setattr(hdc, "PROVINCE", "30")
    monkeypatch.setattr(hdc, "DISTRICT", "3025")
    yield p


@pytest.fixture
def sleeps(monkeypatch):
    got = []
    monkeypatch.setattr(hdc.time, "sleep", lambda s: got.append(s))
    return got


def http_error(code, retry_after=None):
    headers = {"Retry-After": str(retry_after)} if retry_after is not None else {}
    return urllib.error.HTTPError(hdc.API, code, f"HTTP {code}", headers, io.BytesIO(b"{}"))


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def script_urlopen(monkeypatch, outcomes):
    """urlopen ตอบตามลำดับใน outcomes: exception = ยกขึ้น · อย่างอื่น = JSON ที่ตอบสำเร็จ"""
    calls = []
    seq = list(outcomes)

    def fake(req, timeout=None):
        calls.append(req)
        o = seq.pop(0)
        if isinstance(o, BaseException):
            raise o
        return FakeResponse(json.dumps(o).encode())
    monkeypatch.setattr(hdc.urllib.request, "urlopen", fake)
    return calls


def district_row():
    return {"hospcode": "07001", "areacode": "302501", "target": 60, "result": 20, "date_com": "202611120300",
            "age_group": None, "groupcode": None, "groupname": None, "yymm": None}


# --- _post: เคารพ Retry-After -------------------------------------------------------------

def test_post_waits_for_retry_after_instead_of_fixed_20_seconds(monkeypatch, sleeps):
    script_urlopen(monkeypatch, [http_error(429, 48), {"ok": 1}])
    assert hdc._post({"tableName": "t"}) == {"ok": 1}
    assert max(sleeps) >= 48            # รอไม่น้อยกว่าที่ต้นทางบอก
    assert 20 not in sleeps             # ไม่ใช่ค่าตายตัวเดิม


def test_post_without_retry_after_keeps_the_old_backoff(monkeypatch, sleeps):
    script_urlopen(monkeypatch, [http_error(429), {"ok": 1}])
    hdc._post({"tableName": "t"})
    assert 20 in sleeps


def test_post_clamps_absurd_retry_after(monkeypatch, sleeps):
    script_urlopen(monkeypatch, [http_error(429, 86400), {"ok": 1}])
    hdc._post({"tableName": "t"})
    assert max(sleeps) <= hdc.MAX_RETRY_AFTER + 5


def test_post_ignores_unparseable_retry_after(monkeypatch, sleeps):
    script_urlopen(monkeypatch, [http_error(429, "Wed, 21 Oct 2026 07:28:00 GMT"), {"ok": 1}])
    hdc._post({"tableName": "t"})
    assert 20 in sleeps


def test_post_does_not_sleep_after_the_last_failed_attempt(monkeypatch, sleeps):
    script_urlopen(monkeypatch, [http_error(500), http_error(500)])
    with pytest.raises(urllib.error.HTTPError):
        hdc._post({"tableName": "t"}, tries=2)
    assert 6 not in sleeps              # 3*(k+1) ของรอบสุดท้ายที่ไม่มีรอบต่อไป


def test_post_still_raises_the_real_http_error(monkeypatch, sleeps):
    script_urlopen(monkeypatch, [http_error(429, 5)] * 2)
    with pytest.raises(urllib.error.HTTPError) as ei:
        hdc._post({"tableName": "t"}, tries=2)
    assert ei.value.code == 429         # setup_check แยก 404/429 จาก exception ชนิดนี้


# --- sync: โดน 429 หยุดรอบ -------------------------------------------------------------------

def counting_post(monkeypatch, fail_with):
    asked = []

    def post(body, tries=5, **kw):
        asked.append(body["tableName"])
        if fail_with is not None and len(asked) == 1:
            raise fail_with
        return {"data": [district_row()], "total": 1}
    monkeypatch.setattr(hdc, "_post", post)
    return asked


def test_sync_stops_the_round_after_a_429(cache_path, sleeps, monkeypatch):
    asked = counting_post(monkeypatch, http_error(429, 48))
    out = hdc.sync(2570, tables=["s_a", "s_b", "s_c"])
    assert asked == ["s_a"]             # ไม่ขอตารางถัดไปทั้งที่โดนจำกัดอยู่
    assert out["failed"] == ["s_a"] and out["waiting"] == ["s_b", "s_c"]


def test_the_cooldown_also_covers_the_next_sync_call(cache_path, sleeps, monkeypatch):
    asked = counting_post(monkeypatch, http_error(429, 48))
    hdc.sync(2570, tables=["s_a", "s_b"])
    out = hdc.sync(2569, tables=["s_a", "s_b"])      # ปีงบถัดไปในรอบเดียวกัน (pages.sync_hdc วนปีละครั้ง)
    assert asked == ["s_a"] and out["waiting"] == ["s_a", "s_b"]


def test_sync_resumes_once_the_cooldown_is_over(cache_path, sleeps, monkeypatch):
    asked = counting_post(monkeypatch, http_error(429, 48))
    hdc.sync(2570, tables=["s_a", "s_b"])
    monkeypatch.setattr(hdc, "_cooldown_until", 0.0)
    out = hdc.sync(2570, tables=["s_a", "s_b"])
    assert asked == ["s_a", "s_b"]      # s_a ถูกพักด้วย _FAILED ตามเดิม · s_b ถึงคิวแล้ว
    assert out["ok"] == ["s_b"] and out["waiting"] == ["s_a"]


def test_other_errors_do_not_stop_the_round(cache_path, sleeps, monkeypatch):
    asked = counting_post(monkeypatch, http_error(404))
    out = hdc.sync(2570, tables=["s_a", "s_b"])
    assert asked == ["s_a", "s_b"]      # 404/เครือข่ายล้ม ไม่ใช่การจำกัดความถี่ — ตารางอื่นยังลองต่อ
    assert out["failed"] == ["s_a"] and out["ok"] == ["s_b"]


def test_the_429_cause_is_still_recorded_for_the_check_page(cache_path, sleeps, monkeypatch):
    counting_post(monkeypatch, http_error(429, 48))
    hdc.sync(2570, tables=["s_a"])
    assert "429" in hdc.LAST_ERROR["s_a|2570"]
