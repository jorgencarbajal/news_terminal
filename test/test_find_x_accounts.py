"""Tests for scripts/find_x_accounts.py; no token or network needed."""
import importlib.util
import json

from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location("find_x_accounts", Path(__file__).parent.parent / "scripts" / "find_x_accounts.py")
fx = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fx)


def user(id, following=100, followers=10):
    return {"id": str(id), "username": f"u{id}", "name": f"U {id}", "description": "", "created_at": "2020-01-01T00:00:00.000Z",
            "public_metrics": {"following_count": following, "followers_count": followers, "post_count": 100}}


class Answer:
    status_code = 200
    headers = {}

    def __init__(self, body):
        self.content = json.dumps(body).encode()


def test_two_page_list_is_saved_once(tmp_path, monkeypatch):
    monkeypatch.setattr(fx, "API_DIR", tmp_path)
    calls = []

    def fake_get(url, params, **kwargs):
        calls.append(params)
        if "pagination_token" in params:
            return Answer({"data": [user(3)], "meta": {"result_count": 1}})
        return Answer({"data": [user(1), user(2)], "meta": {"next_token": "page2"}})

    monkeypatch.setattr(fx.requests, "get", fake_get)
    for _ in range(2):
        fx.fetch_following("AdamMancini4", user(9, following=3))
    assert [c.get("pagination_token") for c in calls] == [None, "page2"]
    assert [u["id"] for p in fx.pages("AdamMancini4") for u in p["data"]] == ["1", "2", "3"]
    assert fx.spent() == pytest.approx(0.03)


def test_cost_limit_stops_before_asking(tmp_path, monkeypatch):
    monkeypatch.setattr(fx, "API_DIR", tmp_path)
    monkeypatch.setattr(fx, "MAX_COST_USD", 1)
    monkeypatch.setattr(fx.requests, "get", lambda *a, **k: pytest.fail("asked the API"))
    with pytest.raises(SystemExit):
        fx.get("/users/1/following", {}, 101)


def test_pick_covers_areas_first():
    sizes = {"AdamMancini4": 100, "spotgamma": 200, "NickTimiraos": 300, "JavierBlas": 900}
    users = {h.lower(): user(i, following=n) for i, (h, n) in enumerate(sizes.items())}
    assert fx.pick(users, 13.5) == ["AdamMancini4", "NickTimiraos", "JavierBlas"]


def test_score_main_specialist_and_dropped():
    filler = [user(i) for i in range(1000, 1097)]
    lists = {
        "AdamMancini4": [user(1), user(2), user(4)] + filler,   # trading
        "spotgamma": [user(1), user(2)],                        # trading
        "JavierBlas": [user(1), user(3)],                       # energy
        "NickTimiraos": [user(3)],                              # macro
    }
    rows = {r["handle"]: r for r in fx.score(lists)}
    assert set(rows) == {"u1", "u2", "u3"}   # u4 has only one follower
    assert rows["u3"]["list"] == "main"      # two followers from different areas
    assert (rows["u1"]["list"], rows["u1"]["area_count"], rows["u1"]["overlap_count"]) == ("main", 2, 3)
    assert (rows["u2"]["list"], rows["u2"]["area_count"]) == ("specialist", 1)
    assert rows["u2"]["score"] == round(1 + fx.sqrt(50), 2)
