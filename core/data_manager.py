import os
import tempfile
import time
from collections import OrderedDict
from pathlib import Path
from typing import Any

import yaml

from .exceptions import DataLoadError, DataSaveError
from .timers import HOUR, expire
from .utils import random_normal_distribution_int

Loader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
Dumper = getattr(yaml, "CSafeDumper", yaml.SafeDumper)


class DataManager:
    def __init__(self, file_path='data/douniuniu_plugin/user.yaml', trans_time=86400):
        self.trans_time = trans_time
        self.file_path = Path(file_path)
        self.default_yaml = {
            "groups": {},
            "users": {}
        }
        self._ensure_file_exists()
        self.min_length = 1
        self.max_length = 10
        self.min_hardness = 1
        self.max_hardness = 10

    def _ensure_file_exists(self):
        """确保必要文件存在"""
        if not self.file_path.exists():
            self.file_path.parent.mkdir(parents=True, exist_ok=True)
            self.save_all_data(self.default_yaml)

    def load_all_data(self) -> dict[str, Any]:
        try:
            with self.file_path.open(encoding="utf-8") as f:
                data = yaml.load(f, Loader=Loader) or {}
            for key in ("groups", "users"):
                if not isinstance(data.setdefault(key, {}), dict):
                    raise TypeError(f"{key} 必须为映射")
            return data
        except Exception as e:
            raise DataLoadError(str(self.file_path), str(e)) from e

    def save_all_data(self, data: dict[str, Any]):
        """同目录原子替换，避免写入中断造成存档损坏或重复结算。"""
        tmp = None
        try:
            with tempfile.NamedTemporaryFile("w", dir=self.file_path.parent,
                                             encoding="utf-8", delete=False) as f:
                tmp = Path(f.name)
                yaml.dump(data, f, Dumper=Dumper, allow_unicode=True)
            os.replace(tmp, self.file_path)
        except Exception as e:
            if tmp:
                tmp.unlink(missing_ok=True)
            raise DataSaveError(str(self.file_path), str(e)) from e

    def get_group_data(self, group_id: str) -> dict[str, Any]:
        """获取群数据（不存在时初始化）"""
        data = self.load_all_data()
        group_id = str(group_id)

        if group_id not in data["groups"]:
            data["groups"][group_id] = {
                "plugin_enabled": False,
                "manager": [],
                "rank": {}
            }
            self.save_all_data(data)

        return data["groups"][group_id]

    def get_all_group_data(self) -> dict[str, Any]:
        data = self.load_all_data()
        return data["groups"]

    def get_all_user_data(self) -> dict[str, Any]:
        data = self.load_all_data()
        return data["users"]

    def save_all_group_data(self, data: dict[str, Any]):
        all_data = self.load_all_data()
        all_data["groups"] = data
        self.save_all_data(all_data)

    def save_all_user_data(self, data: dict[str, Any]):
        all_data = self.load_all_data()
        all_data["users"] = data
        self.save_all_data(all_data)

    def save_group_data(self, group_id: str, group_data: dict[str, Any]):
        data = self.load_all_data()
        data["groups"][str(group_id)] = group_data
        self.save_all_data(data)

    def get_group_rank_all(self, group_id: str) -> dict[str, Any]:
        """获取群排行榜数据，无排序"""
        group_data = self.get_group_data(group_id)
        return group_data['rank']

    def get_group_rank_n(self, group_id: str, n: int = 10) -> dict[str, Any]:
        """获取群前n名排行榜数据，有排序，默认前十名"""
        rank_data = self.get_group_data(group_id)['rank']
        sorted_items = sorted(rank_data.items(), key=lambda x: x[1][1], reverse=True)[:n]
        sorted_rank_data_n = OrderedDict(sorted_items)
        return sorted_rank_data_n

    def save_group_rank(self, group_id: str, rank_data: dict[str, Any]):
        group_data = self.get_group_data(group_id)
        group_data['rank'] = rank_data
        self.save_group_data(group_id, group_data)

    @staticmethod
    def _sync_rank(data, user_id, user):
        score = round(user["length"] * 0.3 + user["hardness"] * 0.7, 2)
        for group in user["in_group"]:
            entry = data["groups"].setdefault(str(group), {"plugin_enabled": False, "manager": [], "rank": {}})
            entry["rank"][str(user_id)] = [str(user["user_name"]), score]

    def add_in_group(self, user_id, group_id):
        """加入新群到user_data"""
        user_data = self.get_user_data(user_id)
        if group_id not in user_data['in_group']:
            user_data['in_group'].append(str(group_id))
        self.save_user_data(user_id, user_data)

    def get_user_data(self, user_id: str, *, now=None) -> dict[str, Any]:
        """获取用户数据（兼容补全老数据字段与过期状态重置）"""
        data = self.load_all_data()
        user_data = data["users"].get(str(user_id), {})
        
        if user_data and self._refresh(user_data, time.time() if now is None else now):
            self._sync_rank(data, user_id, user_data)
            self.save_all_data(data)
        return user_data

    def resume_users(self):
        """启动时一次读取并结清离线期间到期的任务。"""
        data = self.load_all_data()
        now = time.time()
        changed = False
        for uid, user in data["users"].items():
            if self._refresh(user, now):
                self._sync_rank(data, uid, user)
                changed = True
        if changed:
            self.save_all_data(data)
        return data["users"]

    def _refresh(self, user_data, now):
        changed = False
        default_items = {'viagra': 0, 'transfer': False, 'pills': False, 'drone': [], 'elf_reminder': True, '20off': False, 'sandbag': False, 'jump_egg': False}
        default_items_num = {'伟哥': 0, '迷幻菌子': 0, '春天的药': 0, '黑店壮丁手术体验卡': 0, '诊所壮丁手术体验卡': 0, '医院壮丁手术体验卡': 0, '六味地黄丸': 0, '负重沙袋': 0, '会跳的蛋': 0, '性转针筒': 0, '牛牛转换器': 0, '猫猫转换器': 0, '春风精灵': 0, '牛牛盲盒': 0, '牛牛寄生虫': 0, '改名卡': 0, '商店8折优惠券': 0, '杀虫剂': 0}
        default_time_rec = {'sign': 0, 'do_self': 0, 'do_other': 0, 'start_work': [0, 0], 'start_exercise': [0, 0], 'start_trans': 0, 'start_20off': 0, 'start_elf': 0}

        for key, val in default_items.items():
            if key not in user_data.setdefault('items', {}):
                user_data['items'][key] = val
                changed = True
        for key, val in default_items_num.items():
            if key not in user_data.setdefault('items_num', {}):
                user_data['items_num'][key] = val
                changed = True
        for key, val in default_time_rec.items():
            if key not in user_data.setdefault('time_recording', {}):
                user_data['time_recording'][key] = val
                changed = True

        # 早期 Fork 的打工时长按小时写入，后续版本按整小时的秒数写入。
        records = user_data["time_recording"]
        work = records["start_work"]
        if len(work) == 2 and 0 < work[1] < HOUR and "work" not in user_data.get("timers", {}):
            work[1] *= HOUR
            changed = True

        drones = user_data["items"]["drone"]
        if drones:
            # 老存档无投放日期，从升级起保留一个周期。
            starts = records.setdefault("drone_starts", [])
            if len(starts) < len(drones):
                starts.extend([now] * (len(drones) - len(starts)))
                changed = True
            active = [(uid, ts) for uid, ts in zip(drones, starts, strict=False) if now < ts + 24 * HOUR]
            if len(active) != len(drones):
                user_data["items"]["drone"] = [uid for uid, _ in active]
                records["drone_starts"] = [ts for _, ts in active]
                changed = True
        return expire(user_data, now, self.trans_time) or changed

    def save_user_data(self, user_id: str, user_data: dict[str, Any]):
        data = self.load_all_data()
        data["users"][str(user_id)] = user_data
        self._sync_rank(data, user_id, user_data)
        self.save_all_data(data)

    def create_user(self, group_id: str, user_id: str, user_name: str):
        min_length = self.min_length
        max_length = self.max_length
        min_hardness = self.min_hardness
        max_hardness = self.max_hardness
        init_length = random_normal_distribution_int(min_length, max_length + 1, 1)
        init_hardness = random_normal_distribution_int(min_hardness, max_hardness + 1, 1)

        if init_length / (max_length - min_length + 1) < 0.3:
            message = '😑 长度好短，牛牛从小就自卑\n'
        elif init_length / (max_length - min_length + 1) <= 0.6:
            message = '🤨 长度资质平平，牛牛达到了平均水平\n'
        else:
            message = '😍 长度超长！牛牛犹如天牛下凡\n'

        if init_hardness / (max_hardness - min_hardness + 1) < 0.3:
            message += '😑 硬度好软，牛牛从小体弱多病'
        elif init_hardness / (max_hardness - min_hardness + 1) <= 0.6:
            message += '🤨 硬度资质平平，牛牛能直立行走'
        else:
            message += '😍 硬度超硬！牛牛硬的像根钢管'

        init_user_data = {
            "niuniu_name": f'{user_name}的牛牛',
            "user_name": user_name,
            "length": init_length,
            "coins": 0,
            "hardness": init_hardness,
            "hole": 0,
            "sensitivity": 0,
            "win_count": 0,
            "current_win_count": 0,
            "in_group": [group_id],
            'items': {
                'viagra': 0, 'transfer': False, 'pills': False, 'drone': [], 
                'elf_reminder': True, '20off': False, 'sandbag': False, 'jump_egg': False,
            },
            'items_num':{
                '伟哥': 0, '迷幻菌子': 0, '春天的药': 0, '黑店壮丁手术体验卡': 0, 
                '诊所壮丁手术体验卡': 0, '医院壮丁手术体验卡': 0, '六味地黄丸': 0, 
                '负重沙袋': 0, '会跳的蛋': 0, '性转针筒': 0, '牛牛转换器': 0, 
                '猫猫转换器': 0, '春风精灵': 0, '牛牛盲盒': 0, '牛牛寄生虫': 0, 
                '改名卡': 0, '商店8折优惠券': 0, '杀虫剂': 0,
            },
            'time_recording': {
                'sign': 0, 'do_self': 0, 'do_other': 0, 'start_work': [0,0], 
                'start_exercise': [0,0], 'start_trans': 0, 'start_20off': 0, 'start_elf': 0,
            },
        }
        self.save_user_data(user_id, init_user_data)
        return message, init_length, init_hardness

    def delete_user(self, user_id: str):
        data = self.load_all_data()
        data["users"].pop(user_id, None)
        for group in data["groups"].values():
            group["rank"].pop(user_id, None)
        for user in data["users"].values():
            drones = user.get("items", {}).get("drone", [])
            starts = user.get("time_recording", {}).get("drone_starts", [])
            for i in reversed(range(len(drones))):
                if drones[i] == user_id:
                    drones.pop(i)
                    if i < len(starts):
                        starts.pop(i)
        self.save_all_data(data)

    def add_group_manager(self, group_id, user_id):
        group_data = self.get_group_data(group_id)
        if user_id not in group_data['manager']:
            group_data['manager'].append(user_id)
            self.save_group_data(group_id, group_data)

    def del_group_manager(self, group_id, user_id):
        group_data = self.get_group_data(group_id)
        if user_id in group_data['manager']:
            group_data['manager'].remove(user_id)
            self.save_group_data(group_id, group_data)

    def set_group_enabled(self, group_id, enabled: bool):
        group_data = self.get_group_data(group_id)
        plugin_enabled = group_data['plugin_enabled']
        if enabled != plugin_enabled:
            group_data['plugin_enabled'] = enabled
            self.save_group_data(group_id, group_data)

    def set_value(self, user_id, item_path: list, item_value: Any):
        user_data = self.get_user_data(user_id)
        if len(item_path) == 1:
            user_data[item_path[0]] = item_value
        elif len(item_path) == 2:
            user_data[item_path[0]][item_path[1]] = item_value
        self.save_user_data(user_id, user_data)

    def set_niuniu_name(self, user_id, niuniu_name: str) -> bool:
        user_data = self.get_user_data(user_id)
        if user_data['niuniu_name'] != str(niuniu_name):
            user_data['niuniu_name'] = str(niuniu_name)
            self.save_user_data(user_id, user_data)
            return True
        return False

    def add_length(self, group_id, user_id, length: int):
        user_data = self.get_user_data(user_id)
        # 只分配原始增量，不对被分走的部分递归寄生。
        data = self.load_all_data()
        drones = [owner for owner in user_data["items"]["drone"]
                  if owner in data["users"] and owner != user_id]
        share = length // (len(drones) + 1)
        for owner in drones:
            recipient = data["users"][owner]
            recipient["length"] += share
            self._sync_rank(data, owner, recipient)
        gained = length - share * len(drones)
        user_data["length"] += gained
        data["users"][user_id] = user_data
        self._sync_rank(data, user_id, user_data)
        self.save_all_data(data)
        return gained

    def del_length(self, user_id, length: int):
        user_data = self.get_user_data(user_id)
        previous = user_data['length']
        user_data['length'] = max(1, previous - length)
        self.save_user_data(user_id, user_data)
        return previous - user_data['length']

    def add_hole(self, user_id, deep: int):
        user_data = self.get_user_data(user_id)
        user_data['hole'] += deep
        self.save_user_data(user_id, user_data)

    def del_hole(self, user_id, deep: int):
        user_data = self.get_user_data(user_id)
        user_data['hole'] = max(0, user_data['hole'] - deep)
        self.save_user_data(user_id, user_data)

    def add_sensitivity(self, user_id, sensitivity: int):
        user_data = self.get_user_data(user_id)
        user_data['sensitivity'] += sensitivity
        self.save_user_data(user_id, user_data)

    def del_sensitivity(self, user_id, sensitivity: int):
        user_data = self.get_user_data(user_id)
        user_data['sensitivity'] = max(0, user_data['sensitivity'] - sensitivity)
        self.save_user_data(user_id, user_data)

    def add_hardness(self, user_id, hardness: int):
        user_data = self.get_user_data(user_id)
        user_data['hardness'] += hardness
        self.save_user_data(user_id, user_data)

    def del_hardness(self, user_id, hardness: int):
        user_data = self.get_user_data(user_id)
        user_data['hardness'] = max(1, user_data['hardness'] - hardness)
        self.save_user_data(user_id, user_data)

    def add_coins(self, user_id, coins: int):
        user_data = self.get_user_data(user_id)
        user_data['coins'] += coins
        self.save_user_data(user_id, user_data)

    def del_coins(self, user_id, coins: int):
        user_data = self.get_user_data(user_id)
        user_data['coins'] -= coins
        self.save_user_data(user_id, user_data)

    def reset_win_count(self, user_id):
        user_data = self.get_user_data(user_id)
        if user_data['current_win_count'] == 0:
            return False
        else:
            user_data['current_win_count'] = 0
            self.save_user_data(user_id, user_data)
            return True

    def update_win_count(self, user_id):
        user_data = self.get_user_data(user_id)
        user_data['current_win_count'] += 1
        self.save_user_data(user_id, user_data)
        if user_data['current_win_count'] > user_data['win_count']:
            user_data['win_count'] = user_data['current_win_count']
            self.save_user_data(user_id, user_data)
            return True
        return False

    def use_item(self, user_id, item_path: list, num: int = 1):
        user_data = self.get_user_data(user_id)
        if len(item_path) == 2:
            if user_data[item_path[0]][item_path[1]] >= num:
                user_data[item_path[0]][item_path[1]] -= num
                self.save_user_data(user_id, user_data)
                return True
            else:
                return False

    def add_drone(self, user1_id, user2_id, num) -> int:
        user1_data = self.get_user_data(user1_id)
        user2_data = self.get_user_data(user2_id)
        user2_data["items"]["drone"].extend([user1_id] * num)
        user2_data["time_recording"].setdefault("drone_starts", []).extend([time.time()] * num)
        user1_data["items_num"]["牛牛寄生虫"] -= num
        data = self.load_all_data()
        data["users"].update({user1_id: user1_data, user2_id: user2_data})
        self.save_all_data(data)
        return user2_data["items"]["drone"].count(user1_id)

    def remove_drone(self, user_id, num):
        user_data = self.get_user_data(user_id)
        del user_data["items"]["drone"][:num]
        del user_data["time_recording"]["drone_starts"][:num]
        user_data["items_num"]["杀虫剂"] -= num
        self.save_user_data(user_id, user_data)
