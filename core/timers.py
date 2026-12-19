"""计时状态保存在用户存档中，后台任务只负责唤醒和通知。"""

from .utils import remaining_seconds

HOUR = 3600
DISCOUNT_SECONDS = 300
ACTIVITIES = {"work": "打工", "exercise": "锻炼"}
LABELS = {"coins": "金币", "hardness": "硬度", "sensitivity": "敏感度"}
FLAGS = {"trans": "transfer", "20off": "20off"}


def activity_left(user, kind, now):
    record = user["time_recording"]["start_" + kind]
    return remaining_seconds(record[0], record[1], now)


def begin_activity(user, kind, hours, config, now, origin, group):
    items = user["items"]
    if kind == "work":
        field = "coins"
        rate = max(0, config["coins_per_hour"]) * (2 if items["transfer"] else 1)
    else:
        field, boost = (
            ("sensitivity", "jump_egg")
            if items["transfer"]
            else ("hardness", "sandbag")
        )
        rate = 6 if items[boost] else 3
        items[boost] = False

    # 锁定开始时的奖励类型和倍率，性转到期、重载配置不影响本次收益。
    user["time_recording"]["start_" + kind] = [now, hours * HOUR]
    timer = {"origin": origin, "group": group, "field": field, "amount": rate * hours}
    user.setdefault("timers", {})[kind] = timer
    return timer


def settle(user, kind, now):
    """与调用方的一次存档写入一起提交；旧版两/三元记录已预付。"""
    key = "start_" + kind
    start, duration = user["time_recording"][key][:2]
    timer = user.get("timers", {}).pop(kind, None)
    user["time_recording"][key] = [0, 0]
    if not timer or duration <= 0:
        return 0
    elapsed = duration if now >= start + duration else max(0, int(now - start))
    amount = timer["amount"] * elapsed // duration
    user[timer["field"]] += amount
    return amount


def period(user, kind, trans_time):
    record = user["time_recording"]["start_" + kind]
    if kind in ACTIVITIES:
        return record[:2]
    return record, {"trans": trans_time, "20off": DISCOUNT_SECONDS, "elf": HOUR}[kind]


def expire(user, now, trans_time):
    changed = False
    records = user["time_recording"]
    for kind in ACTIVITIES:
        if records["start_" + kind] != [0, 0] and not activity_left(user, kind, now):
            settle(user, kind, now)
            changed = True
    for kind in ("trans", "20off", "elf"):
        start, duration = period(user, kind, trans_time)
        flag = FLAGS.get(kind)
        active = not flag or user["items"][flag]
        if active and remaining_seconds(start, duration, now):
            continue
        if start or (flag and active) or kind in user.get("timers", {}):
            if flag:
                user["items"][flag] = False
            records["start_" + kind] = 0
            user.get("timers", {}).pop(kind, None)
            changed = True
    return changed


def use_effect(user, kind, now, origin, group, trans_time):
    """成功时由调用方统一保存道具扣减、计时起点与通知地址。"""
    name = {"trans": "性转针筒", "20off": "商店8折优惠券", "elf": "春风精灵"}[kind]
    items = user["items"]
    key = "start_" + kind
    records = user["time_recording"]
    if kind == "trans":
        if trans_time <= 0:
            return False, "性转持续时间需大于 0 秒，请检查插件配置"
        if any(activity_left(user, k, now) for k in ACTIVITIES):
            return False, "打工或锻炼期间不能使用性转针筒"
    elif remaining_seconds(*period(user, kind, trans_time), now):
        return False, f"{name}仍在生效，无需重复使用"
    if user["items_num"][name] < 1:
        return False, f"你没有{name}，请在牛牛商城购买"

    user["items_num"][name] -= 1
    timers = user.setdefault("timers", {})
    if kind == "trans" and items["transfer"]:
        items["transfer"] = False
        records[key] = 0
        timers.pop(kind, None)
        return True, "已提前结束性转，牛牛回归"
    if kind in FLAGS:
        items[FLAGS[kind]] = True
    records[key] = now
    timers[kind] = {"origin": origin, "group": group}
    return True, {
        "trans": f"性转成功，持续{trans_time}秒",
        "20off": "接下来五分钟商店全部商品八折",
        "elf": "接下来一小时由春风精灵照顾",
    }[kind]
