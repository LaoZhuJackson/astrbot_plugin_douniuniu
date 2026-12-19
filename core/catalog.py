"""购买与离线生成商城价目表共用的商品目录。"""

VIAGRA_TIMES = 3

ITEMS = {
    1: {
        "name": "伟哥",
        "price": 80,
        "description": f"无视冷却，连续打胶或自摸 {VIAGRA_TIMES} 次",
    },
    2: {
        "name": "迷幻菌子",
        "price": 150,
        "description": "借用最多 5 名群友的打胶或自摸机会",
    },
    3: {
        "name": "春天的药",
        "price": 150,
        "description": "随机请最多 5 名群友为你锁牛牛或吸猫猫",
    },
    4: {
        "name": "黑店壮丁手术体验卡",
        "price": 100,
        "description": "30% 概率长度翻倍，否则减半",
    },
    5: {
        "name": "诊所壮丁手术体验卡",
        "price": 200,
        "description": "50% 概率长度翻倍，否则减半",
    },
    6: {
        "name": "医院壮丁手术体验卡",
        "price": 400,
        "description": "70% 概率长度翻倍，否则减半",
    },
    7: {"name": "六味地黄丸", "price": 100, "description": "下次主动发起决斗时必胜"},
    8: {"name": "负重沙袋", "price": 100, "description": "牛牛下次锻炼收益翻倍"},
    9: {"name": "会跳的蛋", "price": 100, "description": "猫猫下次锻炼收益翻倍"},
    10: {
        "name": "性转针筒",
        "price": 100,
        "description": "暂时变为猫猫，打工收入翻倍；再用可恢复",
    },
    11: {
        "name": "牛牛转换器",
        "price": 500,
        "description": "与评分相差不超过 20% 的玩家交换牛牛属性",
    },
    12: {
        "name": "猫猫转换器",
        "price": 500,
        "description": "与评分相差不超过 20% 的玩家交换猫猫属性",
    },
    13: {
        "name": "春风精灵",
        "price": 50,
        "description": "1 小时内自动打胶或自摸，间隔至少 60 秒",
    },
    14: {"name": "牛牛盲盒", "price": 150, "description": "随机获得一件商品或金币"},
    15: {
        "name": "牛牛寄生虫",
        "price": 200,
        "description": "在 24 小时内分得目标新增的部分长度",
    },
    16: {
        "name": "改名卡",
        "price": 50,
        "description": "使用 /牛牛取名 修改名字，最多 5 个字",
    },
    17: {
        "name": "商店8折优惠券",
        "price": 100,
        "description": "使用后 5 分钟内全场八折",
    },
    18: {"name": "杀虫剂", "price": 40, "description": "每份消灭一只牛牛寄生虫"},
}


def unit_price(item_id: int, discounted: bool) -> int:
    price = ITEMS[item_id]["price"]
    return price * 4 // 5 if discounted else price
