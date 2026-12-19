import time
from pathlib import Path

from astrbot.api import AstrBotConfig
from astrbot.api.event import AstrMessageEvent, filter
from astrbot.api.event.filter import EventMessageType
from astrbot.api.message_components import At
from astrbot.api.star import Context, Star, StarTools

from .core.battle import Battle
from .core.data_manager import DataManager
from .core.scheduler import TimerService
from .core.shop import Shop
from .core.timers import (
    ACTIVITIES,
    HOUR,
    LABELS,
    activity_left,
    begin_activity,
    settle,
    use_effect,
)
from .core.utils import (
    check_cooldown,
    format_length,
    is_timestamp_today,
    random_normal_distribution_int,
)


class DouNiuniuPlugin(Star):
    def __init__(self, context: Context, config: AstrBotConfig):
        super().__init__(context)
        self.config = config
        directory = StarTools.get_data_dir("douniuniu")
        path = directory / "user.yaml"
        legacy = directory.parents[1] / "douniuniu_plugin" / "user.yaml"
        if not path.exists() and legacy.is_file():
            path = legacy
        self.data_manager = DataManager(path, config["trans_time"])
        self.battles = Battle(self.data_manager)
        self.shop = Shop(self.data_manager)
        self.do_self = self.shop.do_self
        self.do_other = self.shop.do_other
        self.timers = TimerService(context, self.data_manager, self.do_self, config)

    async def initialize(self):
        self.timers.restore()

    def check_group_enable(self, group_id):
        return self.data_manager.get_group_data(group_id)["plugin_enabled"]

    def is_superuser(self, event):
        return event.is_admin() or event.get_sender_id() in map(str, self.config.get("superusers", []))

    def is_niuniu_admin(self, group_id, event):
        if self.is_superuser(event):
            return True
        managers = self.data_manager.get_group_data(group_id).get("manager", [])
        return event.get_sender_id() in map(str, managers)

    @filter.command("创建牛牛", alias={'创建'})
    @filter.event_message_type(EventMessageType.GROUP_MESSAGE)
    async def register_bull(self, event: AstrMessageEvent):
        """用于创建并初始化一个属于你的牛牛"""
        group_id = event.get_group_id()
        if not self.check_group_enable(group_id):
            yield event.plain_result("❌ 牛牛插件未启用")
            return

        user_id = event.get_sender_id()
        user_name = event.get_sender_name()

        user_data = self.data_manager.get_user_data(user_id)
        if user_data != {}:
            text = "⚠️ 你已经创建过牛牛啦！"
            yield event.plain_result(text)
            return

        message, init_length, init_hardness = self.data_manager.create_user(group_id, user_id, user_name)
        text = f"✌️ 你的牛牛长出来啦！\n📏 初始长度：{init_length}cm\n💪 硬度等级：{init_hardness}\n{message}"
        yield event.plain_result(text)

    @filter.command("强制创建牛牛", alias={'强制创建', '强制注册'})
    @filter.event_message_type(EventMessageType.GROUP_MESSAGE)
    async def force_register_bull(self, event: AstrMessageEvent):
        """强制为对方创建牛牛，仅管理员，需要@"""
        group_id = event.get_group_id()
        
        if not self.check_group_enable(group_id):
            yield event.plain_result("❌ 牛牛插件未启用")
            return
            
        if not self.is_niuniu_admin(group_id, event):
            yield event.plain_result("❌ 权限不足，需要牛牛管理员或超级用户权限")
            return

        for comp in event.message_obj.message:
            if isinstance(comp, At) and str(comp.qq) != event.get_self_id():
                target_id = str(comp.qq)
                user_name = comp.name or f"用户{target_id}"
                
                if not self.data_manager.get_user_data(target_id):
                    message, init_length, init_hardness = self.data_manager.create_user(group_id, target_id, user_name)
                    text = f"✌️ {user_name}的牛牛长出来啦！\n📏 初始长度：{init_length}cm\n💪 硬度等级：{init_hardness}\n{message}"
                    yield event.plain_result(text)
                    return
                else:
                    if target_id not in self.data_manager.get_group_rank_all(group_id):
                        yield event.plain_result('❌ 他的牛牛未加入本群，执行强制入群')
                        user_data = self.data_manager.get_user_data(target_id)
                        user_trans = user_data['items']['transfer']
                        name = '猫猫' if user_trans else '牛牛'
                        icon = '🐈️' if user_trans else '🐂'
                        self.data_manager.add_in_group(target_id, group_id)
                        if not user_trans:
                            yield event.plain_result(
                                f"{icon} 你拉着长度为{user_data['length']}cm，硬度为{user_data['hardness']}的{name}强制加入了本群")
                        else:
                            yield event.plain_result(
                                f"{icon} 你拉着深度为{user_data['hole']}cm，敏感度为{user_data['sensitivity']}的{name}强制加入了本群")
                        return
                    else:
                        yield event.plain_result("❌ 对方的牛牛已在本群")
                        return
        yield event.plain_result('❌ 需要@强制创建对象')

    @filter.command("牛牛进群", alias={'进群', '加入牛牛', '牛牛加入', '猫猫进群'})
    @filter.event_message_type(EventMessageType.GROUP_MESSAGE)
    async def enter_group(self, event: AstrMessageEvent):
        """将牛牛数据加入本群"""
        group_id = event.get_group_id()
        if not self.check_group_enable(group_id):
            yield event.plain_result("❌ 牛牛插件未启用")
            return

        user_id = event.get_sender_id()

        user_data = self.data_manager.get_user_data(user_id)
        if user_data == {}:
            yield event.plain_result("❌ 你的牛牛还没出生，输入“/创建牛牛”生成你的牛牛吧！")
            return
        else:
            local_rank = self.data_manager.get_group_rank_all(group_id)
            if user_id in local_rank:
                yield event.plain_result('👀 你的牛牛已在本群')
            else:
                user_trans = user_data['items']['transfer']
                name = '猫猫' if user_trans else '牛牛'
                icon = '🐈️' if user_trans else '🐂'
                self.data_manager.add_in_group(user_id, group_id)
                if not user_trans:
                    yield event.plain_result(
                        f"{icon} 你带着长度为{user_data['length']}cm，硬度为{user_data['hardness']}的{name}加入了本群")
                else:
                    yield event.plain_result(
                        f"{icon} 你带着深度为{user_data['hole']}cm，敏感度为{user_data['sensitivity']}的{name}加入了本群")

    @filter.command("牛牛排行", alias={'排行榜', '排行'})
    @filter.event_message_type(EventMessageType.GROUP_MESSAGE)
    async def show_rank(self, event: AstrMessageEvent, n: int = 10):
        """展示本群前n名的牛牛"""
        group_id = event.get_group_id()
        if not self.check_group_enable(group_id):
            yield event.plain_result("❌ 牛牛插件未启用")
            return

        rank = self.data_manager.get_group_rank_n(group_id, n)
        if rank == {}:
            yield event.plain_result('🤔 本群还没有人有牛牛')
        else:
            text = f"🏆 牛牛排行榜 TOP{n}：\n\n"
            for index, (key, value) in enumerate(rank.items()):
                user_data = self.data_manager.get_user_data(key)
                length_text = format_length(user_data['length'])
                if index == 0:
                    text += f"🥇 {value[0]}➜{length_text} 硬度{user_data['hardness']}级\n"
                elif index == 1:
                    text += f"🥈 {value[0]}➜{length_text} 硬度{user_data['hardness']}级\n"
                elif index == 2:
                    text += f"🥉 {value[0]}➜{length_text} 硬度{user_data['hardness']}级\n"
                else:
                    text += f"🏅 {value[0]}➜{length_text} 硬度{user_data['hardness']}级\n"
            yield event.plain_result(text)

    @filter.command("添加牛牛管理员", alias={'添加'})
    @filter.event_message_type(EventMessageType.GROUP_MESSAGE)
    async def add_manager(self, event: AstrMessageEvent, group_id: str, target_id: str = ""):
        """向指定群里添加指定管理员"""
        targets = [str(c.qq) for c in event.message_obj.message if isinstance(c, At) and str(c.qq) != event.get_self_id()]
        if targets:
            target_id = targets[0]
        if not group_id.isdecimal() or not target_id.isdecimal() or len(targets) > 1:
            yield event.plain_result("用法：/添加牛牛管理员 群号 管理员QQ（或@一人）")
            return
        if not self.is_superuser(event):
            yield event.plain_result("❌ 仅超级用户可变更牛牛管理员")
            return

        group_data = self.data_manager.get_group_data(group_id)
        if target_id in group_data['manager']:
            yield event.plain_result(f"❌ {target_id}已是目标群的牛牛管理员")
        else:
            self.data_manager.add_group_manager(group_id, target_id)
            yield event.plain_result(f"✅ {target_id}已被设为{group_id}的牛牛管理员")

    @filter.command("删除牛牛管理员", alias={'删除'})
    @filter.event_message_type(EventMessageType.GROUP_MESSAGE)
    async def del_manager(self, event: AstrMessageEvent, group_id: str, target_id: str = ""):
        """向指定群里删除指定管理员"""
        targets = [str(c.qq) for c in event.message_obj.message if isinstance(c, At) and str(c.qq) != event.get_self_id()]
        if targets:
            target_id = targets[0]
        if not group_id.isdecimal() or not target_id.isdecimal() or len(targets) > 1:
            yield event.plain_result("用法：/删除牛牛管理员 群号 管理员QQ（或@一人）")
            return
        if not self.is_superuser(event):
            yield event.plain_result("❌ 仅超级用户可变更牛牛管理员")
            return

        group_data = self.data_manager.get_group_data(group_id)
        if target_id not in group_data['manager']:
            yield event.plain_result(f"❌ {target_id}并不是目标群的牛牛管理员")
        else:
            self.data_manager.del_group_manager(group_id, target_id)
            yield event.plain_result(f"✅ 已清除{target_id}在{group_id}的牛牛管理员权限")

    @filter.command("牛牛帮助", alias={'帮助', '文档', '牛牛文档', '菜单', '牛牛菜单'})
    @filter.event_message_type(EventMessageType.GROUP_MESSAGE)
    async def show_help(self, event: AstrMessageEvent, mode: str = "文字"):
        """默认发送完整文字，避免长图在部分客户端被截断。"""
        image = Path(__file__).with_name("help.jpg")
        if mode in ("图片", "image") and image.is_file():
            yield event.image_result(str(image))
            yield event.plain_result("补充：/停止打工、/停止锻炼。完整命令见 /牛牛帮助 文字")
            return
        help_text = Path(__file__).with_name("help.md").read_text(encoding="utf-8")
        yield event.plain_result(help_text.replace("### ", "").replace("# ", "").replace("* ", "• ").strip())

    @filter.command("开启牛牛", alias={'开启', '启用', '牛牛开启', '启用牛牛', '牛牛启用', '启动'})
    @filter.event_message_type(EventMessageType.GROUP_MESSAGE)
    async def enable_niuniu(self, event: AstrMessageEvent):
        """开启本群牛牛功能"""
        group_id = event.get_group_id()
        
        if not self.is_niuniu_admin(group_id, event):
            yield event.plain_result("❌ 你不是本群的牛牛管理员，无法开启牛牛插件")
        else:
            self.data_manager.set_group_enabled(group_id, True)
            yield event.plain_result(
                "🔓️ 牛牛插件已开启\n\n🔗 本插件github链接：https://github.com/LaoZhuJackson/astrbot_plugin_douniuniu#\n🌟 欢迎来点星星，提需求和提交bug━(*｀∀´*)ノ亻!")

    @filter.command("关闭牛牛", alias={'关闭', '牛牛关闭'})
    @filter.event_message_type(EventMessageType.GROUP_MESSAGE)
    async def disable_niuniu(self, event: AstrMessageEvent):
        """关闭本群牛牛功能"""
        group_id = event.get_group_id()
        
        if not self.is_niuniu_admin(group_id, event):
            yield event.plain_result("❌ 你不是本群的牛牛管理员，无法关闭牛牛插件")
        else:
            self.data_manager.set_group_enabled(group_id, False)
            yield event.plain_result("🔒 牛牛插件已关闭")

    @filter.command("注销牛牛", alias={'注销'})
    @filter.event_message_type(EventMessageType.GROUP_MESSAGE)
    async def delete_niuniu(self, event: AstrMessageEvent, who: str = ""):
        """注销自己或其他用户的牛牛并清空对应排行榜"""
        user_id = event.get_sender_id()
        group_id = event.get_group_id()
        
        if not who:
            for comp in event.message_obj.message:
                if isinstance(comp, At) and str(comp.qq) != event.get_self_id():
                    target_id = str(comp.qq)
                    if not self.is_niuniu_admin(group_id, event):
                        yield event.plain_result("❌ 你不是本群的牛牛管理员，无法注销其他用户")
                        return
                    other_data = self.data_manager.get_user_data(target_id)
                    if not other_data:
                        yield event.plain_result('❌ 他的牛牛还没出生，需要对方输入“/创建牛牛”创建牛牛')
                        return
                    if target_id not in self.data_manager.get_group_rank_all(group_id):
                        yield event.plain_result('❌ 他的牛牛还没加入本群，需要对方输入“/牛牛进群”将牛牛加入本群')
                        return
                    self.data_manager.delete_user(target_id)
                    self.timers.cancel_user(target_id)
                    yield event.plain_result(f"✅ 注销用户 {other_data['user_name']} 成功\n")
                    return
            yield event.plain_result("❌ 注销他人牛牛需要管理员权限且@需要注销的人\n如果需要注销自己，输入“/注销 自己”")
        else:
            if who == "自己":
                sender_data = self.data_manager.get_user_data(user_id)
                if not sender_data:
                    yield event.plain_result('❌ 你的牛牛还没出生，输入“/创建牛牛”创建牛牛')
                    return
                self.data_manager.delete_user(user_id)
                self.timers.cancel_user(user_id)
                yield event.plain_result(f"✅ 注销用户 {sender_data['user_name']} 成功\n")
            else:
                yield event.plain_result("❌ 注销他人牛牛需要管理员权限且@需要注销的人\n如果需要注销自己，输入“/注销 自己”")

    @filter.command("牛牛决斗", alias={'比划比划', '🤺', '比划', '决斗', '击剑'})
    @filter.event_message_type(EventMessageType.GROUP_MESSAGE)
    async def battle(self, event: AstrMessageEvent):
        """与另外一个牛牛决斗"""
        group_id = event.get_group_id()
        if not self.check_group_enable(group_id):
            yield event.plain_result("❌ 牛牛插件未启用")
            return

        sender_id = event.get_sender_id()
        sender_data = self.data_manager.get_user_data(sender_id)
        if not sender_data:
            yield event.plain_result('❌ 你的牛牛还没出生，输入“/创建牛牛”创建牛牛')
            return
        if sender_id not in self.data_manager.get_group_rank_all(group_id):
            yield event.plain_result('❌ 你的牛牛还没加入本群，输入“/牛牛进群”将牛牛加入本群')
            return
        name = "猫猫" if self.data_manager.get_user_data(sender_id)['items']['transfer'] else "牛牛"
        if self.is_work(sender_id):
            yield event.plain_result(f'❌ 你的{name}还在卖力工作中')
            return
        if self.is_exercise(sender_id):
            yield event.plain_result(f'❌ 你的{name}还在努力锻炼中')
            return
            
        target_id = ''
        for comp in event.message_obj.message:
            if isinstance(comp, At) and str(comp.qq) != event.get_self_id():
                target_id = str(comp.qq)
                other_data = self.data_manager.get_user_data(target_id)
                if not other_data:
                    yield event.plain_result('❌ 他的牛牛还没出生，需要对方输入“/创建牛牛”创建牛牛')
                    return
                if target_id not in self.data_manager.get_group_rank_all(group_id):
                    yield event.plain_result('❌ 他的牛牛还没加入本群，需要对方输入“/牛牛进群”将牛牛加入本群')
                    return
                name = "猫猫" if self.data_manager.get_user_data(target_id)['items']['transfer'] else "牛牛"
                if self.is_work(target_id):
                    yield event.plain_result(f'❌ 他的{name}还在卖力工作中')
                    return
                if self.is_exercise(target_id):
                    yield event.plain_result(f'❌ 他的{name}还在努力锻炼中')
                    return
                    
        if not target_id:
            yield event.plain_result('❌ 需要@一个与你决斗的人')
            return
            
        sender_trans = sender_data['items']['transfer']
        other_trans = other_data['items']['transfer']
        if sender_id not in self.data_manager.get_group_rank_all(group_id):
            name = '猫猫' if sender_trans else '牛牛'
            icon = '🐈️' if sender_trans else '🐂'
            yield event.plain_result(f'{icon} 你的{name}不在本群，输入“/{name}进群”让{name}加入本群')
            return
        if target_id not in self.data_manager.get_group_rank_all(group_id):
            name = '猫猫' if other_trans else '牛牛'
            icon = '🐈️' if other_trans else '🐂'
            yield event.plain_result(f'{icon} 他的{name}不在本群，需要对方输入“/{name}进群”让他的{name}加入本群')
            return

        yield event.plain_result(self.battles.user1_vs_user2(group_id, sender_id, target_id))

    @filter.command("牛牛取名", alias={'取名', '改名', '名称', '牛牛改名'})
    @filter.event_message_type(EventMessageType.GROUP_MESSAGE)
    async def set_niuniu_name(self, event: AstrMessageEvent, name: str):
        """为牛牛取名"""
        group_id = event.get_group_id()
        if not self.check_group_enable(group_id):
            yield event.plain_result("❌ 牛牛插件未启用")
            return
        user_id = event.get_sender_id()
        user_data = self.data_manager.get_user_data(user_id)
        if not user_data:
            yield event.plain_result('❌ 你的牛牛还没出生，输入“/创建牛牛”创建牛牛')
            return
        yield event.plain_result(self.shop.use_rename_card(user_id, name, self.config))

    def get_info(self, user_id, user_name):
        """获取用户信息"""
        text = f'✨✨✨{user_name}的信息✨✨✨\n'

        user_data = self.data_manager.get_user_data(user_id)
        text += f"🐮 牛牛名称：{user_data['niuniu_name']}\n"
        niuniu_length_text = format_length(user_data['length'])
        text += f"📏 牛牛长度：{niuniu_length_text}\n"
        text += f"💪 牛牛硬度：{user_data['hardness']}级\n"
        drone = user_data['items']['drone']
        drone_text = str(drone) if len(drone) > 0 else '没有寄生虫，牛牛很健康'
        text += f"🐛 寄生虫：{drone_text}\n"
        text += f"💯 牛牛评分：{round(user_data['length'] * 0.3 + user_data['hardness'] * 0.7, 2)}\n"
        maomao_length_text = format_length(user_data['hole'])
        text += f"📏 猫猫深度：{maomao_length_text}\n"
        text += f"💦 猫猫敏感度：{user_data['sensitivity']}级\n"
        text += f"💯 猫猫评分：{user_data['hole'] * 0.3 + user_data['sensitivity'] * 0.7}\n"
        text += f"👛 持有金币：{user_data['coins']}\n"
        text += f"🥊 当前连胜：{user_data['current_win_count']}次\n"
        text += f"🗡️ 最高连胜：{user_data['win_count']}次\n"
        work_done, remain_work = check_cooldown(*user_data["time_recording"]["start_work"][:2])
        exercise_done, remain_exercise = check_cooldown(*user_data["time_recording"]["start_exercise"][:2])
        if work_done:
            remain_work = "未工作"
        if exercise_done:
            remain_exercise = "未锻炼"
        text += f"🥵 打工时长剩余：{remain_work}\n"
        text += f"🦶 锻炼时长剩余：{remain_exercise}\n"

        transfer_text = '是' if user_data['items']['transfer'] else '否'
        text += f"🔄 性转：{transfer_text}\n"
        sign_text = "是" if is_timestamp_today(user_data['time_recording']['sign']) else '否'
        text += f"📅 今日签到：{sign_text}\n"

        return text

    @filter.command("我的信息", alias={'信息', '我的牛牛', '牛牛信息'})
    @filter.event_message_type(EventMessageType.GROUP_MESSAGE)
    async def show_self_info(self, event: AstrMessageEvent):
        """展示自己的个人信息"""
        group_id = event.get_group_id()
        if not self.check_group_enable(group_id):
            yield event.plain_result("❌ 牛牛插件未启用")
            return

        user_id = event.get_sender_id()
        user_name = event.get_sender_name()
        if not self.data_manager.get_user_data(user_id):
            yield event.plain_result('❌ 你的牛牛还没出生，输入“/创建牛牛”创建牛牛')
            return

        yield event.plain_result(self.get_info(user_id, user_name))

    @filter.command("查看信息", alias={'查看'})
    @filter.event_message_type(EventMessageType.GROUP_MESSAGE)
    async def show_other_info(self, event: AstrMessageEvent):
        """查看他人的个人信息"""
        group_id = event.get_group_id()
        if not self.check_group_enable(group_id):
            yield event.plain_result("❌ 牛牛插件未启用")
            return
        for comp in event.message_obj.message:
            if isinstance(comp, At) and str(comp.qq) != event.get_self_id():
                user_id = str(comp.qq)
                if not self.data_manager.get_user_data(user_id):
                    yield event.plain_result('❌ 他的牛牛还没出生，需要对方输入“/创建牛牛”创建牛牛')
                    return
                if user_id not in self.data_manager.get_group_rank_all(group_id):
                    yield event.plain_result('❌ 他的牛牛未加入本群，无法查看')
                    return
                user_name = self.data_manager.get_group_rank_all(group_id)[user_id][0]
                yield event.plain_result(self.get_info(user_id, user_name))
                return
        yield event.plain_result("❌ 查看信息需要@想要查看的人")

    @filter.command("牛牛签到", alias={'签到', '每日签到'})
    @filter.event_message_type(EventMessageType.GROUP_MESSAGE)
    async def daily_sign(self, event: AstrMessageEvent):
        """每日签到"""
        group_id = event.get_group_id()
        if not self.check_group_enable(group_id):
            yield event.plain_result("❌ 牛牛插件未启用")
            return

        user_id = event.get_sender_id()
        user_data = self.data_manager.get_user_data(user_id)
        if not user_data:
            yield event.plain_result('❌ 你的牛牛还没出生，输入“/创建牛牛”创建牛牛')
            return
        if is_timestamp_today(user_data['time_recording']['sign']):
            yield event.plain_result('🥰 你今天已经签过到啦！')
            return
        timestamp = time.time()
        user_data['time_recording']['sign'] = timestamp
        get_coins = random_normal_distribution_int(10, 20, 3)
        user_data['coins'] += get_coins
        self.data_manager.save_user_data(user_id, user_data)
        text = '✨ 签到成功 ✨\n'
        text += f'💰️ 获得金币：{get_coins}\n'
        coins = user_data['coins']
        text += f'👛 当前金币：{coins}'
        yield event.plain_result(text)

    @filter.command("牛牛商城", alias={'商城', '商店', '牛牛商店'})
    @filter.event_message_type(EventMessageType.GROUP_MESSAGE)
    async def show_store(self, event: AstrMessageEvent, output_type: str = 'image'):
        """展示商城的所有商品"""
        group_id = event.get_group_id()
        if not self.check_group_enable(group_id):
            yield event.plain_result("❌ 牛牛插件未启用")
            return
        user_id = event.get_sender_id()
        if not self.data_manager.get_user_data(user_id):
            yield event.plain_result('❌ 你的牛牛还没出生，输入“/创建牛牛”创建牛牛')
            return

        user_data = self.data_manager.get_user_data(user_id)
        image = Path(__file__).with_name("store_items.jpg")
        if output_type in ("image", "图片") and image.is_file() and not user_data["items"]["20off"]:
            yield event.image_result(str(image))
            yield event.plain_result(f"👛 当前持有金币：{user_data['coins']}")
        else:
            yield event.plain_result(self.shop.get_items(user_id))

    @filter.command("购买")
    @filter.event_message_type(EventMessageType.GROUP_MESSAGE)
    async def buy_item(self, event: AstrMessageEvent, items_id: int, num: int = 1):
        """购买商品，必须指定商品编号，可选购买数量，默认买1个"""
        group_id = event.get_group_id()
        if not self.check_group_enable(group_id):
            yield event.plain_result("❌ 牛牛插件未启用")
            return
        user_id = event.get_sender_id()
        if not self.data_manager.get_user_data(user_id):
            yield event.plain_result('❌ 你的牛牛还没出生，输入“/创建牛牛”创建牛牛')
            return

        yield event.plain_result(self.shop.purchase(user_id, items_id, num))

    @filter.command("牛牛背包", alias={'背包', '我的背包'})
    @filter.event_message_type(EventMessageType.GROUP_MESSAGE)
    async def show_bag(self, event: AstrMessageEvent):
        """展示用户背包物品"""
        group_id = event.get_group_id()
        if not self.check_group_enable(group_id):
            yield event.plain_result("❌ 牛牛插件未启用")
            return
        user_id = event.get_sender_id()
        if not self.data_manager.get_user_data(user_id):
            yield event.plain_result('❌ 你的牛牛还没出生，输入“/创建牛牛”创建牛牛')
            return

        user_data = self.data_manager.get_user_data(user_id)
        text = '🎒 你的背包 🎒\n'
        
        # 获取道具名称与对应编号ID的反向映射字典
        name_to_id = {v['name']: k for k, v in self.shop.items.items()}
        
        has_item = False
        for key, value in user_data['items_num'].items():
            if value < 1:
                continue
            
            has_item = True
            # 通过商品名称查找对应的商品编号，如果找不到则默认显示"?"
            item_id = name_to_id.get(key, "?")
            text += f'🛒 【{item_id}】 {key}: {value}\n'
            
        if not has_item:
            text += '\n空空如也'
            
        yield event.plain_result(text)

    @filter.command("钞能力", alias={'超能力'})
    @filter.event_message_type(EventMessageType.GROUP_MESSAGE)
    async def admin_get_money(self, event: AstrMessageEvent, money: int):
        """bot持有者专用，向账户添加金币"""
        user_id = event.get_sender_id()
        if not self.is_superuser(event):
            yield event.plain_result("❌ 权限不足，此命令仅限超级用户(Bot管理员)使用")
            return
            
        group_id = event.get_group_id()
        if not self.check_group_enable(group_id):
            yield event.plain_result("❌ 牛牛插件未启用")
            return
            
        if not self.data_manager.get_user_data(user_id):
            yield event.plain_result('❌ 你的牛牛还没出生，输入“/创建牛牛”创建牛牛')
            return

        self.data_manager.add_coins(user_id, money)
        current_money = self.data_manager.get_user_data(user_id)['coins']
        yield event.plain_result(f'💫 超能力使用成功，当前持有金币：{current_money}\n')

    @filter.command("打胶", alias={'导管', '自摸'})
    @filter.event_message_type(EventMessageType.GROUP_MESSAGE)
    async def do_self_niu(self, event: AstrMessageEvent):
        """为自己导一发"""
        group_id = event.get_group_id()
        if not self.check_group_enable(group_id):
            yield event.plain_result("❌ 牛牛插件未启用")
            return
        user_id = event.get_sender_id()
        if not self.data_manager.get_user_data(user_id):
            yield event.plain_result('❌ 你的牛牛还没出生，输入“/创建牛牛”创建牛牛')
            return
        if user_id not in self.data_manager.get_group_rank_all(group_id):
            yield event.plain_result('❌ 你的牛牛还没加入本群，输入“/牛牛进群”将牛牛加入本群')
            return
        user_data = self.data_manager.get_user_data(user_id)
        name = "猫猫" if user_data['items']['transfer'] else "牛牛"
        if self.is_work(user_id):
            yield event.plain_result(f'❌ 你的{name}还在卖力工作中')
            return
        if self.is_exercise(user_id):
            yield event.plain_result(f'❌ 你的{name}还在努力锻炼中')
            return
        do_self_cd = self.config['do_self_cooldown']

        can_do, remaining_text = check_cooldown(user_data['time_recording']['do_self'], do_self_cd)
        if can_do or user_data['items']['viagra'] > 0:
            if user_data['items']['transfer']:
                yield event.plain_result(self.do_self.do_self_mao(group_id, user_id))
            else:
                yield event.plain_result(self.do_self.do_self_niu(group_id, user_id))
        else:
            yield event.plain_result(f'❌ 你的{name}还在贤者模式，cd剩余：{remaining_text}')

    @filter.command("锁牛牛", alias={'嗦牛牛', '吸猫猫'})
    @filter.event_message_type(EventMessageType.GROUP_MESSAGE)
    async def do_other_niu(self, event: AstrMessageEvent):
        """锁群友牛牛或吸群友猫猫"""
        group_id = event.get_group_id()
        if not self.check_group_enable(group_id):
            yield event.plain_result("❌ 牛牛插件未启用")
            return
        user1_id = event.get_sender_id()
        if not self.data_manager.get_user_data(user1_id):
            yield event.plain_result("❌ 请先输入 /创建牛牛")
            return
        for comp in event.message_obj.message:
            if isinstance(comp, At) and str(comp.qq) != event.get_self_id():
                user2_id = str(comp.qq)
                if not self.data_manager.get_user_data(user2_id):
                    yield event.plain_result('❌ 他的牛牛还没出生，需要对方输入“/创建牛牛”创建牛牛')
                    return
                if user2_id not in self.data_manager.get_group_rank_all(group_id):
                    yield event.plain_result('❌ 他的牛牛未加入本群，无法进行操作')
                    return
                target_data = self.data_manager.get_user_data(user2_id)
                name = "猫猫" if target_data['items']['transfer'] else "牛牛"
                if self.is_work(user2_id):
                    yield event.plain_result(f'❌ 他的{name}还在卖力工作中')
                    return
                if self.is_exercise(user2_id):
                    yield event.plain_result(f'❌ 他的{name}还在努力锻炼中')
                    return
                
                if target_data['items']['transfer']:
                    yield event.plain_result(self.do_other.do_other_mao(group_id, user1_id, user2_id, self.config['do_other_cooldown']))
                else:
                    yield event.plain_result(self.do_other.do_other_niu(group_id, user1_id, user2_id, self.config['do_other_cooldown']))
                return
        yield event.plain_result("操作需要@想要操作的人")

    def is_exercise(self, user_id):
        return activity_left(self.data_manager.get_user_data(user_id), "exercise", time.time()) > 0

    def is_work(self, user_id):
        return activity_left(self.data_manager.get_user_data(user_id), "work", time.time()) > 0

    def _activity(self, event, kind, hours=None):
        group = event.get_group_id()
        if not self.check_group_enable(group):
            return "❌ 牛牛插件未启用"
        uid = event.get_sender_id()
        now = time.time()
        user = self.data_manager.get_user_data(uid, now=now)
        if not user:
            return "❌ 请先输入 /创建牛牛"
        name = ACTIVITIES[kind]
        if hours is None:
            if not activity_left(user, kind, now):
                return f"当前没有进行中的{name}"
            timer = user.get("timers", {}).get(kind)
            if not timer:
                return f"旧版{name}已预付奖励，请等待本次结束"
            amount = settle(user, kind, now)
            self.data_manager.save_user_data(uid, user)
            self.timers.cancel(uid, kind)
            return f"已停止{name}，{LABELS[timer['field']]} +{amount}"

        limit = self.config[f"max_{kind}_hours"] // HOUR
        if limit < 1:
            return f"{name}时长上限不足1小时，请检查配置（单位：秒）"
        if not 1 <= hours <= limit:
            return f"❌ {name}时长范围需要在1~{limit}小时"
        for other, label in ACTIVITIES.items():
            if activity_left(user, other, now):
                _, left = check_cooldown(*user["time_recording"]["start_" + other][:2], now=now)
                return f"正在{label}，剩余时间：{left}"
        timer = begin_activity(user, kind, hours, self.config, now, event.unified_msg_origin, group)
        self.data_manager.save_user_data(uid, user)
        self.timers.schedule(uid, user, kind)
        return f"开始{name}{hours}小时，到期预计{LABELS[timer['field']]} +{timer['amount']}。可用 /停止{name} 提前结算"

    @filter.command("锻炼", alias={"牛牛锻炼", "猫猫锻炼"})
    @filter.event_message_type(EventMessageType.GROUP_MESSAGE)
    async def do_exercise(self, event: AstrMessageEvent, hours: int = 1):
        """按小时锻炼"""
        yield event.plain_result(self._activity(event, "exercise", hours))

    @filter.command("打工", alias={"牛牛打工", "猫猫打工", "工作"})
    @filter.event_message_type(EventMessageType.GROUP_MESSAGE)
    async def do_work(self, event: AstrMessageEvent, hours: int = 1):
        """按小时打工"""
        yield event.plain_result(self._activity(event, "work", hours))

    @filter.command("停止打工")
    @filter.event_message_type(EventMessageType.GROUP_MESSAGE)
    async def stop_work(self, event: AstrMessageEvent):
        """提前结算打工"""
        yield event.plain_result(self._activity(event, "work"))

    @filter.command("停止锻炼")
    @filter.event_message_type(EventMessageType.GROUP_MESSAGE)
    async def stop_exercise(self, event: AstrMessageEvent):
        """提前结算锻炼"""
        yield event.plain_result(self._activity(event, "exercise"))

    @filter.command("转账", alias={'转钱'})
    @filter.event_message_type(EventMessageType.GROUP_MESSAGE)
    async def give_money(self, event: AstrMessageEvent, money: int):
        """向指定用户转账"""
        if money <= 0:
            yield event.plain_result('❌ 转账金额必须大于0')
            return
            
        group_id = event.get_group_id()
        if not self.check_group_enable(group_id):
            yield event.plain_result("❌ 牛牛插件未启用")
            return
        user1_id = event.get_sender_id()
        if not self.data_manager.get_user_data(user1_id):
            yield event.plain_result('❌ 你的牛牛还没出生，输入“/创建牛牛”创建牛牛')
            return
        user1_data = self.data_manager.get_user_data(user1_id)
        have_money = user1_data['coins']
        if have_money < money:
            yield event.plain_result(f'当前金币不足{money}，持有金币：{have_money}')
            return
        else:
            for comp in event.message_obj.message:
                if isinstance(comp, At) and str(comp.qq) != event.get_self_id():
                    user2_id = str(comp.qq)
                    if not self.data_manager.get_user_data(user2_id):
                        yield event.plain_result('❌ 他的牛牛还没出生，需要对方输入“/创建牛牛”创建牛牛')
                        return
                    self.data_manager.del_coins(user1_id, money)
                    self.data_manager.add_coins(user2_id, money)
                    yield event.plain_result("✅ 转账成功")
                    return
            yield event.plain_result("❌ 转账需要@想要转账的人")

    @filter.command_group("使用道具", alias={'使用'})
    @filter.event_message_type(EventMessageType.GROUP_MESSAGE)
    def use_item(self):
        """使用道具命令组"""

    @use_item.command("牛牛寄生虫", alias={'寄生虫', '15'})
    async def use_drone(self, event: AstrMessageEvent, num: int = 1):
        group_id = event.get_group_id()
        if not self.check_group_enable(group_id):
            yield event.plain_result("❌ 牛牛插件未启用")
            return
        user1_id = event.get_sender_id()
        if not self.data_manager.get_user_data(user1_id):
            yield event.plain_result("❌ 请先输入 /创建牛牛")
            return
        for comp in event.message_obj.message:
            if isinstance(comp, At) and str(comp.qq) != event.get_self_id():
                user2_id = str(comp.qq)
                if not self.data_manager.get_user_data(user2_id):
                    yield event.plain_result('❌ 他的牛牛还没出生，需要对方输入“/创建牛牛”创建牛牛')
                    return
                if user2_id not in self.data_manager.get_group_rank_all(group_id):
                    yield event.plain_result('❌ 他的牛牛未加入本群，无法寄生')
                    return
                yield event.plain_result(self.shop.use_drone(user1_id, user2_id, num))
                return
        yield event.plain_result('❌ 使用牛牛寄生虫需要@想要寄生的人')

    @use_item.command("六味地黄丸", alias={'必胜药', '7'})
    async def use_pill(self, event: AstrMessageEvent):
        group_id = event.get_group_id()
        if not self.check_group_enable(group_id):
            yield event.plain_result("❌ 牛牛插件未启用")
            return
        user_id = event.get_sender_id()
        if not self.data_manager.get_user_data(user_id):
            yield event.plain_result('❌ 你的牛牛还没出生，输入“/创建牛牛”创建牛牛')
            return
        yield event.plain_result(self.shop.use_sure_win(user_id))

    @use_item.command("负重沙袋", alias={'沙袋', '8'})
    async def use_sandbag(self, event: AstrMessageEvent):
        group_id = event.get_group_id()
        if not self.check_group_enable(group_id):
            yield event.plain_result("❌ 牛牛插件未启用")
            return
        user_id = event.get_sender_id()
        if not self.data_manager.get_user_data(user_id):
            yield event.plain_result('❌ 你的牛牛还没出生，输入“/创建牛牛”创建牛牛')
            return
        yield event.plain_result(self.shop.use_sandbag(user_id))

    @use_item.command("会跳的蛋", alias={'跳蛋', '9'})
    async def use_jump_egg(self, event: AstrMessageEvent):
        group_id = event.get_group_id()
        if not self.check_group_enable(group_id):
            yield event.plain_result("❌ 牛牛插件未启用")
            return
        user_id = event.get_sender_id()
        if not self.data_manager.get_user_data(user_id):
            yield event.plain_result('❌ 你的牛牛还没出生，输入“/创建牛牛”创建牛牛')
            return
        yield event.plain_result(self.shop.use_jumping_egg(user_id))

    @use_item.command("黑店壮丁手术体验卡", alias={'黑店手术', '黑店', '4'})
    async def use_big_d_1(self, event: AstrMessageEvent):
        group_id = event.get_group_id()
        if not self.check_group_enable(group_id):
            yield event.plain_result("❌ 牛牛插件未启用")
            return
        user_id = event.get_sender_id()
        if not self.data_manager.get_user_data(user_id):
            yield event.plain_result('❌ 你的牛牛还没出生，输入“/创建牛牛”创建牛牛')
            return
        yield event.plain_result(self.shop.use_big_d(group_id, user_id, 0.3))

    @use_item.command("诊所壮丁手术体验卡", alias={'诊所手术', '诊所', '5'})
    async def use_big_d_2(self, event: AstrMessageEvent):
        group_id = event.get_group_id()
        if not self.check_group_enable(group_id):
            yield event.plain_result("❌ 牛牛插件未启用")
            return
        user_id = event.get_sender_id()
        if not self.data_manager.get_user_data(user_id):
            yield event.plain_result('❌ 你的牛牛还没出生，输入“/创建牛牛”创建牛牛')
            return
        yield event.plain_result(self.shop.use_big_d(group_id, user_id, 0.5))

    @use_item.command("医院壮丁手术体验卡", alias={'医院手术', '医院', '6'})
    async def use_big_d_3(self, event: AstrMessageEvent):
        group_id = event.get_group_id()
        if not self.check_group_enable(group_id):
            yield event.plain_result("❌ 牛牛插件未启用")
            return
        user_id = event.get_sender_id()
        if not self.data_manager.get_user_data(user_id):
            yield event.plain_result('❌ 你的牛牛还没出生，输入“/创建牛牛”创建牛牛')
            return
        yield event.plain_result(self.shop.use_big_d(group_id, user_id, 0.7))

    @use_item.command("杀虫剂", alias={'杀虫', '18'})
    async def use_insecticide(self, event: AstrMessageEvent, num: int = 1):
        group_id = event.get_group_id()
        if not self.check_group_enable(group_id):
            yield event.plain_result("❌ 牛牛插件未启用")
            return
        user1_id = event.get_sender_id()
        if not self.data_manager.get_user_data(user1_id):
            yield event.plain_result('❌ 你的牛牛还没出生，输入“/创建牛牛”创建牛牛')
            return
        yield event.plain_result(self.shop.use_insecticide(user1_id, num))

    @use_item.command("牛牛盲盒", alias={'盲盒', '14'})
    async def use_cassette(self, event: AstrMessageEvent):
        group_id = event.get_group_id()
        if not self.check_group_enable(group_id):
            yield event.plain_result("❌ 牛牛插件未启用")
            return
        user_id = event.get_sender_id()
        if not self.data_manager.get_user_data(user_id):
            yield event.plain_result('❌ 你的牛牛还没出生，输入“/创建牛牛”创建牛牛')
            return
        yield event.plain_result(self.shop.use_cassette(user_id))

    @use_item.command("伟哥", alias={'1'})
    async def use_viagra(self, event: AstrMessageEvent, num: int = 1):
        group_id = event.get_group_id()
        if not self.check_group_enable(group_id):
            yield event.plain_result("❌ 牛牛插件未启用")
            return
        user_id = event.get_sender_id()
        if not self.data_manager.get_user_data(user_id):
            yield event.plain_result('❌ 你的牛牛还没出生，输入“/创建牛牛”创建牛牛')
            return
        yield event.plain_result(self.shop.use_viagra(user_id, num))

    @use_item.command("猫猫转换器", alias={'猫猫转换', '12'})
    async def use_exchange_mao(self, event: AstrMessageEvent):
        group_id = event.get_group_id()
        if not self.check_group_enable(group_id):
            yield event.plain_result("❌ 牛牛插件未启用")
            return
        user1_id = event.get_sender_id()
        if not self.data_manager.get_user_data(user1_id):
            yield event.plain_result('❌ 你的牛牛还没出生，输入“/创建牛牛”创建牛牛')
            return
        for comp in event.message_obj.message:
            if isinstance(comp, At) and str(comp.qq) != event.get_self_id():
                user2_id = str(comp.qq)
                user2_data = self.data_manager.get_user_data(user2_id)
                if not user2_data:
                    yield event.plain_result('❌ 他的牛牛还没出生，需要对方输入“/创建牛牛”创建牛牛')
                    return
                if user2_id not in self.data_manager.get_group_rank_all(group_id):
                    yield event.plain_result('❌ 他的牛牛还没加入本群，需要对方输入“/牛牛进群”将牛牛加入本群')
                    return
                yield event.plain_result(self.shop.use_exchange_mao(user1_id, user2_id))
                return
        yield event.plain_result('❌ 使用猫猫转换器需要@想要转换的人')

    @use_item.command("牛牛转换器", alias={'牛牛转换', '11'})
    async def use_exchange_niu(self, event: AstrMessageEvent):
        group_id = event.get_group_id()
        if not self.check_group_enable(group_id):
            yield event.plain_result("❌ 牛牛插件未启用")
            return
        user1_id = event.get_sender_id()
        if not self.data_manager.get_user_data(user1_id):
            yield event.plain_result('❌ 你的牛牛还没出生，输入“/创建牛牛”创建牛牛')
            return
        for comp in event.message_obj.message:
            if isinstance(comp, At) and str(comp.qq) != event.get_self_id():
                user2_id = str(comp.qq)
                user2_data = self.data_manager.get_user_data(user2_id)
                if not user2_data:
                    yield event.plain_result('❌ 他的牛牛还没出生，需要对方输入“/创建牛牛”创建牛牛')
                    return
                if user2_id not in self.data_manager.get_group_rank_all(group_id):
                    yield event.plain_result('❌ 他的牛牛还没加入本群，需要对方输入“/牛牛进群”将牛牛加入本群')
                    return
                yield event.plain_result(self.shop.use_exchange_niu(user1_id, user2_id))
                return
        yield event.plain_result('❌ 使用牛牛转换器需要@想要转换的人')

    @use_item.command("迷幻菌子", alias={'菌子', '2'})
    async def use_mushroom(self, event: AstrMessageEvent):
        group_id = event.get_group_id()
        if not self.check_group_enable(group_id):
            yield event.plain_result("❌ 牛牛插件未启用")
            return
        user1_id = event.get_sender_id()
        if not self.data_manager.get_user_data(user1_id):
            yield event.plain_result('❌ 你的牛牛还没出生，输入“/创建牛牛”创建牛牛')
            return
        yield event.plain_result(self.shop.use_mushroom(group_id, user1_id, self.config['do_self_cooldown']))

    @use_item.command("春天的药", alias={'春药', '3'})
    async def use_aphrodisiac(self, event: AstrMessageEvent):
        group_id = event.get_group_id()
        if not self.check_group_enable(group_id):
            yield event.plain_result("❌ 牛牛插件未启用")
            return
        user1_id = event.get_sender_id()
        if not self.data_manager.get_user_data(user1_id):
            yield event.plain_result('❌ 你的牛牛还没出生，输入“/创建牛牛”创建牛牛')
            return
        yield event.plain_result(self.shop.use_aphrodisiac(group_id, user1_id, self.config['do_other_cooldown']))

    def _use_effect(self, event, kind):
        group = event.get_group_id()
        if not self.check_group_enable(group):
            return "❌ 牛牛插件未启用"
        uid = event.get_sender_id()
        user = self.data_manager.get_user_data(uid)
        if not user:
            return "❌ 请先输入 /创建牛牛"
        ok, text = use_effect(user, kind, time.time(), event.unified_msg_origin,
                              group, self.data_manager.trans_time)
        if ok:
            self.data_manager.save_user_data(uid, user)
            self.timers.schedule(uid, user, kind)
        return text

    @use_item.command("性转针筒", alias={"性转", "针筒", "10"})
    async def use_trans(self, event: AstrMessageEvent):
        yield event.plain_result(self._use_effect(event, "trans"))

    @use_item.command("八折优惠券", alias={"八折", "优惠券", "17"})
    async def use_20off(self, event: AstrMessageEvent):
        yield event.plain_result(self._use_effect(event, "20off"))

    @use_item.command("春风精灵", alias={"精灵", "13"})
    async def use_elf(self, event: AstrMessageEvent):
        yield event.plain_result(self._use_effect(event, "elf"))

    @filter.command_group("配置")
    @filter.event_message_type(EventMessageType.GROUP_MESSAGE)
    def config_group(self):
        """全局配置命令组"""

    @config_group.command("添加名字非法词", alias={'添加非法词', '禁用词'})
    async def add_illegal(self, event: AstrMessageEvent, illegal: str):
        """为取名功能添加禁用词"""
        if not self.is_superuser(event):
            yield event.plain_result("❌ 权限不足，此配置仅限Bot超级用户修改")
            return
            
        group_id = event.get_group_id()
        if not self.check_group_enable(group_id):
            yield event.plain_result("❌ 牛牛插件未启用")
            return
            
        disabled_list = self.config['disabled_name']
        if illegal in disabled_list:
            yield event.plain_result('⚠️ 该词已是非法词，无需添加')
        else:
            disabled_list.append(illegal)
            self.config['disabled_name'] = disabled_list
            self.config.save_config()
            yield event.plain_result('✅ 添加成功该词为非法词')

    @config_group.command("删除名字非法词", alias={'删除非法词'})
    async def del_illegal(self, event: AstrMessageEvent, illegal: str):
        """删除已添加的禁用词"""
        if not self.is_superuser(event):
            yield event.plain_result("❌ 权限不足，此配置仅限Bot超级用户修改")
            return
            
        group_id = event.get_group_id()
        if not self.check_group_enable(group_id):
            yield event.plain_result("❌ 牛牛插件未启用")
            return
            
        disabled_list = self.config['disabled_name']
        if illegal in disabled_list:
            disabled_list.remove(illegal)
            self.config['disabled_name'] = disabled_list
            self.config.save_config()
            yield event.plain_result('✅ 成功删除该词')
        else:
            yield event.plain_result('❌ 该词不在禁用列表')

    @config_group.command("打胶cd", alias={'导管cd'})
    async def set_do_self_cd(self, event: AstrMessageEvent, cd: int):
        """设置打胶/自摸cd"""
        if not self.is_superuser(event):
            yield event.plain_result("❌ 权限不足，此配置仅限Bot超级用户修改")
            return
            
        group_id = event.get_group_id()
        if not self.check_group_enable(group_id):
            yield event.plain_result("❌ 牛牛插件未启用")
            return
            
        if cd < 0:
            yield event.plain_result('❌ 导管cd不能小于0')
            return
        original_cd = self.config['do_self_cooldown']
        if cd == original_cd:
            yield event.plain_result(f'❌ 打胶cd已是{original_cd}秒')
            return
        self.config['do_self_cooldown'] = cd
        self.config.save_config()
        yield event.plain_result(f'✅ 打胶cd设置成功：{cd}秒')

    async def terminate(self):
        await self.timers.close()
