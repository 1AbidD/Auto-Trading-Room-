"""The 3D room is the front page; the old analysis desk stays reachable."""

import Dashboard


def test_room_is_the_front_page_and_the_old_desk_keeps_its_own_address(monkeypatch):
    monkeypatch.setattr(Dashboard, "_get_calendar_data_dict", lambda: {})
    web = Dashboard.app.test_client()
    for path in ("/", "/office"):
        assert 'id="officeCanvas"' in web.get(path).get_data(as_text=True)
    assert 'id="tab-backtest"' in web.get("/analisis").get_data(as_text=True)
