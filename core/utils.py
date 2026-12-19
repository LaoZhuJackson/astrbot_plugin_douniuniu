import math
import random
import time
from datetime import datetime


def random_normal_distribution_int(a, b, n=15):
    """
    在区间 [a, b) 内生成近似正态分布的随机整数。
    通过取 n 个均匀分布随机数的平均值实现中心极限定理。
    :param a: 最小值（包含）
    :param b: 最大值（不包含）
    :param n: 采样数量（值越大分布越集中）
    :return: 符合近似正态分布的整数
    """
    if a >= b:
        return b
    # 生成 n 个均匀分布的随机数并计算均值
    samples = [random.randint(a, b - 1) for _ in range(n)]
    mean = sum(samples) / n
    # 四舍五入返回整数
    return round(mean)


def format_length(length: str) -> str:
    """格式化长度输出"""
    try:
        length = int(length)
    except (TypeError, ValueError, OverflowError) as e:
        print(f"转换长度出错：{e}")
        return length
        
    if length < 100:
        # 100cm 以下显示厘米
        return f"{length}cm"
    elif length < 100000:
        # 100cm 到 99999cm 显示米 (除以100)
        # 例如 1000cm = 10.0m
        return f"{round(length / 100, 2)}m"
    else:
        # 100000cm 及以上显示千米 (除以100,000)
        # 例如 150000cm = 1.5km
        return f"{round(length / 100000, 2)}km"


def probabilistic_decision(probability: float) -> bool:
    """
    根据传入的概率返回 True 或 False。
    """
    if not 0.0 <= probability <= 1.0:
        raise ValueError("概率必须在 0.0 到 1.0 之间")
    return random.random() <= probability


def is_timestamp_today(timestamp: float) -> bool:
    """判断时间戳是否属于今天（本地时区）"""
    try:
        # 转换为本地时区日期
        dt = datetime.fromtimestamp(timestamp)
        today = datetime.now()
        # 比较年月日是否相同
        return (dt.year, dt.month, dt.day) == (today.year, today.month, today.day)
    except (TypeError, OverflowError, OSError):
        return False


def remaining_seconds(start_timestamp: float, cd: float, now: float) -> float:
    """零时间戳表示未启动；时钟回拨时最多显示一个完整周期。"""
    if start_timestamp <= 0 or cd <= 0:
        return 0
    return max(0, min(cd, start_timestamp + cd - now))


def check_cooldown(start_timestamp: float, cd: float, *, now=None) -> tuple[bool, str]:
    remaining = math.ceil(remaining_seconds(start_timestamp, cd, time.time() if now is None else now))
    if not remaining:
        return True, "0秒"
    if remaining < 60:
        text = f"{remaining}秒"
    elif remaining < 3600:
        mins, secs = divmod(remaining, 60)
        text = f"{mins:02d}分{secs:02d}秒"
    else:
        hours, remainder = divmod(remaining, 3600)
        mins, secs = divmod(remainder, 60)
        text = f"{hours}小时{mins:02d}分{secs:02d}秒"

    return False, text


def get_add_text(true_add, original_add, user_data) -> str:
    text = ''
    if true_add < original_add:
        # 修复逻辑：窃取的长度是 原始增加量 - 实际增加量
        stolen = original_add - true_add
        text += f"📏 {user_data['niuniu_name']}的长度在被寄生虫蚕食后增加了{true_add}cm，当前长度：{format_length(user_data['length'])}\n"
        text += f'🐛 寄生虫共分走了{stolen}cm，回馈到主人的牛牛中\n'
    else:
        text += f"📏 {user_data['niuniu_name']}的长度增加{true_add}cm，当前长度：{format_length(user_data['length'])}\n"
    return text
