import time

import pytest

from core.data_manager import DataManager
from core.do_self import DoSelf
from core.exceptions import DataSaveError
from core.shop import Shop
from core.timers import activity_left, begin_activity, settle, use_effect
from core.utils import check_cooldown, format_length


@pytest.fixture
def clock(monkeypatch):
    current = [1700000000.0]
    monkeypatch.setattr(time, "time", lambda: current[0])
    return current


@pytest.fixture
def db(tmp_path, clock):
    data = DataManager(tmp_path / "new" / "user.yaml", trans_time=30)
    assert data.load_all_data() == {"users": {}, "groups": {}}
    data.create_user("g", "u", "测试")
    return data


def start(db, kind="work", hours=2):
    user = db.get_user_data("u")
    begin_activity(
        user, kind, hours, {"coins_per_hour": 30}, time.time(), "origin", "g"
    )
    db.save_user_data("u", user)
    return user


@pytest.mark.parametrize(
    ("delta", "expected"),
    [
        (0, (True, "0秒")),
        (0.01, (False, "1秒")),
        (59.1, (False, "01分00秒")),
        (3599.9, (False, "1小时00分00秒")),
        (90000, (False, "25小时00分00秒")),
    ],
)
def test_countdown(clock, delta, expected):
    assert check_cooldown(time.time() - 90000 + delta, 90000) == expected
    assert check_cooldown(time.time() + 100, 10) == (False, "10秒")
    assert check_cooldown(0, 100) == (True, "0秒")


@pytest.mark.parametrize("duration", [[2], [7200], [7200, 60]])
def test_legacy_paid_once(db, clock, duration):
    user = db.get_user_data("u")
    user["coins"] = 60
    user["time_recording"]["start_work"] = [time.time(), *duration]
    db.save_user_data("u", user)
    clock[0] += 3
    assert activity_left(db.resume_users()["u"], "work", time.time()) == 7197
    clock[0] += 7197
    user = db.get_user_data("u")
    assert user["coins"] == 60
    assert user["time_recording"]["start_work"] == [0, 0]


def test_no_advance_and_offline_settlement(db, clock):
    start(db)
    clock[0] += 7199.99
    assert db.get_user_data("u")["coins"] == 0
    clock[0] += 0.01
    restarted = DataManager(db.file_path)
    assert restarted.resume_users()["u"]["coins"] == 60
    assert restarted.resume_users()["u"]["coins"] == 60
    assert not restarted.get_user_data("u")["timers"]


@pytest.mark.parametrize(
    ("elapsed", "expected"), [(0, 0), (119.9, 0), (120, 1), (1800, 15), (9000, 60)]
)
def test_stop(db, clock, elapsed, expected):
    user = start(db)
    assert settle(user, "work", time.time() + elapsed) == expected
    assert settle(user, "work", time.time() + elapsed) == 0
    assert user["coins"] == expected


def test_exercise_snapshot(db, clock):
    user = db.get_user_data("u")
    user["items_num"]["性转针筒"] = 1
    assert use_effect(user, "trans", time.time(), "origin", "g", 30)[0]
    user["items"]["jump_egg"] = True
    db.save_user_data("u", user)
    assert not start(db, "exercise")["items"]["jump_egg"]
    clock[0] += 30
    assert not db.get_user_data("u")["items"]["transfer"]
    clock[0] += 7170
    result = db.get_user_data("u")
    assert result["hardness"] == user["hardness"]
    assert result["sensitivity"] == 12


def test_cross_group_rank(db, clock):
    db.add_in_group("u", "another")
    user = start(db, "exercise")
    clock[0] += 7200
    db.resume_users()
    score = round(user["length"] * 0.3 + (user["hardness"] + 6) * 0.7, 2)
    for group in ("g", "another"):
        assert db.get_group_rank_all(group)["u"][1] == score


@pytest.mark.parametrize(
    ("kind", "item", "duration"),
    [
        ("20off", "商店8折优惠券", 300),
        ("elf", "春风精灵", 3600),
    ],
)
def test_duplicate_and_expiry(db, clock, kind, item, duration):
    user = db.get_user_data("u")
    user["items_num"][item] = 2
    assert use_effect(user, kind, time.time(), "origin", "g", 30)[0]
    assert not use_effect(user, kind, time.time(), "origin", "g", 30)[0]
    assert user["items_num"][item] == 1
    db.save_user_data("u", user)
    clock[0] += duration
    assert kind not in db.get_user_data("u")["timers"]


