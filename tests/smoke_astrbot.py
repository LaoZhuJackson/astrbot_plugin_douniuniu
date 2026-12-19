"""单独运行：在全新的临时数据目录用真实 PluginManager 装载改名后的插件。"""

import asyncio
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import AsyncMock, patch


async def smoke(root):
    os.environ["ASTRBOT_ROOT"] = str(root)
    sys.path.insert(0, str(root))
    source = Path(__file__).resolve().parents[1]
    plugin_path = root / "data/plugins/renamed_bull"
    plugin_path.mkdir(parents=True)
    (root / "data/config").mkdir()
    for filename in (
        "main.py",
        "metadata.yaml",
        "_conf_schema.json",
        "requirements.txt",
    ):
        shutil.copy(source / filename, plugin_path)
    (plugin_path / "asset").mkdir()
    for filename in ("menu.png", "store.png", "store_sale.png"):
        shutil.copy(source / "asset" / filename, plugin_path / "asset" / filename)
    shutil.copytree(
        source / "core",
        plugin_path / "core",
        ignore=shutil.ignore_patterns("__pycache__"),
    )

    from astrbot.api.message_components import Image
    from astrbot.api.platform import (
        AstrBotMessage,
        AstrMessageEvent,
        Group,
        MessageMember,
        MessageType,
        PlatformMetadata,
    )
    from astrbot.api.star import Context
    from astrbot.core import astrbot_config, db_helper
    from astrbot.core.star.star_manager import (
        PluginManager,
        star_handlers_registry,
        star_registry,
    )

    await db_helper.initialize()
    ctx = Context(asyncio.Queue(), astrbot_config, db_helper, *([None] * 8))
    ctx.send_message = AsyncMock()
    manager = PluginManager(ctx, astrbot_config)
    ok, error = await manager.load(specified_dir_name="renamed_bull")
    assert ok, error
    meta = next(star for star in star_registry if star.name == "douniuniu")
    plugin = meta.star_cls
    assert (
        plugin.data_manager.file_path == root / "data/plugin_data/douniuniu/user.yaml"
    )
    handlers = star_handlers_registry.get_handlers_by_module_name(meta.module_path)
    print("handlers:", len(handlers))
    message = AstrBotMessage()
    message.sender = MessageMember("123", "Alice")
    message.type = MessageType.GROUP_MESSAGE
    message.self_id = "999"
    message.group = Group("456")
    message.message = []
    message.message_id = "100"
    event = AstrMessageEvent(
        "开启牛牛", message, PlatformMetadata("test", "test", "test"), "456"
    )

    async def reply(method, *args):
        results = [result async for result in method(event, *args)]
        return results[0].get_plain_text()

    async def assert_single_image(handler, command, filename):
        event.message_str = command
        assert all(f.filter(event, astrbot_config) for f in handler.event_filters)
        args = event.get_extra("parsed_params")
        results = [result async for result in handler.handler(event, **args)]
        assert len(results) == 1 and len(results[0].chain) == 1, command
        image = results[0].chain[0]
        assert isinstance(image, Image)
        assert image.file == (plugin_path / "asset" / filename).as_uri(), command

    # 未开群、未注册时也能查菜单，但商城仍需开启并注册。
    help_handler = next(h for h in handlers if h.handler_name == "show_help")
    store_handler = next(h for h in handlers if h.handler_name == "show_store")
    event.is_at_or_wake_command = True
    for command in (
        "牛牛帮助",
        "帮助",
        "文档",
        "牛牛文档",
        "菜单",
        "牛牛菜单",
        "牛牛帮助 图片",
    ):
        await assert_single_image(help_handler, command, "menu.png")

    assert "未启用" in await reply(plugin.show_store)
    event.message_str = "开启牛牛"
    assert "不是" in await reply(plugin.enable_niuniu)
    event.role = "admin"
    assert "已开启" in await reply(plugin.enable_niuniu)
    assert "创建牛牛" in await reply(plugin.show_store)
    assert "初始长度" in await reply(plugin.register_bull)

    stores = ("牛牛商城", "商城", "商店", "牛牛商店", "牛牛商城 文字", "牛牛商城 图片")
    for command in stores:
        await assert_single_image(store_handler, command, "store.png")
    db = plugin.data_manager
    db.set_value("123", ["items_num", "商店8折优惠券"], 1)
    assert "八折" in await reply(plugin.use_20off)
    for command in stores:
        await assert_single_image(store_handler, command, "store_sale.png")
    event.message_obj.sender = MessageMember("321", "Bob")
    assert "初始长度" in await reply(plugin.register_bull)
    await assert_single_image(store_handler, "商城", "store.png")
    event.message_obj.sender = MessageMember("123", "Alice")
    start = db.get_user_data("123")["time_recording"]["start_20off"]
    with patch("time.time", return_value=start + 299.99):
        await assert_single_image(store_handler, "商城", "store_sale.png")
    with patch("time.time", return_value=start + 300):
        await assert_single_image(store_handler, "商城", "store.png")

    assert "已被设为456" in await reply(plugin.add_manager, "456", "234")
    event.message_str = "打工 2"
    handler = next(h for h in handlers if h.handler_name == "do_work")
    assert all(f.filter(event, astrbot_config) for f in handler.event_filters)
    args = event.get_extra("parsed_params")
    assert args == {"hours": 2}
    results = [result async for result in handler.handler(event, **args)]
    assert "预计金币 +60" in results[0].get_plain_text()
    assert (
        plugin.data_manager.get_user_data("123")["time_recording"]["start_work"][1]
        == 7200
    )
    assert "正在打工" in await reply(plugin.do_exercise)
    assert "停止打工" in await reply(plugin.stop_work)
    assert "预计硬度" in await reply(plugin.do_exercise)
    assert callable(plugin.battle)
    assert "设置成功" in await reply(plugin.set_do_self_cd, 0)
    plugin.config["trans_time"] = 1
    plugin.config.save_config()
    ok, error = await manager.reload("douniuniu")
    assert ok, error
    assert not plugin.timers.tasks
    plugin = next(star.star_cls for star in star_registry if star.name == "douniuniu")
    assert ("123", "exercise") in plugin.timers.tasks
    assert plugin.config["do_self_cooldown"] == 0
    assert "已停止锻炼" in await reply(plugin.stop_exercise)
    db = plugin.data_manager
    db.set_value("123", ["items_num", "性转针筒"], 3)
    assert "性转成功" in await reply(plugin.use_trans)
    old = plugin.timers.tasks["123", "trans"]
    assert "提前结束" in await reply(plugin.use_trans)
    assert "性转成功" in await reply(plugin.use_trans)
    await asyncio.wait_for(plugin.timers.tasks["123", "trans"], timeout=5)
    assert old.cancelled() and not plugin.timers.tasks
    assert not db.get_user_data("123")["items"]["transfer"]
    ctx.send_message.assert_awaited_once()
    assert ctx.send_message.await_args.args[0] == event.unified_msg_origin
    db.set_value("123", ["items", "elf_reminder"], False)
    db.set_value("123", ["items_num", "春风精灵"], 2)
    assert "一小时" in await reply(plugin.use_elf)
    assert "无需重复" in await reply(plugin.use_elf)
    await asyncio.sleep(0.05)
    user = db.get_user_data("123")
    assert user["items_num"]["春风精灵"] == 1
    assert user["time_recording"]["do_self"] > 0
    ctx.send_message.assert_awaited_once()
    await plugin.terminate()
    assert not plugin.timers.tasks
    # 将临时存档摆到 Fork 旧目录，模拟预付两小时记录并再次加载。
    legacy = root / "data/douniuniu_plugin/user.yaml"
    legacy.parent.mkdir()
    user["time_recording"]["start_work"] = [time.time() - 10, 2]
    user["coins"] = 60
    db.save_user_data("123", user)
    db.file_path.rename(legacy)
    ok, error = await manager.reload("douniuniu")
    assert ok, error
    plugin = next(star.star_cls for star in star_registry if star.name == "douniuniu")
    assert plugin.data_manager.file_path == legacy
    assert "已预付" in await reply(plugin.stop_work)
    assert "正在打工" in await reply(plugin.do_work)
    assert plugin.data_manager.get_user_data("123")["coins"] == 60
    await plugin.terminate()
    print("AstrBot smoke OK")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        asyncio.run(smoke(Path(tmp)))
