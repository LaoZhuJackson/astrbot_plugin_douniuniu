"""同一用户跨群共用一套计时器，不持有消息事件对象。"""

import asyncio
import time

from astrbot.api import logger
from astrbot.api.event import MessageChain

from .timers import ACTIVITIES, LABELS, activity_left, period
from .utils import remaining_seconds


class TimerService:
    def __init__(self, context, data, do_self, config):
        self.context = context
        self.data = data
        self.do_self = do_self
        self.config = config
        self.tasks = {}

    def restore(self):
        for uid, user in self.data.resume_users().items():
            for kind in user.get("timers", {}):
                self.schedule(uid, user, kind)

    def cancel(self, uid, kind):
        task = self.tasks.pop((uid, kind), None)
        if task:
            task.cancel()

    def cancel_user(self, uid):
        for owner, kind in list(self.tasks):
            if owner == uid:
                self.cancel(uid, kind)

    async def close(self):
        tasks = list(self.tasks.values())
        self.tasks.clear()
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    def schedule(self, uid, user, kind):
        self.cancel(uid, kind)
        timer = user.get("timers", {}).get(kind)
        if timer:
            start, duration = period(user, kind, self.data.trans_time)
            self.tasks[uid, kind] = asyncio.create_task(
                self._run(uid, kind, timer, start, duration)
            )

    async def _notify(self, uid, user, timer, text):
        if not self.data.get_group_data(timer["group"])["plugin_enabled"]:
            return
        chain = MessageChain().at(user["user_name"], uid).message(text)
        try:
            await self.context.send_message(timer["origin"], chain)
        except Exception:  # noqa: BLE001 - 平台和任务异常在边界记录
            logger.exception("斗牛牛计时提醒发送失败")

    async def _run(self, uid, kind, timer, start, duration):
        try:
            while left := remaining_seconds(start, duration, time.time()):
                if kind == "elf":
                    delay = await self._elf_tick(uid, timer, start)
                    if delay is None:
                        return
                    left = min(delay, remaining_seconds(start, duration, time.time()))
                # 定期校准系统时间；不能按回调开始时间重新等待完整时长。
                await asyncio.sleep(min(left, 60))

            # 读取时原子结算；其他命令可能已经先一步完成结算。
            user = self.data.get_user_data(uid)
            if not user or kind in user.get("timers", {}):
                return
            if kind in ACTIVITIES:
                text = f"{ACTIVITIES[kind]}结束，{LABELS[timer['field']]} +{timer['amount']}"
            else:
                if kind == "elf" and not user["items"]["elf_reminder"]:
                    return
                text = {
                    "elf": "春风精灵效果结束",
                    "trans": "性转结束，牛牛回归",
                    "20off": "8折优惠券效果结束，商店价格恢复",
                }[kind]
            await self._notify(uid, user, timer, text)
        except Exception:  # noqa: BLE001 - 平台和任务异常在边界记录
            logger.exception("斗牛牛计时任务异常：%s", kind)
        finally:
            if self.tasks.get((uid, kind)) is asyncio.current_task():
                self.tasks.pop((uid, kind))

    async def _elf_tick(self, uid, timer, start):
        user = self.data.get_user_data(uid)
        if not user or user["time_recording"]["start_elf"] != start:
            return None
        group = timer["group"]
        if not self.data.get_group_data(group)["plugin_enabled"]:
            return 60
        now = time.time()
        # 即使手动 CD 配成 0、道具豁免 CD 或关闭提醒，也绝不忙循环。
        cd = max(60, self.config["do_self_cooldown"])
        delay = max(
            remaining_seconds(user["time_recording"]["do_self"], cd, now),
            *(activity_left(user, k, now) for k in ACTIVITIES),
        )
        if delay:
            return delay
        action = (
            self.do_self.do_self_mao
            if user["items"]["transfer"]
            else self.do_self.do_self_niu
        )
        text = action(group, uid)
        if user["items"]["elf_reminder"]:
            await self._notify(uid, user, timer, "春风精灵提醒\n" + text)
        return cd