def test_drone_expiry(db, clock):
    db.create_user("g", "v", "owner")
    db.set_value("v", ["items_num", "牛牛寄生虫"], 3)
    db.set_value("u", ["items_num", "杀虫剂"], 2)
    db.add_drone("v", "u", 2)
    clock[0] += 300
    db.add_drone("v", "u", 1)
    Shop(db).use_insecticide("u", 1)
    assert len(db.get_user_data("u")["items"]["drone"]) == 2
    clock[0] += 86100
    assert db.get_user_data("u")["items"]["drone"] == ["v"]
    clock[0] += 300
    assert not db.get_user_data("u")["items"]["drone"]


def test_failed_save_keeps_original(db, monkeypatch):
    before = db.file_path.read_bytes()

    def fail(*args):
        raise OSError("write failed")

    monkeypatch.setattr("core.data_manager.os.replace", fail)
    with pytest.raises(DataSaveError):
        start(db)
    assert db.file_path.read_bytes() == before


@pytest.mark.parametrize(
    ("length", "expected"),
    [
        (99, "99cm"),
        (1000, "10.0m"),
        (1100, "11.0m"),
        (99999, "999.99m"),
        (100000, "1.0km"),
    ],
)
def test_issue4_units(length, expected):
    assert format_length(length) == expected


def test_issue4_current_value(db, monkeypatch):
    db.set_value("u", ["length"], 1099)
    db.set_value("u", ["items", "viagra"], 1)
    monkeypatch.setattr("core.do_self.random_normal_distribution_int", lambda *args: 1)
    result = DoSelf(db).do_self_niu("g", "u")
    assert "当前长度：11.0m" in result
    assert db.get_user_data("u")["length"] == 1100


def test_issue4_decrease_at_floor(db, monkeypatch):
    db.set_value("u", ["length"], 2)
    monkeypatch.setattr(
        "core.do_self.random.choices", lambda *args, **kwargs: ["减少长度硬度不变"]
    )
    monkeypatch.setattr("core.do_self.random_normal_distribution_int", lambda *args: 9)
    output = DoSelf(db).do_self_niu("g", "u")
    assert "减少了1cm，当前长度：1cm" in output


def test_old_drone_and_cycle(db, clock):
    db.create_user("g", "v", "owner")
    db.set_value("u", ["items", "drone"], ["v"])
    db.set_value("v", ["items", "drone"], ["u"])
    before = sum(user["length"] for user in db.get_all_user_data().values())
    assert db.add_length("g", "u", 5) == 3
    assert sum(user["length"] for user in db.get_all_user_data().values()) == before + 5
    db.resume_users()
    clock[0] += 86400
    assert not db.get_user_data("u")["items"]["drone"]


def test_boost_no_double_cost(db):
    db.set_value("u", ["items_num", "负重沙袋"], 2)
    shop = Shop(db)
    shop.use_sandbag("u")
    shop.use_sandbag("u")
    assert db.get_user_data("u")["items_num"]["负重沙袋"] == 1
    assert start(db, "exercise")["timers"]["exercise"]["amount"] == 12


@pytest.mark.parametrize("discounted", [False, True])
def test_catalog_prices_match_purchase(db, discounted):
    shop = Shop(db)
    prices = [
        80,
        150,
        150,
        100,
        200,
        400,
        100,
        100,
        100,
        100,
        500,
        500,
        50,
        150,
        200,
        50,
        100,
        40,
    ]
    assert len(shop.items) == len(prices)
    user = db.get_user_data("u")
    user["coins"] = 30000
    if discounted:
        user["items_num"]["商店8折优惠券"] = 1
        assert use_effect(user, "20off", time.time(), "origin", "g", 30)[0]
    db.save_user_data("u", user)
    for item_id, original in enumerate(prices, 1):
        name = shop.items[item_id]["name"]
        price = original * 4 // 5 if discounted else original
        for count in (1, 3):
            before = db.get_user_data("u")
            shop.purchase("u", item_id, count)
            after = db.get_user_data("u")
            assert before["coins"] - after["coins"] == price * count
            assert after["items_num"][name] - before["items_num"][name] == count
