import win32api
import win32con
import win32ui
import win32process
import ctypes
import pyautogui
import cv2
import numpy as np
from win32 import win32gui
import time
import random
import os
import re
import sys
import argparse
import atexit
import json
import shutil
from pynput import keyboard, mouse
import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext, filedialog
import threading

# 运行日志：相对路径，随工作目录（发布版为 %APPDATA%\jiangshikaipao）。
LOG_FILE = "bot.log"
LOG_BACKUP = "bot.log.1"  # 启动时轮转，只保留最近一次运行的历史日志


def rotate_log_file(log_file=LOG_FILE, backup_file=LOG_BACKUP):
    """启动时把上一份日志转存为 .1，当前日志重新开始。

    只保留一份历史：既不跨多次运行无限累积，又留下排查问题所需的上次日志。
    轮转失败（如日志被其它进程占用）时静默跳过，不影响程序启动。
    """
    try:
        if os.path.isfile(log_file):
            if os.path.exists(backup_file):
                os.remove(backup_file)
            os.rename(log_file, backup_file)
            return True
    except OSError:
        pass
    return False

SKILL_LIST = [
    # 同一技能的不同图标版本放同一组（含衍生词条）：
    # 衍生卡与主技能共用图标，大类靠模板，具体词条靠 OCR 卡名。
    {"name": "枪械", "template": ["skill.png", "skill-1.png", "skill-qx-2.png"]},
    {"name": "温压弹", "template": ["skill-wyd.png", "skill-wyd-1.png"]},
    {"name": "干冰弹", "template": ["skill-gbd.png", "skill-gbd-1.png"]},
    {"name": "冰暴发生器", "template": ["skill-bb.png", "skill-bb-1.png"]},
    {"name": "装甲车", "template": ["skill-c.png", "skill-c-1.png"]},
    {"name": "电磁穿刺", "template": ["skill-d.png", "skill-d-1.png"]},
    {"name": "压缩气刃", "template": ["skill-fr.png", "skill-fr-1.png"]},
    {"name": "制导激光", "template": ["skill-jg.png", "skill-jg-1.png"]},
    {"name": "旋风加农", "template": ["skill-ljf.png", "skill-ljf-1.png"]},
    {"name": "燃油弹", "template": ["skill-ry.png", "skill-ry-1.png"]},
    {"name": "高能射线", "template": ["skill-sx.png", "skill-sx-1.png"]},
    {"name": "无人机冲击", "template": ["skill-wrj.png", "skill-wrj-1.png"]},
    {"name": "跃迁电子", "template": ["skill-yq.png", "skill-yq-1.png"]},
    {"name": "空投轰炸", "template": ["skill-kt.png", "skill-kt-1.png", "skill-kt-2.png",
                                 "skill-kt-gold-1.png", "skill-kt-gold-2.png"]},
    {"name": "时空裂隙", "template": ["skill-kjlx.png", "skill-kjlx-1.png"]},
    {"name": "电极柱", "template": ["skill-djz.png"]},
    {"name": "生化矩阵", "template": ["skill-swjz.png"]},
    {"name": "迷雾之触", "template": ["skill-mwzc.png"]},
    {"name": "冰筑龙体", "template": ["skill-bzlt.png"]},
    {"name": "多维弹球", "template": ["skill-dwdq.png"]},
]

# 各大类完整衍生词条（用户梳理）。下拉展示会折叠 xx/xx+、I型/II型 为公共词干。
SKILL_DERIVATIVES = {
    "枪械": [
        "伤害增幅", "连发", "齐射", "极速射击", "子弹爆炸", "火焰子弹", "电磁子弹",
        "急冻子弹", "分裂子弹", "分裂子弹四射", "分裂子弹爆炸", "子弹穿透", "子弹弹射",
        "连发+", "齐射+", "全子弹增幅", "分裂子弹增伤", "爆炸增伤", "爆炸扩散",
        "子弹磁暴", "分裂冰片", "子弹穿透+", "穿透弹射+", "生化子弹", "打击指令",
    ],
    "温压弹": [
        "温压冲击", "爆炸火花", "热能爆炸", "热能燃爆", "热能焚身", "温压弹连发",
        "超爆弹", "富燃料填充", "温压弹连发+", "热能爆发", "热能燃烧",
    ],
    "干冰弹": [
        "干冰弹增伤", "急冻寒冰", "低温贯穿", "散射小冰弹", "急冻小冰弹", "干冰弹连发",
        "干冰弹齐射", "极寒大冰弹", "冰冻侵袭", "小冰蛋增伤", "重冰穿透", "凝霜重冰",
    ],
    "电磁穿刺": [
        "麻痹增伤", "电磁爆炸", "电磁追捕", "电磁分流", "电磁裂变", "电磁增伤",
        "核能电磁", "电磁矩阵", "高压电矩阵", "稳定电矩阵", "电系缩减", "高压粒子",
        "电磁爆炸增伤", "电磁爆炸扩张", "电磁爆冰",
    ],
    "装甲车": [
        "急速冲锋", "致命冲撞", "致残碾压", "势不可挡", "增伤装置", "军备强化",
        "重型坦克", "连续出击", "连续出击+", "焦土策略", "钢铁洪流",
    ],
    "高能射线": [
        "充能", "破坏射线", "致残射线", "射线增伤", "射线扩散", "高能过载",
        "闪击射线", "高能光波", "扫荡射线", "能量强化",
    ],
    "制导激光": [
        "功率增幅", "聚焦", "聚焦弱点", "追踪折射", "焦点引爆", "制导电磁",
        "激光增伤", "电能激荡",
    ],
    "冰暴发生器": [
        "冰暴增伤", "连环冰暴", "冰暴延续", "冰暴地带", "冰暴之眼", "冰霜爆炸",
        "冰暴加农", "冰系缩减", "冰雹扩张", "碎裂小冰蛋", "小冰蛋贯穿",
    ],
    "跃迁电子": [
        "复合电子", "增伤电子", "多重跃导", "高压电子", "电离爆炸", "自发电子",
        "永动电子", "电离扩张", "高压电离", "电系增幅",
    ],
    "旋风加农": [
        "风力加强", "气旋扩张", "延长气流", "强袭旋风", "双重旋风", "风暴聚焦",
        "闪电加农", "漩涡增压",
    ],
    "空投轰炸": [
        "精准打击", "轰炸增伤", "轰炸扩张", "轰炸震荡", "连续轰炸", "连续轰炸+",
        "狂轰乱炸", "热核轰炸", "热核侵蚀", "热核延续",
    ],
    "压缩气刃": [
        "气刃连斩", "气刃风波", "低温风波", "旋风气刃", "利刃", "气刃多连斩",
        "多重气刃", "多重气刃+", "气刃穿透", "气刃狂潮", "乱流刃", "膨胀气刃",
        "气刃重击",
    ],
    "燃油弹": [
        "火焰侵袭", "硫化火焰", "死亡爆炸", "火势扩散", "快速装填", "多重油蛋",
        "燃料改良", "燃油凝滞",
    ],
    "无人机冲击": [
        "无人机冲击", "长效蓄能", "旋转利刃", "猛烈震荡", "高速飞行", "重装机型",
        "悬浮滞空", "烈焰无人机", "无人机气刃",
    ],
    "电极柱": [
        "额外电极", "额外电极+", "超负载", "增伤电极", "电极麻痹", "高压吸附",
        "易损电极", "高压电离", "延长连线", "宽度增加", "充能电极",
    ],
    "多维弹球": [
        "弹球浪潮", "超武装", "低维·增伤", "低维·弹射", "低维·连发", "升维",
        "升维+", "急速弹射", "弹射裂变", "弹球重击", "弹球连发", "动能裂变",
        "高维·弹射", "高维·连发", "弹珠雨", "致残撞击", "武装弹球", "终极破坏",
        "终极循环", "毁灭猛击",
    ],
    "时空裂隙": [
        "时空聚变", "相对稳定", "急剧膨胀", "裂隙扩张", "裂隙扩张+", "次元裂隙",
        "多重裂隙", "失重力场", "时间激流", "时空跳跃", "量子观测", "坍缩增幅",
        "多重坍缩",
    ],
    "生化矩阵": [
        "通路污染", "潜热爆发", "矩阵扩散", "同频共振", "矩阵裂变", "矩阵脉冲",
        "同源重组", "中心力场", "重构过载", "相变迷宫", "矩阵毒素", "熵增回响",
    ],
    "冰筑龙体": [
        "冰息强灼", "寒雾扩散", "融化", "快速攻击", "冰链束缚", "冰痕延滞",
        "冰锥震荡", "超导", "机核蜕变I型", "机核蜕变II型", "能量回流", "相对零度",
        "回馈充能", "汲能", "多重冲击", "连锁",
    ],
    "迷雾之触": [
        "蔓延", "重击", "巨大化", "碾压", "迅捷化", "延伸", "缠绕", "污染",
    ],
}

# 新装/无配置时优先技能默认勾选顺序（干冰 → 空投 → 枪械 → 温压）
DEFAULT_PRIORITY_SKILLS = ["干冰弹", "空投轰炸", "枪械", "温压弹"]

# 技能方案（方案1~3）默认优先技能；每套最多 5 格，不足留空。
# 方案1 = 原有代码默认值；方案2/3 = 用户指定的不同模式组合。
SKILL_PRESET_ORDER = (1, 2, 3)
SKILL_PRESET_DEFAULT_SKILLS = {
    1: ["干冰弹", "空投轰炸", "枪械", "温压弹"],
    2: ["空投轰炸", "温压弹", "时空裂隙", "装甲车"],
    3: ["时空裂隙", "跃迁电子", "电极柱", "电磁穿刺"],
}
# 优先技能行数（GUI 与配置规整共用）
PRIORITY_SLOT_COUNT = 5
# 每行偏好衍生个数
DERIVATIVE_SLOT_COUNT = 3
# GUI 布局：row 0~6 为标题/模式/选项，row 7 为「技能方案」单选行，
# 5 行优先技能从 row 8 开始；其后的按钮/状态/控制台依次顺延。
SKILL_ROW_BASE = 8

# 各大类默认偏好衍生（最多 3；用折叠后的展示名，OCR 子串可同时覆盖 xx / xx+）
# 来源：docs/衍生技能默认偏好勾选.md 用户勾选
SKILL_DEFAULT_DERIVATIVES = {
    "枪械": ["连发", "齐射", "子弹弹射"],
    "温压弹": ["热能焚身", "温压弹连发", "超爆弹"],
    "干冰弹": ["干冰弹连发", "干冰弹齐射", "极寒大冰弹"],
    "电磁穿刺": ["电磁分流", "电磁裂变", "电磁矩阵"],
    "装甲车": ["急速冲锋", "连续出击", "焦土策略"],
    "高能射线": ["破坏射线", "射线扩散", "高能光波"],
    "制导激光": ["功率增幅", "聚焦", "聚焦弱点"],
    "冰暴发生器": ["连环冰暴", "冰暴延续", "冰雹扩张"],
    "跃迁电子": ["复合电子", "多重跃导", "永动电子"],
    "旋风加农": ["气旋扩张", "延长气流", "双重旋风"],
    "空投轰炸": ["精准打击", "轰炸扩张", "连续轰炸"],
    "压缩气刃": ["气刃多连斩", "多重气刃", "乱流刃"],
    "燃油弹": ["火势扩散", "快速装填", "多重油蛋"],
    "无人机冲击": ["长效蓄能", "猛烈震荡", "重装机型"],
    "电极柱": ["额外电极", "延长连线", "宽度增加"],
    "多维弹球": ["弹射裂变", "动能裂变", "高维·连发"],
    "时空裂隙": ["急剧膨胀", "裂隙扩张", "多重裂隙"],
    "生化矩阵": ["矩阵脉冲", "矩阵毒素", "熵增回响"],
    "冰筑龙体": ["融化", "机核蜕变", "能量回流"],
    "迷雾之触": ["蔓延", "迅捷化", "缠绕"],
}


def collapse_derivative_labels(names):
    """下拉展示折叠：连发/连发+ → 连发；机核蜕变I型/II型 → 机核蜕变。"""
    uniq = list(dict.fromkeys(n for n in names if n))
    has = set(uniq)
    no_plus = []
    for n in uniq:
        if n.endswith("+") and n[:-1] in has:
            continue
        no_plus.append(n)
    stem_hits = {}
    for n in no_plus:
        m = re.match(r"^(.+?)([IVX]+)型$", n)
        if m:
            stem_hits[m.group(1)] = stem_hits.get(m.group(1), 0) + 1
    out, seen_stem = [], set()
    for n in no_plus:
        m = re.match(r"^(.+?)([IVX]+)型$", n)
        if m and stem_hits.get(m.group(1), 0) > 1:
            stem = m.group(1)
            if stem in seen_stem:
                continue
            seen_stem.add(stem)
            out.append(stem)
        else:
            out.append(n)
    return out


def derivative_choices_for(skill_name):
    """某大类可供选择的衍生展示名（已折叠）。"""
    return collapse_derivative_labels(SKILL_DERIVATIVES.get(skill_name, []))


def _pad_slots(values, count):
    """把列表补/截到固定长度，None/空白归一为空串。"""
    out = [(str(v).strip() if v is not None else "") for v in list(values or [])[:count]]
    while len(out) < count:
        out.append("")
    return out


def default_preset_skills(index):
    """方案 index 的默认优先技能（固定 PRIORITY_SLOT_COUNT 格）。"""
    return _pad_slots(SKILL_PRESET_DEFAULT_SKILLS.get(index, []), PRIORITY_SLOT_COUNT)


def default_preset_derivatives(index):
    """方案 index 的默认偏好衍生 {技能名: [3格]}，按 SKILL_DEFAULT_DERIVATIVES 填。"""
    out = {}
    for name in default_preset_skills(index):
        if not name:
            continue
        out[name] = _pad_slots(
            SKILL_DEFAULT_DERIVATIVES.get(name, []), DERIVATIVE_SLOT_COUNT
        )
    return out


def default_skill_preset(index):
    """方案 index 的完整默认数据。"""
    return {
        "priority_skills": default_preset_skills(index),
        "priority_derivatives": default_preset_derivatives(index),
    }


def default_skill_presets():
    """三套方案的默认数据 {1:..., 2:..., 3:...}。"""
    return {i: default_skill_preset(i) for i in SKILL_PRESET_ORDER}


def normalize_preset(raw):
    """把 config 里的一套方案规整成 {priority_skills:[5], priority_derivatives:{名:[3]}}。

    缺失/非法一律回落到方案默认，保证 GUI 读到的结构恒定。
    """
    raw = raw if isinstance(raw, dict) else {}
    raw_skills = raw.get("priority_skills")
    skills = _pad_slots(
        raw_skills if isinstance(raw_skills, list) else [], PRIORITY_SLOT_COUNT
    )
    raw_deriv = raw.get("priority_derivatives")
    raw_deriv = raw_deriv if isinstance(raw_deriv, dict) else {}
    derivatives = {}
    for name in skills:
        if not name:
            continue
        if name in raw_deriv:
            derivatives[name] = _pad_slots(raw_deriv.get(name), DERIVATIVE_SLOT_COUNT)
        else:
            derivatives[name] = _pad_slots(
                SKILL_DEFAULT_DERIVATIVES.get(name, []), DERIVATIVE_SLOT_COUNT
            )
    return {"priority_skills": skills, "priority_derivatives": derivatives}


# 寰球征途 G1–G4 → 房间标题模板（只裁标题文字+问号图标，不带下方限时时长条）。
ZHENTU_G_ORDER = ("G1", "G2", "G3", "G4")
ZHENTU_G_MAP = {
    "G1": ("zhentu-title-beast.png",),                          # 巨兽巢穴
    "G2": ("zhentu-title-lab.png",),                            # 冰封实验室
    "G3": ("zhentu-title-deep-a.png", "zhentu-title-deep-b.png"),  # 深海遗迹
    "G4": ("zhentu-title-mist.png",),                           # 雾隐秘坛
}

# 纯 BOSS 副本（进去后没有小怪，直接打首领）：槽位兜底会空点，
# 必须跳过小怪链路直接试首领。G1 巨兽巢穴实测确认（2026-12-06 用户截图）。
ZHENTU_G_NO_MINIONS = ("G1",)


def zhentu_g_for_title(template_name):
    """标题模板名 → 所属档位（如 zhentu-title-beast.png → G1）；未知返回 None。"""
    for g, names in ZHENTU_G_MAP.items():
        if template_name in names:
            return g
    return None


# 征途队伍等待上限（秒）：其它模式沿用 60 秒，征途放宽到 3 分钟。
ZHENTU_TEAM_WAIT_SECONDS = 180


def zhentu_titles_for_gs(allowed_gs, template_dir="templates"):
    """按勾选档位展开标题模板；缺文件的档位跳过（返回 templates, missing）。"""
    templates, missing = [], []
    for g in ZHENTU_G_ORDER:
        if g not in allowed_gs:
            continue
        for name in ZHENTU_G_MAP[g]:
            if os.path.isfile(os.path.join(template_dir, name)):
                templates.append(name)
            else:
                missing.append((g, name))
    return templates, missing


# 同名双窗：按启动渠道优先选 hwnd（微信小程序 / 应用宝 Androws）。
WINDOW_CHANNEL_WECHAT = "wechat"
WINDOW_CHANNEL_ANDROWS = "androws"
WINDOW_CHANNEL_LABELS = {
    WINDOW_CHANNEL_WECHAT: "微信",
    WINDOW_CHANNEL_ANDROWS: "应用宝",
}
_CHANNEL_PATH_MARKERS = {
    WINDOW_CHANNEL_WECHAT: ("xwechat",),
    WINDOW_CHANNEL_ANDROWS: ("androws",),
}


def normalize_window_channel(channel):
    """把 UI/配置值收敛成 wechat|androws；无法识别时默认微信。"""
    text = str(channel or "").strip().lower()
    if text in ("androws", "appbao", "yingyongbao", "应用宝"):
        return WINDOW_CHANNEL_ANDROWS
    if text in ("wechat", "微信", WINDOW_CHANNEL_WECHAT):
        return WINDOW_CHANNEL_WECHAT
    # 中文未 lower 成功的兜底
    raw = str(channel or "").strip()
    if raw == "应用宝":
        return WINDOW_CHANNEL_ANDROWS
    if raw == "微信":
        return WINDOW_CHANNEL_WECHAT
    return WINDOW_CHANNEL_WECHAT


def _channel_path_match(exe_path, channel):
    path = (exe_path or "").lower()
    markers = _CHANNEL_PATH_MARKERS.get(normalize_window_channel(channel), ())
    return any(m in path for m in markers)


def pick_hwnd_by_channel(candidates, preferred_channel="wechat"):
    """从 [(hwnd, exe_path), ...] 里优先选 preferred 渠道；没有则回退任一。"""
    if not candidates:
        return None
    channel = normalize_window_channel(preferred_channel)
    for hwnd, exe_path in candidates:
        if _channel_path_match(exe_path, channel):
            return hwnd
    return candidates[0][0]


def _process_exe_path(pid):
    """QueryFullProcessImageName；失败返回空串。"""
    access = 0x1000  # PROCESS_QUERY_LIMITED_INFORMATION
    handle = ctypes.windll.kernel32.OpenProcess(access, False, int(pid))
    if not handle:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = ctypes.c_uint(1024)
        if ctypes.windll.kernel32.QueryFullProcessImageNameW(
            handle, 0, buf, ctypes.byref(size)
        ):
            return buf.value
        return ""
    finally:
        ctypes.windll.kernel32.CloseHandle(handle)


def find_game_hwnd(game_title, window_channel="wechat"):
    """枚举同名窗口，按渠道优先返回 hwnd；没有同名窗返回 0/None。"""
    channel = normalize_window_channel(window_channel)
    candidates = []

    def _enum(hwnd, _):
        if win32gui.GetWindowText(hwnd) != game_title:
            return True
        try:
            _tid, pid = win32process.GetWindowThreadProcessId(hwnd)
        except Exception:
            return True
        candidates.append((hwnd, _process_exe_path(pid)))
        return True

    try:
        win32gui.EnumWindows(_enum, None)
    except Exception:
        hwnd = win32gui.FindWindow(None, game_title)
        return hwnd or None
    return pick_hwnd_by_channel(candidates, channel)


class GameBot:
    def __init__(
        self,
        game_title="游戏窗口标题",
        battle_time=0,
        max_battle_count=0,
        mode=0,
        priority_skills=None,
        rich_mode=0,
        wait_time=60,
        quick_exit=False,
        background_mode=False,
        match_log_enabled=False,
        debug_mode=False,
        recruit_click_interval=0.05,
        priority_derivatives=None,
        exclude_element_ammo=False,
        skill_capture_enabled=False,
        friend_invite_enabled=False,
        friend_name="",
        mutual_start_role="invite",
        zhentu_allowed_gs=None,
        mainline_auto_next=False,
        window_channel="wechat",
    ):
        self.running = True
        # 单步调试模式：主循环每轮开头阻塞在 step_event，由 GUI 点"下一步"放行一轮。
        # 用 threading.Event 做线程间同步，避免自动连跑刷屏，便于逐步观察决策。
        self.debug_mode = debug_mode
        self.step_event = threading.Event()
        self.step_count = 0
        # 热键：11/22 的 pynput 全局钩子（焦点机制随 11/22 版本整体保留）
        self.hotkey_listener = None
        self.mouse_listener = None
        # 记录用户最近一次点击的位置和时间（用于判断是否在主动操作游戏）
        self._last_click_pos = None
        self._last_click_time = 0
        # 临时查看窗口的截止时间（F8触发后几秒内不隐藏）
        self._peek_until = 0
        """初始化游戏机器人"""
        self.game_title = game_title
        self.window_channel = normalize_window_channel(window_channel)
        # 后台模式：截图用PrintWindow、点击用PostMessage，不占用真实鼠标键盘
        self.background_mode = background_mode
        self.hwnd = None
        self.battle_time = battle_time
        self.current_battle_time = 0
        self.max_battle_count = max_battle_count
        self.game_window = None
        self.screenshot_dir = "screenshots"
        self.priority_skills = priority_skills if priority_skills else []
        # {技能名: [偏好衍生1, 偏好衍生2, 偏好衍生3]}，空串忽略；图标认大类，OCR 认衍生名
        self.priority_derivatives = priority_derivatives if priority_derivatives else {}
        self.exclude_element_ammo = bool(exclude_element_ammo)
        self.skill_capture_enabled = bool(skill_capture_enabled)
        self._ocr_engine = None
        self._ocr_load_failed = False
        # 单次选技能决策内 OCR 调用次数（找卡顶/卡名），供日志与回归断言
        self._skill_ocr_call_count = 0
        self.rich_mode = rich_mode
        # 环球指定好友：勾选后不走"发布招募"，而是在组队邀请弹窗的好友页
        # 滚动查找目标昵称并邀请；游戏侧邀请有 60 秒冷却。
        self.friend_invite_enabled = bool(friend_invite_enabled)
        self.friend_name = re.sub(r"\s+", "", str(friend_name or ""))
        self.friend_invite_cooldown = 60.0
        self._friend_last_invite_ts = 0.0
        self._friend_search_fail_ts = 0.0
        # 互环(rich_mode=3)：两人轮流开房。role=invite 本局我主动拉对方，
        # role=accept 本局等对方拉我并接受；每局结束点返回时翻转。
        # 中途启动时 role=None，用画面房主或配置的起始角色判定。
        self.mutual_mode = rich_mode == 3
        # 蹭好友票(rich_mode=4)：只等好友邀请，进房后核对房主，不是好友就离开。
        self.hitchhike_mode = rich_mode == 4
        self._hitchhike_join_ts = 0.0
        self._hitchhike_leave_streak = 0
        self.mutual_start_role = mutual_start_role if mutual_start_role in ("invite", "accept") else "invite"
        self._mutual_role = None
        self._mutual_last_flip_ts = 0.0
        self._mutual_accept_fail_ts = 0.0
        self._mutual_logged = False
        self.quick_exit = quick_exit
        # 主线「通关后自动下一关」：成功结算 → 点返回 → 进下一关；
        # 失败结算 → 重打当前关。仅在 mode=1 生效，默认关闭。
        self.mainline_auto_next = bool(mainline_auto_next)
        # 成功结算后等待进入下一关的状态：结算层关闭 → 等卡关页 → 点右箭头。
        self.mainline_pending_advance = False
        self.mainline_advance_clicked = False
        self.mainline_advance_since = 0.0
        self.mainline_advance_title = None
        self.on_battle_count_changed = None
        self.expedition_in_team_max_time = time.time() + wait_time
        self.wait_time = wait_time
        # 远征准备页：点首领试探冷却；占用弹窗后避开刚点过的小怪 x
        self.EXPEDITION_BOSS_TRY_INTERVAL = 10.0
        self._expedition_boss_try_ts = 0.0
        self._expedition_last_minion_x = None
        self._expedition_avoid_minion_x = None
        self.battle_count = 0
        self.last_battle_count_time = 0
        # 深渊挑战：本次运行已发起的挑战次数（点一次"挑战"算一次）
        self.abyss_count = 0
        self.abyss_no_chance_logged = False
        # 深渊"待战斗"状态：点挑战后进入，倒计时/强化弹窗/选技能/战斗期间一律不导航。
        # 用状态而非死等时间（倒计时约10秒，死等8秒会在弹窗出现前误判为不在深渊页）。
        self.abyss_pending_battle = False
        self.abyss_pending_since = 0
        # 4选2 卡住降级：弹球衍生技能会弹「3选1 + 0/1确定」而非标准 4选2，
        # 此时读不到 0/2、4个卡位只有±195两张卡有效。连续 N 轮完全无效就改走 3选1。
        self.abyss_stuck_rounds = 0
        self.abyss_pick_one_fallback = False

        # 征途：点准备后进入"等待其他玩家"状态。等待期间主循环只打印等待日志，
        # 不再跑房间判定/入口链路，避免按钮状态短暂落空时误去大厅上滑刷卡片。
        self.zhentu_ready_waiting = False
        self.zhentu_ready_wait_logged = False
        # 当前所在档位（房间标题校验命中时更新）；纯 BOSS 副本据此跳过小怪兜底。
        self.zhentu_current_g = None
        # 征途副本过滤：只接受勾选的 Gx；默认全选（与旧行为一致）。
        raw_gs = zhentu_allowed_gs if zhentu_allowed_gs else list(ZHENTU_G_ORDER)
        self.zhentu_allowed_gs = [g for g in ZHENTU_G_ORDER if g in set(raw_gs)]
        # 标题模板列表在 template_dir 定好后再填（见下方）。

        # 元素试炼：本次运行已完成轮数、次数用完日志去重
        self.element_count = 0
        self.element_no_chance_logged = False
        # 次数耗尽需连续N次确认"在详情页但挑战按钮点不动"，防单次误判提前退出
        self.element_no_chance_streak = 0
        # 待战斗中连续点「开始游戏」仍停在弹窗 = 无次数；满阈值则停脚本
        self.element_start_click_streak = 0
        # 元素试炼"待战斗"状态：点"挑战"进入，选技能/战斗/结算期间一律不导航。
        # 结算页只有约10秒窗口，靠状态+每轮高频检测"下一关"按钮接手，不用死等。
        self.element_pending_battle = False
        self.element_pending_since = 0
        # 结算页点"下一关"后的过渡标记：游戏会直接进入下一局(可能跳过详情页和
        # 开始游戏弹窗)。此期间严禁导航，否则会被误判成"不在任何页面"而跑回大厅。
        self.element_after_next = False
        # 历练大厅下滑计数：元素试炼在最底部，需连续下滑多次才露出，
        # 期间不依赖易滚出屏幕的深渊标题判断，避免中途被误判回首页反复重导。
        self.element_scroll_count = 0
        # 主塔扫荡/次数用完后转副塔：core_done 后只点亮副塔；side_done 记已耗尽的槽位。
        self.element_core_done = False
        self.element_side_done = set()
        self.element_current_side = None  # None=核心塔；int=副塔槽位下标

        # 前台压制：记录用户最近使用的前台窗口，游戏抢前台时立即压回
        self._last_foreground = None
        self._suppress_thread = None
        self._noactivate_hwnd = None
        self._orig_exstyle = None
        # 窗口隐藏：把游戏窗口移到屏幕外，被抢前台也完全不可见
        self._hidden_hwnd = None
        self._hidden_orig_pos = None
        # 进程退出时兜底恢复游戏窗口（防止异常退出后窗口留在屏幕外）
        atexit.register(self._restore_window_state)

        if getattr(sys, "frozen", False):
            self.template_dir = os.path.join(sys._MEIPASS, "templates")
        else:
            self.template_dir = "templates"

        self.zhentu_title_templates, zhentu_missing = zhentu_titles_for_gs(
            self.zhentu_allowed_gs, self.template_dir
        )
        if mode == 6:
            print("[征途] 已勾选档位: " + ",".join(self.zhentu_allowed_gs or ["(无)"]))
            if zhentu_missing:
                print(
                    "[征途] 缺少标题模板，对应档位暂无法识别: "
                    + ", ".join("%s(%s)" % (g, n) for g, n in zhentu_missing)
                )

        self.mode = mode

        self.template_cache = {}
        # 匹配诊断日志：记录模板匹配分数，便于排查"UI改版导致模板失配"类问题。
        # 由 GUI 复选框控制，默认关闭，避免日常运行时产生大量日志。
        self.match_log_enabled = match_log_enabled
        self._match_log_state = {}      # {模板名: (状态桶, 上次打印时间)}
        self.MATCH_LOG_INTERVAL = 20    # 同一模板状态不变时的最短重复间隔(秒)
        self.MATCH_LOG_NEAR = 0.28      # 低于阈值但在该范围内记为"接近阈值"(重点诊断信号)
        # 模式状态机日志节流：同一状态键 10 秒内只打印一次，避免主循环刷屏。
        # 主线等分支以前完全没有日志，模板失配时用户只能看到"一直点战斗"却无从排查。
        self._branch_log_state = {}
        # 主线卡关页：难度是否已确认。离开页面时清零，下次进页只点一次普通标签。
        self.mainline_difficulty_ready = False
        self.mainline_last_start_ts = 0
        # 抢队：点间隔 + 按「新队伍出现」统计成功率（旧队空点不计入）
        self.recruit_click_interval = max(0.01, float(recruit_click_interval))
        self._recruit_prev_ys = set()
        self._recruit_pending_since = None
        self._recruit_new = 0
        self._recruit_ok = 0
        self._recruit_fail = 0
        self.RECRUIT_RACE_SEC = 2.0
        self.RECRUIT_Y_BUCKET = 20
        # 穷B：本局点过结算返回后置位。战后还在原房间时不要再空等房主。
        # 初始 False：脚本启动时人已经在房间，仍旧等房主开局。
        self._huanqiu_leave_after_clear = False
        # 置位之后是否已经看见过环球房间。结算页刚点返回时房间模板还是假的，不能立刻清标记。
        self._huanqiu_leave_seen_room = False
        self._preload_templates()

        self._screenshot_bgr = None
        self._screenshot_time = 0
        self._screenshot_ttl = 0.1
        # 匹配/OCR 耗时账本：供 [巡检] 对比改前改后（战斗内层为主）
        self._match_stat_calls = 0
        self._match_stat_ms = 0.0
        self._ocr_stat_calls = 0
        self._ocr_stat_ms = 0.0

        os.makedirs(self.screenshot_dir, exist_ok=True)

    def _preload_templates(self):
        """预加载所有模板图像到内存缓存"""
        if not os.path.exists(self.template_dir):
            print(f"模板目录不存在: {self.template_dir}")
            return

        loaded_count = 0
        skipped_count = 0
        for filename in os.listdir(self.template_dir):
            if filename.lower().endswith((".png", ".jpg", ".jpeg")):
                template_path = os.path.join(self.template_dir, filename)
                template = cv2.imread(template_path)
                if template is None:
                    continue
                # 跳过超大模板（如battling-stop.png是2160x2160全屏大图）：
                # 它们比任何游戏窗口截图都大，matchTemplate永远用不上，还浪费内存和加载时间
                h, w = template.shape[:2]
                if h > 2000 or w > 2000:
                    skipped_count += 1
                    continue
                self.template_cache[filename] = template
                loaded_count += 1

        print(f"模板预加载完成: {loaded_count} 个模板已加载到内存" + (f"，跳过 {skipped_count} 个超大模板" if skipped_count else ""))

    # ==================== 后台模式基础设施 ====================

    def _get_hwnd(self):
        """获取并缓存游戏窗口句柄（同名多窗时按 window_channel 优先）"""
        if self.hwnd and win32gui.IsWindow(self.hwnd):
            return self.hwnd
        self.hwnd = find_game_hwnd(self.game_title, self.window_channel)
        return self.hwnd


    def _post_mouse(self, x, y, msg, wparam):
        """向游戏窗口客户区发送鼠标消息（屏幕坐标 -> 客户区坐标）"""
        hwnd = self._get_hwnd()
        if not hwnd:
            return
        client_x, client_y = win32gui.ScreenToClient(hwnd, (int(x), int(y)))
        # 手动打包lparam（部分pywin32版本没有MAKELPARAM）
        lparam = (client_y & 0xFFFF) << 16 | (client_x & 0xFFFF)
        win32gui.PostMessage(hwnd, msg, wparam, lparam)

    def _post_click(self, x, y, press_delay=0.05):
        """后台点击：发送鼠标按下/抬起消息，不移动真实鼠标"""
        self._post_mouse(x, y, win32con.WM_MOUSEMOVE, 0)
        time.sleep(0.02)
        self._post_mouse(x, y, win32con.WM_LBUTTONDOWN, win32con.MK_LBUTTON)
        time.sleep(press_delay)
        self._post_mouse(x, y, win32con.WM_LBUTTONUP, 0)

    def _post_drag(self, x1, y1, x2, y2, duration=0.3):
        """后台拖动：分步发送鼠标消息模拟滑动（减速收尾，松开后不触发惯性滚动）"""
        steps = 12
        delay = max(0.01, duration / steps)
        self._post_mouse(x1, y1, win32con.WM_MOUSEMOVE, 0)
        time.sleep(0.05)
        self._post_mouse(x1, y1, win32con.WM_LBUTTONDOWN, win32con.MK_LBUTTON)
        time.sleep(0.05)
        # ease-out：先快后慢，接近终点时速度趋近0
        for i in range(1, steps + 1):
            t = 1 - (1 - i / steps) ** 2
            cur_x = x1 + (x2 - x1) * t
            cur_y = y1 + (y2 - y1) * t
            self._post_mouse(cur_x, cur_y, win32con.WM_MOUSEMOVE, win32con.MK_LBUTTON)
            time.sleep(delay)
        # 在终点按住不动片刻，让速度彻底归零后再松开，避免页面继续滑动
        for _ in range(3):
            self._post_mouse(x2, y2, win32con.WM_MOUSEMOVE, win32con.MK_LBUTTON)
            time.sleep(0.05)
        self._post_mouse(x2, y2, win32con.WM_LBUTTONUP, 0)

    def _post_key(self, key, presses=1, interval=0.1):
        """后台按键：向窗口发送键盘消息"""
        hwnd = self._get_hwnd()
        if not hwnd:
            return

        # 键名 -> 虚拟键码映射
        key_map = {
            "esc": win32con.VK_ESCAPE,
            "enter": win32con.VK_RETURN,
            "return": win32con.VK_RETURN,
            "space": win32con.VK_SPACE,
            "backspace": win32con.VK_BACK,
            "delete": win32con.VK_DELETE,
            "del": win32con.VK_DELETE,
            "tab": win32con.VK_TAB,
            "up": win32con.VK_UP,
            "down": win32con.VK_DOWN,
            "left": win32con.VK_LEFT,
            "right": win32con.VK_RIGHT,
        }
        vk = key_map.get(key.lower())
        if vk is None and len(key) == 1:
            vk = ord(key.upper())

        if vk is None:
            # 无法映射的键回退前台模式
            print(f"按键 {key} 无法后台发送，使用前台模式")
            pyautogui.press(key, presses=presses, interval=interval)
            return

        lparam_down = 1 | (win32api.MapVirtualKey(vk, 0) << 16)
        lparam_up = lparam_down | (1 << 30) | (1 << 31)
        for _ in range(presses):
            win32gui.PostMessage(hwnd, win32con.WM_KEYDOWN, vk, lparam_down)
            win32gui.PostMessage(hwnd, win32con.WM_CHAR, vk, lparam_down)
            time.sleep(max(0.05, interval))
            win32gui.PostMessage(hwnd, win32con.WM_KEYUP, vk, lparam_up)
            print(f"后台按下按键: {key}")

    def _restore_foreground(self, target_hwnd):
        """把前台还给指定窗口（AttachThreadInput绕过前台锁定限制）
        注意：pywin32 312 的 win32api 没有 AttachThreadInput，必须走 ctypes.user32"""
        if not target_hwnd or not win32gui.IsWindow(target_hwnd) or win32gui.IsIconic(target_hwnd):
            return
        try:
            cur_thread = win32api.GetCurrentThreadId()
            fg = win32gui.GetForegroundWindow()
            threads = set()
            for hwnd in (fg, target_hwnd):
                if hwnd:
                    tid, _ = win32process.GetWindowThreadProcessId(hwnd)
                    if tid and tid != cur_thread:
                        threads.add(tid)
            # 用ctypes调用user32.AttachThreadInput（win32api没有这个函数）
            for tid in threads:
                ctypes.windll.user32.AttachThreadInput(cur_thread, tid, True)
            try:
                win32gui.SetForegroundWindow(target_hwnd)
                win32gui.BringWindowToTop(target_hwnd)
            finally:
                for tid in threads:
                    ctypes.windll.user32.AttachThreadInput(cur_thread, tid, False)
        except Exception as e:
            # 不再静默吞掉：至少打一次日志便于排查
            now = time.time()
            if now - getattr(self, "_last_fg_log", 0) >= 5:
                self._last_fg_log = now
                print(f"归还焦点失败: {e}")





    def _ensure_noactivate(self):
        """给游戏窗口加WS_EX_NOACTIVATE样式，从根源上禁止它激活自己置顶
        （微信调用SetForegroundWindow会直接失败，不会闪现窗口；游戏窗口关闭重开后自动重新应用）"""
        hwnd = self._get_hwnd()
        if not hwnd or hwnd == self._noactivate_hwnd:
            return
        try:
            exstyle = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
            # WS_EX_APPWINDOW保证加了防激活样式后任务栏图标仍然显示
            win32gui.SetWindowLong(
                hwnd,
                win32con.GWL_EXSTYLE,
                exstyle | win32con.WS_EX_NOACTIVATE | win32con.WS_EX_APPWINDOW,
            )
            self._noactivate_hwnd = hwnd
            self._orig_exstyle = exstyle
            print("已为游戏窗口启用防激活(WS_EX_NOACTIVATE)，它将无法再抢前台")
        except Exception as e:
            print(f"设置防激活样式失败: {e}")

    def _remove_noactivate(self):
        """脚本停止时恢复游戏窗口原始样式，方便用户手动操作游戏"""
        hwnd = self._noactivate_hwnd
        if not hwnd:
            return
        try:
            if win32gui.IsWindow(hwnd):
                win32gui.SetWindowLong(hwnd, win32con.GWL_EXSTYLE, self._orig_exstyle)
            print("已恢复游戏窗口原始样式")
        except Exception:
            pass
        finally:
            self._noactivate_hwnd = None
            self._orig_exstyle = None

    def _is_above_foreground(self, hwnd, fg):
        """判断游戏窗口是否叠在当前前台窗口之上（未激活但被单独置顶的情况）"""
        if not fg or fg == hwnd:
            return False
        h = win32gui.GetTopWindow(None)
        while h:
            if h == hwnd:
                return True
            if h == fg:
                return False
            h = win32gui.GetWindow(h, win32con.GW_HWNDNEXT)
        return False

    def _push_game_down(self, hwnd, restore_focus):
        """把游戏窗口压回窗口堆叠底部"""
        # 只在用户最近3秒内真实点击过游戏窗口时才不压制（用户在主动操作游戏）。
        # 鼠标只是悬停不算——游戏窗口占屏幕很大，悬停很常见，不能因此跳过压制。
        try:
            if self._last_click_pos and time.time() - self._last_click_time <= 3:
                l, t, r, b = win32gui.GetWindowRect(hwnd)
                cx, cy = self._last_click_pos
                if l <= cx <= r and t <= cy <= b:
                    return
        except Exception:
            pass
        flags = win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOACTIVATE
        try:
            win32gui.SetWindowPos(hwnd, win32con.HWND_NOTOPMOST, 0, 0, 0, 0, flags)
            win32gui.SetWindowPos(hwnd, win32con.HWND_BOTTOM, 0, 0, 0, 0, flags)
            if restore_focus:
                self._restore_foreground(self._last_foreground)
            # 日志节流：同一消息最多2秒打一次，避免刷屏
            now = time.time()
            if now - getattr(self, "_last_push_log", 0) >= 2:
                self._last_push_log = now
                print("检测到游戏窗口抢前台，已压回后台")
        except Exception:
            pass

    def _keep_game_background(self):
        """兜底监测：万一游戏窗口仍抢到前台或被单独置顶，立刻压回"""
        hwnd = self._get_hwnd()
        if not hwnd:
            return
        fg = win32gui.GetForegroundWindow()
        if fg == hwnd:
            # 抢到前台：压回底部并归还焦点
            self._push_game_down(hwnd, restore_focus=True)
        else:
            if fg:
                # 记录用户当前正在使用的窗口，供抢前台时归还焦点
                self._last_foreground = fg
            if self._is_above_foreground(hwnd, fg):
                # 仅置顶未激活：压回底部即可，焦点没丢
                self._push_game_down(hwnd, restore_focus=False)

    def _ensure_hidden(self):
        """把游戏窗口移到屏幕外隐藏：彻底不打扰用户、不闪烁，
        而PrintWindow截图和模板识别不受窗口位置影响（已验证屏幕外识别正常）。
        微信偶尔会恢复/缩放窗口，这里持续强制移回屏幕外并保持正确尺寸。"""
        hwnd = self._get_hwnd()
        if not hwnd:
            return
        try:
            # 用户请求临时查看窗口（按快捷键后几秒内不隐藏）
            if getattr(self, "_peek_until", 0) and time.time() < self._peek_until:
                if win32gui.IsIconic(hwnd):
                    win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
                return

            # 最小化窗口无法截图，先恢复（恢复后可能回屏幕内，下一轮再藏）
            if win32gui.IsIconic(hwnd):
                win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
                time.sleep(0.3)
                return

            left, top, right, bottom = win32gui.GetWindowRect(hwnd)
            win_w, win_h = right - left, bottom - top

            # 目标：放在虚拟屏幕左边界之外（屏幕外左侧），保持542x1010客户区尺寸
            vx = win32api.GetSystemMetrics(76)  # SM_XVIRTUALSCREEN
            target_x = vx - 3000

            # 已在屏幕外且尺寸正确：无需操作
            if right <= vx and left >= target_x - 100:
                return

            # 窗口被微信恢复/缩放/移到别处：重新藏起来
            # 记录原始位置（仅第一次，供停止脚本时恢复）
            if not self._hidden_orig_pos:
                # 若窗口此刻是最小化(-32000)或屏幕外，先恢复/记录一个合理位置，
                # 避免停止脚本后窗口回不到屏幕内
                if left <= -30000 or top <= -30000:
                    self._hidden_orig_pos = (100, 100)
                else:
                    self._hidden_orig_pos = (left, top)

            # 强制正确尺寸（542x1010客户区 = 约558x1048窗口含边框）
            client_rect = win32gui.GetClientRect(hwnd)
            border_w = win_w - client_rect[2]
            border_h = win_h - client_rect[3]
            target_w = 542 + max(0, border_w)
            target_h = 1010 + max(0, border_h)

            win32gui.MoveWindow(hwnd, target_x, vy if (vy := win32api.GetSystemMetrics(77)) else 0, target_w, target_h, True)
            self._hidden_hwnd = hwnd
            # 日志节流：避免每次检测都打印
            now = time.time()
            if now - getattr(self, "_last_hide_log", 0) >= 5:
                self._last_hide_log = now
                print("已将游戏窗口移到屏幕外隐藏（停止脚本后自动移回）")
        except Exception as e:
            print(f"隐藏游戏窗口失败: {e}")

    def _restore_window_state(self):
        """脚本停止/进程退出：把游戏窗口移回原位置并恢复原始样式"""
        hwnd = self._hidden_hwnd
        if hwnd and self._hidden_orig_pos and win32gui.IsWindow(hwnd):
            try:
                # 若窗口当前被移出屏幕，先恢复到屏幕内原位置，并恢复542x1010推荐尺寸
                cur = win32gui.GetWindowRect(hwnd)
                client_rect = win32gui.GetClientRect(hwnd)
                border_w = (cur[2]-cur[0]) - client_rect[2]
                border_h = (cur[3]-cur[1]) - client_rect[3]
                target_w = 542 + max(0, border_w)
                target_h = 1010 + max(0, border_h)
                win32gui.MoveWindow(
                    hwnd,
                    self._hidden_orig_pos[0],
                    self._hidden_orig_pos[1],
                    target_w,
                    target_h,
                    True,
                )
                print("游戏窗口已移回屏幕")
            except Exception:
                pass
        self._hidden_hwnd = None
        self._hidden_orig_pos = None
        self._remove_noactivate()

    def _suppress_loop(self):
        """压制线程：隐藏窗口+防激活+焦点监测，游戏窗口抢前台时立即压制"""
        tick = 0
        while self.running:
            try:
                self._ensure_hidden()
                if tick % 10 == 0:
                    # 慢速任务(约0.5秒一次)：防激活样式 + Z序兜底检查
                    self._ensure_noactivate()
                    self._keep_game_background()
                else:
                    # 快速焦点监测(0.05秒一次)：游戏抢到前台立即压回并归还焦点
                    hwnd = self._get_hwnd()
                    if hwnd:
                        fg = win32gui.GetForegroundWindow()
                        if fg == hwnd:
                            self._push_game_down(hwnd, restore_focus=True)
                        elif fg:
                            self._last_foreground = fg
            except Exception:
                pass
            tick += 1
            time.sleep(0.05)
        # 脚本停止：恢复游戏窗口位置和样式
        self._restore_window_state()

    def _capture_window(self):
        """后台截图：PrintWindow抓取窗口内容（窗口可被遮挡，不能最小化）"""
        hwnd = self._get_hwnd()
        if not hwnd:
            return None

        left, top, right, bottom = win32gui.GetWindowRect(hwnd)
        win_w, win_h = right - left, bottom - top
        if win_w <= 0 or win_h <= 0:
            return None

        hwnd_dc = win32gui.GetWindowDC(hwnd)
        mfc_dc = win32ui.CreateDCFromHandle(hwnd_dc)
        save_dc = mfc_dc.CreateCompatibleDC()
        bitmap = win32ui.CreateBitmap()
        bitmap.CreateCompatibleBitmap(mfc_dc, win_w, win_h)
        save_dc.SelectObject(bitmap)

        # PW_RENDERFULLCONTENT(2)对Chromium/DirectX渲染的窗口有效，失败则回退标准模式
        if not ctypes.windll.user32.PrintWindow(hwnd, save_dc.GetSafeHdc(), 2):
            ctypes.windll.user32.PrintWindow(hwnd, save_dc.GetSafeHdc(), 0)

        bmp_info = bitmap.GetInfo()
        # 必须传True才返回bytes，不传返回tuple会导致np.frombuffer报错
        bmp_str = bitmap.GetBitmapBits(True)
        img = np.frombuffer(bmp_str, dtype=np.uint8).reshape(
            bmp_info["bmHeight"], bmp_info["bmWidth"], 4
        )
        img = cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)

        win32gui.DeleteObject(bitmap.GetHandle())
        save_dc.DeleteDC()
        mfc_dc.DeleteDC()
        win32gui.ReleaseDC(hwnd, hwnd_dc)

        # 裁剪出客户区，保证截图左上角与self.game_window坐标一致
        client_rect = win32gui.GetClientRect(hwnd)
        client_origin = win32gui.ClientToScreen(hwnd, (0, 0))
        client_w, client_h = client_rect[2], client_rect[3]
        off_x = client_origin[0] - left
        off_y = client_origin[1] - top

        # DPI缩放时位图像素与窗口逻辑尺寸不一致，按比例换算裁剪区域
        scale_x = bmp_info["bmWidth"] / win_w
        scale_y = bmp_info["bmHeight"] / win_h
        x0 = int(off_x * scale_x)
        y0 = int(off_y * scale_y)
        x1 = int((off_x + client_w) * scale_x)
        y1 = int((off_y + client_h) * scale_y)
        img = img[max(0, y0):y1, max(0, x0):x1]

        # 统一缩放到客户区逻辑尺寸，保证模板匹配坐标系一致
        if img.shape[1] != client_w or img.shape[0] != client_h:
            img = cv2.resize(img, (client_w, client_h))

        # 刷新窗口位置（窗口被拖动后依然有效）
        self.game_window = (client_origin[0], client_origin[1], client_w, client_h)
        return img

    def find_game_window(self):
        """查找游戏窗口（后台模式下不抢占前台）"""
        hwnd = self._get_hwnd()
        if hwnd:
            if not self.background_mode:
                win32gui.SetForegroundWindow(hwnd)
            left, top, right, bottom = win32gui.GetWindowRect(hwnd)
            self.game_window = (left, top, right - left, bottom - top)
            label = WINDOW_CHANNEL_LABELS.get(self.window_channel, self.window_channel)
            print(f"找到游戏窗口[{label}]: {self.game_window}")
            return True
        else:
            print("未找到游戏窗口")
            return False

    def resize_game_window(self, width=542, height=1010):
        """调整游戏窗口大小，并确保窗口处于屏幕内可见位置（便于PrintWindow截图）"""
        hwnd = find_game_hwnd(self.game_title, self.window_channel)
        if hwnd:
            self.hwnd = hwnd
            # 最小化窗口无法调整，先恢复
            if win32gui.IsIconic(hwnd):
                win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
                time.sleep(0.3)
            # 获取当前窗口位置
            left, top, right, bottom = win32gui.GetWindowRect(hwnd)
            # 计算窗口边框和标题栏的大小
            # 先获取客户区大小
            client_rect = win32gui.GetClientRect(hwnd)
            client_width = client_rect[2] - client_rect[0]
            client_height = client_rect[3] - client_rect[1]
            # 计算边框和标题栏的总大小
            border_width = (right - left) - client_width
            border_height = (bottom - top) - client_height
            # 计算需要设置的窗口总大小
            window_width = width + border_width
            window_height = height + border_height
            # 若窗口被移出屏幕外，放回屏幕内可见位置（主屏居中偏右上）
            vx = win32api.GetSystemMetrics(76)
            vy = win32api.GetSystemMetrics(77)
            vw = win32api.GetSystemMetrics(78)
            vh = win32api.GetSystemMetrics(79)
            if right <= vx or bottom <= vy or left >= vx + vw or top >= vy + vh:
                left = vx + vw - window_width - 40
                top = vy + 40
                if left < vx:
                    left = vx
            # 设置新的窗口大小
            win32gui.MoveWindow(hwnd, left, top, window_width, window_height, True)
            # 更新游戏窗口信息
            self.game_window = (left, top, width, height)
            print(f"游戏窗口已调整为: {self.game_window}")
            return True
        else:
            print("未找到游戏窗口，无法调整大小")
            return False

    def find_fullscreen_window(self):
        """查找全屏幕窗口"""
        # 使用pyautogui获取屏幕尺寸，更简单可靠
        try:
            # 获取主屏幕尺寸
            width, height = pyautogui.size()
            left, top = 0, 0
            self.game_window = (left, top, width, height)
            print(f"全屏幕窗口: {self.game_window}")
            return True
        except Exception as e:
            print(f"获取屏幕尺寸时出错: {e}")
            # 如果pyautogui失败，尝试使用win32gui的基本方法
            try:
                width = win32gui.GetSystemMetrics(0)  # SM_CXSCREEN
                height = win32gui.GetSystemMetrics(1)  # SM_CYSCREEN
                left, top = 0, 0
                self.game_window = (left, top, width, height)
                print(f"使用备用方法获取全屏幕窗口: {self.game_window}")
                return True
            except Exception as e2:
                print(f"备用方法也失败: {e2}")
                return False

    def take_screenshot(self, force_new=False):
        """截取游戏窗口画面（支持缓存，返回BGR格式）"""
        now = time.time()

        if not force_new and self._screenshot_bgr is not None:
            if (now - self._screenshot_time) <= self._screenshot_ttl:
                return self._screenshot_bgr

        if not self.game_window:
            if not self.find_game_window():
                return None

        if self.background_mode and self._get_hwnd():
            # 后台模式：PrintWindow截图，窗口可被遮挡
            img = self._capture_window()
        else:
            screenshot = pyautogui.screenshot(region=self.game_window)
            img = cv2.cvtColor(np.array(screenshot), cv2.COLOR_RGB2BGR)

        if img is None:
            return None
        self._screenshot_bgr = img
        self._screenshot_time = now
        return self._screenshot_bgr

    def save_screenshot(self, filename=None):
        """保存截图"""
        img = self.take_screenshot()
        if img is not None:
            if not filename:
                filename = f"{self.screenshot_dir}/{int(time.time())}.png"
            cv2.imwrite(filename, img)
            print(f"截图已保存: {filename}")
            return filename
        return None

    def find_template(self, template_name, threshold=0.8):
        """在游戏窗口中查找模板图像"""
        if template_name in self.template_cache:
            template = self.template_cache[template_name]
        else:
            template_path = os.path.join(self.template_dir, template_name)
            template = cv2.imread(template_path)
            if template is not None:
                self.template_cache[template_name] = template

        if template is None:
            print(f"无法加载模板: {template_name}")
            return None

        img = self.take_screenshot()
        if img is None:
            return None

        t_h, t_w = template.shape[:2]
        i_h, i_w = img.shape[:2]
        # 模板比截图还大：OpenCV matchTemplate要求模板<=截图，否则断言崩溃。
        # 这种情况说明窗口太小或模板异常（如battling-stop.png是2160x2160大图），直接跳过。
        if t_h > i_h or t_w > i_w:
            return None

        t0 = time.perf_counter()
        result = cv2.matchTemplate(img, template, cv2.TM_CCOEFF_NORMED)
        min_val, max_val, min_loc, max_loc = cv2.minMaxLoc(result)
        self._note_match_cost(time.perf_counter() - t0)

        # 匹配诊断日志（节流）：命中 或 接近阈值时记录，避免逐帧刷屏
        if self.match_log_enabled:
            self._log_match_score(template_name, max_val, threshold, max_loc)

        if max_val >= threshold:
            h, w = template.shape[:2]
            center_x = self.game_window[0] + max_loc[0] + w // 2
            center_y = self.game_window[1] + max_loc[1] + h // 2
            return (center_x, center_y)

        return None

    def _log_match_score(self, name, score, threshold, max_loc):
        """节流输出匹配分数：只记录命中或接近阈值的情况。
        命中状态翻转或分数档位变化时立即记录，否则按 MATCH_LOG_INTERVAL 间隔记录。"""
        if not self.match_log_enabled:
            return
        hit = score >= threshold
        near = (not hit) and score >= threshold - self.MATCH_LOG_NEAR
        if not (hit or near):
            return

        # 命中/未命中 + 分数档位(0.05一档)，作为节流的状态标识
        bucket = (hit, round(score * 20))
        now = time.time()
        prev = self._match_log_state.get(name)
        # 单步调试时不节流：用户每点一次"下一步"就要看到完整匹配分数，
        # 否则相同分数档位被压制，看起来像"卡住没反应"。
        if prev and prev[0] == bucket and now - prev[1] < self.MATCH_LOG_INTERVAL and not self.debug_mode:
            return
        self._match_log_state[name] = (bucket, now)

        tag = "命中" if hit else "接近阈值(未点击)"
        print(f"[匹配] {name:<22s} {score:.3f}/{threshold:.2f} {tag} @({max_loc[0]},{max_loc[1]})")

    def _log_throttled(self, key, msg, interval=10):
        """模式状态机日志节流：同一 key 在 interval 秒内只打印一次。"""
        now = time.time()
        if now - self._branch_log_state.get(key, 0) < interval:
            return
        self._branch_log_state[key] = now
        print(msg)

    def find_all_templates(self, template_name, threshold=0.8):
        """在游戏窗口中查找所有匹配的模板图像位置"""
        if template_name in self.template_cache:
            template = self.template_cache[template_name]
        else:
            template_path = os.path.join(self.template_dir, template_name)
            template = cv2.imread(template_path)
            if template is not None:
                self.template_cache[template_name] = template

        if template is None:
            print(f"无法加载模板: {template_name}")
            return []

        img = self.take_screenshot()
        if img is None:
            return []

        t_h, t_w = template.shape[:2]
        i_h, i_w = img.shape[:2]
        # 模板比截图还大：OpenCV matchTemplate要求模板<=截图，否则断言崩溃，直接跳过
        if t_h > i_h or t_w > i_w:
            return []

        t0 = time.perf_counter()
        result = cv2.matchTemplate(img, template, cv2.TM_CCOEFF_NORMED)
        self._note_match_cost(time.perf_counter() - t0)

        locations = np.where(result >= threshold)
        matches = []

        h, w = template.shape[:2]

        for pt in zip(*locations[::-1]):
            center_x = self.game_window[0] + pt[0] + w // 2
            center_y = self.game_window[1] + pt[1] + h // 2
            matches.append((center_x, center_y))

        return matches

    def click(self, x, y, duration=0.2, human_like=True):
        """模拟鼠标点击"""
        if human_like:
            # 添加随机偏移，模拟人类点击
            x += random.randint(-5, 5)
            y += random.randint(-5, 5)

        if self.background_mode and self._get_hwnd():
            # 后台模式：发送鼠标消息，不占用真实鼠标
            self._post_click(x, y)
            return

        duration += random.uniform(-0.1, 0.1)
        duration = max(0.1, duration)
        pyautogui.moveTo(x, y, duration=duration)
        pyautogui.click()
        # print(f"点击位置: ({x}, {y})")

    def click_fast(self, x, y):
        """快速点击（后台模式发送消息，前台模式直接发送鼠标事件）"""
        if self.background_mode and self._get_hwnd():
            self._post_click(x, y, press_delay=0.02)
            return
        win32api.SetCursorPos((int(x), int(y)))
        win32api.mouse_event(win32con.MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
        win32api.mouse_event(win32con.MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)

    def click_fast_batch(self, positions, interval=0.05):
        """批量后台点击多个位置（仅 PostMessage，不移动真实鼠标）"""
        for x, y in positions:
            self.click_fast(x, y)
            time.sleep(interval)

    def swipe_up(self, distance=200, duration=0.3):
        """在游戏窗口中间位置按住鼠标向上滑动，页面上划指定像素"""
        if not self.game_window:
            if not self.find_game_window():
                return
        left, top, width, height = self.game_window
        center_x = left + width // 2
        start_y = top + height // 2
        end_y = start_y - distance

        if self.background_mode and self._get_hwnd():
            # 后台模式：发送拖动消息
            self._post_drag(center_x, start_y, center_x, end_y, duration)
            self._wait_render(1.5)
            return

        pyautogui.moveTo(center_x, start_y, duration=0.1)
        pyautogui.mouseDown()
        # ease-out减速收尾，终点停顿后再松开，避免页面惯性滑动
        pyautogui.moveTo(center_x, end_y, duration=duration, tween=pyautogui.easeOutQuad)
        time.sleep(0.15)
        pyautogui.mouseUp()
        self._wait_render(1.5)

    def _wait_render(self, seconds, step=0.1):
        """等待页面渲染，但 ESC 停止后立刻返回（分片检查 running）。"""
        deadline = time.time() + seconds
        while self.running and time.time() < deadline:
            time.sleep(min(step, max(0, deadline - time.time())))

    def swipe_down(self, distance=200):
        """在游戏窗口中间向下滑动（用于征挑战按钮被滑出顶部时回拉）。"""
        self.swipe_up(-distance)

    def press_key(self, key, presses=1, interval=0.1, human_like=True):
        """模拟按键"""
        if human_like:
            interval += random.uniform(-0.05, 0.05)
            interval = max(0.05, interval)

        if self.background_mode and self._get_hwnd():
            # 后台模式：向窗口发送键盘消息
            self._post_key(key, presses, interval)
            return

        pyautogui.press(key, presses=presses, interval=interval)
        print(f"按下按键: {key}")

    def click_template(self, template_name, sleep_after=0.05):
        """查找并点击单个模板"""
        pos = self.find_template(template_name)
        if pos:
            self.click(*pos)
            if sleep_after > 0:
                time.sleep(sleep_after)
            return True
        return False

    def click_first_template(self, template_names, sleep_after=0.05):
        """查找并点击第一个匹配的模板"""
        for template_name in template_names:
            pos = self.find_template(template_name)
            if pos:
                self.click(*pos)
                if sleep_after > 0:
                    time.sleep(sleep_after)
                return True
        return False

    def find_click_receive(self):
        """判断能否点击领取按钮；点到返回 True。"""
        return self.click_template("receive.png")

    def find_click_im(self):
        """判断能否点击环球页面"""
        self.click_template("im.png")

    def find_click_continue(self):
        """判断能否点击继续按钮"""
        self.click_template("click-continue.png")

    def find_team_up(self):
        """判断能否发现队伍页面"""
        return self.find_template("recruitment-1.png")

    def _recruit_y_keys(self, positions):
        b = self.RECRUIT_Y_BUCKET
        return {int(round(y / b)) for _, y in positions}

    def _recruit_note_new(self, positions):
        """上一帧没有、本帧新出现的环球位 → 记一次新队机会（已在抢窗口内则不重复计）"""
        keys = self._recruit_y_keys(positions)
        new_keys = keys - self._recruit_prev_ys
        self._recruit_prev_ys = keys
        if not new_keys:
            return
        if self._recruit_pending_since is not None:
            return
        self._recruit_pending_since = time.time()
        self._recruit_new += 1
        print(
            f"[抢队] 新队伍 #{self._recruit_new} "
            f"(间隔 {self.recruit_click_interval:.2f}s)"
        )

    def _recruit_settle(self, in_team):
        """结算进行中的新队窗口：进队=成功，超时=失败"""
        if self._recruit_pending_since is None:
            return False
        now = time.time()
        if in_team:
            self._recruit_ok += 1
            self._recruit_pending_since = None
            self._print_recruit_stats("抢中")
            return True
        if now - self._recruit_pending_since >= self.RECRUIT_RACE_SEC:
            self._recruit_fail += 1
            self._recruit_pending_since = None
            self._print_recruit_stats("未中")
        return False

    def _print_recruit_stats(self, event=None):
        n = self._recruit_new
        ok = self._recruit_ok
        rate = (100.0 * ok / n) if n else 0.0
        prefix = f"[抢队] {event} · " if event else "[抢队] "
        print(
            f"{prefix}新队 {n} · 抢中 {ok} · "
            f"未中 {self._recruit_fail} · 成功率 {rate:.0f}% · "
            f"间隔 {self.recruit_click_interval:.2f}s"
        )

    def find_click_recruitment(self):
        while True and self.running:
            """判断能否点击招募页面"""
            team_up = self.find_team_up()
            if not team_up:
                recruitments = ["recruitment.png"]
                in_recruitment = False
                for recruitment in recruitments:
                    xy = self.find_template(recruitment)
                    if xy:
                        self.click(*xy)
                        in_recruitment = True
                        break
                if not in_recruitment:
                    print("未找到招募页面")
                    return False
            self.find_click_reconnection()
            for i in range(20):
                if not self.running:
                    break
                try:
                    huanqiu_positions = self.find_all_templates("huanqiu.png")
                    if huanqiu_positions:
                        self._recruit_note_new(huanqiu_positions)
                        # 使用快速点击方法点击所有找到的环球按钮
                        positions = []
                        for pos in huanqiu_positions:
                            pos = (pos[0] + 150, pos[1])
                            positions.append(pos)
                        if positions:
                            # 倒序连点，间隔可配，优先抢队速度
                            positions.reverse()
                            self.click_fast_batch(
                                positions, interval=self.recruit_click_interval
                            )
                        if self._recruit_settle(self.find_in_huanqiu_team()):
                            return True
                    else:
                        self._recruit_prev_ys = set()
                        if self._recruit_settle(self.find_in_huanqiu_team()):
                            return True
                        leave_button = self.find_leave_button()
                        if leave_button:
                            if not self.find_in_huanqiu_team():
                                self.click(*leave_button)
                                time.sleep(0.04)
                                self.find_click_sure()
                        # 不打深渊
                        if self.find_double_abyss():
                            self.find_click_dont_battle_return()
                    self._recruit_settle(False)
                except Exception:
                    # 兜底：单次异常不影响主循环，节流打印
                    now = time.time()
                    if now - getattr(self, "_last_recruit_log", 0) >= 5:
                        self._last_recruit_log = now
                        print("查找环球按钮时出错")
        return False

    def find_in_huanqiu_team(self):
        """是否在环球队伍"""
        huanqiu_team = self.find_template("in-huanqiu-team.png")
        if huanqiu_team:
            return True
        return False

    def _wait_huanqiu_host(self, seconds=30, step=0.4):
        """刚进环球队后等房主开局。最多 seconds 秒，看到战斗或开始按钮、或停止即返回。"""
        start = time.time()
        deadline = start + seconds
        while self.running and time.time() < deadline:
            if self.find_battling():
                break
            if self.find_template("battle.png") or self.find_template("battle-1.png"):
                break
            remain = deadline - time.time()
            if remain <= 0:
                break
            self._wait_render(min(step, remain))
        return time.time() - start

    def _huanqiu_poor_after_recruit(self, joined, in_room):
        """穷B抢队之后：刚进队才等房主，战后原房间直接交给调用方离房。

        返回 (等待秒数, 是否走了等房主)。
        """
        waited, did_wait = 0.0, False
        if joined:
            # 刚抢进队必须先清战后离房标记，否则打完再抢到的新队也会被马上退出。
            self._huanqiu_leave_after_clear = False
            self._huanqiu_leave_seen_room = False
            waited = self._wait_huanqiu_host()
            did_wait = True
        elif in_room and self._huanqiu_leave_after_clear:
            # 战后还在原房间：不等。调用方在没有开始按钮时点 return-1。
            self._huanqiu_leave_seen_room = True
        elif not in_room:
            # 看见过战后房间之后，模板变为假才算离开。
            # 离开确认框还在时保留标记，盖住「这轮 return-1、下轮 find_click_sure」。
            # 结算页刚点返回、还没回到房间时也不清。
            if self._huanqiu_leave_seen_room and not self.find_template("sure.png"):
                self._huanqiu_leave_after_clear = False
                self._huanqiu_leave_seen_room = False
        else:
            # 标记初始为假：脚本启动时人已经在房间，仍等房主开局。
            waited = self._wait_huanqiu_host()
            did_wait = True
        return waited, did_wait

    def find_team_full(self):
        """环球队伍是否已满员：出现「关卡人数已满」横幅（好友已进房）。"""
        return self.find_template("team-full-banner.png", 0.9) is not None

    def find_click_home_close(self):
        """判断能否点击关闭按钮；点到返回 True。"""
        return self.click_first_template(
            [
                "home-close.png",
                "home-close-1.png",
                "home-close-2-text.png",
                "home-close-2.png",
            ]
        )

    def find_click_close(self):
        """判断能否点击关闭按钮"""
        return self.click_first_template(
            [
                "close.png",
                "auto-close.png",
                "battling-4.png",
            ]
        )

    def find_click_reconnection(self):
        """判断能否点击重新连接按钮"""
        self.click_template("reconnection.png")

    def find_huanqiu(self):
        """判断能否发现环球按钮"""
        return self.find_template("huanqiu.png")

    def find_click_start_button(self):
        """判断能否点击战斗按钮"""
        return self.click_first_template(["battle.png", "battle-1.png"])

    def find_click_sure(self):
        """判断能否点击确定按钮"""
        self.click_template("sure.png")

    def find_click_auto_close(self):
        """判断能否点击继续战斗按钮"""
        self.click_template("auto-close.png")

    def _card_offsets_4(self):
        """4选2：卡位图标中心相对「选择技能」锚点（542x1010 实测）。"""
        return [(-195, 151), (-65, 151), (65, 151), (195, 151)]

    def _card_offsets_3_band_icon(self):
        """3选1 全模式通用：带状 ROI 中心，兼容小卡/大卡两套布局。

        实测两套（锚点均为「选择技能」标题中心）：
          小卡：锚点 ay≈195，图标中心 y≈+278（翻牌前 / 元素专属三选一）
          大卡：锚点 ay≈275，图标中心 y≈+205（翻牌后 / 局内升级三选一）
        旧版元素试炼写死 ±150/+278，遇到大卡(锚点275)时三张全部落空 →
        rank 全 999 → 只能按默认顺序盲点卡位0（2026-11-29 实测空转 3 分钟）。
        这里把中心放在两档之间 +243，配 half_h=115 覆盖 y≈+128~+358，两套都罩住；
        x 用 ±165、half_w=95（实测三张图标中心 98/278/461，ax≈280），大卡小卡均完整覆盖。
        """
        return [(-165, 243), (0, 243), (165, 243)]

    def _card_offsets_3_click(self):
        """3选1：点击点相对锚点（文字区更易点中，元素实测 +345）。"""
        return [(-150, 345), (0, 345), (150, 345)]

    def _abyss_selection_count(self, img, anchor_cx_client, anchor_cy_client):
        """用底部确定按钮上的「0/2」「1/2」「2/2」文字判断已选张数。

        金框=技能强化特效，不能当选中态。
        注意：没有 0of2 时，「0/2」会更像「2/2」(实测 0.93) 而被误判已满，
        从而对灰掉的确定按钮空点卡住——必须三态一起比。
        """
        ax, ay = int(anchor_cx_client), int(anchor_cy_client)
        bx, by = ax - 8, ay + 410
        h_img, w_img = img.shape[:2]
        x1, y1 = max(0, bx - 130), max(0, by - 40)
        x2, y2 = min(w_img, bx + 130), min(h_img, by + 40)
        roi = img[y1:y2, x1:x2]
        if roi.size == 0:
            return 0

        scores = {}
        for n, name in (
            (0, "abyss-skill-0of2.png"),
            (1, "abyss-skill-1of2.png"),
            (2, "abyss-skill-2of2.png"),
        ):
            if name in self.template_cache:
                tmpl = self.template_cache[name]
            else:
                tmpl = cv2.imread(os.path.join(self.template_dir, name))
                if tmpl is not None:
                    self.template_cache[name] = tmpl
            if tmpl is None:
                scores[n] = 0.0
                continue
            th, tw = tmpl.shape[:2]
            rh, rw = roi.shape[:2]
            if th > rh or tw > rw:
                scores[n] = 0.0
                continue
            res = cv2.matchTemplate(roi, tmpl, cv2.TM_CCOEFF_NORMED)
            scores[n] = float(cv2.minMaxLoc(res)[1])

        best_n, best_s = max(scores.items(), key=lambda kv: kv[1])
        if best_s < 0.90:
            return 0
        return best_n

    # 3选1 卡图标大(≈原图尺寸)，4选2 卡图标小(≈原图0.72倍)，缩放按场景传参。
    # 实测：3选1 用1.0时时空裂隙0.99/温压弹0.83；用0.72则全部0.47漏匹配。
    #       4选2 用0.72时0.93~0.98；用1.0则模板大于图标全不匹配。
    SKILL_TPL_SCALE = 0.72          # 4选2（保留兼容旧调用）
    SKILL_TPL_SCALE_PICK_ONE = 1.0  # 3选1
    PICK_ONE_FLIP_WAIT = 2.0        # 3选1 等三张翻牌的总时长上限(秒)；正常≈0.6s，留足翻牌动画慢的余量
    PICK_ONE_FLIP_INTERVAL = 0.2    # 未凑齐 3 张时的抓帧间隔(秒)
    PICK_ONE_FRAME_BUDGET = 0.15    # 单帧截图+识别耗时预算(实测≈0.11s)，用于卡住总时长
    # 同 phase / 同族多模板：得分达到此值即早停，避免继续穷举
    SKILL_MATCH_EARLY_STOP = 0.92
    # 战斗内层：无弹窗降频；门铃命中后再加密（指标 2）
    # idle 0.35：选技能/重连/返回会停在屏上，略降频不改功能语义，显著省 CPU
    BATTLE_IDLE_SLEEP = 0.35
    BATTLE_BUSY_SLEEP = 0.05
    BATTLE_PATROL_LOG_INTERVAL = 60.0
    # 客户区 ROI（542×1010 校准，带宽松；战斗存在性/门铃灰度只扫小块）
    # (x1, y1, x2, y2)。return 必须盖住结算中部，禁止再缩成左下角。
    _BATTLE_ROI = {
        "battling.png": (0, 0, 542, 240),
        "battling-3.png": (0, 0, 542, 240),
        "battling-4.png": (0, 0, 542, 320),
        "battling-5.png": (0, 0, 542, 240),
        # 深渊「本层怪物」面板会把「选择技能」标题顶到 y≈456；下沿须盖住标题。
        "choose-skill.png": (0, 90, 542, 520),
        "choose-skill-1.png": (0, 90, 542, 520),
        "open-skills.png": (0, 60, 542, 400),
        "auto-close.png": (60, 220, 480, 720),
        "think_tank.png": (0, 90, 542, 450),
        "reconnection.png": (40, 280, 500, 760),
        "close.png": (320, 0, 542, 220),
        "return.png": (40, 380, 502, 1000),
    }

    def _note_match_cost(self, elapsed_s):
        """累计一次 matchTemplate 耗时（find_template / ROI / find_all）。"""
        self._match_stat_calls = getattr(self, "_match_stat_calls", 0) + 1
        self._match_stat_ms = getattr(self, "_match_stat_ms", 0.0) + elapsed_s * 1000.0

    def _note_ocr_cost(self, elapsed_s):
        """累计一次 OCR 引擎调用耗时。"""
        self._ocr_stat_calls = getattr(self, "_ocr_stat_calls", 0) + 1
        self._ocr_stat_ms = getattr(self, "_ocr_stat_ms", 0.0) + elapsed_s * 1000.0

    def _gray_template(self, template_name):
        """模板灰度缓存（战斗门铃/存在性专用）。"""
        key = f"gray:{template_name}"
        cached = self.template_cache.get(key)
        if cached is not None:
            return cached
        tmpl = self.template_cache.get(template_name)
        if tmpl is None:
            path = os.path.join(self.template_dir, template_name)
            tmpl = cv2.imread(path)
            if tmpl is not None:
                self.template_cache[template_name] = tmpl
        if tmpl is None:
            return None
        if len(tmpl.shape) == 2:
            gray = tmpl
        else:
            gray = cv2.cvtColor(tmpl, cv2.COLOR_BGR2GRAY)
        self.template_cache[key] = gray
        return gray

    def _match_template_roi_gray(self, template_name, roi, threshold=0.8, gray_img=None):
        """在灰度图指定 ROI 内 matchTemplate；命中返回屏幕坐标中心，否则 None。"""
        if gray_img is None:
            img = self.take_screenshot()
            if img is None:
                return None
            if len(img.shape) == 2:
                gray_img = img
            else:
                gray_img = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        if gray_img is None or not self.game_window:
            return None
        tmpl = self._gray_template(template_name)
        if tmpl is None:
            return None
        gh, gw = gray_img.shape[:2]
        x1, y1, x2, y2 = roi
        x1, y1 = max(0, int(x1)), max(0, int(y1))
        x2, y2 = min(gw, int(x2)), min(gh, int(y2))
        if x2 <= x1 or y2 <= y1:
            return None
        crop = gray_img[y1:y2, x1:x2]
        th, tw = tmpl.shape[:2]
        ch, cw = crop.shape[:2]
        if th > ch or tw > cw:
            return None
        t0 = time.perf_counter()
        result = cv2.matchTemplate(crop, tmpl, cv2.TM_CCOEFF_NORMED)
        _min_val, max_val, _min_loc, max_loc = cv2.minMaxLoc(result)
        self._note_match_cost(time.perf_counter() - t0)
        if max_val < threshold:
            return None
        cx = self.game_window[0] + x1 + max_loc[0] + tw // 2
        cy = self.game_window[1] + y1 + max_loc[1] + th // 2
        return (cx, cy)

    def _match_templates_in_roi(self, img, cx, cy, templates, threshold=0.65,
                                scale=None, half_w=65, half_h=80, min_tpl_side=0):
        """仅在卡位 ROI 内匹配技能模板，避免全屏误匹配战斗背景。

        scale: 模板缩放比。3选1传1.0(图标≈原尺寸)、4选2传0.72(图标更小)；
               不传则用 SKILL_TPL_SCALE。缓存 key 带 scale，两种尺寸互不污染。
        half_w/half_h: ROI 半宽/半高，默认 ±65/±80 是 4选2 原值，不要随意改。
        min_tpl_side: 跳过(缩放后)短边小于该值的模板。3选1 传 60 可滤掉
               25~35px 的战斗 HUD 小图标——它们会在大 ROI 里随机拿到 0.99 分。
        """
        if scale is None:
            scale = self.SKILL_TPL_SCALE
        h_img, w_img = img.shape[:2]
        x1, y1 = max(0, cx - half_w), max(0, cy - half_h)
        x2, y2 = min(w_img, cx + half_w), min(h_img, cy + half_h)
        roi = img[y1:y2, x1:x2]
        if roi.size == 0:
            return 0.0
        best = 0.0
        early = self.SKILL_MATCH_EARLY_STOP
        for name in templates:
            if not name:
                continue
            if not name.endswith(".png"):
                name = f"{name}.png"
            cache_key = f"scaled:{scale}:{name}"
            if cache_key in self.template_cache:
                tmpl = self.template_cache[cache_key]
            else:
                raw = cv2.imread(os.path.join(self.template_dir, name))
                if raw is None:
                    continue
                tmpl = cv2.resize(
                    raw, None, fx=scale, fy=scale,
                    interpolation=cv2.INTER_AREA,
                )
                self.template_cache[cache_key] = tmpl
            th, tw = tmpl.shape[:2]
            rh, rw = roi.shape[:2]
            if min(th, tw) < min_tpl_side:
                continue
            if th > rh or tw > rw:
                continue
            t0 = time.perf_counter()
            res = cv2.matchTemplate(roi, tmpl, cv2.TM_CCOEFF_NORMED)
            score = float(cv2.minMaxLoc(res)[1])
            self._note_match_cost(time.perf_counter() - t0)
            if score > best:
                best = score
                if best >= early:
                    break
        return best if best >= threshold else 0.0

    # 诊断开关：最终决策帧出现 rank=999（所有模板都低于 0.65）时，存卡位 ROI
    # 并打印各家族未截断的原始最高分。score 被阈值压成 0.00 之后，无法区分
    # 「图标没翻开（全模板 0.2~0.4）」与「差一点点到阈值（0.64）」，必须看原始分布。
    # 默认关：生产态不跑全表诊断；match_log 或显式置 True 时开启。
    SKILL_UNRECOGNIZED_DIAG = False

    def _diag_unrecognized_slot(self, img, slot, cx, cy, scale=None,
                                half_w=95, half_h=115, min_tpl_side=0):
        """rank=999 取证：存卡位 ROI + 打印各家族未截断的原始最高分，返回 rows。

        刻意不复用 `_match_templates_in_roi`：那条路径带 0.65 阈值截断和 0.92
        早停，会把真实分数分布抹平。模板缩放与缓存 key 与之保持一致，避免重复读盘。
        只在最终决策帧（do_capture=True）对未识别卡位调用，不影响翻牌等待帧。
        诊断耗时不计入 `_note_match_cost`，以免污染 [巡检] 的 match 账本对比。
        """
        try:
            if img is None or not hasattr(img, "shape"):
                print(f"[选技能] 卡{slot} 未识别诊断跳过：截图不可用")
                return None
            if scale is None:
                scale = self.SKILL_TPL_SCALE
            h_img, w_img = img.shape[:2]
            x1, y1 = max(0, cx - half_w), max(0, cy - half_h)
            x2, y2 = min(w_img, cx + half_w), min(h_img, cy + half_h)
            roi = img[y1:y2, x1:x2]
            if roi.size == 0:
                print(
                    f"[选技能] 卡{slot} 未识别诊断: ROI 为空 "
                    f"(cx={cx},cy={cy},half={half_w}x{half_h},img={w_img}x{h_img})"
                )
                return None
            shot_dir = getattr(self, "screenshot_dir", "screenshots")
            os.makedirs(shot_dir, exist_ok=True)
            path = os.path.join(
                shot_dir, f"skill-unrecognized-slot{slot}-{int(time.time())}.png"
            )
            cv2.imwrite(path, roi)

            t0 = time.perf_counter()
            rh, rw = roi.shape[:2]
            rows = []
            skipped_small = skipped_big = 0
            for skill in SKILL_LIST:
                best, best_tpl = 0.0, ""
                for name in skill["template"]:
                    if not name:
                        continue
                    if not name.endswith(".png"):
                        name = f"{name}.png"
                    cache_key = f"scaled:{scale}:{name}"
                    tmpl = self.template_cache.get(cache_key)
                    if tmpl is None:
                        raw = cv2.imread(os.path.join(self.template_dir, name))
                        if raw is None:
                            continue
                        tmpl = cv2.resize(
                            raw, None, fx=scale, fy=scale,
                            interpolation=cv2.INTER_AREA,
                        )
                        self.template_cache[cache_key] = tmpl
                    th, tw = tmpl.shape[:2]
                    if min(th, tw) < min_tpl_side:
                        skipped_small += 1
                        continue
                    if th > rh or tw > rw:
                        skipped_big += 1
                        continue
                    res = cv2.matchTemplate(roi, tmpl, cv2.TM_CCOEFF_NORMED)
                    score = float(cv2.minMaxLoc(res)[1])
                    if score > best:
                        best, best_tpl = score, name
                rows.append((best, skill["name"], best_tpl))
            rows.sort(reverse=True)
            ms = (time.perf_counter() - t0) * 1000.0
            top = ", ".join(
                f"{name}={best:.3f}({tpl})" for best, name, tpl in rows[:5]
            )
            print(
                f"[选技能] 卡{slot} 未识别诊断: ROI=({x1},{y1})-({x2},{y2}) "
                f"{rw}x{rh} 中心=({cx},{cy}) scale={scale} "
                f"half={half_w}x{half_h} min_tpl_side={min_tpl_side} "
                f"跳过(过小)={skipped_small} 跳过(超ROI)={skipped_big} 耗时={ms:.0f}ms"
            )
            print(f"[选技能] 卡{slot} 原始分Top5(阈值0.65): {top}")
            print(f"[选技能] 卡{slot} 诊断截图: {path}")
            return rows
        except Exception as e:
            print(f"[选技能] 卡{slot} 未识别诊断失败: {e}")
            return None

    def _need_skill_ocr(self):
        """仅在配置了偏好衍生 / 排除元素弹药 / 采集截图时才跑 OCR。"""
        if self.exclude_element_ammo or self.skill_capture_enabled:
            return True
        for names in (self.priority_derivatives or {}).values():
            if any(n and str(n).strip() for n in (names or [])):
                return True
        return False

    def _get_ocr_engine(self):
        if self._ocr_engine is not None:
            return self._ocr_engine
        if self._ocr_load_failed:
            return None
        try:
            from rapidocr_onnxruntime import RapidOCR
            self._ocr_engine = RapidOCR()
            return self._ocr_engine
        except Exception as e:
            self._ocr_load_failed = True
            print(f"[OCR] 初始化失败，衍生名识别不可用: {e}")
            return None

    def _ocr_text_boxes(self, img=None, roi=None, min_score=0.5, upscale=1.0):
        """OCR 文本锚点：返回 [(文字, cx, cy, score), ...]，坐标为**客户区**像素。

        与 `_ocr_card_name`（只返回文字）不同，这里保留每个文本的位置，用于按
        文字内容定位按钮/页标签。游戏换皮时按钮文字比美术模板稳定得多：
        11-30 主线失配实证——`card-start.png` 在当前「开始游戏」按钮上只有 0.438，
        而 OCR 直接读到「开始游戏」(271,827)；`card-normal-1.png` 甚至误命中
        旁边的「精英」标签(0.745)，导致点错难度。

        roi: (x1, y1, x2, y2) 客户区；None 表示整屏。
        upscale: 小字放大倍数，返回的坐标会自动换算回原图。
        OCR 不可用时返回空列表，调用方必须走显式兜底，不能静默空转。
        """
        engine = self._get_ocr_engine()
        if engine is None:
            return []
        if img is None:
            img = self.take_screenshot(force_new=True)
        if img is None:
            return []
        h, w = img.shape[:2]
        if roi:
            x1, y1 = max(0, int(roi[0])), max(0, int(roi[1]))
            x2, y2 = min(w, int(roi[2])), min(h, int(roi[3]))
        else:
            x1, y1, x2, y2 = 0, 0, w, h
        if x2 <= x1 or y2 <= y1:
            return []
        crop = img[y1:y2, x1:x2]
        scale = float(upscale)
        if scale != 1.0:
            crop = cv2.resize(crop, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
        try:
            t0 = time.perf_counter()
            result, _ = engine(crop)
            self._note_ocr_cost(time.perf_counter() - t0)
        except Exception as e:
            if self.match_log_enabled:
                print(f"[OCR] 文本锚点识别失败: {e}")
            return []
        hits = []
        for item in (result or []):
            if len(item) < 3:
                continue
            try:
                score = float(item[2])
            except (TypeError, ValueError):
                continue
            if score < min_score:
                continue
            text = self._normalize_skill_text(item[1])
            if not text:
                continue
            xs = [float(pt[0]) for pt in item[0]]
            ys = [float(pt[1]) for pt in item[0]]
            cx = (min(xs) + max(xs)) / 2.0 / scale + x1
            cy = (min(ys) + max(ys)) / 2.0 / scale + y1
            hits.append((text, cx, cy, score))
        return hits

    def find_text(self, keywords, roi=None, min_score=0.5, img=None):
        """找到第一个包含任一关键词的文本锚点，返回客户区 (cx, cy)；找不到返回 None。"""
        if isinstance(keywords, str):
            keywords = [keywords]
        keys = [self._normalize_skill_text(k) for k in keywords if k]
        for text, cx, cy, score in self._ocr_text_boxes(img=img, roi=roi, min_score=min_score):
            if any(k in text for k in keys):
                return (cx, cy)
        return None

    def _ocr_card_derivative(self, img, cx, cy, half_w=70, top=-145, bottom=-95):
        """读卡顶标题栏的衍生技能名（如「伤害增幅」「轰炸增伤」）。

        3选1 卡片标题栏在图标中心上方约 103~132px；标题字小且有描边，
        直接 OCR 原图会漏，放大 4 倍后实测可稳定识别（置信度≈0.80）。
        上下沿必须留余量：旧的 -130/-100 只有 30px 高，实测会切掉标题上下边缘，
        读成「伤舍增幅」「小泰蒸发土器」「小泰发王器」甚至读空；
        放宽到 -145/-95（50px）后同一批截图全部读对。
        失败返回空串，调用方会回退到读效果描述的老逻辑。
        """
        engine = self._get_ocr_engine()
        if engine is None or img is None:
            return ""
        h_img, w_img = img.shape[:2]
        x1, y1 = max(0, int(cx - half_w)), max(0, int(cy + top))
        x2, y2 = min(w_img, int(cx + half_w)), min(h_img, int(cy + bottom))
        if x2 <= x1 or y2 <= y1:
            return ""
        roi = img[y1:y2, x1:x2]
        if roi.size == 0:
            return ""
        try:
            self._skill_ocr_call_count = getattr(self, "_skill_ocr_call_count", 0) + 1
            big = cv2.resize(roi, None, fx=4, fy=4, interpolation=cv2.INTER_CUBIC)
            t0 = time.perf_counter()
            result, _ = engine(big)
            self._note_ocr_cost(time.perf_counter() - t0)
            if not result:
                return ""
            parts = [
                str(item[1]).strip()
                for item in result
                if len(item) >= 2 and item[1]
            ]
            return self._normalize_skill_text("".join(parts))
        except Exception as e:
            if self.match_log_enabled:
                print(f"[OCR] 衍生名识别失败: {e}")
            return ""

    @staticmethod
    def _normalize_skill_text(s):
        return re.sub(r"\s+", "", str(s or ""))

    def _ocr_card_name(self, img, cx, cy, half_w=70, top=35, bottom=105):
        """在图标中心下方标题带 OCR 卡名；失败返回空串。"""
        engine = self._get_ocr_engine()
        if engine is None or img is None:
            return ""
        h_img, w_img = img.shape[:2]
        x1, y1 = max(0, int(cx - half_w)), max(0, int(cy + top))
        x2, y2 = min(w_img, int(cx + half_w)), min(h_img, int(cy + bottom))
        if x2 <= x1 or y2 <= y1:
            return ""
        roi = img[y1:y2, x1:x2]
        if roi.size == 0:
            return ""
        try:
            # RapidOCR 接受 BGR ndarray；结果 [(box, text, score), ...]
            self._skill_ocr_call_count = getattr(self, "_skill_ocr_call_count", 0) + 1
            t0 = time.perf_counter()
            result, _ = engine(roi)
            self._note_ocr_cost(time.perf_counter() - t0)
            if not result:
                return ""
            parts = []
            for item in result:
                if len(item) >= 2 and item[1]:
                    parts.append(str(item[1]).strip())
            return self._normalize_skill_text("".join(parts))
        except Exception as e:
            if self.match_log_enabled:
                print(f"[OCR] 卡名识别失败: {e}")
            return ""

    @staticmethod
    def _family_label_from_detail(display):
        """detail 展示串 → 大类名（去掉 /衍生 与 [偏好] 后缀）。"""
        text = str(display or "").strip()
        if "/" in text:
            text = text.split("/", 1)[0]
        if "[" in text:
            text = text.split("[", 1)[0]
        return text.strip()

    def _slots_needing_skill_ocr(self, detail):
        """根据图标阶段 detail 决定哪些卡位必须 OCR。

        条件（满足任一）：
          - 采集截图开启 → 全部卡位（标注需要卡名）
          - 图标未识别 (rank>=999 / 未识别)
          - 排除元素弹药且大类为枪械
          - 同一 family_rank 出现 ≥2 张，且该大类配置了偏好衍生
        """
        if not detail:
            return frozenset()
        if self.skill_capture_enabled:
            return frozenset(int(d[0]) for d in detail)
        need = set()
        by_rank = {}
        for item in detail:
            slot, rank = int(item[0]), int(item[1])
            family = self._family_label_from_detail(item[3] if len(item) > 3 else "")
            if rank >= 999 or family in ("", "未识别"):
                need.add(slot)
                continue
            if self.exclude_element_ammo and family == "枪械":
                need.add(slot)
            by_rank.setdefault(rank, []).append((slot, family))
        for items in by_rank.values():
            if len(items) < 2:
                continue
            for slot, family in items:
                prefs = (self.priority_derivatives or {}).get(family) or []
                if any(n and str(n).strip() for n in prefs):
                    need.add(slot)
        return frozenset(need)

    @classmethod
    def _family_from_derivative(cls, card_name):
        """由衍生名反查大类：模板未识别时的兜底。

        必须最长词条优先：按大类遍历会让「连发」先于「温压弹连发」命中，
        把带公共词干的衍生全误判成枪械。只做「词条 in OCR文本」，
        不用反向包含，避免短 OCR 片段命中长词条。
        """
        name = cls._normalize_skill_text(card_name)
        if not name:
            return ""
        pairs = []
        for family, words in SKILL_DERIVATIVES.items():
            for word in words:
                w = cls._normalize_skill_text(word)
                if w:
                    pairs.append((len(w), w, family))
        for _, w, family in sorted(pairs, key=lambda x: -x[0]):
            if w in name:
                return family
        return ""

    @classmethod
    def _rank_of_family(cls, family, group_names):
        """大类在排序分组里的序号；未配置返回 len（排在优先技能之后）。"""
        if family in group_names:
            return group_names.index(family)
        return len(group_names)

    def _matched_derivative_of(self, family, card_name):
        """返回命中的偏好衍生词（未命中空串），供日志展示。"""
        prefs = [
            self._normalize_skill_text(n)
            for n in (self.priority_derivatives.get(family) or [])[:3]
            if n and str(n).strip()
        ]
        if not card_name or not prefs:
            return ""
        name = self._normalize_skill_text(card_name)
        for p in prefs:
            if p and (p in name or name in p):
                return p
        return ""

    def _derivative_rank_of(self, family, card_name):
        """该大类下偏好衍生 0..2；同族其它或 OCR 失败 → 3。"""
        prefs = [
            self._normalize_skill_text(n)
            for n in (self.priority_derivatives.get(family) or [])[:3]
            if n and str(n).strip()
        ]
        hit = self._matched_derivative_of(family, card_name)
        return prefs.index(hit) if hit else 3

    # 卡面标题栏只显示具体衍生名，不会出现「元素弹药」这个统称。
    # 仅火/电/冰三种算元素弹药；生化子弹属生化系，不在此列。
    ELEMENT_AMMO_DERIVATIVES = ("火焰子弹", "电磁子弹", "急冻子弹")

    @classmethod
    def _matched_element_ammo(cls, card_name):
        """返回命中的元素弹药词条，未命中空串（兼容 xx/xx+ 后缀）。"""
        name = cls._normalize_skill_text(card_name)
        if not name:
            return ""
        for word in cls.ELEMENT_AMMO_DERIVATIVES:
            if word in name:
                return word
        return ""

    def _is_excluded_skill_card(self, family, card_name):
        if not self.exclude_element_ammo:
            return False
        if family != "枪械":
            return False
        return bool(self._matched_element_ammo(card_name))

    def _preferred_skill_slots(self, img, client_centers, scale=None,
                               return_detail=False, roi_half=None, min_tpl_side=60,
                               use_ocr=None, do_capture=False, use_derivative_name=False,
                               derivative_roi=None, icon_detail=None,
                               sticky_detail=None):
        """全模式共用：按 优先技能 → 同族偏好衍生 → SKILL_LIST → 左到右 排序。

        图标只认大类；OCR 认卡名后，在同一 family_rank 内用衍生偏好细分。
        同族非偏好衍生仍保留该大类优先级（derivative_rank=3），不会掉到后面大类之后。
        开启「排除元素弹药」时，枪械族且 OCR 含该名的卡直接剔除。

        性能：Phase1 扫优先技能 + Phase2 扫全量 SKILL_LIST，两趟都跑后取最高分
        （不能只在 Phase1 未识别时兜底，否则不在优先列表的大类会被蹭分误判）。
        同 phase 内得分 ≥ SKILL_MATCH_EARLY_STOP 则早停。
        OCR 懒触发：仅 `_slots_needing_skill_ocr` 指出的卡位才读字。
        icon_detail: 翻牌阶段已算出的 detail，传入则跳过模板匹配、只补必要 OCR。
        sticky_detail: 翻牌帧高分粘滞；仅复用所列卡位，其余仍跑 Phase1+2。

        use_ocr: None=按配置自动；翻牌等待帧传 False，最终决策帧传 True。
        do_capture: 仅最终决策时 True，避免每帧存图。
        use_derivative_name: 读卡顶标题栏的衍生技能名（3选1/4选2 均可；ROI 按布局传）。
        derivative_roi: 可选 (half_w, top, bottom)，4选2 等小卡用更紧的标题栏。
        """
        # 两段匹配：Phase1 扫优先技能，Phase2 扫全量 SKILL_LIST，两者都跑后取最高分。
        # rank 语义不变：优先列表下标在前，随后才是 SKILL_LIST。
        prio_groups, prio_names = [], []
        for templates in self.priority_skills:
            if templates:
                prio_groups.append(templates)
                prio_names.append(self._skill_name_of(templates))
        full_groups = [skill["template"] for skill in SKILL_LIST]
        full_names = [skill["name"] for skill in SKILL_LIST]
        # OCR 反查大类用的完整名字表（与旧 groups 顺序一致）
        group_names = prio_names + full_names
        n_prio = len(prio_groups)
        early = self.SKILL_MATCH_EARLY_STOP

        want_ocr = self._need_skill_ocr() if use_ocr is None else bool(use_ocr)
        half_w, half_h = roi_half if roi_half else (95, 115)

        def _best_in_phase(cx, cy, groups, names, rank_base):
            """在一组大类里取最佳分；得分达 early-stop 则不再扫后续大类。"""
            rank, score, best_name = 999, 0.0, "未识别"
            for i, templates in enumerate(groups):
                s = self._match_templates_in_roi(
                    img, cx, cy, templates, scale=scale,
                    half_w=half_w, half_h=half_h, min_tpl_side=min_tpl_side,
                )
                if s > score:
                    rank, score, best_name = rank_base + i, s, names[i]
                    if score >= early:
                        break
            return rank, score, best_name

        # 图标阶段：复用翻牌 detail，或现场两段匹配（可粘滞部分卡位）
        icon_rows = []  # (slot, cx, cy, rank, score, best_name)
        if icon_detail is not None:
            by_slot = {int(d[0]): d for d in icon_detail}
            for slot, (cx, cy) in enumerate(client_centers):
                d = by_slot.get(slot)
                if d:
                    rank = int(d[1])
                    score = float(d[2])
                    best_name = self._family_label_from_detail(d[3])
                    if not best_name:
                        best_name = "未识别"
                else:
                    rank, score, best_name = 999, 0.0, "未识别"
                icon_rows.append((slot, cx, cy, rank, score, best_name))
        else:
            sticky_map = {}
            if sticky_detail:
                sticky_map = {int(d[0]): d for d in sticky_detail}
            for slot, (cx, cy) in enumerate(client_centers):
                stuck = sticky_map.get(slot)
                if (
                    stuck is not None
                    and int(stuck[1]) < 999
                    and float(stuck[2]) >= early
                ):
                    best_name = self._family_label_from_detail(stuck[3]) or "未识别"
                    icon_rows.append(
                        (slot, cx, cy, int(stuck[1]), float(stuck[2]), best_name)
                    )
                    continue
                rank, score, best_name = 999, 0.0, "未识别"
                if prio_groups:
                    rank, score, best_name = _best_in_phase(
                        cx, cy, prio_groups, prio_names, 0)
                # Phase2 必须无条件执行，不能只在 Phase1 未识别时兜底。
                # 实证（2026-12-09 元素试炼 4选2）：冰筑龙体不在优先列表，
                # 枪械模板 skill-qx-2.png 在「冰锥震荡」图标上蹭到 0.7648 ≥阈值，
                # Phase1 即认定枪械并短路；全量表里 skill-bzlt.png 的 0.9862
                # 根本没机会参与比较 → 冰筑龙体被永久误判成枪械。
                # 代价：选技能帧 35ms→112ms（3.16x）。该路径只在门铃命中
                # (有弹窗)时跑，走 BATTLE_BUSY_SLEEP，与 BATTLE_IDLE_SLEEP 降频无关。
                if full_groups:
                    p2_rank, p2_score, p2_name = _best_in_phase(
                        cx, cy, full_groups, full_names, n_prio)
                    if p2_score > score:
                        rank, score, best_name = p2_rank, p2_score, p2_name
                icon_rows.append((slot, cx, cy, rank, score, best_name))

        ocr_slots = frozenset()
        if want_ocr:
            prelim = [
                (slot, rank, score, best_name)
                for slot, _cx, _cy, rank, score, best_name in icon_rows
            ]
            ocr_slots = self._slots_needing_skill_ocr(prelim)

        slot_rank, detail, excluded = [], [], []
        for slot, cx, cy, rank, score, best_name in icon_rows:
            card_name = ""
            if slot in ocr_slots:
                # 卡顶标题栏是衍生技能名。
                if use_derivative_name:
                    if derivative_roi:
                        d_hw, d_top, d_bot = derivative_roi
                        card_name = self._ocr_card_derivative(
                            img, cx, cy, half_w=d_hw, top=d_top, bottom=d_bot)
                    else:
                        card_name = self._ocr_card_derivative(img, cx, cy)
                    # 大类已识别、仅为偏好细分：卡顶失败不跑效果描述二次 OCR。
                    # 未识别（反查大类）或排除弹药需读名时仍回退。
                    allow_effect_fallback = (
                        rank >= 999
                        or (self.exclude_element_ammo and best_name == "枪械")
                    )
                    if not card_name and allow_effect_fallback:
                        card_name = self._ocr_card_name(img, cx, cy)
                elif not card_name:
                    card_name = self._ocr_card_name(img, cx, cy)
            # 兜底：图标未翻开但标题可读 → OCR 反查大类
            if rank >= 999 and card_name:
                guess = self._family_from_derivative(card_name)
                if guess:
                    rank = self._rank_of_family(guess, group_names)
                    best_name = guess

            # 诊断：最终决策帧仍未识别 → 存 ROI + 原始分。默认关；
            # match_log 或显式 SKILL_UNRECOGNIZED_DIAG 时开启。
            diag_on = self.SKILL_UNRECOGNIZED_DIAG or self.match_log_enabled
            if (rank >= 999 and do_capture and img is not None and diag_on):
                self._diag_unrecognized_slot(
                    img, slot, cx, cy, scale=scale,
                    half_w=half_w, half_h=half_h, min_tpl_side=min_tpl_side)

            if self._is_excluded_skill_card(best_name, card_name):
                excluded.append(slot)
                display = f"{best_name}/{card_name or '?'}[排除]"
                detail.append((slot, 9999, score, display))
                if self.match_log_enabled or want_ocr:
                    print(f"[选技能] 卡{slot} 排除={display}")
                continue

            deriv = self._derivative_rank_of(best_name, card_name)
            hit_word = self._matched_derivative_of(best_name, card_name)
            display = best_name if not card_name else f"{best_name}/{card_name}"
            if hit_word:
                display += f"[{hit_word}]"
            slot_rank.append((rank, deriv, -score, slot))
            detail.append((slot, rank, score, display))
            if self.match_log_enabled or (slot in ocr_slots and card_name):
                print(
                    f"[选技能] 卡{slot} 识别={display}({score:.2f}) "
                    f"rank={rank} deriv={deriv}"
                )

        slot_rank.sort()
        ordered = [slot for _, __, ___, slot in slot_rank]
        if not ordered:
            ordered = list(range(len(client_centers)))
        if do_capture and self.skill_capture_enabled and img is not None:
            self._save_skill_pick_capture(img, client_centers, detail, excluded)
        if return_detail:
            return ordered, detail
        return ordered

    def _save_skill_pick_capture(self, img, client_centers, detail, excluded=None):
        """选技能采集：保存带卡位/大类/OCR 名标注的截图。"""
        try:
            os.makedirs(self.screenshot_dir, exist_ok=True)
            vis = img.copy()
            by_slot = {d[0]: d for d in detail}
            for slot, (cx, cy) in enumerate(client_centers):
                d = by_slot.get(slot)
                label = d[3] if d else "?"
                color = (0, 0, 255) if excluded and slot in excluded else (0, 200, 0)
                cv2.rectangle(
                    vis,
                    (int(cx - 70), int(cy + 35)),
                    (int(cx + 70), int(cy + 105)),
                    color,
                    2,
                )
                cv2.putText(
                    vis,
                    f"{slot}:{label}"[:28],
                    (int(cx - 70), int(cy + 30)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.45,
                    color,
                    1,
                    cv2.LINE_AA,
                )
            path = os.path.join(
                self.screenshot_dir, f"skill-pick-{int(time.time())}.png"
            )
            cv2.imwrite(path, vis)
            print(f"[选技能] 采集截图: {path}")
            for d in detail:
                print(f"  卡{d[0]} → {d[3]} (family_rank={d[1]}, score={d[2]:.2f})")
        except Exception as e:
            print(f"[选技能] 采集截图失败: {e}")

    @staticmethod
    def _skill_name_of(templates):
        """模板列表 -> 技能中文名（仅用于诊断日志）。"""
        for skill in SKILL_LIST:
            if skill["template"] == templates:
                return skill["name"]
        return str(templates[0]) if templates else "?"

    def _match_choose_skill_client(self, img, threshold=0.8):
        """在截图（客户区坐标系）上找「选择技能」锚点中心，返回 (cx,cy) 或 None。"""
        best = None
        for name in ("choose-skill.png", "choose-skill-1.png"):
            if name in self.template_cache:
                tmpl = self.template_cache[name]
            else:
                tmpl = cv2.imread(os.path.join(self.template_dir, name))
                if tmpl is not None:
                    self.template_cache[name] = tmpl
            if tmpl is None:
                continue
            th, tw = tmpl.shape[:2]
            ih, iw = img.shape[:2]
            if th > ih or tw > iw:
                continue
            res = cv2.matchTemplate(img, tmpl, cv2.TM_CCOEFF_NORMED)
            max_val = float(cv2.minMaxLoc(res)[1])
            max_loc = cv2.minMaxLoc(res)[3]
            if max_val >= threshold and (best is None or max_val > best[0]):
                best = (max_val, max_loc[0] + tw // 2, max_loc[1] + th // 2)
        if not best:
            return None
        return (best[1], best[2])

    def _click_client(self, cx, cy, press_delay=0.12):
        """客户区坐标 → 当前窗口实时屏幕坐标再后台点击（避免藏窗后仍用旧屏幕坐标）。"""
        hwnd = self._get_hwnd()
        if not hwnd:
            return
        sx, sy = win32gui.ClientToScreen(hwnd, (int(cx), int(cy)))
        if self.background_mode:
            self._post_click(sx, sy, press_delay=press_delay)
        else:
            self.click(sx, sy, human_like=False)

    def _fallback_pick_one_from_abyss(self, tag, img, ax, ay):
        """4选2 卡住后的降级：处理「3选1 + 0/1确定」的弹球衍生技能弹窗。

        实测该弹窗：标题仍在画面中部(y≈400)，但三张卡沿用 4选2 的小图标
        布局(图标偏移 ±195, y=+151)，底部是「0/1确定」(约 y=+410)。
        用标准 3选1 的 band 偏移(+243/+345)会全部点空，所以这里独立处理。
        选一张优先级最高的卡 → 点确定。

        锚点沿用 4选2 已匹配到的正确标题位置（实测全图最高就是真标题，
        无需重定位）——之前误以为锚点错，是因为裁剪客户区时截错了区域。
        """
        fresh = self.take_screenshot(force_new=True)
        if fresh is None:
            fresh = img
        # 三卡图标中心：沿用 4选2 的小图标偏移（实测 ±195,y+151 三张全中）
        icon_centers = [(ax + dx, ay + 151) for dx in (-195, 0, 195)]
        preferred = self._preferred_skill_slots(
            fresh, icon_centers, scale=self.SKILL_TPL_SCALE,
            use_ocr=self._need_skill_ocr(), do_capture=True,
        )
        slot = preferred[0] if preferred else 0
        cx, cy = icon_centers[slot]
        self._click_client(cx, cy, press_delay=0.12)
        time.sleep(0.4)
        print(
            f"[{tag}选技能·降级3选1] 锚点({ax},{ay}) 点卡位{slot} "
            f"客户区({cx},{cy}) 优先顺序={preferred}"
        )
        # 点底部「0/1确定」→「1/1确定」提交
        confirm_cx, confirm_cy = ax - 8, ay + 410
        self._click_client(confirm_cx, confirm_cy, press_delay=0.12)
        time.sleep(0.4)
        print(f"[{tag}选技能·降级3选1] 点确定 客户区({confirm_cx},{confirm_cy})")
        return (ax, ay)

    def find_click_skill_abyss(self, anchor=None, tag="深渊", choose_threshold=None):
        """深渊/元素试炼共用的 4选2 选技能（按技能优先级选卡）。

        已选张数看底部按钮「0/2」「1/2」「2/2」（金框=强化特效不能当选中）。
        点卡后复核张数：增加=选中；减少=点到已选被取消，点回并跳过。
        全程客户区坐标 + 点击时 ClientToScreen，后台 PostMessage，不挪真实鼠标。

        anchor: 可选的「选择技能」锚点(屏幕坐标)，匹配失败时回退换算。
        choose_threshold: 标题匹配阈值；默认深渊0.8、传入anchor时0.55（元素火焰帧）。
        tag: 日志前缀，区分深渊/元素。
        """
        img = self.take_screenshot(force_new=True)
        if img is None:
            return None

        if choose_threshold is None:
            choose_threshold = 0.55 if anchor is not None else 0.8
        client_anchor = self._match_choose_skill_client(img, threshold=choose_threshold)
        if not client_anchor and anchor and self.game_window:
            client_anchor = (
                int(anchor[0] - self.game_window[0]),
                int(anchor[1] - self.game_window[1]),
            )
        if not client_anchor:
            return None

        ax, ay = client_anchor
        client_centers = [(ax + dx, ay + dy) for dx, dy in self._card_offsets_4()]
        count = self._abyss_selection_count(img, ax, ay)
        # 4选2 图标约 0.72× 于 3选1，标题栏 ROI 收紧：half_w=50, top=-95, bottom=-70
        preferred = self._preferred_skill_slots(
            img, client_centers, use_ocr=self._need_skill_ocr(), do_capture=True,
            use_derivative_name=True, derivative_roi=(50, -95, -70),
        )
        print(f"[{tag}选技能] 按钮张数={count}/2 优先顺序={preferred}")

        confirm_cx, confirm_cy = ax - 8, ay + 410

        if count >= 2:
            self._click_client(confirm_cx, confirm_cy)
            time.sleep(0.4)
            print(f"[{tag}选技能] 已满2张，直接确定 客户区({confirm_cx},{confirm_cy})")
            return (ax, ay)

        picked = []
        for slot in preferred:
            if count >= 2:
                break
            cx, cy = client_centers[slot]
            before = count
            self._click_client(cx, cy, press_delay=0.12)
            time.sleep(0.55)
            img = self.take_screenshot(force_new=True)
            if img is None:
                break
            # 锚点可能随动画微抖，张数仍按原 ay 附近按钮区域读
            count = self._abyss_selection_count(img, ax, ay)
            if count > before:
                picked.append((slot, "选中", count))
                print(f"[{tag}选技能] 卡位{slot}选中 → {count}/2")
            elif count < before:
                self._click_client(cx, cy, press_delay=0.12)
                time.sleep(0.55)
                img = self.take_screenshot(force_new=True)
                if img is not None:
                    count = self._abyss_selection_count(img, ax, ay)
                picked.append((slot, "已选跳过", count))
                print(f"[{tag}选技能] 卡位{slot}本已选中，恢复后跳过 → {count}/2")
            else:
                picked.append((slot, "无效果", count))
                print(f"[{tag}选技能] 卡位{slot}点击无效果 → {count}/2")

        if count >= 2:
            time.sleep(0.2)
            self._click_client(confirm_cx, confirm_cy)
            time.sleep(0.4)
            print(
                f"[{tag}选技能] 凑满2张后确定 {picked} 客户区({confirm_cx},{confirm_cy})"
            )
        else:
            print(f"[{tag}选技能] 本轮仍不足2张({count})，下轮再试 {picked}")
            # 4选2 卡住降级：弹球衍生技能会弹「3选1 + 0/1确定」而非标准 4选2。
            # 特征：读不到 0/2（count=0）且点击4个卡位全部无效果——三张卡只在
            # ±195 两个位置，±65 点空，而「0/1」被当成「0/2」读成 0。
            # 连续 2 轮如此就改走 3选1，避免无限空转几十秒卡死。
            all_ineffective = bool(picked) and all(p[1] == "无效果" for p in picked)
            if count == 0 and all_ineffective:
                self.abyss_stuck_rounds += 1
                if self.abyss_stuck_rounds >= 2:
                    print(
                        f"[{tag}选技能] 4选2连续{self.abyss_stuck_rounds}轮点击无效，"
                        f"疑似弹球衍生「3选1」弹窗，降级走3选1流程"
                    )
                    self.abyss_pick_one_fallback = True
                    self.abyss_stuck_rounds = 0
                    self._fallback_pick_one_from_abyss(tag, img, ax, ay)
            else:
                # 有任一卡位生效/读到张数 → 标准 4选2 正常，清掉卡住计数
                self.abyss_stuck_rounds = 0
        return (ax, ay)

    def find_click_skill_pick_one(self, tag="选技能", choose_threshold=0.8):
        """3选1 统一逻辑：卡位 ROI 按技能优先级排序，点排序第一的卡（点即生效）。

        卡位一律用带状 ROI（±165 / +243，half 95x115），小卡与大卡两套布局共用一套点位，
        不再区分模式——元素试炼同样会遇到局内升级的大卡三选一（锚点 y≈275、图标 +205），
        写死小卡的 +278 会让三张卡全部识别失败。

        翻牌判断：等三张卡都识别出来再比优先级，总等待封顶 PICK_ONE_FLIP_WAIT(2s)。
        正常翻牌≈0.6s 就三张全中立即 break；翻牌动画慢时最长等 2s，
        避免图标没翻开就超时决策（曾因此把空投轰炸误排到最后）。
        帧数上限按等待时长推导，确保不会因为帧数先耗尽而提前放弃等待。
        """
        max_wait = self.PICK_ONE_FLIP_WAIT
        flip_sleep = self.PICK_ONE_FLIP_INTERVAL
        # 帧数保险由时间上限推导：单帧≈识别0.11s+间隔0.2s≈0.31s，向上取整再留2帧余量
        max_frames = max(6, int(max_wait / (flip_sleep + self.PICK_ONE_FRAME_BUDGET)) + 2)
        offsets = self._card_offsets_3_band_icon()
        roi_half = (95, 115)
        min_tpl_side = 60
        icon_hits = 0
        self._skill_ocr_call_count = 0
        t0 = time.monotonic()
        deadline = t0 + max_wait
        preferred, detail = [], []
        sticky = {}
        img = None
        ax = ay = 0
        icon_centers = []
        click_centers = []
        early = self.SKILL_MATCH_EARLY_STOP
        for attempt in range(max_frames):
            # 预算不够再抓一帧时直接用上一帧的识别结果，避免总时长越过 max_wait
            if attempt and time.monotonic() + self.PICK_ONE_FRAME_BUDGET > deadline:
                break
            img = self.take_screenshot(force_new=True)
            if img is None:
                return None
            client_anchor = self._match_choose_skill_client(img, threshold=choose_threshold)
            if not client_anchor:
                return None
            ax, ay = client_anchor
            icon_centers = [(ax + dx, ay + dy) for dx, dy in offsets]
            click_centers = [(ax + dx, ay + dy) for dx, dy in self._card_offsets_3_click()]
            # 翻牌等待只跑图标匹配；高分卡位粘滞，少做 Phase1+2 重扫。
            # OCR 留到凑齐/超时后的最终决策帧，避免拖慢翻牌。
            sticky_detail = list(sticky.values()) if sticky else None
            preferred, detail = self._preferred_skill_slots(
                img, icon_centers, scale=self.SKILL_TPL_SCALE_PICK_ONE,
                return_detail=True, roi_half=roi_half, min_tpl_side=min_tpl_side,
                use_ocr=False, do_capture=False,
                sticky_detail=sticky_detail,
            )
            for d in detail:
                slot, rank, score = int(d[0]), int(d[1]), float(d[2])
                if rank < 999 and score >= early:
                    sticky[slot] = d
            any_hit = [d for d in detail if d[1] < 999]
            hit_count = len(any_hit)
            icon_hits = max(icon_hits, hit_count)
            elapsed = time.monotonic() - t0
            # 三张都翻开了 → 可以完整比较优先级
            if hit_count >= 3:
                break
            if elapsed >= max_wait:
                break
            if self.match_log_enabled:
                print(f"[{tag}] 第{attempt+1}帧已翻牌{hit_count}/3张，等其余翻牌 ({elapsed:.2f}s/{max_wait:.1f}s)")
            time.sleep(min(flip_sleep, max(0.0, deadline - time.monotonic())))

        elapsed = time.monotonic() - t0

        # 最终决策：复用翻牌 detail；仅必要时懒 OCR（同族细分/排除弹药/未识别）
        # use_derivative_name 恒开：衍生名既能细分偏好，也能在大图衍生卡反查大类
        t_post0 = time.monotonic()
        ocr_needed = self._slots_needing_skill_ocr(detail)
        if ocr_needed or self.skill_capture_enabled:
            preferred, detail = self._preferred_skill_slots(
                img, icon_centers, scale=self.SKILL_TPL_SCALE_PICK_ONE,
                return_detail=True, roi_half=roi_half, min_tpl_side=min_tpl_side,
                use_ocr=True, do_capture=True,
                use_derivative_name=True,
                icon_detail=detail,
            )
        post_ms = (time.monotonic() - t_post0) * 1000.0
        any_hit = [d for d in detail if d[1] < 999]
        if not any_hit:
            # 图标与 OCR 双双失败才算异常；此时才存图，避免大图衍生卡每轮刷诊断截图
            self._save_skill_debug(img, tag, ax, ay, suffix="unrecognized")

        slot = preferred[0]
        cx, cy = click_centers[slot]
        self._click_client(cx, cy, press_delay=0.12)
        time.sleep(0.3)
        chosen = next((d[3] for d in detail if d[0] == slot), "?")
        print(
            f"[{tag}] 3选1 翻牌{icon_hits}/3 识别{len(any_hit)}/3 "
            f"等待{elapsed:.2f}s ocr={self._skill_ocr_call_count} post={post_ms:.0f}ms "
            f"优先顺序={preferred} → 点卡位{slot}({chosen}) 客户区({cx},{cy})"
        )
        return (ax, ay)

    def _save_skill_debug(self, img, tag, ax, ay, suffix=""):
        """选技能识别异常时保存截图，便于事后诊断加载时序/布局问题。

        文件名带模式号、tag、帧标记（如 m0_环球_选技能_first），不同模式/阶段一眼可区分。
        """
        try:
            os.makedirs(self.screenshot_dir, exist_ok=True)
            mode_name = {0: "环球", 1: "主线", 2: "普通远征", 4: "深渊", 5: "元素", 6: "寰球征途"}.get(
                getattr(self, "mode", -1), f"m{getattr(self, 'mode', -1)}"
            )
            safe_tag = re.sub(r"[^\w\u4e00-\u9fff-]", "", str(tag))
            safe_suffix = f"_{re.sub(r'[^\w-]', '', str(suffix))}" if suffix else ""
            name = f"skill_m{getattr(self, 'mode', -1)}_{mode_name}_{safe_tag}_{int(time.time())}{safe_suffix}.png"
            path = os.path.join(self.screenshot_dir, name)
            cv2.imwrite(path, img)
            print(f"[{tag}] 诊断截图已保存: {path} (锚点客户区 y={ay})")
        except Exception as e:
            print(f"[{tag}] 保存诊断截图失败: {e}")

    def find_click_skill_element(self):
        """元素试炼选技能：前5轮4选2、第6轮起3选1；一律按技能优先级。
        两种布局靠"选择技能"标题中心 y 区分（客户区）：
          4选2 标题中心 y≈342；3选1 小卡 y≈195 / 大卡 y≈275
        分界取 310（3选1 大卡 275~279 与 4选2 342 之间，实测差距 63px）——
        旧的 280 只差 1px，火焰帧抖动就会把大卡三选一翻进 4选2 分支。
        不拿底部「x/2」确定按钮做判据：弹球衍生弹窗是「0/1确定」，与 0/2 模板
        分到 0.84，比阈值 0.90 低一点点，靠它判定反而会把 0/1 弹窗误判成 4选2。
        标题模板火焰动画帧会导致匹配分波动，阈值取 0.55。
        """
        img = self.take_screenshot(force_new=True)
        if img is None:
            return None
        client_anchor = self._match_choose_skill_client(img, threshold=0.55)
        if not client_anchor:
            return None
        ax, ay = client_anchor
        if ay >= 310:
            # 4选2：与深渊同一套优先级+按钮张数逻辑（火焰标题用 0.55）
            return self.find_click_skill_abyss(tag="元素", choose_threshold=0.55)
        return self.find_click_skill_pick_one(tag="元素", choose_threshold=0.55)

    def find_click_skill(self):
        """选技能总入口：所有模式统一按技能优先级选卡。"""
        self.find_click_think_tank()
        if self.mode == 4:
            return self.find_click_skill_abyss(tag="深渊")
        if self.mode == 5:
            return self.find_click_skill_element()
        # 主线/环球：3选1，卡位 ROI + 优先级（不再全屏盲匹配、不再固定点中间）
        return self.find_click_skill_pick_one(tag="选技能", choose_threshold=0.8)

    def find_battling(self):
        """判断是否在战斗中（灰度 ROI；选技能等遮罩 UI 仍算在战）。"""
        battles = [
            "battling.png",
            "battling-3.png",
            "battling-4.png",
            "battling-5.png",
            "auto-close.png",
            "choose-skill.png",
            "choose-skill-1.png",
            "open-skills.png",
        ]
        img = self.take_screenshot()
        if img is None:
            return None
        if len(img.shape) == 2:
            gray = img
        else:
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        rois = self._BATTLE_ROI
        for battle in battles:
            roi = rois.get(battle)
            if not roi:
                continue
            xy = self._match_template_roi_gray(battle, roi, 0.8, gray_img=gray)
            if xy:
                if not self.current_battle_time:
                    self.current_battle_time = time.time()
                return xy
        return None

    def _battle_ui_sentinel(self):
        """战斗内便宜门铃：是否有需要立刻处理的 UI（灰度 ROI）。

        未命中 → 跳过选技能/关闭长串并降频；命中 → 跑完整动作链。
        元素/深渊选技能标题阈值用 0.55，避免门铃比正式识别更严而漏检。
        return.png ROI 必须盖住结算中部（见 _BATTLE_ROI）。
        """
        choose_th = 0.55 if self.mode in (4, 5) else 0.8
        checks = (
            ("choose-skill.png", choose_th),
            ("choose-skill-1.png", choose_th),
            ("open-skills.png", 0.8),
            ("auto-close.png", 0.8),
            ("think_tank.png", 0.8),
            ("reconnection.png", 0.8),
            ("close.png", 0.8),
            ("return.png", 0.8),
        )
        img = self.take_screenshot()
        if img is None:
            return False
        if len(img.shape) == 2:
            gray = img
        else:
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        rois = self._BATTLE_ROI
        for name, th in checks:
            roi = rois.get(name)
            if roi and self._match_template_roi_gray(name, roi, th, gray_img=gray):
                return True
        return False

    def _note_battle_patrol(self, full_scan):
        """累计战斗内巡检统计，每 60s 打一行便于对比改前改后。"""
        now = time.time()
        st = getattr(self, "_battle_patrol_stats", None)
        if not st:
            st = {"t0": now, "loops": 0, "full": 0, "idle": 0}
            self._battle_patrol_stats = st
        st["loops"] += 1
        if full_scan:
            st["full"] += 1
        else:
            st["idle"] += 1
        if now - st["t0"] >= self.BATTLE_PATROL_LOG_INTERVAL:
            match_n = getattr(self, "_match_stat_calls", 0)
            match_ms = getattr(self, "_match_stat_ms", 0.0)
            ocr_n = getattr(self, "_ocr_stat_calls", 0)
            ocr_ms = getattr(self, "_ocr_stat_ms", 0.0)
            print(
                f"[巡检] battle {int(self.BATTLE_PATROL_LOG_INTERVAL)}s "
                f"loops={st['loops']} full={st['full']} idle={st['idle']} "
                f"match_calls={match_n} match_ms={match_ms:.0f} "
                f"ocr_calls={ocr_n} ocr_ms={ocr_ms:.0f}"
            )
            st["t0"] = now
            st["loops"] = st["full"] = st["idle"] = 0
            self._match_stat_calls = 0
            self._match_stat_ms = 0.0
            self._ocr_stat_calls = 0
            self._ocr_stat_ms = 0.0

    def find_click_dont_battle_return(self):
        """判断能否点击返回按钮"""
        self.click_template("return-1.png")

    def find_click_return(self):
        """判断能否点击返回主界面"""
        return_button = self.find_template("return.png")
        if return_button:
            # 主线自动下一关：必须与 return.png 命中帧同帧判定结算页。
            # 根因（2026-12-05 实测）：外层/内层的 _mainline_try_settlement()
            # 用 force_new 另截一帧，而它与本函数之间隔着 find_click_skill()
            # ——后者用 force_new=True 刷帧且 OCR 耗时数百 ms 到数秒。结算页
            # 在这期间弹出时，拦截看到的帧 A 是战斗画面（判据全不命中），本函数
            # 拿到的帧 B 已是结算页 → 拦截漏判、成功意图丢失。
            # 诊断日志已证实：通用返回命中时 OCR 关键词齐全，拦截却未触发。
            # 这里用缓存帧（TTL 0.1s 内与 find_template 同一帧）判定，两侧严格同帧。
            # 只用 OCR 判据，不做 return.png 模板兜底——本函数已被 return.png
            # 命中触发，若再兜底会把任何含"返回"按钮的页面误当结算页。
            if self.mode == 1 and getattr(self, "mainline_auto_next", False):
                img = self.take_screenshot()
                settle = self.mainline_settlement_info(img=img)
                if settle:
                    self.run_mainline_settlement_step(settle)
                    return
            # 诊断：主线自动下一关开启时，若结算拦截漏判导致通用返回先命中，
            # 打印当时 OCR 读到的结算关键词，便于定位是判据问题还是时序问题。
            if self.mode == 1 and getattr(self, "mainline_auto_next", False):
                texts = self._ocr_text_boxes(self.take_screenshot(), min_score=0.4)
                keys = ["奖励总览", "伤害统计", "再来一次", "恭喜获得", "已获得奖励", "完美通关", "挑战失败"]
                hits = [(t[0], int(t[2])) for t in texts if any(k in t[0] for k in keys)]
                print(f"[主线诊断] 通用返回命中，结算关键词={hits}")
            self.current_battle_time = 0
            if self.mode not in [2, 3]:
                self.battle_count_add()
            # 互环：通关返回 = 本局结束，翻转到下一局角色
            self._mutual_on_battle_finished()

            if self.mode == 0 and self.rich_mode == 1:
                # 穷B结算点返回后会回到原房间。标记盖住随后离房
                # （这轮 return-1，下轮开头 find_click_sure），避免再空等房主。
                self._huanqiu_leave_after_clear = True
                self._huanqiu_leave_seen_room = False
            self.click(*return_button)
            print(f"战斗次数: {self.battle_count}")
            time.sleep(0.1)

    def battle_count_add(self):
        """战斗次数+1"""
        now = time.time()
        if now - self.last_battle_count_time >= 5:
            self.battle_count += 1
            self.last_battle_count_time = now
            if self.on_battle_count_changed:
                self.on_battle_count_changed(self.battle_count)

    def find_stop(self):
        """找到停止按钮"""
        stop = self.find_template("battling.png")
        if stop:
            return stop
        return None

    def force_click_stop(self):
        """强制点击停止按钮"""
        (left, top, width, height) = self.game_window
        stop_left = left + 50
        stop_top = top + 85
        stop = (stop_left, stop_top)
        print(f"强制点击停止按钮: {stop}")
        self.click(*stop)
        
    def find_click_exit(self):
        """判断能否点击退出按钮"""
        self.click_template("exit.png")

    def mainline_page_info(self, img=None):
        """识别主线卡关页：难度标签(普通/精英) + 开始游戏按钮，全部用 OCR 文本锚点。

        返回 {'img':img, 'difficulty':[(text,cx,cy,score)], 'start':(text,cx,cy,score)}
        或 None。远征/征途房间同样有「开始游戏」按钮，但没有「普通/精英」难度标签，
        靠两者共存区分，避免串模式误点。

        不用 card-normal-1.png / card-normal.png / card-start.png 做判据：11-30 实测
        在当前游戏 UI 上分别只有 0.745 / 0.593 / 0.438，其中 card-normal-1 还误命中
        了「精英」标签（模板失配 → 点错难度 → 永远到不了开始游戏）。
        """
        if img is None:
            img = self.take_screenshot(force_new=True)
        if img is None:
            return None
        h, _ = img.shape[:2]
        texts = self._ocr_text_boxes(img, min_score=0.5)
        difficulty = [
            t for t in texts
            if t[0] in ("普通", "精英") and 0.15 * h < t[2] < 0.40 * h
        ]
        starts = [
            t for t in texts
            if "开始游戏" in t[0] and t[2] > 0.68 * h
        ]
        if not difficulty or not starts:
            return None
        return {
            "img": img,
            "difficulty": difficulty,
            "start": max(starts, key=lambda t: t[3]),
        }

    @staticmethod
    def _tab_green_score(img, cx, cy, half_w=45, half_h=14):
        """难度标签底色的"绿"程度：BGR 通道 G-B。选中(绿)为正，未选中(棕)接近 0/为负。"""
        h, w = img.shape[:2]
        x1, x2 = max(0, int(cx - half_w)), min(w, int(cx + half_w))
        y1, y2 = max(0, int(cy - half_h)), min(h, int(cy + half_h))
        if x2 <= x1 or y2 <= y1:
            return 0.0
        mean = img[y1:y2, x1:x2].mean(axis=(0, 1))
        return float(mean[1] - mean[0])

    def _mainline_ensure_normal(self, info):
        """只在「普通」未选中时点它；拿不准也点一次（重复点已选标签无副作用）。"""
        normal = next((t for t in info["difficulty"] if t[0] == "普通"), None)
        if not normal:
            return False
        scores = {
            t[0]: self._tab_green_score(info["img"], t[1], t[2])
            for t in info["difficulty"]
        }
        if "精英" in scores and scores["普通"] <= scores["精英"] + 20:
            pos = self._client_xy(normal[1], normal[2])
            if pos:
                self.click(*pos)
                self._log_throttled("mainline.difficulty", "[主线] 点击「普通」难度标签")
                time.sleep(0.2)
        return True

    def mainline_settlement_info(self, img=None, texts=None):
        """识别主线结算页，返回 {'img','kind','anchor','texts'} 或 None。

        判据分层（用户实测 12-04）：
          - 结算页共有特征：底部「奖励总览」/「伤害统计」(y≈0.75h)，
            游戏内通知只盖顶部，遮不到这里。
          - 失败页独有：底部「再来一次」(y≈0.85h)。
          - 中部「恭喜获得」(成功) /「已获得奖励」(失败) 作补充——会被通知
            遮盖，不能单独依赖，只能作为额外的成功/失败信号。

        「完美通关」/「挑战失败」一概不用：用户实测这两个标题会被通知遮盖。
        """
        if img is None:
            img = self.take_screenshot(force_new=True)
        if img is None:
            return None
        if texts is None:
            texts = self._ocr_text_boxes(img, min_score=0.5)
        h, _ = img.shape[:2]
        bottom = 0.6 * h
        # 结算页共有锚点：底部「奖励总览」/「伤害统计」
        settle = next(
            (t for t in texts
             if ("奖励总览" in t[0] or "伤害统计" in t[0]) and t[2] > bottom),
            None,
        )
        # 失败页独有：底部「再来一次」
        retry = next(
            (t for t in texts if "再来一次" in t[0] and t[2] > bottom), None
        )
        # 中部补充信号（会被通知遮盖，只作辅助）
        success_mid = next(
            (t for t in texts
             if "恭喜获得" in t[0] and 0.12 * h < t[2] < 0.40 * h), None
        )
        fail_mid = next(
            (t for t in texts
             if "已获得奖励" in t[0] and 0.12 * h < t[2] < 0.40 * h), None
        )
        if not settle and not success_mid and not fail_mid:
            return None
        # 失败：有「再来一次」或中部「已获得奖励」；否则算成功
        is_fail = bool(retry or (fail_mid and not success_mid))
        anchor = retry or fail_mid or success_mid or settle
        return {
            "img": img,
            "texts": texts,
            "kind": "fail" if is_fail else "success",
            "anchor": anchor,
        }

    def _mainline_click_settle_button(self, info, keywords):
        """在结算页同帧里找按钮文字并点击；未点中返回 False。"""
        for text, cx, cy, _ in info.get("texts") or []:
            if any(k in text for k in keywords):
                pos = self._client_xy(cx, cy)
                if pos:
                    self.click(*pos)
                    time.sleep(0.3)
                    return True
        return False

    def _mainline_try_settlement(self):
        """主线自动下一关：先于通用 find_click_return() 拦截结算页。

        返回 True 表示本轮已处理结算，主循环必须 continue——否则通用返回
        会把结算页点掉，成功/失败意图丢失，下一关就跳不过去。
        """
        if self.mode != 1 or not getattr(self, "mainline_auto_next", False):
            return False
        settle = self.mainline_settlement_info()
        if not settle:
            # OCR 判据依赖文字，游戏通知遮挡是随机的：上次遮中部，这次可能
            # 连底部「奖励总览」也遮住 → 整段识别失效，结算页被通用
            # find_click_return() 点掉，又开当前关。用 return.png 模板兜底：
            # 实测结算页 0.92、卡关页 0.34，不受通知遮挡影响。
            # 成功/失败再按同帧 OCR 的「再来一次」判断；读不到就当成功
            # （失败页有该按钮，误判只会导致多打一次当前关，不会跳错关）。
            img = self.take_screenshot(force_new=True)
            if img is None or not self.find_template("return.png", 0.88):
                return False
            texts = self._ocr_text_boxes(img, min_score=0.5)
            is_fail = (
                any("再来一次" in t[0] for t in texts)
                or self.find_template("mainline-retry.png", 0.85) is not None
            )
            settle = {
                "img": img,
                "texts": texts,
                "kind": "fail" if is_fail else "success",
                "anchor": None,
            }
            self._log_throttled(
                "mainline.settle.template_fallback",
                "[主线] 结算页 OCR 未读到，用返回按钮模板兜底识别",
            )
        return self.run_mainline_settlement_step(settle)

    def _mainline_level_title(self, img=None):
        """读卡关页顶部关卡号标题（如「101.物流大厅」），用于确认右箭头是否换关。"""
        texts = self._ocr_text_boxes(img, min_score=0.55)
        h = (img.shape[0] if img is not None else 1010)
        import re as _re
        for text, cx, cy, _ in texts:
            if cy >= 0.25 * h:
                continue
            # 关卡标题形如「101.物流大厅」：数字点号后必须跟中文。
            # 不加中文约束会把顶部金币「321.23万」误当关卡号。
            if _re.match(r"^\d{2,4}\.[\u4e00-\u9fff]", text):
                return text
        return None

    def run_mainline_settlement_step(self, info):
        """结算页一步：成功→点返回并标记待进下一关；失败→重打当前关。

        返回 True 表示已处理，主循环必须 continue，不能让通用
        find_click_return() 再点一次返回（会丢掉"成功"意图）。
        """
        kind = info["kind"]
        if kind == "success":
            # 成功页底部「返回」；OCR 未读到时退回模板，保证一定能离页。
            if not self._mainline_click_settle_button(info, ["返回"]):
                self.click_template("return.png")
            self.mainline_pending_advance = True
            self.mainline_advance_clicked = False
            self.mainline_advance_since = time.time()
            self._log_throttled(
                "mainline.settle.success",
                "[主线] 挑战成功，返回后自动进入下一关",
            )
        else:
            # 失败页有「再来一次」；点它直接重开当前关，无需回卡关页。
            if not self._mainline_click_settle_button(info, ["再来一次"]):
                self.click_template("return.png")
            self.mainline_pending_advance = False
            self.mainline_advance_clicked = False
            self._log_throttled(
                "mainline.settle.fail",
                "[主线] 挑战失败，重打当前关卡",
            )
        self.battle_count_add()
        time.sleep(0.4)
        return True

    def run_mainline_step(self):
        """主线一步：不在卡关页才点底部战斗 TAB；在卡关页按文字锚点选普通 + 开始游戏。

        返回 True 表示本轮已处理；False 表示未识别到可操作元素，主循环继续。
        这样即使 OCR 暂未读到文字，也不会每轮重复点「战斗」TAB。
        """
        info = self.mainline_page_info()

        # 自动下一关：成功结算点完返回后，这里接管卡关页的推进。
        # 用「关卡标题变化」确认真的换了关，不能只看点过右箭头——否则点击
        # 未生效时会停在新页面空转。锁页（用户截图：中间灰锁、无开始游戏）
        # 点左箭头退回当前关并清 pending，避免每轮反复右箭头空转。
        if getattr(self, "mainline_auto_next", False) and getattr(
            self, "mainline_pending_advance", False
        ):
            lock = self.find_template("mainline-level-lock.png", 0.9)
            if lock:
                self.click_template("mainline-prev-arrow.png", sleep_after=0.4)
                self.mainline_pending_advance = False
                self.mainline_advance_clicked = False
                self._log_throttled(
                    "mainline.advance.locked",
                    "[主线] 下一关未解锁，退回当前关卡继续挑战",
                )
                return True
            if info is None:
                # 返回后卡关页尚未渲染，等下一轮；超时兜底清状态防卡死。
                if time.time() - self.mainline_advance_since > 15:
                    self.mainline_pending_advance = False
                    self.mainline_advance_clicked = False
                    self._log_throttled(
                        "mainline.advance.timeout", "[主线] 等待下一关超时，保持当前关"
                    )
                return True
            title = self._mainline_level_title(info["img"])
            if not self.mainline_advance_clicked:
                self.mainline_advance_title = title
                if self.click_template("mainline-next-arrow.png", sleep_after=0.5):
                    self.mainline_advance_clicked = True
                    self.mainline_advance_since = time.time()
                    self.mainline_difficulty_ready = False
                    self._log_throttled(
                        "mainline.advance.next",
                        f"[主线] 点击右箭头进入下一关（原关卡 {title}）",
                    )
                return True
            # 原关卡标题没读到（顶部被游戏通知遮住，实战常见）时，标题变化
            # 判据不可用；用短等待后放行，避免白等 8 秒超时才继续。
            if not self.mainline_advance_title:
                if time.time() - self.mainline_advance_since > 1.5:
                    self.mainline_pending_advance = False
                    self.mainline_advance_clicked = False
                    self.mainline_difficulty_ready = False
                    self._log_throttled(
                        "mainline.advance.fast",
                        "[主线] 已进入下一关（原标题未识别），开始挑战",
                    )
                return True
            # 已点右箭头：标题变了才算换关成功，清状态继续走开始游戏；
            # 标题未变且超时则视为点击无效，保持当前关。
            if title and title != self.mainline_advance_title:
                self.mainline_pending_advance = False
                self.mainline_advance_clicked = False
                self.mainline_difficulty_ready = False
                self._log_throttled(
                    "mainline.advance.ok",
                    f"[主线] 已进入下一关「{title}」，开始挑战",
                )
            elif time.time() - self.mainline_advance_since > 8:
                self.mainline_pending_advance = False
                self.mainline_advance_clicked = False
                self._log_throttled(
                    "mainline.advance.stuck", "[主线] 右箭头未换关，保持当前关卡"
                )
                return True
            else:
                return True

        if info is None:
            self.mainline_difficulty_ready = False
            if self._get_ocr_engine() is None:
                # OCR 依赖缺失时保留旧链路，但必须显式告警，不能静默空转。
                self._log_throttled(
                    "mainline.noocr", "[主线] OCR 不可用，回退旧模板（可能随游戏更新失配）"
                )
                self.find_click_card()
                return True
            tab = self.find_template("battle-1.png", 0.9) or self.find_template("battle.png", 0.9)
            if tab:
                self.click(*tab)
                self._log_throttled("mainline.tab", "[主线] 未在卡关页，点击底部「战斗」TAB")
                return True
            self._log_throttled("mainline.wait", "[主线] 等待卡关页出现（未识别到战斗TAB/难度标签）")
            return False

        if not self.mainline_difficulty_ready:
            self._mainline_ensure_normal(info)
            self.mainline_difficulty_ready = True

        # 点开始游戏后有加载过程，3 秒内不重复点击；离开页面会清零难度状态。
        if time.time() - self.mainline_last_start_ts < 3:
            return True
        start = info["start"]
        pos = self._client_xy(start[1], start[2])
        if not pos:
            return False
        self.click(*pos)
        self.mainline_last_start_ts = time.time()
        self._log_throttled(
            "mainline.start",
            f"[主线] 点击「开始游戏」(OCR {start[3]:.2f} @ {int(start[1])},{int(start[2])})",
        )
        time.sleep(0.2)
        return True

    def find_click_card(self):
        """旧主线模板链路：仅 OCR 依赖不可用时兜底，正常流程走 run_mainline_step()。"""
        card1 = self.find_template("card-normal-1.png")
        if card1:
            self.click(*card1)
            time.sleep(0.2)
        card = self.find_template("card-normal.png")
        if card:
            self.click(*card)
            time.sleep(0.2)
            card = self.find_template("card-start.png")
            if card:
                self.click(*card)
                time.sleep(0.1)

    def find_click_orange_start_game(self):
        """判断能否点击橘子开始游戏按钮"""
        self.click_template("orange-start.png")

    def expedition_page_info(self, img=None, texts=None):
        """远征房间通用识别：只认所有副本共有的房间结构文字，不认具体副本标题。

        11-30 实测根因：远征有多个副本（生化实验室 / 暗黑修道院 / 法老王墓穴…），
        房间按钮模板 expedition-team-hall.png 在用户日志里只有 0.536，
        expedition-exit.png 0.581 且误命中画面中部，expedition-tickets.png 0.916
        则只是底部常驻门票 HUD（任何状态都在），拿它判断"有票可开"必然误判。
        文字锚点用所有副本共有的「远征一队/二队」+「开始游戏/组队大厅/房间锁」，
        副本标题只记日志、不参与判定，游戏新增副本也无需改代码。

        返回 {'img','team','start','hall','lock','title'} 或 None（不在房间）。
        texts 可由调用方一次 OCR 后传入，避免同一帧跑两遍全屏 OCR。
        """
        if img is None:
            img = self.take_screenshot(force_new=True)
        if img is None:
            return None
        h, w = img.shape[:2]
        if texts is None:
            texts = self._ocr_text_boxes(img, min_score=0.5)
        team = next((
            t for t in texts
            if "队" in t[0] and ("远征" in t[0] or "一队" in t[0] or "二队" in t[0])
            and 0.68 * h < t[2] < 0.86 * h
        ), None)
        bottom = [t for t in texts if t[2] > 0.84 * h]
        start = next((t for t in bottom if "开始游戏" in t[0]), None)
        hall = next((t for t in bottom if "组队大厅" in t[0]), None)
        lock = next((t for t in bottom if "房间锁" in t[0]), None)
        if not team or not (start or hall or lock):
            return None
        # 标题仅用于日志：取上方左侧最长的副本名，排除顶部状态栏与"限时/奖励"行
        titles = [
            t for t in texts
            if 0.11 * h < t[2] < 0.22 * h and t[1] < 0.55 * w
            and len(t[0]) >= 3 and not t[0].isdigit()
            and not any(k in t[0] for k in ("时长", "奖励", "挑战", "分"))
        ]
        title = min(titles, key=lambda t: t[2]) if titles else None
        return {
            "img": img, "team": team, "start": start,
            "hall": hall, "lock": lock, "title": title,
        }

    @staticmethod
    def _expedition_hp_ratio(text):
        """OCR 血条文本 → 百分比数值；非血条文本返回 None。

        OCR 会把 `100%` 左右读反成 `%001`，也会读出 `85.04%` 这类
        非满血条。点小怪只需要知道「这是血条」，数值仅用于日志。
        """
        s = (text or "").replace("％", "%").strip()
        if "%" not in s:
            return None
        digits = "".join(ch for ch in s if ch.isdigit() or ch == ".")
        if not digits or digits in (".", ".."):
            return None
        if s.startswith("%"):
            digits = digits[::-1]  # `%001` → `100`
        try:
            value = float(digits)
        except ValueError:
            return None
        return value if 0 <= value <= 100 else None

    def _bonus_remain_count(self, texts, count_box):
        """解析「本周剩余翻牌次数：N/M」里的剩余次数 N，读不到返回 None。

        OCR 常把这行拆成两条：前半句「本周剩余翻牌次数：」和后半句「0/3」，
        只看 count_box 会拿不到数字。所以先在整行文本里找 N/M，找不到再
        去同一行（y 相差 12px 内）右侧的独立片段里找。
        """
        pattern = re.compile(r"(\d+)\s*/\s*(\d+)")
        if count_box:
            m = pattern.search(count_box[0])
            if m:
                return int(m.group(1))
            cy = count_box[2]
            near = [t for t in texts if abs(t[2] - cy) <= 12 and t[1] > count_box[1]]
            for t in sorted(near, key=lambda t: t[1]):
                m = pattern.search(t[0])
                if m:
                    return int(m.group(1))
        for t in texts:
            if "翻牌次数" in t[0] or "翻牌" in t[0]:
                m = pattern.search(t[0])
                if m:
                    return int(m.group(1))
        return None

    def expedition_battle_info(self, img=None, texts=None):
        """识别远征战斗准备页 / 怪物强化弹窗。

        战斗页和组队房间共用底部「远征一队/二队」HUD：expedition-team-2.png
        在两页都是 0.98，旧模板兜底会把战斗页误判成房间，于是走到
        handle_expedition_team_state()，按血条 100% 点到 BOSS，弹出
        「怪物强化」弹窗；弹窗遮住房间按钮后又被判成"不在房间"，去
        历练大厅反复上滑找挑战按钮——这就是用户说的「卡在 BOSS 调整界面滑动」。

        判据全部用战斗页特有文字：
          settlement — 「挑战成功」/「点击空白处继续」
          dialog_busy — 「关卡正在挑战中」（队友已进）
          dialog_locked — 「关卡尚未/尚末解锁」（首领未开）
          dialog — 「怪物强化/生化强化」弹窗；可点「开始挑战」，或已击败仅关 X
          prep — 「剩余…时间」+「首领血量」；附带 minions/boss/defeated
        返回 {'img','phase',...} 或 None（不是战斗页）。
        """
        if img is None:
            img = self.take_screenshot(force_new=True)
        if img is None:
            return None
        if texts is None:
            texts = self._ocr_text_boxes(img, min_score=0.5)
        h, _ = img.shape[:2]
        # 每天前几次征途结束会先出「惊喜奖励」翻牌页，必须点卡片才继续；
        # 它没有「挑战成功/点击空白处继续」，不单独判会落到 None → 走大厅导航乱上滑。
        bonus_title = next((t for t in texts if "惊喜奖励" in t[0]), None)
        bonus_count = next((t for t in texts if "翻牌次数" in t[0]), None)
        bonus_over = next((t for t in texts if "已结束" in t[0]), None)
        if bonus_title or (bonus_count and bonus_over):
            return {
                "img": img,
                "phase": "bonus_cards",
                "title": bonus_title,
                "count": bonus_count,
                "remain": self._bonus_remain_count(texts, bonus_count),
            }
        # 小怪结算层盖在准备页 HUD 上：顶部「剩余时间/首领血量」仍在，
        # 若不先识别会落入 prep 空等小怪血条（双人打不过清完小怪后卡死）。
        settle_continue = next(
            (t for t in texts if "空白" in t[0] and "继续" in t[0]), None
        )
        settle_title = next((t for t in texts if "挑战成功" in t[0]), None)
        # OCR 可能漏读标题（动画/横幅遮挡）；结算页 tab 是独有特征，补判据。
        settle_reward = next(
            (t for t in texts
             if "奖励总览" in t[0] or "伤害统计" in t[0] or "恭喜获得" in t[0]),
            None,
        )
        if settle_continue or settle_title or settle_reward:
            return {
                "img": img,
                "phase": "settlement",
                "continue": settle_continue,
                "title": settle_title,
                # 真正的关闭入口：「返回」按钮；标题文字点了页面不会关。
                "return": next(
                    (t for t in texts
                     if t[0].strip() == "返回" and t[2] > 0.7 * h),
                    None,
                ),
            }
        busy = next(
            (t for t in texts if "关卡" in t[0] and "挑战中" in t[0]), None
        )
        locked = next(
            (t for t in texts if "关卡" in t[0] and "解锁" in t[0]), None
        )
        # 「生化强化」是强化弹窗子类型；「怪物已击败」是底部不可点态（无开始挑战）。
        buff = next(
            (
                t for t in texts
                if "怪物强化" in t[0] or "怪物加强" in t[0] or "生化强化" in t[0]
            ),
            None,
        )
        dead_btn = next((t for t in texts if "怪物已击败" in t[0]), None)
        start = next((t for t in texts if "开始挑战" in t[0]), None)
        timer = next(
            (t for t in texts if "剩余" in t[0] and "时间" in t[0]), None
        )
        top_hp = next((t for t in texts if "首领血量" in t[0]), None)
        if not (busy or locked or buff or dead_btn or start or timer or top_hp):
            return None
        # 占用/未解锁/强化弹窗优先：背景仍有首领血量时不能落入 prep 盲点小怪。
        if busy or locked or buff or dead_btn or (start and not top_hp):
            if busy:
                return {
                    "img": img, "phase": "dialog_busy",
                    "start": start, "buff": buff, "banner": busy,
                }
            if locked:
                return {
                    "img": img, "phase": "dialog_locked",
                    "start": start, "buff": buff, "banner": locked,
                }
            return {
                "img": img, "phase": "dialog",
                "start": start, "buff": buff, "dead": dead_btn,
            }
        if not timer or not top_hp:
            return None
        # 血条分区以 x 为主，不能只按 y：深海遗迹的小怪血条居中
        # (x≈270/y463)，和标准布局 BOSS (x≈271/y457) 几乎同高。
        #   标准布局：小怪在左右两侧 x≈151/391，BOSS 居中 x≈271；
        #   深海遗迹：单只小怪居中 x≈270，另一只「已击败」，无独立 BOSS 血条。
        # 文本不要求精确 100%：OCR 会把 100% 读成 %001，战斗中也会是 85.04%。
        fulls = [
            t for t in texts
            if self._expedition_hp_ratio(t[0]) is not None
            and 0.3 * h < t[2] < 0.8 * h
        ]
        defeated = [
            t for t in texts
            if "击败" in t[0] and 0.48 * h < t[2] < 0.8 * h
        ]
        w = img.shape[1]
        side = [t for t in fulls if abs(t[1] - w / 2) > 80]
        center = [t for t in fulls if abs(t[1] - w / 2) <= 80]
        if side:
            # 左右血条一定是小怪，居中那条是 BOSS（标准布局）。
            minions = sorted(side, key=lambda t: -t[2])
            boss = center
        elif center and len(defeated) == 1 and any(
            abs(d[1] - center[0][1]) < 80 for d in defeated
        ):
            # 深海单怪：居中血条与「已击败」同 x，是还活着的那只小怪。
            minions = center
            boss = []
        else:
            minions = []
            boss = center
        # 血条掉到非 100% 时 fulls 为空，但仍是战斗页；必须继续返回 prep，
        # 否则会被队伍标签模板兜底判成房间，在战斗中误点准备/开始游戏。
        return {
            "img": img, "phase": "prep", "minions": minions,
            "boss": boss, "defeated": defeated,
            "timer": timer, "top": top_hp,
        }

    def _close_expedition_challenge_dialog(self):
        """关掉怪物强化弹窗：模板关闭优先，否则点纸窗右上角 X 区域。"""
        if self.find_click_close() or self.find_click_home_close():
            time.sleep(0.2)
            return True
        pos = self._client_xy(500, 210)
        if pos:
            self.click(*pos)
            time.sleep(0.2)
            return True
        return False

    def _expedition_slot_minions(self, img=None):
        """左右小怪槽位兜底锚点（血条被皮肤特效挡住、OCR 读不到 100% 时用）。"""
        if img is not None:
            h, w = img.shape[:2]
        else:
            h, w = 1010, 542
        y = int(0.627 * h)  # 约等于实测小怪血条 y≈633/1010
        return [("slot", int(0.28 * w), y, 0.0), ("slot", int(0.72 * w), y, 0.0)]

    def _merge_expedition_minion_targets(self, minions, defeated, img=None):
        """OCR 血条优先；只有完全读不到血条时才用固定槽位兜底。

        深海遗迹单怪是居中坐标，若拿到 OCR 目标还补左右槽位，
        下一轮「换另一侧」会点到写死的血条位置（x≈151/391,y≈533）。
        """
        targets = list(minions or [])
        dead = list(defeated or [])
        if len(dead) >= 2:
            return targets
        if targets:
            return targets
        # 纯 BOSS 副本（如 G1 巨兽巢穴）画面里没有小怪，盲点左右槽位只会空点；
        # 返回空列表让下游直接走「冷却后试首领」。
        if getattr(self, "zhentu_current_g", None) in ZHENTU_G_NO_MINIONS:
            return targets
        for slot in self._expedition_slot_minions(img):
            if any(abs(m[1] - slot[1]) < 80 for m in targets):
                continue
            if any(abs(d[1] - slot[1]) < 80 for d in dead):
                continue
            targets.append(slot)
        return targets

    def _pick_expedition_minion(self, minions):
        """选一只满血小怪；若刚遇到占用弹窗，优先换另一侧。"""
        if not minions:
            return None
        avoid = self._expedition_avoid_minion_x
        if avoid is not None:
            others = [m for m in minions if abs(m[1] - avoid) > 80]
            if others:
                return others[0]
        return minions[0]

    def run_expedition_battle_step(self, info, tag="远征"):
        """战斗页一步：结算/弹窗分流/点小怪/冷却试首领。

        远征与征途共用；tag 只改日志前缀。
        返回 True 表示本轮已处理，主循环 continue；任何情况下都不回退到
        「回基地 → 历练大厅 → 上滑找挑战按钮」的导航链（那会在弹窗上空滑）。
        """
        if info.get("phase") == "bonus_cards":
            # 翻牌页退出规则（用户实机确认）：
            #   剩余次数 > 0 → 按顺序点四张卡片各一次，最后点「本周剩余翻牌次数」文字退出
            #   剩余次数 = 0 → 问号卡已翻不动，直接点该文字退出
            # 曾经卡死的原因：无论次数都只点第一张卡，次数用完后那张卡点不动，
            # 11 秒一轮空转到天荒地老。
            img = info.get("img")
            h, w = (img.shape[:2] if img is not None else (1010, 542))
            remain = info.get("remain")
            # 四张卡片中心比例：实测 542x1010 下为 x=164/381、y=415/733
            card_points = [
                (0.3026 * w, 0.4109 * h),
                (0.7030 * w, 0.4109 * h),
                (0.3026 * w, 0.7257 * h),
                (0.7030 * w, 0.7257 * h),
            ]
            if remain is None or remain > 0:
                for idx, (cx, cy) in enumerate(card_points, 1):
                    pos = self._client_xy(int(cx), int(cy))
                    if not pos:
                        break
                    self.click(*pos)
                    self._log_throttled(
                        "expedition.bonus",
                        f"[{tag}] 点击「惊喜奖励」第{idx}张卡片",
                    )
                    time.sleep(0.4)
            # 退出入口：点「本周剩余翻牌次数」文字位置
            count_box = info.get("count")
            if count_box:
                exit_xy = (count_box[1], count_box[2])
            else:
                exit_xy = (0.4982 * w, 0.9114 * h)
            pos = self._client_xy(int(exit_xy[0]), int(exit_xy[1]))
            if pos:
                self.click(*pos)
                self._log_throttled(
                    "expedition.bonus.exit",
                    f"[{tag}] 点击「本周剩余翻牌次数」退出翻牌页"
                    f"（剩余次数 {remain}）",
                )
                time.sleep(0.3)
            return True

        if info.get("phase") == "settlement":
            # 「挑战成功」标题不可点；结算页真正的关闭入口是「返回」按钮。
            # 没有返回按钮的结算层才退回「点击空白处继续」或点标题兜底。
            anchor = (
                info.get("return") or info.get("continue") or info.get("title")
            )
            if anchor:
                pos = self._client_xy(anchor[1], anchor[2])
            else:
                # OCR 只认出结算态但漏坐标时，点客户区中部空白关掉奖励层
                img = info.get("img")
                h, w = (img.shape[:2] if img is not None else (1010, 542))
                pos = self._client_xy(w // 2, int(h * 0.55))
            if pos:
                self.click(*pos)
                self._log_throttled(
                    "expedition.settlement",
                    f"[{tag}] 点击关闭「挑战成功」结算层",
                )
                time.sleep(0.2)
            return True

        if info.get("phase") == "dialog_busy":
            self._close_expedition_challenge_dialog()
            if self._expedition_last_minion_x is not None:
                self._expedition_avoid_minion_x = self._expedition_last_minion_x
            self._log_throttled(
                "expedition.dialog.busy",
                f"[{tag}] 关卡正在挑战中，关闭弹窗并改点另一小怪",
            )
            return True

        if info.get("phase") == "dialog_locked":
            self._close_expedition_challenge_dialog()
            self._expedition_boss_try_ts = time.time()
            self._log_throttled(
                "expedition.dialog.locked",
                f"[{tag}] 关卡尚未解锁，关闭弹窗，10 秒后再试首领",
            )
            return True

        if info.get("phase") == "dialog":
            btn = info.get("start")
            if btn:
                self._expedition_avoid_minion_x = None
                pos = self._client_xy(btn[1], btn[2])
                if pos:
                    self.click(*pos)
                    self._log_throttled(
                        "expedition.dialog.start",
                        f"[{tag}] 点击「开始挑战」关闭怪物强化弹窗",
                    )
                    time.sleep(0.2)
                    return True
                # OCR 有文字但坐标异常时再试模板
                self.find_click_start_challenge()
                return True
            # 已击败 / 无「开始挑战」：点 X 关掉，避免再点同一只小怪。
            if self._expedition_last_minion_x is not None:
                self._expedition_avoid_minion_x = self._expedition_last_minion_x
            self._close_expedition_challenge_dialog()
            self._log_throttled(
                "expedition.dialog.dead",
                f"[{tag}] 怪物已击败/无开始挑战，关闭弹窗并改点另一小怪",
            )
            return True

        minions = self._merge_expedition_minion_targets(
            info.get("minions"), info.get("defeated"), info.get("img")
        )
        if minions:
            t = self._pick_expedition_minion(minions)
            pos = self._client_xy(t[1], t[2] - 100)
            if pos:
                self._expedition_last_minion_x = t[1]
                self.click(*pos)
                kind = f"OCR 血条 {t[0]}" if t[0] != "slot" else "槽位兜底"
                self._log_throttled(
                    "expedition.minion",
                    f"[{tag}] 先点小怪调整 ({kind} @ {int(t[1])},{int(t[2])})",
                )
                time.sleep(0.2)
                return True

        boss = info.get("boss") or []
        top = info.get("top")
        now = time.time()
        wait = self.EXPEDITION_BOSS_TRY_INTERVAL - (now - self._expedition_boss_try_ts)
        if wait > 0:
            self._log_throttled(
                "expedition.boss.wait",
                f"[{tag}] 无满血小怪，{int(wait)} 秒后再试首领",
            )
            return True
        target = boss[0] if boss else top
        if target:
            pos = self._client_xy(target[1], target[2] - (40 if boss else 0))
            if pos:
                self._expedition_boss_try_ts = now
                self.click(*pos)
                self._log_throttled(
                    "expedition.boss.try",
                    f"[{tag}] 试探点击首领 (OCR @ {int(target[1])},{int(target[2])})",
                )
                time.sleep(0.2)
                return True
        self._log_throttled(
            "expedition.prep.wait", f"[{tag}] 战斗准备页未见可点目标，等待渲染"
        )
        return True

    @staticmethod
    def _expedition_is_host(info):
        """房主判据：房间内「开始游戏」按钮可见。不再用常驻门票 HUD 图标。"""
        return bool(info and info.get("start"))

    def find_expedition_team(self):
        """判断能否在远征队伍中：OCR 房间结构优先，旧小模板仅兜底。"""
        if self._get_ocr_engine() is not None and self.expedition_page_info():
            return True
        for icon in ("expedition-team.png", "expedition-team-2.png"):
            if self.find_template(icon):
                return True
        return False

    def find_click_base(self):
        """判断能否点击基地按钮"""
        self.click_first_template(["base.png", "base-2.png"])

    def find_base(self):
        """判断能否点击基地按钮"""
        bases_icon = ["base.png", "base-2.png"]
        for icon in bases_icon:
            base = self.find_template(icon)
            if base:
                return base
        return None

    def find_click_experience(self):
        """判断能否点击历练按钮"""
        self.click_template("experience.png")

    # ==================== 启动通用归位（所有模式共用）====================
    # 用户可能在任意界面开启任意模式（核心试炼页 / 历练大厅 / 元素塔页 /
    # 征途房间等），而各模式导航只覆盖有限起点。启动时统一点左下角返回箭头
    # 一路回到「无返回按钮」的基地主页，再走各模式原有流程，保证起点确定。

    def find_back_button(self, img=None):
        """识别左下角返回箭头，返回屏幕坐标；没有则返回 None。

        双模板覆盖两种背景：
          back-universal.png      — 深色圆底（历练大厅/元素塔页/征途房间）
          back-universal-dark.png — 橙黄底（核心试炼详情页）
        实测左下角命中：图1 1.000、图2 1.000、图3 0.946、征途房间 0.962。
        必须加位置约束 x<110 且 y>880：选技能弹窗(0.609)、基地主页(0.615)
        的误匹配都不在左下角，会被排除；基地主页因此成为可靠归位终点。
        """
        if img is None:
            img = self.take_screenshot(force_new=True)
        if img is None:
            return None
        best = None
        for name in ("back-universal.png", "back-universal-dark.png"):
            tpl = self.template_cache.get(name)
            if tpl is None:
                tpl = cv2.imread(os.path.join(self.template_dir, name))
                if tpl is None:
                    continue
                self.template_cache[name] = tpl
            th, tw = tpl.shape[:2]
            if th > img.shape[0] or tw > img.shape[1]:
                continue
            res = cv2.matchTemplate(img, tpl, cv2.TM_CCOEFF_NORMED)
            _, score, _, loc = cv2.minMaxLoc(res)
            cx, cy = loc[0] + tw // 2, loc[1] + th // 2
            if score >= 0.8 and cx < 110 and cy > 880:
                if best is None or score > best[0]:
                    best = (score, cx, cy)
        if not best:
            return None
        if self.game_window:
            return (self.game_window[0] + best[1], self.game_window[1] + best[2])
        return (best[1], best[2])

    def reset_to_home_on_start(self, max_steps=8, require_base_home=False):
        """启动归位：一路点左下角返回箭头回到基地主页，再走模式流程。

        仅在脚本启动时调用一次；运行中仍由各模式自己的状态机接管，
        不干扰战斗/选技能/结算窗口。

        征途/远征房间也有左下角返回箭头，点它会弹「离开队伍」确认框；
        启动时遇到就点「确定」继续退出（重新启动本就意味着重新开始）。

        require_base_home=True（仅征途）：主线卡关首页也没有返回箭头，
        若按「无返回=基地主页」收尾，征途会把首页的「开始游戏」误判为房主，
        再把组队大厅固定坐标(488,918)点到首页右下角「征途」入口。
        实测首页 battle-1=0.97+/start-game=0.93+，真正基地主页分别仅
        0.26/0.29，故无返回时若首页判据命中，先点底部「基地」TAB 回主页。
        其它模式保持原行为，不多点一次。
        """
        base_tab_clicked = False
        for step in range(max_steps):
            if not self.running:
                return False
            img = self.take_screenshot(force_new=True)
            if img is None:
                return False
            # 房间页点返回会弹确认框：点「确定」继续退出，否则卡住归位链
            if self.find_template("leave-team-confirm.png", 0.85):
                if self.click_template("zhentu-leave-sure.png"):
                    print("[归位] 确认离开队伍，继续返回")
                    self._wait_render(0.5)
                    continue
            pos = self.find_back_button(img)
            if not pos:
                # 征途专用：无返回箭头不代表一定在基地主页。主线卡关首页
                # 同样无返回，但底部「战斗」TAB 高亮 + 「开始游戏」可见。
                # 此时必须先点底部「基地」TAB，否则征途主循环会在首页
                # 误判房主 → 重加固定坐标(488,918)点到右下角征途入口。
                # 只点一次：点击后若仍判不出，按原逻辑收尾，避免死循环。
                if require_base_home and not base_tab_clicked:
                    at_home_page = (
                        self.find_template("battle-1.png", 0.85)
                        and self.find_template("start-game-button.png", 0.85)
                    )
                    if at_home_page:
                        base_pos = None
                        for name in ("base.png", "base-2.png"):
                            p = self.find_template(name)
                            if p and self.game_window and p[1] - self.game_window[1] > 880:
                                base_pos = p
                                break
                        if base_pos:
                            print("[归位] 识别到主线卡关首页，先点底部「基地」TAB")
                            self.click(*base_pos)
                            base_tab_clicked = True
                            self._wait_render(0.6)
                            continue
                if step == 0:
                    print("[归位] 无返回按钮，已在基地主页，直接进入模式流程")
                else:
                    print(f"[归位] 已回到基地主页（共返回 {step} 次）")
                return True
            self.click(*pos)
            print(f"[归位] 点返回箭头({pos[0]},{pos[1]})，第 {step+1} 次")
            self._wait_render(0.5)
        print("[归位] 达到最大返回次数，停止归位")
        return False

    # ==================== 深渊挑战模式 (mode=4) ====================
    # 导航路径: 首页 -> 基地 -> 历练大厅 -> 深渊挑战页 -> 挑战 -> 战斗 -> 结算 -> 回深渊页
    # 全部模板基于 542x1010 客户区截图，缩放比例一致。
    # 历练大厅有4个同形"挑战"按钮，必须用"深渊挑战"标题做锚点定位，不能全局找挑战。

    def find_abyss_title(self):
        """在历练大厅定位"深渊挑战"标题条(唯一锚点)，返回其左上角坐标"""
        return self.find_template("abyss-title.png")

    def find_click_abyss_entry(self):
        """在历练大厅：找到深渊挑战标题锚点，点击其卡片内的"挑战"按钮。

        注意 find_template() 返回的是模板"中心点"屏幕坐标，不是左上角，
        所以偏移必须以标题中心为基准，不能拿左上角的偏移来加。
        实测(542×1010)：标题中心(109,262)、挑战按钮中心(370,407) → 偏移(+261,+145)。
        """
        title = self.find_abyss_title()
        if not title:
            return False
        # 挑战按钮中心 = 标题中心 + 固定偏移（实测，相对中心而非左上角）
        btn_x = title[0] + 261
        btn_y = title[1] + 145
        self.click(btn_x, btn_y)
        time.sleep(0.3)
        print(f"[深渊] 点击入口挑战按钮 ({btn_x},{btn_y})")
        return True

    def find_click_abyss_confirm(self):
        """点击"深渊怪物强化"弹窗的确定按钮(阈值0.9，避免误点选技能界面的确定)"""
        pos = self.find_template("abyss-confirm.png", threshold=0.9)
        if not pos:
            return False
        self.click(*pos)
        time.sleep(0.3)
        return True

    def find_abyss_page(self):
        """判断是否已进入深渊挑战页面：用顶部"当前层数"固定锚点判定。
        该锚点在深渊页=1.0，其他页面约0.5，不随挑战次数变化，
        因此与"挑战按钮是否可点"解耦，次数用完时仍能正确识别在深渊页。
        """
        return self.find_template("abyss-page-anchor.png", threshold=0.85)

    def find_click_abyss_challenge(self):
        """在深渊挑战页点击"挑战"按钮。
        次数用完后按钮变灰，模板匹配分数会低于0.85 -> 返回False 表示次数耗尽。
        """
        pos = self.find_template("abyss-page-challenge.png", threshold=0.9)
        if not pos:
            return False
        self.click(*pos)
        time.sleep(0.3)
        return True

    # ==================== 元素试炼模式 (mode=5) ====================
    # 导航路径: 首页 -> 基地 -> 历练大厅 ->(下滑到底) 元素试炼"挑战"
    #           -> 元素试炼塔页 -> 点核心塔 -> 核心试炼详情页
    #           -> "挑战" -> "开始游戏"弹窗 -> 战斗(选技能) -> 结算页
    #           -> "下一关" -> 回详情页(层数+1/次数-1) -> 循环
    # 核心出现「扫荡」或次数用完：不点扫荡，返回塔页只打亮副塔；
    # 副塔有「速通」先点，关「恭喜获得」后再挑战；亮塔全耗尽才停。
    # 满层信号用扫荡按钮（不写死 1400），兼容以后 1600/1800。

    def find_element_title(self):
        """历练大厅底部"元素试炼"标题条锚点。
        阈值0.9：真标题实测1.000；顶部"深渊挑战"橙色标题误匹配仅0.796，
        阈值0.85会误命中并按偏移点到深渊卡片(跑偏模式)，故提到0.9隔离。
        """
        return self.find_template("element-title.png", threshold=0.9)

    def find_click_element_entry(self):
        """历练大厅：定位"元素试炼"标题，点其卡片内"挑战"按钮。
        实测(542x1010)：标题中心(106,711)、挑战按钮中心(369,854) -> 偏移(+263,+143)。
        """
        title = self.find_element_title()
        if not title:
            return False
        btn_x, btn_y = title[0] + 263, title[1] + 143
        self.click(btn_x, btn_y)
        time.sleep(0.3)
        print(f"[元素] 点击入口挑战按钮 ({btn_x},{btn_y})")
        return True

    def scroll_lobby_down(self):
        """历练大厅向下滑动一屏（从底部往上划），用于露出底部的元素试炼卡片。

        坐标坑：_post_drag/_post_mouse 期望【屏幕坐标】并内部做 ScreenToClient；
        客户端区目标点(271,780)->(271,300)必须加 game_window 原点偏移再传入。
        直接传客户区坐标会被二次扣减原点变成负X，消息落到窗口外，滑动无效。
        """
        if not self.game_window:
            if not self.find_game_window():
                return
        ox, oy = self.game_window[0], self.game_window[1]
        self._post_drag(ox + 271, oy + 780, ox + 271, oy + 300, duration=0.4)
        time.sleep(0.4)
        print(f"[元素] 历练大厅下滑一次 (计数 {self.element_scroll_count}/5)")

    def find_element_tower_page(self):
        """判断是否进入元素试炼塔页（顶部"元素试炼"大字锚点）"""
        return self.find_template("element-tower.png", threshold=0.85)

    def find_click_element_core_tower(self):
        """元素试炼塔页：点中央核心塔的发光核心，进入核心试炼详情页。
        实测核心塔发光核心中心客户区(320,358)。
        """
        gw = self.game_window
        x = gw[0] + 320 if gw else 320
        y = gw[1] + 358 if gw else 358
        self.click(x, y)
        time.sleep(0.5)
        print(f"[元素] 点击核心塔 ({x},{y})")
        return True

    def find_element_core_page(self):
        """判断是否进入核心试炼详情页——只用"挑战"按钮做判据。
        曾把标题 element-core-page.png(阈值0.75)作辅判据，但历练大厅顶部
        "跨服战争争霸"卡片会误匹配到0.936，导致在大厅里误判"在详情页"，
        随后找不到挑战按钮被当成"次数用完"提前退出(实际次数9/10)。
        挑战按钮实测：真详情页1.000，大厅元素卡片0.65，阈值0.9可干净区分。
        """
        return bool(self.find_template("element-core-btn.png", threshold=0.9))

    def find_element_challenge_greyed(self):
        """次数用完后挑战按钮变灰：用较低阈值确认"详情页还在、但按钮已灰"。
        真页橙色按钮1.000；灰色按钮分数会掉到0.9以下；大厅元素卡片仅0.65。
        取阈值0.78：能覆盖灰按钮，又不会把大厅卡片(0.65)误判成灰按钮。
        """
        return bool(self.find_template("element-core-btn.png", threshold=0.78))

    def find_click_element_challenge(self):
        """核心试炼详情页：点"挑战"按钮（模板定位）。
        次数用完时按钮变灰/消失 -> 匹配失败返回False。
        """
        pos = self.find_template("element-core-btn.png", threshold=0.9)
        if not pos:
            return False
        self.click(*pos)
        time.sleep(0.3)
        return True

    def find_element_sweep(self):
        """详情页「扫荡」= 当前塔已满层（1400/1600/1800…），不点扫荡，只作满层信号。"""
        return bool(self.find_template("element-sweep.png", threshold=0.85))

    def find_element_detail_back(self):
        """是否在试炼详情页：仅认橙黄底返回（back-universal-dark）。

        塔选页命中的是 back-universal（深色圆底），阈值下 dark 模板过不了，
        可把「详情页却未认出扫荡/挑战」与大厅下滑区分开，避免详情页被拖滑。
        """
        img = self.take_screenshot(force_new=True)
        if img is None:
            return False
        tpl = self.template_cache.get("back-universal-dark.png")
        if tpl is None:
            path = os.path.join(self.template_dir, "back-universal-dark.png")
            tpl = cv2.imread(path)
            if tpl is None:
                return False
            self.template_cache["back-universal-dark.png"] = tpl
        th, tw = tpl.shape[:2]
        if th > img.shape[0] or tw > img.shape[1]:
            return False
        res = cv2.matchTemplate(img, tpl, cv2.TM_CCOEFF_NORMED)
        _, score, _, loc = cv2.minMaxLoc(res)
        cx, cy = loc[0] + tw // 2, loc[1] + th // 2
        return bool(score >= 0.8 and cx < 110 and cy > 880)

    def find_click_element_back(self):
        """详情页/塔页左下角返回。"""
        pos = self.find_back_button()
        if not pos:
            return False
        self.click(*pos)
        time.sleep(0.5)
        print("[元素] 点返回离开当前页")
        return True

    def find_click_element_speedclear(self):
        """副塔详情页：点橙色「速通」。"""
        pos = self.find_template("element-speedclear.png", threshold=0.85)
        if not pos:
            return False
        self.click(*pos)
        time.sleep(0.4)
        print("[元素] 点击速通")
        return True

    def find_click_element_reward_close(self):
        """速通后「恭喜获得」弹层：点中下部空白关闭。"""
        pos = self.find_template("element-reward-congrats.png", threshold=0.8)
        if not pos:
            return False
        if not self.game_window:
            return False
        self.click(self.game_window[0] + 272, self.game_window[1] + 700, human_like=False)
        time.sleep(0.4)
        print("[元素] 关闭速通奖励弹层")
        return True

    def list_lit_element_side_towers(self, img=None):
        """元素塔页：按固定槽位色彩饱和度筛出亮副塔。

        返回 [(槽位下标, 客户区x, 客户区y), ...]。置灰塔色彩低，阈值 32 可区分
        实测截图中的动能/极寒（亮）与烈焰等（灰）。
        """
        slots = (
            (120, 350),
            (400, 310),
            (95, 470),
            (455, 455),
            (145, 600),
            (400, 575),
        )
        if img is None:
            img = self.take_screenshot(force_new=True)
        if img is None:
            return []
        lit = []
        h, w = img.shape[:2]
        for idx, (cx, cy) in enumerate(slots):
            x0, x1 = max(0, cx - 28), min(w, cx + 28)
            y0, y1 = max(0, cy - 28), min(h, cy + 28)
            block = img[y0:y1, x0:x1]
            if block.size == 0:
                continue
            # BGR：通道极差均值 ≈ 色彩丰富度
            color = float(np.mean(block.max(axis=2) - block.min(axis=2)))
            if color >= 32.0:
                lit.append((idx, cx, cy))
        return lit

    def find_click_element_side_tower(self):
        """塔页点下一座未耗尽的亮副塔；没有则返回 False。"""
        lit = self.list_lit_element_side_towers()
        for idx, cx, cy in lit:
            if idx in self.element_side_done:
                continue
            if not self.game_window:
                if not self.find_game_window():
                    return False
            x = self.game_window[0] + cx
            y = self.game_window[1] + cy
            self.click(x, y)
            time.sleep(0.5)
            self.element_current_side = idx
            print(f"[元素] 点击亮副塔槽位 {idx} ({cx},{cy})")
            return True
        return False

    def _element_mark_current_tower_done(self):
        """当前详情页对应的塔（核心或副塔）记为已耗尽。"""
        if self.element_current_side is None:
            self.element_core_done = True
            print("[元素] 核心塔已满层/次数用完，转打副塔")
        else:
            self.element_side_done.add(self.element_current_side)
            print(f"[元素] 副塔槽位 {self.element_current_side} 已耗尽")
            self.element_current_side = None
        self.element_no_chance_streak = 0
        self.element_scroll_count = 0

    def find_click_element_start(self):
        """点击"开始游戏"弹窗按钮；无弹窗返回False。"""
        pos = self.find_template("element-start.png", threshold=0.9)
        if not pos:
            return False
        self.click(*pos)
        time.sleep(0.4)
        return True

    def find_click_element_next(self):
        """结算页：点击"下一关"按钮。
        关键：用只含"下一关"三字的紧致模板 element-next-text.png，而非整块橙色按钮——
        整块按钮与选技能页"0/2确定"按钮形状颜色几乎一样(误匹配0.846)，会导致脚本
        在选技能页误判结算页狂点下一关(选技能只完成第一轮的真正根因)。
        文字模板实测：真结算页0.98~1.0，选技能页确定按钮仅0.389，阈值0.75安全隔离。
        """
        pos = self.find_template("element-next-text.png", threshold=0.75)
        if not pos:
            return False
        # 下一关按钮在结算页底部，客户区y≈898；加坐标下限排除顶部偶发误匹配
        client_y = pos[1] - self.game_window[1] if self.game_window else pos[1]
        if client_y < 700:
            if self.match_log_enabled:
                print(f"[元素] 下一关文字在y={client_y}误匹配，忽略")
            return False
        self.click(*pos)
        time.sleep(0.4)
        return True

    def find_click_element_fail_return(self):
        """挑战失败页：确认失败文案后再点返回，回到详情页可再点挑战。

        成功结算也有返回按钮，不能无条件点返回——必须先命中「挑战失败」文字。
        失败页无「下一关」，若不处理会卡在 element_pending_battle 空转。
        """
        fail = self.find_template("element-fail-text.png", threshold=0.75)
        if not fail:
            return False
        ret = self.find_template("return.png")
        if ret:
            self.click(*ret)
        elif self.game_window:
            # 客户区底部中心黄按钮约 y=880-920（窗口约 544x1011）
            left, top = self.game_window[0], self.game_window[1]
            self.click(left + 272, top + 900)
        else:
            return False
        time.sleep(0.4)
        print("[元素] 挑战失败页点返回，准备重开")
        return True

    def find_click_activated_skills(self):
        """关闭每局开局都会弹出的「已激活技能」确认页。

        用户实测：点弹窗中间的技能卡不会消失，必须点下方文字/空白区域；
        即使不点，9 秒后也会自动消失。标题模板用于识别该页，底部提示行兜底。
        截图客户区为 542x1010，底部提示行中心约 (271, 925)。
        """
        title = self.find_template("activated-skills-title.png", threshold=0.85)
        tip = None if title else self.find_template("activated-skills-tip.png", threshold=0.8)
        if not title and not tip:
            return False
        if not self.game_window:
            return False
        # click() 期望屏幕坐标，内部会 ScreenToClient 后发后台消息
        self.click(self.game_window[0] + 271, self.game_window[1] + 925, human_like=False)
        time.sleep(0.5)
        print(f"[技能] 已激活技能确认页，点底部文字区关闭 (标题={bool(title)}, 提示行={bool(tip)})")
        return True

    def find_click_expedition_challenge(self):
        """判断能否点击远征挑战按钮；点到返回 True。

        11-30 全模式审计：远征沿用固定上滑 200px + 双模板入口，失配时原本静默。
        这里补一条节流告警，出现同类 UI 改版时能像主线一样从日志直接定位，
        而不必等用户观察到「一直在点基地/历练」。
        """
        hit = self.click_first_template(
            ["expedition-challenge.png", "expedition-challenge-1.png"]
        )
        if not hit:
            self._log_throttled(
                "expedition.challenge",
                "[远征] 未找到挑战按钮（模板可能失配或滚动位置变化）",
            )
        return hit

    def find_zhentu_title(self):
        """定位历练大厅「寰球征途」卡片标题（备用锚点）。"""
        return self.find_template("huanqiu-zhentu-title.png", threshold=0.9)

    def find_zhentu_challenge_anchor(self):
        """定位征途卡片特有的「副本选择 + 挑战」按钮组。

        同页多个橙色「挑战」按钮外观相同，且滚动位置会随入口路径变化：
        用绿色「副本选择」做邻居才能唯一锁定征途挑战，标题滑出屏幕时仍可用。
        """
        return self.find_template("huanqiu-zhentu-challenge.png", threshold=0.85)

    def find_click_zhentu_challenge(self):
        """点击寰球征途卡片的「挑战」按钮；按钮不完整可见时返回 False 让调用方滚动。"""
        anchor = self.find_zhentu_challenge_anchor()
        if anchor:
            # 按钮组模板左上角(220,224)，组内挑战按钮中心(428,253) → 相对模板中心偏移(+71,0)
            btn_x, btn_y = anchor[0] + 71, anchor[1]
        else:
            title = self.find_zhentu_title()
            if not title:
                return False
            btn_x, btn_y = title[0] + 301, title[1] + 154
        btn_client_y = btn_y - self.game_window[1]
        # 留出 80px 安全边距：贴到窗口上下边缘的按钮点不到，继续滚动
        if btn_client_y > 880 or btn_client_y < 80:
            print(f"[征途] 挑战按钮尚未完整露出(客户区y={btn_client_y})，调整滚动")
            return False
        self.click(btn_x, btn_y, human_like=False)
        time.sleep(0.3)
        print("[征途] 点击寰球征途挑战按钮")
        return True

    def scroll_zhentu_toward_challenge(self):
        """按锚点位置自适应滚动；一次滚动量按缺口计算，不用固定 200px。"""
        anchor = self.find_zhentu_challenge_anchor()
        btn_y = anchor[1] - self.game_window[1] if anchor else None
        if btn_y is None:
            title = self.find_zhentu_title()
            if title:
                btn_y = title[1] - self.game_window[1] + 154
        if btn_y is not None and btn_y > 880:
            distance = min(400, max(120, int(btn_y - 720)))
            print(f"[征途] 挑战按钮偏下，上滑 {distance}px")
            self.swipe_up(distance)
            return
        if btn_y is not None and btn_y < 80:
            distance = min(400, max(120, int(720 - btn_y)))
            print(f"[征途] 挑战按钮已在顶部之上，下滑 {distance}px")
            self.swipe_down(distance)
            return
        # 锚点完全不可见：先判断当前到底在哪一页，避免在非大厅页盲目上滑。
        # 诊断用：不再只刷「未找到征途卡片」，而是给出页面证据，定位导航失败。
        at_base = self.find_template("base-lilian-hall-2.png", 0.85)
        at_lobby = self.find_template("experience.png", 0.85)
        if at_base and not at_lobby:
            print("[征途] 仍在基地主页(未见历练大厅页标签)，上滑无法找到卡片，需先进入历练大厅")
        elif at_lobby:
            print("[征途] 在历练大厅页但征途卡片未露出，上滑 240px 继续查找")
        else:
            print("[征途] 未识别当前页面(既非基地也非大厅)，上滑 240px 继续查找")
        self.swipe_up(240)

    def _wait_click_template(self, template_name, timeout=4.0, interval=0.3):
        """等待页面渲染并重试点击模板，避免切换动画期间漏点。

        ESC 停止后 running=False，必须立刻退出等待，不能继续点击。
        """
        deadline = time.time() + timeout
        while self.running and time.time() < deadline:
            if self.click_template(template_name):
                return True
            time.sleep(interval)
        return False

    def find_click_zhentu_team_hall(self):
        """征途房间专用于点「组队大厅」。

        通用模板 expedition-team-hall.png 在征途房间实测分数只有 0.842，
        贴着默认阈值 0.8，房间背景/按钮状态一变就匹配不到，整条入口链路空转。
        因此：放宽阈值到 0.7；若仍不中，确认处于房间页后用固定坐标兜底
        （窗口客户区固定 542x1010，组队大厅按钮中心实测 (488,918)）。
        """
        # 首选征途专用模板：跨巨兽巢穴/深海遗迹/雾隐秘坛等各副本分数 0.95~1.0，
        # 新增副本只要按钮样式不变就能通用；不用旧通用模板(实测仅 0.842)。
        pos = self.find_template("zhentu-team-hall.png", threshold=0.85)
        if pos:
            self.click(*pos)
            print("[征途] 已点击组队大厅(专用模板)")
            return True
        pos = self.find_template("expedition-team-hall.png", threshold=0.7)
        if pos:
            self.click(*pos)
            print("[征途] 已点击组队大厅(通用模板)")
            return True
        in_room = (
            self.find_template("start-game-button.png", threshold=0.85)
            or self.find_template("expedition-ready.png", threshold=0.85)
        )
        if in_room:
            x = self.game_window[0] + 488
            y = self.game_window[1] + 918
            self.click(x, y)
            print("[征途] 已点击组队大厅(固定坐标 488,918)")
            return True
        return False

    def _wait_zhentu_team_hall(self, timeout=4.0, interval=0.3):
        """等待房间页渲染并重试点击组队大厅；ESC 后立刻停止。"""
        deadline = time.time() + timeout
        while self.running and time.time() < deadline:
            if self.find_click_zhentu_team_hall():
                return True
            time.sleep(interval)
        return False

    def zhentu_rejoin_hall(self):
        """征途专属重加：组队大厅 → 快速加入；绝不点「开始游戏」（房主出票）。"""
        if not self.find_click_zhentu_team_hall():
            print("[征途] 未找到组队大厅按钮，本轮重加失败")
            return False
        time.sleep(1.0)
        if not self._wait_click_template("expedition-fast-join.png"):
            print("[征途] 未找到快速加入按钮，本轮重加失败")
            return False
        self.expedition_in_team_max_time = time.time() + self.wait_time
        # 重新加入是新队伍，清掉上一队的"已准备"等待状态
        self.zhentu_ready_waiting = False
        self.zhentu_ready_wait_logged = False
        print("[征途] 已重新点击组队大厅 → 快速加入")
        return True

    def find_click_zhentu_back(self):
        """点击征途房间/大厅左下角返回箭头（进入历练大厅用）。

        注意：在房间页点它会弹「是否离开并退出当前队伍」确认框，
        主循环已禁止在征途模式主动调用，仅在明确需要退出时使用。
        """
        return self.click_template("zhentu-back.png")

    def find_click_leave_team_cancel(self):
        """识别「您是否要离开此玩法并退出当前的队伍？」确认框并点「取消」留在队伍。

        该弹窗会遮住房间页所有按钮，若不先关掉，后续模板判定全失败会陷入死循环。
        """
        if self.find_template("leave-team-confirm.png", threshold=0.85):
            if self.click_template("leave-cancel.png"):
                print("[征途] 检测到离开队伍确认框，点取消留在队伍")
                return True
        return False

    def zhentu_verify_room_title(self, retries=4, interval=0.4):
        """房间标题白名单校验：命中已勾选 Gx 对应标题才留下。

        房间按钮、「远征一队/二队」标签在征途/远征完全通用，无法区分；
        只有副本标题能区分。模板必须只裁标题文字，不能带下方那条会实时
        刷新的世界聊天通知——否则通知一变，同一征途房间也会误判成远征而
        退出重进（实测旧模板在巨兽巢穴/雾隐秘坛房间只有 0.45）。
        纯标题模板实测 0.96~1.0，远征房间（黑暗修道院）<0.47，阈值 0.85 有余量。

        白名单来自 GUI 勾选的 G1–G4（self.zhentu_title_templates）；
        未勾选或缺模板的档位不会命中 → 退出重进。

        判定采用双轮确认（非对称）：
          判定"是目标" — 任一轮命中即通过，快速放行；
          判定"非目标" — 需两轮都未命中，中间等 0.8s 让画面稳定，
                        避免刚入队标题未渲染/弹窗遮挡的单帧抖动造成误退。
        """
        titles = getattr(self, "zhentu_title_templates", None) or ()
        if not titles:
            return False
        for round_idx in range(2):
            for attempt in range(retries):
                if not self.running:
                    return False
                for name in titles:
                    if self.find_template(name, 0.85):
                        # 记录命中的档位：战斗页据此判断是否纯 BOSS 副本。
                        self.zhentu_current_g = zhentu_g_for_title(name)
                        return True
                if attempt < retries - 1:
                    self._wait_render(interval)
            if round_idx == 0:
                self._wait_render(0.8)
        return False

    def zhentu_leave_wrong_room(self):
        """误入非征途房间（远征）：返回箭头 → 确定离开 → 统一导航重进征途。

        主循环已不再调用：白名单未命中时改为留在当前房间重新
        「组队大厅 → 快速加入」(zhentu_rejoin_hall)，省掉退队+重走入口链路。
        本方法保留作手动/兜底入口。
        注意：离开队伍确认框要点「确定」(zhentu-leave-sure.png) 而不是
        「取消」(leave-cancel.png)——取消是留在队伍用的。
        """
        if not self.running:
            return False
        if not self.click_template("zhentu-back.png"):
            print("[征途] 未找到返回箭头，无法退出错误房间")
            return False
        self._wait_render(0.6)
        if self.find_template("leave-team-confirm.png", 0.85):
            if not self.click_template("zhentu-leave-sure.png"):
                print("[征途] 未找到确定按钮，退出错误房间失败")
                return False
        self._wait_render(0.8)
        self.zhentu_ready_waiting = False
        self.zhentu_ready_wait_logged = False
        print("[征途] 已离开非征途房间，重新进入征途")
        self.zhentu_navigate_to_lobby()
        return self.zhentu_join_team()

    def zhentu_in_lobby(self):
        """判断当前是否在历练大厅页（含征途卡片滚动区）。

        不能只用「征途标题/挑战锚点」判断：刚进大厅时征途卡片在页面下方，
        标题实测只有 0.895（卡在 0.9 阈值下）、挑战锚点 0.434，会误判成
        「不在大厅」→ 反复导航刷「导航到历练大厅未成功」。

        可靠判据：大厅页有返回箭头(zhentu-back 0.997 / return-1 0.934)，
        基地页二者只有 0.57 / 0.52；再排除房间页（房间有准备/组队大厅/
        开始游戏按钮，大厅没有）。
        """
        back = self.find_template("zhentu-back.png", 0.85) or \
               self.find_template("return-1.png", 0.85)
        if not back:
            return False
        # 房间页也有返回箭头，必须排除，否则会把房间当成大厅
        in_room = (
            self.find_template("expedition-ready.png", 0.9)
            or self.find_template("zhentu-team-hall.png", 0.85)
            or self.find_template("start-game-button.png", 0.85)
            # 已准备态按钮是「取消准备」，上面三个都不命中；不加这条会把
            # 已准备房间当成大厅（返回箭头在房间页也匹配 0.93~0.96）。
            # 实测该模板在非已准备页面最高 0.671，0.9 阈值不会误排除大厅。
            or self.find_template("zhentu-cancel-ready.png", 0.9)
        )
        return not in_room

    def zhentu_navigate_to_lobby(self, tag="征途"):
        """统一导航到历练大厅：不管当前在哪个页面都走同一条可靠路径。

        基地主页的「历练大厅」是建筑标签，和历练大厅页内的同名标签是两套模板；
        旧的 find_click_experience() 用的是页内模板，在基地主页匹配只有 0.32，
        导致脚本卡在基地页反复上滑、刷「未找到征途卡片」。这里改为：
          1) 若已在历练大厅（征途锚点可见）→ 直接返回 True
          2) 否则先回基地主页：底部「基地」TAB(0.84) 或基地建筑图标
          3) 用基地主页专用双模板点「历练大厅」建筑
        底部 TAB 栏并非全局通用：只有基地主页/世界页有，历练大厅与房间页没有，
        所以不能只依赖 TAB，必须配合建筑标签模板。

        tag 只影响日志前缀：远征模式复用这条链路时打印「[远征]」而非「[征途]」。
        """
        # 已在历练大厅：用返回箭头判据（征途卡片可能还在页面下方没露出）。
        # 若同时能看到征途锚点也直接算在大厅。
        if self.zhentu_in_lobby() or self.find_zhentu_challenge_anchor() or self.find_zhentu_title():
            return True

        # 回基地主页：优先底部「基地」TAB，再试建筑图标。
        # 注意 zhentu-tab.png 小模板(58x78)在地面纹理上会假命中 1.0，
        # 不能单凭它就认定在基地页；必须配合「历练大厅」建筑标签才算数。
        base_label = self.find_template("base-lilian-hall-2.png", 0.85) or \
                     self.find_template("base-lilian-hall-1.png", 0.85)
        if base_label:
            print(f"[{tag}] 识别到基地主页，准备进入历练大厅")
        else:
            # 不在基地主页：直接点底部「基地」TAB。
            # 旧逻辑要求先命中 zhentu-tab 且 y>880 才点 base；主线卡关页底部是
            # 「战斗」TAB，zhentu-tab 常不命中 → 根本不点基地 → 进厅死循环。
            # 用 base 模板自身的底部位置约束防假命中（与旧 tab 门控同阈值）。
            for name in ("base.png", "base-2.png"):
                pos = self.find_template(name)
                if pos and pos[1] - self.game_window[1] > 880:
                    self.click(*pos)
                    time.sleep(0.6)
                    break

        # 基地主页专用「历练大厅」建筑标签（双模板覆盖不同渲染状态）
        if self.click_first_template(["base-lilian-hall-1.png", "base-lilian-hall-2.png"]):
            time.sleep(0.8)
            print(f"[{tag}] 已从基地主页进入历练大厅")
            return True

        # 兜底：再点一次基地，同轮立刻重试建筑标签（旧链路只走 experience.png，
        # 在基地主页匹配约 0.32，且点到基地后不重试建筑 → 仍判失败）。
        self.find_click_base()
        time.sleep(0.6)
        if self.click_first_template(["base-lilian-hall-1.png", "base-lilian-hall-2.png"]):
            time.sleep(0.8)
            print(f"[{tag}] 已从基地主页进入历练大厅")
            return True
        self.find_click_experience()
        time.sleep(0.5)
        # 关键：用「是否在大厅页」判定，而不是「征途卡片锚点是否可见」。
        # 刚进大厅卡片在下方没露出时，锚点看不到但人已经在大厅了。
        ok = self.zhentu_in_lobby() or bool(
            self.find_zhentu_challenge_anchor() or self.find_zhentu_title())
        if not ok:
            print(f"[{tag}] 导航到历练大厅未成功")
        return ok

    def zhentu_join_team(self):
        """寰球征途入口链路：挑战 → 组队大厅 → 快速加入（不点副本选择、不出票）。"""
        for _ in range(8):
            if not self.running:
                return False  # ESC 停止：立刻退出，不再滚动/点击
            if self.find_click_zhentu_challenge():
                break
            self.scroll_zhentu_toward_challenge()
        else:
            print("[征途] 滚动 8 次仍未找到征途挑战按钮")
            return False
        if not self.running:
            return False
        time.sleep(1.2)
        if not self._wait_zhentu_team_hall():
            print("[征途] 未找到组队大厅按钮")
            return False
        time.sleep(0.8)
        if not self._wait_click_template("expedition-fast-join.png"):
            print("[征途] 未找到快速加入按钮")
            return False
        self.expedition_in_team_max_time = time.time() + self.wait_time
        # 新进队：清掉上一队的"已准备"等待状态
        self.zhentu_ready_waiting = False
        self.zhentu_ready_wait_logged = False
        print("[征途] 已点击组队大厅 → 快速加入")
        return True

    def zhentu_handle_team_state(self):
        """征途队伍页：只点准备/重加，绝不点「开始游戏」（房主会消耗门票）。"""
        # 已准备("取消准备"按钮，模板实测 0.99~1.0)：进入等待状态，只记录不重复点。
        if self.find_template("zhentu-cancel-ready.png", threshold=0.9):
            if not self.zhentu_ready_waiting:
                self.zhentu_ready_waiting = True
                self.zhentu_ready_wait_logged = False
                self.expedition_in_team_max_time = time.time() + self.wait_time
                print("[征途] 已准备，等待其他玩家进队...")
            return
        ready = self.find_template("expedition-ready.png", threshold=0.9)
        if ready:
            self.click(*ready)
            print("[征途] 已点击准备")
            self.zhentu_ready_waiting = True
            self.zhentu_ready_wait_logged = False
            self.expedition_in_team_max_time = time.time() + self.wait_time
            return
        # 征途房间该按钮实测恒为 0.899~0.900，阈值 0.9 会漏判导致房主状态空转；
        # 大厅页仅 0.33~0.38，放宽到 0.85 不会误命中。
        if self.find_template("start-game-button.png", threshold=0.85):
            print("[征途] 检测到开始游戏(当前为房主)，改走组队大厅快速加入")
            self.zhentu_ready_waiting = False
            self.zhentu_rejoin_hall()
            return
        if time.time() > self.expedition_in_team_max_time:
            print("[征途] 等待超过最大时间，重试快速加入")
            self.zhentu_ready_waiting = False
            self.zhentu_rejoin_hall()

    def find_expedition_difficulty(self):
        """判断能否发现远征困难按钮"""
        difficulty_icon = ["expedition-difficulty.png"]
        for icon in difficulty_icon:
            difficulty = self.find_template(icon)
            if difficulty:
                return True
        return False

    def find_expedition_normal(self):
        """判断能否发现远征普通按钮"""
        normal_icon = ["expedition-normal.png"]
        for icon in normal_icon:
            normal = self.find_template(icon)
            if normal:
                return True
        return False

    def find_click_expedition_team_hall(self, info=None):
        """点远征「组队大厅」：OCR 文字锚点优先，旧模板兜底。

        用户 11-30 日志里 expedition-team-hall.png 只有 0.536，而文字锚点
        「组队大厅」可直接读到 (504,936)；副本换皮不影响按钮文字。
        """
        hall = info.get("hall") if info else None
        if not hall and self._get_ocr_engine() is not None:
            img = (info or {}).get("img")
            h, w = (img.shape[:2] if img is not None else (1010, 542))
            hall = self.find_text(
                "组队大厅",
                roi=(int(0.68 * w), int(0.84 * h), w, h),
                min_score=0.5, img=img,
            )
        if hall:
            cx, cy = (hall[1], hall[2]) if len(hall) >= 4 else hall
            pos = self._client_xy(cx, cy)
            if pos:
                self.click(*pos)
                self._log_throttled(
                    "expedition.hall.click", "[远征] 点击「组队大厅」(OCR 文字锚点)"
                )
                return True
        return self.click_template("expedition-team-hall.png")

    def find_click_expedition_fast_join(self):
        """判断能否点击远征快速加入按钮"""
        self.click_template("expedition-fast-join.png")

    def find_click_fast_join_text(self, img=None):
        """组队大厅弹窗里点「快速加入」；OCR 读不到返回 False 走模板兜底。"""
        pos = self.find_text("快速加", min_score=0.5, img=img)
        if not pos:
            return False
        screen = self._client_xy(*pos)
        if not screen:
            return False
        self.click(*screen)
        self._log_throttled("expedition.join.click", "[远征] 点击「快速加入」(OCR 文字锚点)")
        return True

    def find_expedition_tickets(self):
        """判断能否发现远征门票按钮"""
        tickets_icon = ["expedition-tickets.png"]
        for icon in tickets_icon:
            tickets = self.find_template(icon)
            if tickets:
                return True
        return False

    def click_expedition_fast_join(self, info=None):
        """点击远征快速加入：组队大厅 → 快速加入。

        两步都必须显式确认；旧代码不管点没点到都把等待计时器重置，
        于是「组队大厅 0.536 没点中 → 只刷等待时间剩余 N 秒」的空转被藏起来。
        """
        hall_ok = self.find_click_expedition_team_hall(info)
        if not hall_ok:
            self._log_throttled(
                "expedition.hall.miss", "[远征] 未找到「组队大厅」，本轮重加失败"
            )
        time.sleep(1)
        join_ok = self.find_click_fast_join_text((info or {}).get("img"))
        if not join_ok:
            join_ok = self.click_template("expedition-fast-join.png")
        if not join_ok:
            self._log_throttled(
                "expedition.join.miss", "[远征] 未找到「快速加入」，本轮重加失败"
            )
        time.sleep(1)
        ok = hall_ok and join_ok
        if ok:
            # 只有真的进了组队大厅并点了快速加入才重置等待；
            # 失败时保留旧计时器，让下一轮立刻重试，不再「空转 60 秒」。
            self.expedition_in_team_max_time = time.time() + self.wait_time
        return ok

    def find_click_expedition_ready(self, info=None):
        """点准备：OCR 文字锚点优先，已「取消准备」则不点；模板兜底。"""
        img = (info or {}).get("img")
        if img is not None and self._get_ocr_engine() is not None:
            h, w = img.shape[:2]
            texts = self._ocr_text_boxes(
                img, roi=(0, int(0.80 * h), w, h), min_score=0.5
            )
            if any("取消准备" in t[0] for t in texts):
                return False
            ready = next((t for t in texts if "准备" in t[0]), None)
            if ready:
                pos = self._client_xy(ready[1], ready[2])
                if pos:
                    self.click(*pos)
                    self._log_throttled(
                        "expedition.ready", "[远征] 点击「准备」(OCR 文字锚点)"
                    )
                    time.sleep(0.1)
                    return True
        ready = self.find_template("expedition-ready.png")
        if ready:
            self.click(*ready)
            time.sleep(0.1)
            return True
        return False

    def _click_expedition_start(self, info=None):
        """点「开始游戏」的 OCR 通道；读不到返回 False，由调用方走模板兜底。"""
        if info and info.get("start"):
            pos = self._client_xy(info["start"][1], info["start"][2])
            if pos:
                self.click(*pos)
                self._log_throttled(
                    "expedition.start", "[远征] 点击「开始游戏」(OCR 文字锚点)"
                )
                time.sleep(0.2)
                return True
        return False

    def find_expedition_personnels(self):
        """判断能否发现远征人员按钮"""
        personnel_icon = ["expedition-personnel.png"]
        for icon in personnel_icon:
            personnels = self.find_all_templates(icon, 0.9)
            return len(personnels)

    def find_expedition_exit(self):
        """判断能否发现远征退出按钮"""
        exit_icon = ["expedition-exit.png"]
        for icon in exit_icon:
            exit = self.find_template(icon)
            if exit:
                return exit
        return None

    def find_leave_button(self):
        """判断能否点击离开按钮"""
        leave_icon = ["leave-button.png"]
        for icon in leave_icon:
            leave = self.find_template(icon)
            if leave:
                return leave
        return None

    def find_click_huanqiu_challenge(self):
        """判断能否点击环球挑战按钮"""
        self.click_template("huanqiu-challenge.png")

    def find_huanqiu_invite(self):
        """判断能否发现环球邀请按钮"""
        invite_icon = ["huanqiu-invite.png"]
        for icon in invite_icon:
            invite = self.find_template(icon)
            if invite:
                return invite
        return None

    def find_click_huanqiu_post_recruitment(self):
        """判断能否点击环球发布招募按钮"""
        self.click_template("huanqiu-post-recruitmen.png")

    # ---- 环球指定好友：组队邀请弹窗 → 好友页 → OCR 找昵称 → 邀请 ----

    @staticmethod
    def _normalize_friend_text(s):
        """昵称归一化：去空白、去掉（xxxx服）后缀，便于 OCR 子串匹配。"""
        s = re.sub(r"[\s\u3000]+", "", str(s or ""))
        s = re.sub(r"[（(]\d+服.*$", "", s)
        return s

    @staticmethod
    def _friend_name_matches(target, candidate):
        """输入昵称与 OCR 昵称是否视为同一人；OCR 偶发错字用相似度兜底。"""
        if not target or not candidate:
            return False
        if len(target) >= 2 and len(candidate) >= 2:
            if target in candidate or candidate in target:
                return True
        from difflib import SequenceMatcher

        threshold = 0.75 if len(target) >= 4 else 0.85
        return SequenceMatcher(None, target, candidate).ratio() >= threshold

    def _client_xy(self, x, y):
        """客户区坐标 → 屏幕坐标（click/swipe 均用屏幕坐标）。"""
        if not self.game_window and not self.find_game_window():
            return None
        return (self.game_window[0] + int(x), self.game_window[1] + int(y))

    def _click_client_simple(self, x, y, sleep_after=0.1):
        """好友弹窗专用：固定窗口偏移换算 + 前台点击。

        注意：不要命名为 _click_client，否则会覆盖 1681 行选技能用的
        _click_client(cx, cy, press_delay=...)，导致选技能传 press_delay 报错。
        """
        pos = self._client_xy(x, y)
        if not pos:
            return False
        self.click(*pos)
        if sleep_after > 0:
            time.sleep(sleep_after)
        return True

    def _ocr_friend_rows(self, img):
        """从组队邀请弹窗截图中识别好友昵称列，返回 [(归一化昵称, 文字中心y, OCR原文), ...]。"""
        engine = self._get_ocr_engine()
        if engine is None or img is None:
            return []
        try:
            result, _ = engine(img)
        except Exception as e:
            if self.match_log_enabled:
                print(f"[好友] OCR 失败: {e}")
            return []
        rows = []
        for item in result or []:
            if len(item) < 2:
                continue
            text = str(item[1]).strip()
            if not text:
                continue
            box = item[0]
            xs = [p[0] for p in box]
            ys = [p[1] for p in box]
            cx = (min(xs) + max(xs)) / 2
            cy = (min(ys) + max(ys)) / 2
            # 昵称列在客户区 x≈140~360、y≈200~800；其余是等级/战力/在线/按钮/说明
            if not (130 <= cx <= 370 and 200 <= cy <= 800):
                continue
            norm = self._normalize_friend_text(text)
            if not norm or re.fullmatch(r"\d+", norm):
                continue
            rows.append((norm, cy, text))
        return sorted(rows, key=lambda r: r[1])

    def _friend_invite_buttons(self):
        """好友列表中所有橙色邀请按钮，返回客户区中心坐标列表。"""
        if not self.game_window and not self.find_game_window():
            return []
        buttons = self.find_all_templates("friend-invite.png", 0.92)
        return [(x - self.game_window[0], y - self.game_window[1]) for x, y in buttons]

    def _invite_friend_once(self):
        """在已打开的组队邀请弹窗里切到好友页，滚动找人并点邀请。

        返回 True=已发送邀请；False=未找到/未就绪（调用方负责关闭弹窗）。
        """
        target = self._normalize_friend_text(self.friend_name)
        if not target:
            return False

        # 游戏侧 60 秒冷却：两次邀请之间至少间隔 60 秒
        wait = self.friend_invite_cooldown - (time.time() - self._friend_last_invite_ts)
        if wait > 0:
            print(f"[好友] 邀请冷却中，等待 {wait:.1f}s")
            end = time.time() + wait
            while self.running and time.time() < end:
                time.sleep(0.2)
            if not self.running:
                return False

        # 好友 Tab 文字中心约 (226, 945)（客户区 542x1010）
        self._click_client_simple(226, 945, sleep_after=0.4)

        last_sig = None
        same_count = 0
        max_scroll = 30
        for scroll in range(max_scroll + 1):
            if not self.running:
                return False
            img = self.take_screenshot(force_new=True)
            if img is None:
                time.sleep(0.2)
                continue
            names = self._ocr_friend_rows(img)
            sig = "|".join(n for n, _, _ in names)
            same_count = same_count + 1 if sig and sig == last_sig else 0
            last_sig = sig

            buttons = self._friend_invite_buttons()
            if not buttons and scroll >= 2:
                print("[好友] 未识别到好友邀请按钮，可能未切到好友页或 OCR 不可用")
                self._friend_search_fail_ts = time.time()
                return False

            hit = None
            for norm, cy, raw in names:
                if not self._friend_name_matches(target, norm):
                    continue
                # 昵称与该行邀请按钮 y 坐标相差约 17~20px，40px 内视为同一行
                cands = [b for b in buttons if abs(b[1] - cy) < 40]
                if cands:
                    hit = min(cands, key=lambda b: abs(b[1] - cy))
                    print(f"[好友] 找到「{raw}」→ 点击邀请 @客户区{hit}")
                    break
                print(f"[好友] 找到「{raw}」，但该行邀请按钮未就绪，继续下滑")
            if hit:
                pos = self._client_xy(*hit)
                if pos:
                    self.click(*pos)
                    self._friend_last_invite_ts = time.time()
                    self._friend_search_fail_ts = 0.0
                    time.sleep(0.3)
                    return True

            if same_count >= 2 or scroll >= max_scroll:
                if scroll >= max_scroll:
                    print(f"[好友] 下滑 {max_scroll} 次仍未找到「{self.friend_name}」")
                else:
                    print(f"[好友] 已滑到好友列表底部，未找到「{self.friend_name}」")
                self._friend_search_fail_ts = time.time()
                return False
            self.swipe_up(350)

        self._friend_search_fail_ts = time.time()
        return False

    # ---- 上局队友快捷邀请弹窗（房间页右下角「是否邀请上局队友？」）----

    def find_last_team_popup(self):
        """房间页右下角是否出现「是否邀请上局队友？」快捷弹窗。

        整块模板 199x86，实测在队伍页/好友列表/组队邀请弹窗/局内画面最高仅 0.376，
        不会误判；标题固定文案，与上一局队友是谁无关。
        """
        return self.find_template("last-team-popup.png", 0.9)

    def find_click_last_team_invite(self):
        """点快捷弹窗的「确认」邀请上局队友；返回是否点击。"""
        if not self.find_last_team_popup():
            return False
        pos = self.find_template("last-team-confirm.png", 0.9)
        if not pos:
            return False
        self.click(*pos)
        self._friend_last_invite_ts = time.time()
        self._friend_search_fail_ts = 0.0
        print(f"[好友] 快捷邀请上局队友「{self.friend_name}」@客户区{pos}")
        time.sleep(0.5)
        return True

    def find_click_last_team_cancel(self):
        """点快捷弹窗的「取消」关闭它（互环模式用来给组队邀请弹窗让路）。"""
        if not self.find_last_team_popup():
            return False
        pos = self.find_template("last-team-cancel.png", 0.9)
        if not pos:
            return False
        self.click(*pos)
        print("[快捷弹窗] 点「取消」关闭「邀请上局队友」")
        time.sleep(0.2)
        return True

    def _try_quick_invite_last_teammate(self):
        """指定好友模式的快捷入口：弹窗在且冷却已过 → 点确认。

        返回 True 表示本轮已处理（弹窗存在但冷却中也算，避免又去翻列表把
        同一个快捷弹窗叠成两层）。弹窗不存在时返回 False，由调用方回退到
        原有的「打开组队邀请弹窗 → 好友页下滑找人」流程。
        """
        if not (self.friend_invite_enabled and self.friend_name):
            return False
        if not self.find_last_team_popup():
            return False
        wait = self.friend_invite_cooldown - (time.time() - self._friend_last_invite_ts)
        if wait > 0:
            print(f"[好友] 快捷邀请冷却中（剩余 {wait:.1f}s），本轮跳过")
            return True
        return self.find_click_last_team_invite()

    # ---- 互环模式(rich_mode=3)：轮流开房，我拉一把 / 对方拉我一把 ----

    def find_group_invite_popup(self):
        """屏幕上是否有「组队邀请」弹窗（用橙色「接受」按钮作锚点）。"""
        return self.find_template("accept-invite.png", 0.9)

    def find_click_reject_invite(self):
        """点「拒绝」按钮。"""
        return self.click_template("reject-invite.png")

    def _ocr_inviter_name(self, img):
        """读「组队邀请」弹窗里的邀请人昵称。

        弹窗中昵称行在客户区 x≈150~280、y≈225~315（蓝头像右侧：账号名/战力/关卡）。
        OCR 到的账号名形如「卓德润（14744服）」，归一化后与好友名比对。
        """
        engine = self._get_ocr_engine()
        if engine is None or img is None:
            return []
        h, w = img.shape[:2]
        x1, y1 = max(0, int(w * 0.20)), max(0, int(h * 0.19))
        x2, y2 = min(w, int(w * 0.62)), min(h, int(h * 0.34))
        roi = img[y1:y2, x1:x2]
        if roi.size == 0:
            return []
        try:
            result, _ = engine(roi)
        except Exception:
            return []
        names = []
        for item in result or []:
            if len(item) < 2:
                continue
            text = str(item[1]).strip()
            norm = self._normalize_friend_text(text)
            if norm and not re.fullmatch(r"\d+[\.\d]*", norm) and "关卡" not in text:
                names.append((norm, text))
        return names

    def _ocr_room_host(self, img):
        """读左下角房主账号名，用于中途启动判定（返回按 x 排序，房主=最左）。

        两套画面实测（542x1010 客户区）：
          - 队伍页「邀请确认关卡人数已满.png」：左下「牛油果（14738服）」y≈835~862、x≈34~181（带服号）
          - 局内游戏画面：底部「牛油果」x≈149~205、「爱季同」x≈337~395，y≈976~1000（无服号，房主在左）
        故不能用「服」字过滤（局内无服号），也不能只取最左 ROI（局内房主 x≈149 偏中）。
        取底部整条 y≥76%、x≤90% 的 OCR 结果，按 x 排序；调用方用好友名比对，
        最左那个若匹配好友即判定房主是好友。
        """
        engine = self._get_ocr_engine()
        if engine is None or img is None:
            return []
        h, w = img.shape[:2]
        roi = img[int(h * 0.76):h, 0:int(w * 0.90)]
        if roi.size == 0:
            return []
        try:
            result, _ = engine(roi)
        except Exception:
            return []
        names = []
        y_off = int(h * 0.76)
        for item in result or []:
            if len(item) < 2:
                continue
            text = str(item[1]).strip()
            box = item[0]
            xs = [p[0] for p in box]
            ys = [p[1] for p in box]
            cx = (min(xs) + max(xs)) / 2
            cy = (min(ys) + max(ys)) / 2 + y_off
            norm = self._normalize_friend_text(text)
            # 过滤：纯数字(血量/战力)、功能词、过短噪声；保留 2~12 字的中文昵称
            if not norm or re.fullmatch(r"[\d\.]+", norm):
                continue
            if any(k in text for k in ("开始", "邀请", "关卡", "佣兵", "列队", "FPS", "ms")):
                continue
            if not re.search(r"[\u4e00-\u9fa5]", norm) or len(norm) > 12:
                continue
            names.append((norm, text, cx, cy))
        # 房主在左：按 x 升序；同一水平线上取到的多个昵称会按左右排好
        names.sort(key=lambda n: n[2])
        return [(n[0], n[1]) for n in names]

    def _mutual_decide_role(self):
        """中途启动判定本局角色：先看待处理邀请，再看画面房主，最后用配置。"""
        if not self.mutual_mode or not self.friend_name:
            return
        if self._mutual_role in ("invite", "accept"):
            return
        target = self._normalize_friend_text(self.friend_name)
        img = self.take_screenshot(force_new=True)
        if img is not None:
            if self.find_group_invite_popup():
                # 多人邀请列表时好友可能在第 2/3 行，用全屏 OCR 逐行匹配
                names = self._ocr_inviter_rows(img)
                if any(self._friend_name_matches(target, n) for n, _, _ in names):
                    self._mutual_role = "accept"
                    print("[互环] 检测到对方邀请，本局等待接受")
                    return
            hosts = self._ocr_room_host(img)
            if hosts:
                # 房主 = 最左那个名字（局内画面左下角房主、右下角队友）
                host_norm, host_raw = hosts[0]
                if self._friend_name_matches(target, host_norm):
                    # 房主是好友 → 本局对方开的 → 本局我处于被拉方
                    self._mutual_role = "accept"
                    print(f"[互环] 左下角房主「{host_raw}」= 好友，本局等对方开局")
                    return
                if len(hosts) >= 2:
                    # 局内两角色、房主不是好友 → 房主是自己 → 本局我开的
                    self._mutual_role = "invite"
                    print(f"[互环] 左下角房主「{host_raw}」= 自己，本局我开房")
                    return
                # 只有单个名字且非好友：多半是打完回房间只剩自己，判不出上一把 → 用配置
        self._mutual_role = self.mutual_start_role
        print(f"[互环] 起始角色：{'我主动拉' if self._mutual_role == 'invite' else '等对方拉'}")

    def _find_accept_buttons(self, img, threshold=0.9):
        """在截图里找**所有**「接受」按钮中心（客户区坐标），聚类去重。

        多人邀请列表下每个人一行、各有一个接受按钮，find_template 只返回
        最高分的那个会点错人，故这里用 matchTemplate + 非极大值去重。

        两条邀请真实截图实测（542x1010）：按钮 66x38，行距 107px，
        每个按钮 0.9+ 命中像素只有 1 个点。故 20px 聚类阈值足够合并
        「同一按钮的相邻像素」，又远小于 107px 行距，绝不会把两行合并。
        """
        template = self.template_cache.get("accept-invite.png")
        if template is None:
            path = os.path.join(self.template_dir, "accept-invite.png")
            template = cv2.imread(path)
            if template is not None:
                self.template_cache["accept-invite.png"] = template
        if template is None or img is None:
            return []
        t_h, t_w = template.shape[:2]
        i_h, i_w = img.shape[:2]
        if t_h > i_h or t_w > i_w:
            return []
        result = cv2.matchTemplate(img, template, cv2.TM_CCOEFF_NORMED)
        ys, xs = np.where(result >= threshold)
        points = []
        for x, y in zip(xs, ys):
            cx, cy = int(x) + t_w // 2, int(y) + t_h // 2
            # 同一按钮会有多个相邻像素命中：20px 内视为同一个
            if not any(abs(cx - px) < 20 and abs(cy - py) < 20 for px, py in points):
                points.append((cx, cy))
        return points

    def _ocr_inviter_rows(self, img):
        """读「组队邀请」弹窗里的邀请人，返回 (归一化名, 原文, 客户区 y)。

        与 `_ocr_inviter_name`（只弹窗上半部分）不同：多人列表可能占满弹窗，
        好友排在第 2/3 行时旧 ROI 读不到。

        关键：优先只 OCR「接受」按钮所在的行带（按钮 y ±70）。多人邀请列表
        每行一个接受按钮，该行带已覆盖昵称/战力/关卡。全屏 OCR 在两条邀请的
        实测图上会多读 8 条无关文字（顶部标题「向僵尸开炮」、队友名「牛油果」、
        底部 TAB「角色/核心/战斗/商城/军团/征途」），既慢又可能让
        `_mutual_decide_role` 把队友名误判成邀请人。无按钮时回退全屏。
        """
        engine = self._get_ocr_engine()
        if engine is None or img is None:
            return []
        h, w = img.shape[:2]
        y_off = 0
        roi = img
        buttons = self._find_accept_buttons(img)
        if buttons:
            ys = [b[1] for b in buttons]
            y1 = max(0, min(ys) - 70)
            y2 = min(h, max(ys) + 70)
            if y2 - y1 >= 40:
                roi = img[y1:y2, 0:w]
                y_off = y1
        try:
            result, _ = engine(roi)
        except Exception:
            return []
        rows = []
        for item in result or []:
            if len(item) < 2:
                continue
            text = str(item[1]).strip()
            norm = self._normalize_friend_text(text)
            if not norm or re.fullmatch(r"[\d\.]+", norm):
                continue
            if any(
                k in text
                for k in ("关卡", "接受", "拒绝", "组队邀请", "攻击", "金币", "额外")
            ):
                continue
            if not re.search(r"[\u4e00-\u9fa5]", norm) or len(norm) > 16:
                continue
            ys = [p[1] for p in item[0]]
            cy = (min(ys) + max(ys)) / 2 + y_off
            rows.append((norm, text, cy))
        return rows

    def _invite_row_tolerance(self, buttons):
        """按实测行距推导昵称↔接受按钮的 y 配对容差。

        两条邀请真实截图实测：同一行昵称与按钮 y 差 4.5px；相邻行按钮中心
        间距 107px（接受 247/354、拒绝 294/401 均为 107）。取最小行距的 1/3
        作容差，既远大于同行误差，又不会跨行配错；单行邀请无行距时回退 35px。
        """
        if len(buttons) >= 2:
            ys = sorted(b[1] for b in buttons)
            gaps = [ys[i + 1] - ys[i] for i in range(len(ys) - 1)]
            gap = min(g for g in gaps if g > 0) if any(g > 0 for g in gaps) else 0
            if gap >= 40:
                return max(20, gap // 3)
        return 35

    def _waiting_friend_invite(self):
        """互环被动局 / 蹭好友票：只应答好友的组队邀请。"""
        if not self.friend_name:
            return False
        if self.hitchhike_mode:
            return True
        return self.mutual_mode and self._mutual_role == "accept"

    def _hitchhike_should_leave(self, hosts):
        """进房后底部名单里没有好友 → 离开。OCR 空结果不离开，避免误退。

        不只看最左房主：OCR 左右排反时好友仍在画面里，不能离房。
        """
        if not hosts:
            return False
        target = self._normalize_friend_text(self.friend_name)
        return not any(self._friend_name_matches(target, n) for n, _ in hosts)

    def _hitchhike_try_leave(self, hosts, now=None):
        """接邀请后宽限 4 秒，且连续两帧都看不到好友才离房。"""
        now = time.time() if now is None else now
        if now - self._hitchhike_join_ts < 4:
            return False
        if self._hitchhike_should_leave(hosts):
            self._hitchhike_leave_streak += 1
            if self._hitchhike_leave_streak >= 2:
                self._hitchhike_leave_streak = 0
                return True
            return False
        self._hitchhike_leave_streak = 0
        return False

    def _mutual_try_accept(self):
        """被动方：多人邀请列表里逐行核对邀请人，只点好友那一行的「接受」。

        两条邀请真实截图实测：行距 107px、同行昵称与按钮 y 差 4.5px，
        容差按行距动态推导（见 `_invite_row_tolerance`），不再用固定 35px 硬编码。
        好友不在列表中时点「拒绝」清掉一个非好友邀请，下一轮好友升到可见
        位置再接受。返回是否处理过。
        """
        if not self._waiting_friend_invite():
            return False
        if time.time() - self._mutual_accept_fail_ts < 5:
            return False
        if not self.find_group_invite_popup():
            return False
        img = self.take_screenshot(force_new=True)
        if img is None:
            return False

        target = self._normalize_friend_text(self.friend_name)
        rows = self._ocr_inviter_rows(img)
        buttons = self._find_accept_buttons(img)
        tol = self._invite_row_tolerance(buttons)
        hit = None
        hit_raw = None
        for norm, raw, cy in rows:
            if not self._friend_name_matches(target, norm):
                continue
            cands = [b for b in buttons if abs(b[1] - cy) <= tol]
            if cands:
                hit = min(cands, key=lambda b: abs(b[1] - cy))
                hit_raw = raw
                break
        if hit:
            pos = self._client_xy(*hit)
            if pos:
                self.click(*pos)
                self._mutual_accept_fail_ts = 0.0
                tag = "蹭票" if self.hitchhike_mode else "互环"
                print(f"[{tag}] 接受「{hit_raw}」的邀请 @客户区{hit}，本局对方开房")
                if self.hitchhike_mode:
                    self._hitchhike_join_ts = time.time()
                    self._hitchhike_leave_streak = 0
                time.sleep(0.5)
                return True

        # 日志只列真正的邀请行（能配上接受按钮的昵称），不再打印全屏噪声
        seen = [raw for _, raw, cy in rows if any(abs(b[1] - cy) <= tol for b in buttons)]
        tag = "蹭票" if self.hitchhike_mode else "互环"
        print(f"[{tag}] 邀请列表中无好友「{self.friend_name}」（候选：{seen}），点拒绝")
        self.find_click_reject_invite()
        self._mutual_accept_fail_ts = time.time()
        time.sleep(0.2)
        return True

    def _mutual_on_battle_finished(self):
        """每局结束翻转角色：我拉的→下局等对方拉；对方拉的→下局我主动拉。

        结算页可能停留多轮被 find_click_return 重复命中，用 8 秒去重避免来回翻转。
        """
        if not self.mutual_mode or self._mutual_role not in ("invite", "accept"):
            return
        now = time.time()
        if now - self._mutual_last_flip_ts < 8:
            return
        self._mutual_role = "accept" if self._mutual_role == "invite" else "invite"
        self._mutual_last_flip_ts = now
        print(f"[互环] 本局结束，下局{'我主动拉' if self._mutual_role == 'invite' else '等对方拉'}")

    def find_click_start_game_button(self):
        """判断能否点击开始游戏按钮；点到返回 True。"""
        return self.click_template("start-game-button.png")

    def find_expedition_vice_captain(self):
        """判断能否远征副队长按钮"""
        vice_captain_icon = ["expedition-vice-captain.png"]
        for icon in vice_captain_icon:
            vice_captain = self.find_template(icon)
            if vice_captain:
                return True
        return False

    def find_expedition_vice_captain_tag(self):
        """判断能否发现远征副队长标签按钮"""
        vice_captain_tag_icon = ["expedition-vice-captain-tag.png"]
        for icon in vice_captain_tag_icon:
            vice_captain_tag = self.find_template(icon)
            if vice_captain_tag:
                return True
        return False

    def find_expedition_elite_tag(self):
        """判断能否发现远征精英标签按钮"""
        elite_tag_icon = ["expedition-elite-tag.png"]
        for icon in elite_tag_icon:
            elite_tag = self.find_template(icon)
            if elite_tag:
                return elite_tag
        return None

    def find_click_start_challenge(self):
        """判断能否点击开始挑战按钮"""
        self.click_template("start-challenge.png")

    def find_expedition_health_100s(self):
        """判断能否发现远征健康值100按钮"""
        expedition_health_icon = ["expedition-health-100.png"]
        for icon in expedition_health_icon:
            expedition_healths = self.find_all_templates(icon)
            if len(expedition_healths) > 0:
                return expedition_healths
        return []

    def find_click_expedition_continue(self):
        """判断能否点击远征继续按钮"""
        self.click_template("expedition-continue.png")

    def find_click_think_tank(self):
        """判断能否点击智库按钮"""
        self.click_template("think_tank.png")

    def find_double_abyss(self):
        """判断能否发现双深渊按钮"""
        double_abyss_icon = ["double-abyss.png"]
        for icon in double_abyss_icon:
            double_abyss = self.find_template(icon)
            if double_abyss:
                return double_abyss
        return None
    def expedition_in_team(self, in_expedition, info=None):
        """远征房间决策。in_expedition 实为「当前难度是否符合目标」。

        返回 True 表示本轮确实发起了开局/准备/重加，调用方可重置等待计时；
        返回 False 表示什么都没点（例如已准备），此时才应等到超时再重试。
        """
        if not in_expedition:
            return self.click_expedition_fast_join(info)
        if self.rich_mode == 1:
            # 穷B模式：只在自己是房主（「开始游戏」可见）时重加别人队伍，绝不出票。
            # 旧代码用 expedition-tickets.png 判「有票」，但那是底部常驻门票 HUD，
            # 房间里恒命中 → 每轮重加却点不中组队大厅，只剩「等待时间剩余 N 秒」空转。
            host = self._expedition_is_host(info)
            if not host and self._get_ocr_engine() is None:
                host = bool(self.find_template("start-game-button.png", 0.85))
            if host:
                self._log_throttled(
                    "expedition.poor.host",
                    "[远征] 穷B模式：当前为房主，重新组队大厅快速加入（不出票）",
                )
                return self.click_expedition_fast_join(info)
        acted = False
        if self.rich_mode in (0, 2):
            vice_captain = self.find_expedition_vice_captain()
            base_button = self.find_base()
            if not vice_captain and not base_button:
                # OCR 锚点优先；读不到才退回 start-game-button.png（不可省略：
                # 征途/远征共用这个开局按钮，OCR 偶发漏读时仍需能开局）。
                if info and self._click_expedition_start(info):
                    acted = True
                else:
                    acted = self.find_click_start_game_button() or acted
        if self.find_click_expedition_ready(info):
            acted = True
        self.find_click_sure()
        return acted

    def handle_expedition_team_state(self, info=None):
        """远征队伍页处理：继续、清人、精英标注、血量100（不含秒退）。

        11-30 应用户要求取消远征秒退：原秒退分支依赖 expedition-exit.png，
        在战斗准备页会被判为 prep 而根本走不到，在房间页又与「一个人就退出」
        共用同一退出按钮，属于无效且易误触的逻辑，已整体移除。
        只处理已进入队伍页之后的状态；导航与快速加入由各模式自己负责。
        info 为 expedition_page_info() 结果；传入后即使 exit 模板失配也不会
        整段跳过（11-30 日志 exit 0.581，导致继续/清人/精英标注全部失效）。
        返回 True 表示已退出房间，主循环应 continue。
        """
        expedition_exit_button = self.find_expedition_exit()
        if not info and not expedition_exit_button:
            return False
        self.find_click_expedition_continue()
        self.find_click_close()
        # 一个人就退出
        vice_captain_tag = self.find_expedition_vice_captain_tag()
        if vice_captain_tag and expedition_exit_button:
            self.click(*expedition_exit_button)
            self.find_click_sure()
            return False
        elite_tag = self.find_expedition_elite_tag()
        if elite_tag:
            # y轴向下100个像素
            self.click(elite_tag[0], elite_tag[1] + 100)
            time.sleep(0.1)
            self.find_click_start_challenge()
        expedition_healths = self.find_expedition_health_100s()
        if len(expedition_healths) == 1:
            self.click(expedition_healths[0][0], expedition_healths[0][1] - 100)
            time.sleep(0.1)
            self.find_click_start_challenge()
        return False

    def run_expedition_step(self, mode):
        """远征一步：OCR 房间结构判定 → 房间内处理；不在房间才走入口导航。

        副本标题（生化实验室 / 暗黑修道院 / 法老王墓穴…）只用于日志，
        判据永远是所有副本共有的队伍标签 + 底部按钮，新增副本无需改代码。
        返回 True 表示本轮已处理（房间内等待 / 导航重试等，主循环 continue）；
        False 表示不在房间且入口已点过挑战，主循环可继续走通用流程。
        """
        # 战斗页与房间共用「远征一队/二队」HUD，必须先识别战斗页，
        # 否则模板兜底会把准备页/强化弹窗当成房间，点到 BOSS 后空滑。
        img = self.take_screenshot(force_new=True)
        texts = (
            self._ocr_text_boxes(img, min_score=0.5)
            if self._get_ocr_engine() is not None else []
        )
        battle = self.expedition_battle_info(img=img, texts=texts)
        if battle:
            return self.run_expedition_battle_step(battle)

        info = self.expedition_page_info(img=img, texts=texts)
        if not info:
            # OCR 读不到（依赖缺失 / 文字被弹窗遮挡）时用旧小模板兜底，
            # 避免把房间误判成"不在远征"后又去点基地、历练。
            if any(
                self.find_template(n)
                for n in ("expedition-team.png", "expedition-team-2.png")
            ):
                self._log_throttled(
                    "expedition.fallback",
                    "[远征] OCR 未识别房间，使用队伍标签模板兜底（可能随更新失配）",
                )
                img = self.take_screenshot()
                info = {
                    "img": img, "team": None, "start": None,
                    "hall": None, "lock": None, "title": None,
                }
            elif self._get_ocr_engine() is None:
                self._log_throttled(
                    "expedition.noocr", "[远征] OCR 不可用，房间判定退化为旧模板"
                )

        if info:
            if info.get("title"):
                self._log_throttled(
                    "expedition.room",
                    f"[远征] 房间: {info['title'][0]} / {info['team'][0] if info.get('team') else '队伍标签未识别'}",
                )
            if self.handle_expedition_team_state(info):
                return True
            if mode == 2:
                in_normal = self.find_expedition_normal()
                if not in_normal:
                    in_normal = not self.find_expedition_difficulty()
            else:
                in_normal = self.find_expedition_difficulty()
            # 穷B房主 / 难度不符时 expedition_in_team 自己就会重加；
            # 它失败时不能在同一轮再点一次组队大厅（会连点两遍且掩盖失败）。
            rejoin_branch = (
                not in_normal
                or (self.rich_mode == 1 and self._expedition_is_host(info))
            )
            acted = self.expedition_in_team(in_normal, info)
            if acted:
                self.expedition_in_team_max_time = time.time() + self.wait_time
            elif not rejoin_branch and time.time() > self.expedition_in_team_max_time:
                self._log_throttled(
                    "expedition.timeout", "[远征] 等待超过最大时间，重新点击"
                )
                self.click_expedition_fast_join(info)
            else:
                remain = int(self.expedition_in_team_max_time - time.time())
                self._log_throttled("expedition.wait", f"[远征] 房间内等待（剩余 {remain} 秒）")
            return True

        # 不在房间：退掉误入的环球队伍，再走统一入口链路。
        if self.find_in_huanqiu_team():
            self.find_click_dont_battle_return()
        # 12-01 实测：卡在主线/基地页时旧链路 find_click_experience() 用的是
        # 历练大厅**页内**模板，在基地主页只有 0.32，永远进不去大厅；随后
        # 固定上滑 200px 再找远征挑战，自然一直报「未找到挑战按钮」。
        # 与征途模式共用已验证的导航（基地主页建筑标签 + 进入确认），
        # 只在日志前缀上区分模式。
        h = img.shape[0] if img is not None else 1010
        looks_mainline = (
            any(t[0] == "普通" and 0.15 * h < t[2] < 0.40 * h for t in texts)
            and any("开始游戏" in t[0] and t[2] > 0.68 * h for t in texts)
        )
        if looks_mainline:
            self._log_throttled(
                "expedition.mainline", "[远征] 误入主线卡关页，回基地重进历练大厅"
            )
            # 日志曾名不副实：这里必须先点基地 TAB，再交给统一进厅导航。
            self.find_click_base()
            time.sleep(0.6)
        if not self.zhentu_navigate_to_lobby(tag="远征"):
            self._log_throttled("expedition.nav", "[远征] 未能进入历练大厅，等待重试")
            # True：本轮已处理（尝试回厅），避免主循环再 find_click_continue 乱点。
            return True
        # 大厅顶部是环球「挑战」；远征挑战模板易误命中该按钮。
        # 旧链路固定先 swipe_up(200) 再点；改成「先点后滑」后会反复进环球、看不到滑动。
        # 这里恢复先上滑再点；若仍误进环球则退出并继续上滑找远征卡片。
        for _ in range(4):
            if not self.running:
                return False
            self.swipe_up(200)
            time.sleep(0.35)
            if not self.find_click_expedition_challenge():
                continue
            time.sleep(0.8)
            if self.find_in_huanqiu_team():
                self._log_throttled(
                    "expedition.misclick_huanqiu",
                    "[远征] 挑战误进环球房间，退出后继续上滑",
                )
                self.find_click_dont_battle_return()
                time.sleep(0.5)
                continue
            return False
        return False

    def _handle_esc(self):
        # 幂等：ESC 可能被多个监听回调/GUI 停止同时触发，只处理一次
        if not self.running:
            return
        print("检测到ESC键，正在停止脚本...")
        self.running = False
        self.step_event.set()

    def _handle_f8(self):
        # F8: 临时显示游戏窗口8秒（供查看情况），之后自动藏回屏幕外
        print("F8: 临时显示游戏窗口8秒，之后自动藏回")
        self._peek_until = time.time() + 8
        hwnd = self._get_hwnd()
        if not hwnd:
            return
        try:
            if win32gui.IsIconic(hwnd):
                win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            vx = win32api.GetSystemMetrics(76)
            vy = win32api.GetSystemMetrics(77)
            vw = win32api.GetSystemMetrics(78)
            cur = win32gui.GetWindowRect(hwnd)
            w = cur[2] - cur[0]
            h = cur[3] - cur[1]
            new_x = vx + vw - w - 30
            new_y = vy + 30
            if new_x < vx:
                new_x = vx
            win32gui.MoveWindow(hwnd, new_x, new_y, w, h, True)
        except Exception as e:
            print(f"F8显示窗口失败: {e}")



    def on_hotkey(self, key):
        """快捷键回调函数"""
        try:
            if key == keyboard.Key.esc:
                self._handle_esc()
                if getattr(self, "hotkey_listener", None):
                    self.hotkey_listener.stop()
                if getattr(self, "mouse_listener", None):
                    self.mouse_listener.stop()
                return False
            if key == keyboard.Key.f8:
                self._handle_f8()
        except AttributeError:
            pass
        return True

    def setup_hotkey(self):
        """设置快捷键监听"""
        print("已设置快捷键: ESC键 - 停止脚本, F8键 - 临时显示游戏窗口5秒")
        self.hotkey_listener = keyboard.Listener(on_release=self.on_hotkey)
        self.hotkey_listener.start()

        # 鼠标监听：记录用户真实点击位置，用于判断是否在主动操作游戏
        # （避免"鼠标只是悬停在游戏窗口上"就错误地不压制）
        def on_click(x, y, button, pressed):
            if pressed:
                self._last_click_pos = (x, y)
                self._last_click_time = time.time()
        self.mouse_listener = mouse.Listener(on_click=on_click)
        self.mouse_listener.start()

    def main_loop(self):
        """主循环"""
        self.setup_hotkey()

        # 后台模式：启动压制线程（窗口移出屏幕外隐藏+防激活+焦点监测）
        if self.background_mode:
            self._suppress_thread = threading.Thread(target=self._suppress_loop, daemon=True)
            self._suppress_thread.start()

        print("开始自动刷图脚本...")
        print("提示: 按下ESC键可以随时停止脚本")

        # 启动时确保窗口尺寸；找不到则稍后由下方 find_game_window 重试
        self.resize_game_window()
        # resize 后首帧常是旧画面/黑屏/过渡态，立即判定会全部落空，
        # 征途模式会误走「其它页面」→ 在基地页滚卡片刷「未找到征途卡片」。
        # 等待画面稳定并丢弃缓存截图，再进主循环。
        self._screenshot_bgr = None
        self._wait_render(0.8)

        # 启动通用归位：不管用户停在哪个界面开启哪种模式，先一路点左下角
        # 返回箭头回到「无返回按钮」的基地主页，再走各模式原有导航流程。
        # 解决各模式启动场景覆盖不全、从中间页启动时流程走不下去的问题。
        # 征途必须从真正的基地主页起步：主线卡关首页也无返回箭头，
        # 不先回基地会被误判为房间，点 (488,918) 时落到右下角征途入口。
        self.reset_to_home_on_start(require_base_home=(self.mode == 6))

        # timestamp = time.time()
        while self.running:
            # 单步调试：每轮阻塞等待 GUI 点"下一步"，避免自动连跑刷屏。
            # 只有放行后才执行本轮逻辑；停止时 stop_bot 会 set 事件唤醒线程退出。
            if self.debug_mode:
                self.step_count += 1
                print(f"\n[单步] 第 {self.step_count} 步就绪 — 点击 GUI「下一步」执行本轮")
                self.step_event.wait()
                self.step_event.clear()
                if not self.running:
                    break

            # 检查是否达到刷图次数
            if self.max_battle_count > 0 and self.battle_count >= self.max_battle_count:
                print(f"已完成 {self.battle_count} 次刷图，脚本停止")
                self.running = False
                break

            # 外层节流：放在循环顶部，continue 路径也会经过，避免空转打满 CPU。
            # 选技能等重逻辑自身耗时远大于 0.1s，不拖慢点选。
            time.sleep(0.1)

            # 确保游戏窗口被找到
            if not self.game_window and not self.find_game_window():
                time.sleep(5)
                continue

            # ==================== 元素试炼模式 (mode=5) ====================
            # 全流程自管理，放在通用点击之前：结算页背景是战斗画面，若走通用
            # find_click_return() 会误点到结算页"返回"而退出。故本模式独立处理
            # 导航/选技能/结算，continue 跳过下方所有通用逻辑。
            if self.mode == 5:
                # 首页巡逻「领取」等弹窗：通用段被本模式 continue 跳过，这里复用同款逻辑。
                # 仍不调用 find_click_return（成功结算页也有返回，会误退出试炼）。
                if self.find_click_receive():
                    print("[元素] 领取首页奖励弹窗")
                    continue
                if self.find_click_home_close():
                    print("[元素] 关闭首页弹窗")
                    continue
                # 0a) 速通奖励「恭喜获得」：盖住详情页，须先关再挑战/导航。
                if self.find_click_element_reward_close():
                    continue
                # 0) 每局开局都会弹「已激活技能」确认页：点下方文字区关闭。
                #    点"下一关"后必然出现；不识别就会一直等，直到过渡超时误走首页导航。
                if self.find_click_activated_skills():
                    if self.element_after_next:
                        self.element_after_next = False  # 已确认进入新一局
                    self.element_pending_since = time.time()
                    self.element_start_click_streak = 0  # 已进局
                    continue
                # 1) 结算页最优先：只有约10秒窗口，且背景战斗画面有选技能残留模板
                #    (实测0.70)，若先判选技能会在结算页误点、耗尽窗口。故先找"下一关"。
                if self.find_click_element_next():
                    self.element_count += 1
                    self.element_pending_battle = True
                    self.element_after_next = True
                    self.element_pending_since = time.time()
                    self.element_start_click_streak = 0
                    self.battle_count += 1
                    if self.on_battle_count_changed:
                        self.on_battle_count_changed(self.battle_count)
                    print(f"[元素] 结算页点下一关，第 {self.element_count} 轮完成，进入下一局过渡")
                    continue
                # 1.5) 挑战失败页：无「下一关」，先确认失败文案再点返回 → 详情页重开。
                #     不可无条件 find_click_return（成功结算也有返回，会误退出）。
                if self.find_click_element_fail_return():
                    # 失败返回后回到的是「核心试炼详情页」（挑战按钮可见），不是历练大厅。
                    # 1) 清零上一局导航残留的下滑计数，否则下一帧直接走步骤8下滑把详情页滚走；
                    # 2) 进入「待战斗等待态」——步骤3会持续等详情页挑战按钮出现再接手点挑战，
                    #    过渡期间不导航、不下滑。与成功结算「下一关」用同一套等待机制。
                    self.element_pending_battle = True
                    self.element_after_next = False
                    self.element_pending_since = time.time()
                    self.element_scroll_count = 0
                    self.battle_count += 1
                    if self.on_battle_count_changed:
                        self.on_battle_count_changed(self.battle_count)
                    print(f"[元素] 挑战失败返回，战斗计数={self.battle_count}，准备重开")
                    continue
                # 2) 选技能界面（战斗中最常见，必须高频响应）
                if self.find_click_skill_element():
                    if self.element_after_next:
                        self.element_after_next = False  # 已进入新一局的战斗
                    self.element_pending_since = time.time()
                    self.element_start_click_streak = 0  # 已真正进战斗
                    continue

                # 3) 待战斗状态：选技能/战斗/倒计时/结算期间一律不导航。
                if self.element_pending_battle:
                    # 点"挑战"后会弹"开始游戏"确认框（本分支会先于第4步执行，
                    # 若不在这里处理，下面的 continue 会让第4步永远轮不到 -> 卡死）。
                    if self.find_click_element_start():
                        self.element_start_click_streak += 1
                        print(
                            f"[元素] 待战斗中点开始游戏，进入战斗"
                            f"（连续 {self.element_start_click_streak} 次）"
                        )
                        self.element_after_next = False  # 已进入新一局
                        # 次数用尽时弹窗不消、点了进不了战斗 → 同一句日志会刷屏。
                        if self.element_start_click_streak >= 3:
                            if not self.element_no_chance_logged:
                                print(
                                    f"[元素] 连续点开始游戏无效，剩余次数已用完，"
                                    f"共完成 {self.element_count} 轮，脚本停止"
                                )
                                self.element_no_chance_logged = True
                            self.running = False
                            break
                        continue
                    # 已回到核心试炼详情页 -> 本轮结束，清状态继续走下面步骤5点挑战
                    # 用低阈值：次数用完时按钮变灰也能识别，交给步骤5判定停止
                    if self.find_element_challenge_greyed() or self.find_element_sweep():
                        self.element_pending_battle = False
                        self.element_after_next = False
                        self.element_scroll_count = 0
                        self.element_start_click_streak = 0
                    elif self.element_after_next:
                        # 结算页点"下一关"后：游戏直接进入下一局，不经过详情页/
                        # 开始弹窗。此时任何页面都可能正在加载，绝不能掉进导航。
                        # 只在此等待(步骤2的选技能/步骤1的结算会在命中时接手)。
                        if time.time() - self.element_pending_since > 180:
                            print("[元素] 下一关过渡超时(180s)，重置状态重新导航")
                            self.element_pending_battle = False
                            self.element_after_next = False
                        continue
                    else:
                        # 仍在战斗/加载中，超时兜底防止卡死
                        if time.time() - self.element_pending_since > 240:
                            print("[元素] 待战斗超时，重置状态")
                            self.element_pending_battle = False
                        continue

                # 4) "开始游戏"弹窗 -> 点它进入战斗，进入待战斗状态
                if self.find_click_element_start():
                    self.element_pending_battle = True
                    self.element_pending_since = time.time()
                    self.element_start_click_streak = 1
                    continue

                # 4.5) 详情页「扫荡」= 满层：不点扫荡，记耗尽后返回塔页打其他亮塔。
                #      必须在挑战判定和下滑之前，否则会落到历练大厅无限下滑。
                if self.find_element_sweep():
                    self._element_mark_current_tower_done()
                    self.element_pending_battle = False
                    self.element_after_next = False
                    if self.find_click_element_back():
                        continue
                    time.sleep(0.3)
                    continue

                # 4.6) 副塔「速通」：有则先点，奖励弹层由 0a 关闭后再挑战。
                if self.find_click_element_speedclear():
                    continue

                # 5) 核心/副塔详情页 -> 点"挑战"
                # 入口用低阈值(0.78)判断"在详情页"（橙色按钮1.0、灰色按钮0.8x都能命中，
                # 大厅卡片0.65不会命中），再区分按钮是否可点：
                #   0.9命中=橙色可点 -> 点挑战；0.9未命中但0.78命中=灰色 -> 次数用完。
                if self.find_element_challenge_greyed():
                    if self.find_click_element_challenge():
                        print(f"[元素] 第 {self.element_count+1} 轮挑战开始")
                        # 进入待战斗：下一步会出现"开始游戏"弹窗
                        self.element_pending_battle = True
                        self.element_pending_since = time.time()
                        self.element_no_chance_streak = 0
                        self.element_start_click_streak = 0
                    else:
                        # 挑战按钮变灰 = 本塔次数用完 → 返回换其他亮塔（不再直接停）。
                        self.element_no_chance_streak += 1
                        if self.element_no_chance_streak >= 3:
                            self._element_mark_current_tower_done()
                            self.find_click_element_back()
                        else:
                            time.sleep(0.5)
                    continue

                # 6) 元素试炼塔页：核心未完成先点核心；否则点亮副塔；都无则停止。
                if self.find_element_tower_page():
                    self.element_scroll_count = 0
                    if not self.element_core_done:
                        self.element_current_side = None
                        self.find_click_element_core_tower()
                    elif self.find_click_element_side_tower():
                        pass
                    else:
                        if not self.element_no_chance_logged:
                            print(
                                f"[元素] 亮副塔已全部打完，共完成 {self.element_count} 轮，脚本停止"
                            )
                            self.element_no_chance_logged = True
                        self.running = False
                        break
                    continue

                # 7) 历练大厅：找元素试炼标题 -> 点其"挑战"入口（找到即重置下滑计数）
                if self.find_element_title():
                    self.element_scroll_count = 0
                    self.find_click_element_entry()
                    continue

                # 8) 详情页兜底：橙黄底返回在，说明人还在试炼详情页（扫荡模板偶发失配、
                #    跑马灯挡住等），绝不能走大厅下滑——否则拖的是塔层列表「一直下滑」。
                if self.find_element_detail_back():
                    self._element_mark_current_tower_done()
                    self.element_pending_battle = False
                    self.element_after_next = False
                    self.element_scroll_count = 0
                    if self.find_click_element_back():
                        print("[元素] 详情页兜底返回（未认出扫荡/挑战，避免误下滑）")
                    continue

                # 9) 下滑阶段：持续下滑露出底部的元素试炼卡片。
                #    不依赖易滚出屏幕的锚点，只用计数器；上限到了仍未找到就重新导航。
                if self.element_scroll_count > 0 and self.element_scroll_count < 6:
                    self.scroll_lobby_down()
                    self.element_scroll_count += 1
                    time.sleep(0.3)
                    continue

                # 10) 首页/基地 -> 逐层导航进历练大厅，并把下滑计数置1（进入下滑阶段）
                #    点"基地"后必须等页面切换完成再找"历练大厅"，否则第二次点击扑空。
                if self.find_base():
                    self.find_click_base()
                    time.sleep(1.0)
                self.find_click_experience()
                self.element_scroll_count = 1
                print("[元素] 导航：进入历练大厅，准备下滑找元素试炼")
                time.sleep(0.5)
                continue

            # 互环模式：先处理「组队邀请」弹窗。
            # 注意必须早于通用关闭——弹窗右上角 X 与 home-close-2.png 匹配 0.948，
            # 先走通用关闭会把邀请弹窗直接关掉，永远接不到对方邀请。
            if (self.mutual_mode or self.hitchhike_mode) and self._mutual_try_accept():
                continue

            # 互环/蹭票：右下角「是否邀请上局队友」快捷弹窗会盖住对方发来的
            # 组队邀请弹窗，主动点「取消」清掉；必须早于通用关闭/确定。
            if (self.mutual_mode or self.hitchhike_mode) and self.find_click_last_team_cancel():
                continue

            # 主线自动下一关：必须先于通用返回/领取拦截结算页，否则意图丢失。
            # receive.png 在结算页「返回」按钮上误匹配 0.753，也会先点掉返回。
            if self._mainline_try_settlement():
                continue

            # 点击领取
            self.find_click_receive()

            # 关闭按钮
            self.find_click_home_close()

            # 检查是否需要重新连接
            self.find_click_reconnection()

            # 是否确定
            self.find_click_sure()

            # 是不是通关了
            self.find_click_return()

            # 是不是在战斗中
            while True and self.running:

                # 深渊模式：强化弹窗的战斗背景会让 find_battling() 误判为"战斗中"。
                # 但内层循环只会点选技能/继续/重连/返回，都不处理强化弹窗的"确定"，
                # 导致在这个 while 里空转卡死。所以每轮先检查强化弹窗：出现就点确定并
                # 跳出内层循环，交给外层 mode=4 分支接管（它会继续选技能/战斗流程）。
                if self.mode == 4 and self.find_click_abyss_confirm():
                    print("[深渊] 战斗循环中检测到强化弹窗，点确定并跳出")
                    break

                # 元素试炼：结算页背景是战斗画面，会被find_battling()误判为战斗中。
                # 每轮先检测结算页"下一关"按钮，点到就跳出内层循环，标记本轮完成。
                # 主线自动下一关：必须在 find_battling() 之前拦截结算页。
                # 之前放在 find_battling() 之后，结算页背景一旦被判为"不战斗中"
                # 就直接 break，根本走不到拦截，导致结算页落到外层被通用
                # find_click_return() 点掉，成功意图丢失（又重开当前关）。
                if self._mainline_try_settlement():
                    break

                battling = self.find_battling()
                if not battling:
                    break

                # 互环：对局中启动时角色还是 None，必须趁现在（局内画面、左下角
                # 房主可见）判定本局角色。战斗循环结束后画面变结算/房间，左下角
                # 只剩自己就判不出了，会错误兜底成「我先拉」并重复邀请。
                if self.mutual_mode and self._mutual_role is None:
                    self._mutual_decide_role()

                # 指标 2：门铃未响则跳过选技能/关闭长串并降频；命中再跑完整链。
                if self._battle_ui_sentinel():
                    self._note_battle_patrol(full_scan=True)
                    self.find_click_skill()
                    self.find_click_auto_close()
                    self.find_click_reconnection()
                    self.find_click_close()
                    self.find_click_return()
                    battle_sleep = self.BATTLE_BUSY_SLEEP
                else:
                    self._note_battle_patrol(full_scan=False)
                    battle_sleep = self.BATTLE_IDLE_SLEEP

                if (
                    self.battle_time > 0
                    and time.time() - self.current_battle_time > self.battle_time
                ) or (
                    self.mode == 1
                    and self.quick_exit
                ):
                    print(f"战斗时间超过{self.battle_time}秒,退出")
                    self.force_click_stop()
                    self.find_click_exit()
                # 战斗时间日志节流：最多10秒打印一次，避免刷屏
                now = time.time()
                if now - getattr(self, "_last_battle_time_log", 0) >= 10:
                    self._last_battle_time_log = now
                    print(
                        "战斗时间:",
                        round(time.time() - self.current_battle_time, 1),
                    )
                time.sleep(battle_sleep)

            # 深渊挑战模式 (mode=4)
            # 从首页自动导航进入深渊页，循环挑战直到次数用完。
            # 绝不自动点"+"加次数（避免误触收费），次数由用户手动加。
            if self.mode == 4:
                # 待战斗状态：点挑战后，依次经历 倒计时(约10s,自动过) -> 强化弹窗 -> 选技能 -> 战斗
                # 期间一律不导航（弹窗/选技能会遮住深渊页锚点，误判为"不在深渊页"而乱点基地）。
                if self.abyss_pending_battle:
                    # 1) 强化弹窗出现 -> 点确定进入选技能/战斗
                    if self.find_click_abyss_confirm():
                        continue
                    # 2) 已回到深渊页 -> 说明这一轮打完了（次数用完时挑战按钮会变灰），
                    #    清除待战斗状态，让下面正常判断能否再挑战一次
                    if self.find_abyss_page():
                        self.abyss_pending_battle = False
                        # 不 continue，继续走下面的"在深渊页"逻辑
                    else:
                        # 3) 倒计时/选技能/战斗/结算中 -> 交给战斗循环处理，这里只等待
                        #    超时兜底：60秒还没回深渊页，强制清除避免卡死
                        if time.time() - self.abyss_pending_since > 60:
                            print("[深渊] 待战斗超时，重置状态")
                            self.abyss_pending_battle = False
                        continue

                # 强化弹窗兜底：若刚进循环就遇到弹窗（非待战斗状态），点确定
                if self.find_click_abyss_confirm():
                    continue

                in_abyss = self.find_abyss_page()
                if in_abyss:
                    # 已在深渊挑战页：点"挑战"开始一次
                    if self.find_click_abyss_challenge():
                        self.abyss_count += 1
                        self.abyss_no_chance_logged = False
                        print(f"[深渊] 第 {self.abyss_count} 次挑战开始")
                        # 进入待战斗状态：倒计时->强化弹窗->选技能->战斗->回深渊页
                        self.abyss_pending_battle = True
                        self.abyss_pending_since = time.time()
                    else:
                        # 挑战按钮变灰/消失 = 次数用完
                        if not self.abyss_no_chance_logged:
                            print(f"[深渊] 剩余次数已用完，共完成 {self.abyss_count} 次挑战，脚本停止")
                            self.abyss_no_chance_logged = True
                        self.running = False
                        break
                else:
                    # 不在深渊页：按导航路径逐层进入
                    # 1) 历练大厅 -> 深渊挑战页
                    if self.find_abyss_title():
                        self.find_click_abyss_entry()
                        time.sleep(0.8)
                    else:
                        # 2) 首页/基地 -> 历练大厅 -> (下一轮再找深渊标题)
                        self.find_click_base()
                        self.find_click_experience()
                        time.sleep(0.5)
                # 交给下方的通用"点击继续"和战斗循环处理
                continue

            # 是否刷环球
            if self.mode == 0:
                # 穷B消费模式
                if self.rich_mode == 1:
                    # True=本轮刚抢进队；False=没进队（含战后还在原房间）
                    joined = self.find_click_recruitment() is True
                    in_huanqiu_team = self.find_in_huanqiu_team()
                    _, did_wait = self._huanqiu_poor_after_recruit(
                        joined, in_huanqiu_team
                    )
                    # 等房主期间已经开打：不要点 return-1（历练大厅也能匹配到约 0.93）
                    if not self.running or (did_wait and self.find_battling()):
                        continue
                    # 先确定位置。没有开始按钮才点离开，离房后不无条件点。
                    start_button = self.find_click_start_button()
                    if not start_button:
                        # 不打远征
                        self.find_click_dont_battle_return()
                        self.find_click_continue()
                        continue
                    # 检查当前页面是否在环球页面
                    self.find_click_im()
                # 互环模式：3 轮流开房（我拉一把 / 对方拉我一把）
                if self.rich_mode == 3:
                    in_huanqiu_team = self.find_in_huanqiu_team()
                    if not in_huanqiu_team:
                        # 打完回房间/不在队伍页：先判定本局角色，再逐层导航进环球
                        self._mutual_decide_role()
                        self.find_click_base()
                        self.find_click_experience()
                        self.find_click_huanqiu_challenge()
                    else:
                        # 中途在队伍页启动：用画面房主或配置判定
                        if self._mutual_role is None:
                            self._mutual_decide_role()
                        # 队友已进房（满员横幅）→ 开局，谁房主谁点开始
                        if self.find_team_full():
                            self.find_click_start_game_button()
                            self.find_click_start_challenge()
                        elif self._mutual_role == "invite":
                            # 我方开房：走指定好友邀请流程
                            invite_button = self.find_huanqiu_invite()
                            if invite_button:
                                retry_ok = (
                                    time.time() - self._friend_search_fail_ts >= 10
                                    and time.time() - self._friend_last_invite_ts
                                    >= self.friend_invite_cooldown
                                )
                                if retry_ok:
                                    self.click(*invite_button)
                                    time.sleep(0.3)
                                    self._invite_friend_once()
                                    self.find_click_home_close()
                                    time.sleep(0.5)
                            else:
                                # 邀请按钮消失：可能好友已进房，尝试开局
                                self.find_click_start_game_button()
                                self.find_click_start_challenge()
                        # role=accept：什么都不做，等对方邀请弹窗（前置检测会处理）

                # 蹭好友票：首页/房间挂机等邀请；进房后房主不是好友就离开。
                if self.rich_mode == 4:
                    if self.find_in_huanqiu_team():
                        img = self.take_screenshot(force_new=True)
                        hosts = self._ocr_room_host(img) if img is not None else []
                        if self._hitchhike_try_leave(hosts):
                            seen = [raw for _, raw in hosts]
                            print(f"[蹭票] 房间名单无好友「{self.friend_name}」（{seen}），离开")
                            self.find_click_dont_battle_return()

                # 土豪消费模式：0 出票邀请，2 单人自己开
                if self.rich_mode in (0, 2):
                    in_huanqiu_team = self.find_in_huanqiu_team()
                    if not in_huanqiu_team:
                        # 打环球
                        self.find_click_base()
                        self.find_click_experience()
                        self.find_click_huanqiu_challenge()
                    elif self.rich_mode == 2:
                        # 单人：不邀请、不发布招募，直接开始
                        self.find_click_start_game_button()
                        self.find_click_start_challenge()
                    else:
                        # 队伍满员（有人进房）时会出现「关卡人数已满」横幅，
                        # 此时"邀请"按钮仍在屏幕上，必须优先开局，不能继续邀请。
                        if self.find_team_full():
                            self.find_click_start_game_button()
                            self.find_click_start_challenge()
                        else:
                            # 指定好友：优先用右下角「邀请上局队友」快捷弹窗，
                            # 没出现/不生效时仍回退到原有的好友页翻列表流程。
                            if not self._try_quick_invite_last_teammate():
                                invite_button = self.find_huanqiu_invite()
                                if invite_button:
                                    if self.friend_invite_enabled and self.friend_name:
                                        # 不发布招募，好友页找人邀请；失败/冷却期间不重复弹窗
                                        retry_ok = (
                                            time.time() - self._friend_search_fail_ts >= 10
                                            and time.time() - self._friend_last_invite_ts
                                            >= self.friend_invite_cooldown
                                        )
                                        if retry_ok:
                                            self.click(*invite_button)
                                            time.sleep(0.3)
                                            self._invite_friend_once()
                                            self.find_click_home_close()
                                            time.sleep(0.5)
                                    else:
                                        self.click(*invite_button)
                                        time.sleep(0.2)
                                        self.find_click_huanqiu_post_recruitment()
                                        self.find_click_home_close()
                                        time.sleep(1)
                                else:
                                    self.find_click_start_game_button()
                                    self.find_click_start_challenge()
            # 是否刷卡关（主线）：由 OCR 文字锚点驱动，避免旧模板失配后每轮空点战斗 TAB。
            if self.mode == 1:
                self.run_mainline_step()
            # 寰球征途 (mode=6)：挑战 → 组队大厅 → 快速加入，进队后只点准备。
            # 绝不点「开始游戏」：房主开始会消耗团队门票，也就是「出票」。
            # 检测到开始游戏说明当前是房主，重新走组队大厅快速加入别人的队伍。
            if self.mode == 6:
                # 最高优先级：若出现「离开队伍」确认框，点取消留在队伍。
                # 否则弹窗遮罩会让下方所有房间判定失败，进而误走"其它页面"分支
                # 又点返回箭头，形成"自动退队→卡死"的死循环。
                if self.find_click_leave_team_cancel():
                    continue

                # 战斗准备页/强化弹窗与房间共用「一队/二队」HUD；若不先分流，
                # 会落到下方「其它页面」去 zhentu_navigate_to_lobby，弹窗上乱导航。
                # 与远征共用 expedition_battle_*（含已击败关 X、占用换边、点小怪）。
                battle_img = self.take_screenshot(force_new=True)
                battle_texts = (
                    self._ocr_text_boxes(battle_img, min_score=0.5)
                    if self._get_ocr_engine() is not None else []
                )
                battle = self.expedition_battle_info(
                    img=battle_img, texts=battle_texts
                )
                if battle:
                    self.run_expedition_battle_step(battle, tag="征途")
                    continue

                # 已准备后的等待阶段：只安静等待，不再跑任何房间判定/入口链路。
                # 之前点完准备立刻回主循环重新判定，任一帧按钮状态落空就会误判
                # "其它页面"→去历练大厅上滑刷卡片。等待期间只要房间还在就不动。
                if self.zhentu_ready_waiting:
                    # 变房主（开始游戏 0.85）→ 退出等待，重加；绝不点开始。
                    if self.find_template("start-game-button.png", 0.85):
                        self.zhentu_ready_waiting = False
                        print("[征途] 检测到房主状态(开始游戏)，重新组队大厅快速加入")
                        self.zhentu_rejoin_hall()
                        continue
                    # 房间仍在（组队大厅按钮或「取消准备」）：只打印等待日志。
                    # 注意不能用 return-1.png：它在大厅也匹配 0.93，会误判为仍在房间。
                    in_room = (
                        self.find_template("zhentu-team-hall.png", 0.85)
                        or self.find_template("zhentu-cancel-ready.png", 0.9)
                        or self.find_template("expedition-ready.png", 0.9)
                    )
                    if in_room and time.time() <= self.expedition_in_team_max_time:
                        if not self.zhentu_ready_wait_logged:
                            remain = int(self.expedition_in_team_max_time - time.time())
                            print(f"[征途] 已准备，等待其他玩家（最多再等 {remain} 秒）")
                            self.zhentu_ready_wait_logged = True
                        self._wait_render(1.0)
                        continue
                    # 离开房间或等待超时：退出等待，回到正常判定
                    self.zhentu_ready_waiting = False
                    print("[征途] 等待结束，重新检测房间状态")

                # 注意：征途分支绝不调用 find_click_dont_battle_return()。
                # 那是远征模式用来退出误入的环球队伍的，return-1.png 在征途
                # 房间页匹配高达 0.93~0.98，一点就弹「离开队伍」确认框。

                # 房主状态（队友退光后自动变房主）：征途房间「开始游戏」按钮模板
                # 实测分数恒为 0.899~0.900，卡在 0.9 阈值下方会永远判不中，
                # 导致误判为"其它页面"跑去大厅刷「未找到征途卡片」。阈值留余量用 0.85；
                # 大厅页该模板仅 0.33~0.38，不会误判。检测到房主就重新走组队大厅
                # → 快速加入，绝不点「开始游戏」（房主点它=出票）。
                if self.find_template("start-game-button.png", 0.85):
                    # 房间按钮通用，误入远征房间时也会出现「开始游戏」。
                    # 用副本标题白名单区分：不在已勾选档位内也不退队，
                    # 直接在当前房间重新点「组队大厅 → 快速加入」换一队。
                    if not self.zhentu_verify_room_title():
                        print("[征途] 房间标题不在已勾选档位内，重新组队大厅快速加入")
                        self.zhentu_rejoin_hall()
                        continue
                    print("[征途] 检测到房主状态(开始游戏)，重新组队大厅快速加入")
                    self.zhentu_rejoin_hall()
                    continue

                # 组队大厅弹窗还开着：补点快速加入
                if self.find_template("expedition-fast-join.png", 0.9):
                    self.find_click_expedition_fast_join()
                    self.expedition_in_team_max_time = time.time() + self.wait_time
                    continue

                # 征途房间页（准备/组队大厅）：只准备，不出票。
                # 注意不能用 return-1.png(返回箭头) 兜底：它在历练大厅也匹配 0.93，
                # 会把大厅误判成房间，堵死入口链路。
                if (
                    self.find_template("expedition-ready.png", 0.9)
                    or self.find_template("zhentu-team-hall.png", 0.85)
                    or self.find_template("expedition-team-hall.png", 0.7)
                    # 已准备态只剩「取消准备」：不加这条，等待结束后会掉进
                    # 下方大厅/其它页面分支，在房间里刷「未识别当前页面」。
                    or self.find_template("zhentu-cancel-ready.png", 0.9)
                ):
                    # 房间按钮、队伍标签在征途/远征完全通用，只有副本标题能区分。
                    # 未勾选档位 / 误入远征：白名单未命中也不退队，
                    # 直接在当前房间重新点「组队大厅 → 快速加入」换一队。
                    if not self.zhentu_verify_room_title():
                        print("[征途] 房间标题不在已勾选档位内，重新组队大厅快速加入")
                        self.zhentu_rejoin_hall()
                        continue
                    self.find_click_expedition_continue()
                    self.find_click_close()
                    self.zhentu_handle_team_state()
                    continue

                # 已在历练大厅页（返回箭头判据）或征途卡片锚点可见 → 走入口链路。
                # 不能只用卡片锚点：刚进大厅征途卡片在页面下方没露出，标题只有
                # 0.895 会漏判，导致已在厅内却反复导航刷「导航未成功」。
                if self.zhentu_in_lobby() or self.find_zhentu_challenge_anchor() or self.find_zhentu_title():
                    self.zhentu_join_team()
                    continue

                # 其它页面：绝不在这里点返回箭头——房间页点它会弹「离开队伍」
                # 确认框导致卡死。统一走 zhentu_navigate_to_lobby()：
                # 先回基地主页，再用基地专用「历练大厅」模板进入，避免卡在基地页
                # 反复上滑刷「未找到征途卡片」。
                # 关键：只有确认进入历练大厅(join 前 nav 成功)才走入口链路；
                # 否则在错误页面滚卡片只会一直刷「未找到征途卡片」，先重试导航。
                if not self.zhentu_navigate_to_lobby():
                    continue
                self.zhentu_join_team()
                continue

            # 普通/困难远征 (mode=2/3)：OCR 房间结构状态机。
            # 不再用 expedition-tickets.png（常驻门票 HUD）当"有票可开"判据，
            # 也不在房间内重复点基地/历练/挑战；房间内处理完直接 continue。
            if self.mode in [2, 3]:
                if self.run_expedition_step(self.mode):
                    continue
            # 点击继续
            self.find_click_continue()
            # 每100秒随机点个位置
            # if time.time() - timestamp > 100:
            # 随机点击
            # self.click(random.randint(int(self.game_window[2]), int(self.game_window[0])), random.randint(int(self.game_window[1]), int(self.game_window[3])))
            # self.click(500, 100)
            # timestamp = time.time()


class OutputRedirector:
    """将print输出重定向到Tkinter文本控件，同时写入日志文件便于外部监控"""

    def __init__(self, text_widget, max_lines=100, log_file=None):
        self.text_widget = text_widget
        self.max_lines = max_lines
        self._queue = []
        self._lock = threading.Lock()
        self._log_file = log_file

    def write(self, text):
        # 写入日志文件（便于外部进程监控运行状态）
        if self._log_file:
            try:
                with open(self._log_file, "a", encoding="utf-8") as f:
                    f.write(f"[{time.strftime('%H:%M:%S')}] {text}")
            except Exception:
                pass
        if self.text_widget and self.text_widget.winfo_exists():
            with self._lock:
                self._queue.append(text)
            # 使用after确保在主线程更新GUI
            self.text_widget.after(0, self._flush)

    def _flush(self):
        with self._lock:
            lines = self._queue[:]
            self._queue.clear()

        for text in lines:
            self.text_widget.insert(tk.END, text)
            self.text_widget.see(tk.END)

        # 限制最大行数
        current_lines = int(self.text_widget.index(tk.END).split('.')[0]) - 1
        if current_lines > self.max_lines:
            self.text_widget.delete('1.0', f'{current_lines - self.max_lines}.0')

    def flush(self):
        pass

    def isatty(self):
        return False


class GameBotGUI:
    CONFIG_FILE = "config.json"

    def __init__(self, root):
        self.root = root
        try:
            from app_version import window_title
            self.root.title(window_title())
        except Exception:
            self.root.title("向僵尸开炮助手")
        self.root.geometry("760x920")
        self.root.resizable(True, True)

        self.bot = None
        self.is_running = False

        # 创建界面组件
        self.create_widgets()

        # 加载保存的配置
        self.load_config()

        # 启动时轮转日志：上一份转存为 bot.log.1，本次写入全新的 bot.log。
        # 必须在 _redirect_output 之前，否则新进程会先把旧日志追加进去。
        rotate_log_file()

        # 重定向print输出到控制台
        self._redirect_output()

    def get_skill_template_by_name(self, name):
        """根据技能名称获取模板文件名列表"""
        for skill in SKILL_LIST:
            if skill["name"] == name:
                return skill["template"]
        return None

    def load_config(self):
        """加载保存的配置"""
        try:
            if os.path.exists(self.CONFIG_FILE):
                with open(self.CONFIG_FILE, "r", encoding="utf-8") as f:
                    config = json.load(f)
                    # 加载游戏窗口标题
                    game_title = config.get("game_title", "向僵尸开炮")
                    self.game_title_var.set(game_title)
                    self.window_channel_var.set(
                        normalize_window_channel(
                            config.get("window_channel", WINDOW_CHANNEL_WECHAT)
                        )
                    )
                    # 加载模式
                    mode = config.get("mode", "环球")
                    if mode in ["环球", "主线", "深渊挑战", "元素试炼", "普通远征", "寰球征途"]:
                        self.mode_var.set(mode)
                    # 加载消费模式
                    rich_mode = config.get("rich_mode", 0)
                    self.rich_mode_var.set(rich_mode)
                    # 加载环球指定好友（挂在土豪出票模式下）
                    self.friend_invite_var.set(config.get("friend_invite_enabled", False))
                    self.friend_name_var.set(config.get("friend_name", ""))
                    # 加载秒退模式
                    quick_exit = config.get("quick_exit", False)
                    self.quick_exit_var.set(quick_exit)
                    self.mainline_auto_next_var.set(
                        config.get("mainline_auto_next", False)
                    )
                    # 征途 G1–G4 勾选（缺省全开，与旧「任意征途副本都进」一致）
                    saved_gs = config.get("zhentu_allowed_gs")
                    if isinstance(saved_gs, list) and saved_gs:
                        selected = set(saved_gs)
                        for g, var in self.zhentu_g_vars.items():
                            var.set(g in selected)
                    else:
                        for var in self.zhentu_g_vars.values():
                            var.set(True)
                    # 加载后台模式（缺省不勾选）
                    background_mode = config.get("background_mode", False)
                    self.background_mode_var.set(background_mode)
                    # 加载匹配日志开关（默认关闭）
                    match_log_enabled = config.get("match_log_enabled", False)
                    self.match_log_var.set(match_log_enabled)
                    # 加载战斗次数
                    max_battle_count = config.get("max_battle_count", 0)
                    self.max_battle_count_var.set(max_battle_count)
                    # 加载战斗时间
                    battle_time = config.get("battle_time", 0)
                    self.battle_time_var.set(battle_time)
                    recruit_click_interval = config.get("recruit_click_interval", 0.05)
                    self.recruit_interval_var.set(recruit_click_interval)
                    self.exclude_ammo_var.set(config.get("exclude_element_ammo", False))
                    # 加载技能方案（方案1~3）
                    # 新格式 skill_presets；旧配置无该字段时，把 priority_skills /
                    # priority_derivatives 迁移为方案1，方案2/3 用默认值。
                    saved_presets = config.get("skill_presets")
                    if isinstance(saved_presets, dict) and saved_presets:
                        for idx in SKILL_PRESET_ORDER:
                            raw = saved_presets.get(str(idx))
                            if raw is None:
                                raw = saved_presets.get(idx)
                            if isinstance(raw, dict):
                                self.skill_presets[idx] = normalize_preset(raw)
                            else:
                                self.skill_presets[idx] = default_skill_preset(idx)
                    else:
                        legacy = {
                            "priority_skills": config.get("priority_skills"),
                            "priority_derivatives": config.get(
                                "priority_derivatives"
                            ),
                        }
                        if legacy["priority_skills"] or legacy["priority_derivatives"]:
                            self.skill_presets[1] = normalize_preset(legacy)
                            print(
                                "[技能方案] 已把旧配置迁移为方案1，方案2/3 使用默认值"
                            )
                    active = config.get("active_preset", 1)
                    try:
                        active = int(active)
                    except (TypeError, ValueError):
                        active = 1
                    if active not in SKILL_PRESET_ORDER:
                        active = 1
                    self.preset_var.set(active)
                    self._apply_preset_to_gui(active)
                    # 触发模式变化更新显示
                    self.on_mode_changed(None)
                    self.on_skill_selected(None)
        except Exception as e:
            print(f"加载配置失败: {e}")

    def _collect_priority_derivatives(self):
        """当前 GUI → {技能名: [衍生1,衍生2,衍生3]}，空技能跳过。"""
        out = {}
        for i, skill_var in enumerate(self.priority_skill_vars):
            skill_name = skill_var.get()
            if not skill_name:
                continue
            names = [v.get().strip() for v in self.priority_deriv_vars[i]]
            out[skill_name] = names
        return out

    def _collect_current_preset(self):
        """当前 GUI → 单套方案结构。"""
        return {
            "priority_skills": [var.get() for var in self.priority_skill_vars],
            "priority_derivatives": self._collect_priority_derivatives(),
        }

    def _apply_preset_to_gui(self, index):
        """把方案 index 的内容写进 5 行下拉（技能 + 衍生），不改内存态以外的东西。"""
        preset = self.skill_presets.get(index) or default_skill_preset(index)
        skills = _pad_slots(preset.get("priority_skills"), PRIORITY_SLOT_COUNT)
        derivatives = preset.get("priority_derivatives") or {}
        for i in range(PRIORITY_SLOT_COUNT):
            skill_name = skills[i]
            self.priority_skill_vars[i].set(skill_name)
            self._fill_derivative_defaults(i, skill_name, force=True)
            names = _pad_slots(derivatives.get(skill_name), DERIVATIVE_SLOT_COUNT)
            if skill_name:
                choices = [""] + derivative_choices_for(skill_name)
                for j in range(DERIVATIVE_SLOT_COUNT):
                    val = names[j]
                    if val and val not in choices:
                        choices.append(val)
                    self.priority_deriv_combos[i][j]["values"] = choices
                    self.priority_deriv_vars[i][j].set(val)
        self._current_preset = index
        # 刷新互斥候选
        self.on_skill_selected(None)

    def on_preset_changed(self):
        """方案单选切换：先把当前 GUI 存回旧方案，再载入新方案。"""
        try:
            new_index = int(self.preset_var.get())
        except (TypeError, ValueError):
            new_index = 1
        if new_index not in SKILL_PRESET_ORDER:
            new_index = 1
        old_index = getattr(self, "_current_preset", 1)
        if new_index == old_index:
            return
        self.skill_presets[old_index] = self._collect_current_preset()
        self._apply_preset_to_gui(new_index)
        print(f"[技能方案] 已切换到方案{new_index}")

    def save_config(self):
        """保存当前配置"""
        try:
            # 存盘前把 GUI 当前内容回写到当前方案，避免未切换时丢失编辑
            active = getattr(self, "_current_preset", 1)
            self.skill_presets[active] = self._collect_current_preset()
            config = {
                "game_title": self.game_title_var.get(),
                "window_channel": normalize_window_channel(
                    self.window_channel_var.get()
                ),
                "mode": self.mode_var.get(),
                "rich_mode": self.rich_mode_var.get(),
                "friend_invite_enabled": self.friend_invite_var.get(),
                "friend_name": self.friend_name_var.get().strip(),
                "quick_exit": self.quick_exit_var.get(),
                "mainline_auto_next": self.mainline_auto_next_var.get(),
                "background_mode": self.background_mode_var.get(),
                "match_log_enabled": self.match_log_var.get(),
                "max_battle_count": self.max_battle_count_var.get(),
                "battle_time": self.battle_time_var.get(),
                "recruit_click_interval": self.recruit_interval_var.get(),
                "exclude_element_ammo": self.exclude_ammo_var.get(),
                "zhentu_allowed_gs": [
                    g for g in ZHENTU_G_ORDER if self.zhentu_g_vars[g].get()
                ],
                # 顶层字段保留为当前方案内容，兼容旧版本读取
                "priority_skills": [var.get() for var in self.priority_skill_vars],
                "priority_derivatives": self._collect_priority_derivatives(),
                "active_preset": active,
                "skill_presets": {
                    str(idx): self.skill_presets[idx] for idx in SKILL_PRESET_ORDER
                },
            }
            with open(self.CONFIG_FILE, "w", encoding="utf-8") as f:
                json.dump(config, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"保存配置失败: {e}")

    def create_widgets(self):
        for i in range(SKILL_ROW_BASE + PRIORITY_SLOT_COUNT + 5):
            self.root.grid_rowconfigure(i, minsize=40)

        # 游戏标题 + 启动渠道（同名双窗时优先绑勾选渠道）
        ttk.Label(self.root, text="游戏窗口标题:").grid(
            row=0, column=0, padx=10, pady=5, sticky=tk.W
        )
        title_col = ttk.Frame(self.root)
        title_col.grid(row=0, column=1, padx=10, pady=5, sticky=tk.W)
        self.game_title_var = tk.StringVar(value="向僵尸开炮")
        self.game_title_entry = ttk.Entry(
            title_col, textvariable=self.game_title_var, width=30
        )
        self.game_title_entry.pack(anchor=tk.W)
        channel_row = ttk.Frame(title_col)
        channel_row.pack(anchor=tk.W, pady=(4, 0))
        ttk.Label(channel_row, text="启动渠道:").pack(side=tk.LEFT)
        self.window_channel_var = tk.StringVar(value=WINDOW_CHANNEL_WECHAT)
        self.window_channel_wechat = ttk.Radiobutton(
            channel_row,
            text="微信",
            variable=self.window_channel_var,
            value=WINDOW_CHANNEL_WECHAT,
        )
        self.window_channel_wechat.pack(side=tk.LEFT, padx=(6, 2))
        self.window_channel_androws = ttk.Radiobutton(
            channel_row,
            text="应用宝",
            variable=self.window_channel_var,
            value=WINDOW_CHANNEL_ANDROWS,
        )
        self.window_channel_androws.pack(side=tk.LEFT, padx=2)
        lic_btns = ttk.Frame(self.root)
        lic_btns.grid(row=0, column=2, padx=4, pady=5, sticky=tk.E)
        ttk.Button(lic_btns, text="复制激活请求", command=self._copy_activation_request).pack(side=tk.LEFT, padx=2)
        ttk.Button(lic_btns, text="导入激活码", command=self._import_license).pack(side=tk.LEFT, padx=2)
        ttk.Button(lic_btns, text="授权注销", command=self._open_refund).pack(side=tk.LEFT, padx=2)

        # 模式选择
        ttk.Label(self.root, text="模式:").grid(
            row=1, column=0, padx=10, pady=5, sticky=tk.W
        )
        self.mode_var = tk.StringVar(value="环球")
        self.mode_combo = ttk.Combobox(
            self.root,
            textvariable=self.mode_var,
            values=["环球", "主线", "深渊挑战", "元素试炼", "普通远征", "寰球征途"],
            width=15,
            state="readonly",
        )
        self.mode_combo.grid(row=1, column=1, padx=10, pady=5, sticky=tk.W)
        self.mode_combo.bind("<<ComboboxSelected>>", self.on_mode_changed)

        # 征途副本勾选：模式正下方一排 G1–G4，仅寰球征途显示（占用 row=2）
        self.zhentu_g_label = ttk.Label(self.root, text="征途副本:")
        self.zhentu_g_frame = ttk.Frame(self.root)
        self.zhentu_g_vars = {}
        for g in ZHENTU_G_ORDER:
            var = tk.BooleanVar(value=True)
            self.zhentu_g_vars[g] = var
            ttk.Checkbutton(self.zhentu_g_frame, text=g, variable=var).pack(
                side=tk.LEFT, padx=5
            )

        # 消费模式选择（环球/普通远征显示；普通远征不支持单人，隐藏土豪单人项）
        self.rich_mode_label = ttk.Label(self.root, text="消费模式:")
        self.rich_mode_label.grid(row=2, column=0, padx=10, pady=5, sticky=tk.W)
        self.rich_mode_frame = ttk.Frame(self.root)
        # 两行结构：第 1 行三个单选框，第 2 行指定好友。
        # 必须用 grid 分行——pack 的 side=BOTTOM 会被挤到 LEFT 控件右侧，撑宽窗口。
        self.rich_radio_frame = ttk.Frame(self.rich_mode_frame)
        self.rich_radio_frame.grid(row=0, column=0, sticky=tk.W)
        self.rich_mode_var = tk.IntVar(value=0)
        self.rich_normal_radio = ttk.Radiobutton(
            self.rich_radio_frame,
            text="我是土豪（出票）",
            variable=self.rich_mode_var,
            value=0,
            command=self.on_rich_mode_changed,
        )
        self.rich_normal_radio.pack(side=tk.LEFT, padx=5)
        self.rich_single_radio = ttk.Radiobutton(
            self.rich_radio_frame,
            text="土豪单人（自己开）",
            variable=self.rich_mode_var,
            value=2,
            command=self.on_rich_mode_changed,
        )
        self.rich_single_radio.pack(side=tk.LEFT, padx=5)
        self.rich_poor_radio = ttk.Radiobutton(
            self.rich_radio_frame,
            text="我是穷B（不出票）",
            variable=self.rich_mode_var,
            value=1,
            command=self.on_rich_mode_changed,
        )
        self.rich_poor_radio.pack(side=tk.LEFT, padx=5)
        # 互环：仅环球显示，放在第一个 radio 前，避免撑宽窗口
        self.rich_mutual_radio = ttk.Radiobutton(
            self.rich_radio_frame,
            text="互环（轮流开房）",
            variable=self.rich_mode_var,
            value=3,
            command=self.on_rich_mode_changed,
        )
        self.rich_mutual_radio.pack(side=tk.LEFT, padx=5, before=self.rich_normal_radio)
        self.rich_hitchhike_radio = ttk.Radiobutton(
            self.rich_radio_frame,
            text="蹭好友票",
            variable=self.rich_mode_var,
            value=4,
            command=self.on_rich_mode_changed,
        )
        self.rich_hitchhike_radio.pack(side=tk.LEFT, padx=5, before=self.rich_normal_radio)

        # 指定好友：挂在「我是土豪（出票）」下，独占第二行，仅环球模式可见
        self.friend_invite_frame = ttk.Frame(self.rich_mode_frame)
        self.friend_invite_var = tk.BooleanVar(value=False)
        self.friend_invite_check = ttk.Checkbutton(
            self.friend_invite_frame,
            text="指定好友",
            variable=self.friend_invite_var,
            command=self.on_rich_mode_changed,
        )
        self.friend_invite_check.pack(side=tk.LEFT, padx=(5, 2))
        self.friend_name_var = tk.StringVar(value="")
        self.friend_name_entry = ttk.Entry(
            self.friend_invite_frame, textvariable=self.friend_name_var, width=16
        )
        self.friend_name_entry.pack(side=tk.LEFT, padx=2)
        ttk.Label(self.friend_invite_frame, text="好友昵称（不含服号）").pack(
            side=tk.LEFT, padx=2
        )

        self.rich_mode_frame.grid(row=2, column=1, columnspan=2, padx=10, pady=5, sticky=tk.W)

        # 秒退选项（仅主线显示；普通远征 11-30 起不再提供）
        self.quick_exit_label = ttk.Label(self.root, text="秒退模式:")
        self.quick_exit_label.grid(row=3, column=0, padx=10, pady=5, sticky=tk.W)
        self.quick_exit_var = tk.BooleanVar(value=False)
        self.quick_exit_check = ttk.Checkbutton(
            self.root, text="开启秒退", variable=self.quick_exit_var
        )
        self.quick_exit_check.grid(row=3, column=1, padx=10, pady=5, sticky=tk.W)

        # 通关后自动下一关（仅主线显示）：成功进下一关，失败重打当前关
        self.mainline_auto_next_label = ttk.Label(self.root, text="自动下一关:")
        self.mainline_auto_next_var = tk.BooleanVar(value=False)
        self.mainline_auto_next_check = ttk.Checkbutton(
            self.root, text="通关后进下一关", variable=self.mainline_auto_next_var
        )

        # 运行选项（后台模式 + 诊断日志），放在同一格纵向堆叠，不占用动态显隐的行
        run_opts = ttk.Frame(self.root)
        run_opts.grid(row=3, column=2, padx=10, pady=2, sticky=tk.W)

        # 后台模式（不占用鼠标键盘，游戏窗口不能最小化）；默认不勾选
        self.background_mode_var = tk.BooleanVar(value=False)
        self.background_mode_check = ttk.Checkbutton(
            run_opts,
            text="后台运行（不占用鼠标键盘）",
            variable=self.background_mode_var,
        )
        self.background_mode_check.grid(row=0, column=0, sticky=tk.W)

        # 匹配日志（排查用，默认关闭）：开启后记录模板匹配分数到 bot.log
        self.match_log_var = tk.BooleanVar(value=False)
        self.match_log_check = ttk.Checkbutton(
            run_opts,
            text="记录匹配日志（排查用，会写入 bot.log）",
            variable=self.match_log_var,
        )
        self.match_log_check.grid(row=1, column=0, sticky=tk.W)

        self.exclude_ammo_var = tk.BooleanVar(value=False)
        self.exclude_ammo_check = ttk.Checkbutton(
            run_opts,
            text="排除枪械「元素弹药」",
            variable=self.exclude_ammo_var,
        )
        self.exclude_ammo_check.grid(row=2, column=0, sticky=tk.W)

        # 默认模式是环球，所以默认显示
        self.on_mode_changed(None)

        # 战斗次数
        ttk.Label(self.root, text="战斗次数:").grid(
            row=4, column=0, padx=10, pady=5, sticky=tk.W
        )
        self.max_battle_count_var = tk.IntVar(value=0)
        self.max_battle_count_spinbox = ttk.Spinbox(
            self.root, from_=0, to=999, textvariable=self.max_battle_count_var, width=10
        )
        self.max_battle_count_spinbox.grid(
            row=4, column=1, padx=10, pady=5, sticky=tk.W
        )
        ttk.Label(self.root, text="(0表示无限循环)").grid(
            row=4, column=2, padx=5, pady=5, sticky=tk.W
        )

        # 战斗时间
        ttk.Label(self.root, text="战斗时间(秒):").grid(
            row=5, column=0, padx=10, pady=5, sticky=tk.W
        )
        self.battle_time_var = tk.IntVar(value=0)
        self.battle_time_spinbox = ttk.Spinbox(
            self.root, from_=0, to=999, textvariable=self.battle_time_var, width=10
        )
        self.battle_time_spinbox.grid(row=5, column=1, padx=10, pady=5, sticky=tk.W)
        ttk.Label(self.root, text="(0表示无限制)").grid(
            row=5, column=2, padx=5, pady=5, sticky=tk.W
        )

        ttk.Label(self.root, text="抢队点间隔(秒):").grid(
            row=6, column=0, padx=10, pady=5, sticky=tk.W
        )
        self.recruit_interval_var = tk.DoubleVar(value=0.05)
        self.recruit_interval_spinbox = ttk.Spinbox(
            self.root,
            from_=0.02,
            to=0.2,
            increment=0.01,
            textvariable=self.recruit_interval_var,
            width=10,
        )
        self.recruit_interval_spinbox.grid(
            row=6, column=1, padx=10, pady=5, sticky=tk.W
        )
        ttk.Label(self.root, text="(新队抢中率对比用)").grid(
            row=6, column=2, padx=5, pady=5, sticky=tk.W
        )

        # 技能方案选择：独占一行，排在 5 行优先技能的上方
        # 方案1~3：每套独立保存 5 行技能 + 衍生，切方案时先存当前再载入目标。
        preset_frame = ttk.Frame(self.root)
        preset_frame.grid(row=7, column=0, columnspan=3, padx=10, pady=(5, 0), sticky=tk.W)
        ttk.Label(preset_frame, text="技能方案:").pack(side=tk.LEFT, padx=(0, 6))
        self.preset_var = tk.IntVar(value=1)
        self.preset_radios = []
        for idx in SKILL_PRESET_ORDER:
            radio = ttk.Radiobutton(
                preset_frame,
                text=f"方案{idx}",
                variable=self.preset_var,
                value=idx,
                command=self.on_preset_changed,
            )
            radio.pack(side=tk.LEFT, padx=(0, 8))
            self.preset_radios.append(radio)
        # 三套方案的内存态（GUI 是当前方案的可编辑视图）
        self.skill_presets = default_skill_presets()
        self._current_preset = 1

        # 优先技能选项（5个）+ 每技能最多 3 个偏好衍生名
        ttk.Label(self.root, text="优先技能/偏好衍生:").grid(
            row=SKILL_ROW_BASE, column=0, padx=10, pady=5, sticky=tk.W
        )

        # 获取技能名称列表
        skill_names = [skill["name"] for skill in SKILL_LIST]

        # 5个优先技能下拉框；右侧 3 个偏好衍生下拉（选项来自词条表，已折叠 xx/xx+）
        self.priority_skill_vars = []
        self.priority_skill_combos = []
        self.priority_deriv_vars = []
        self.priority_deriv_combos = []
        preset1 = self.skill_presets[1]
        for i in range(PRIORITY_SLOT_COUNT):
            default = preset1["priority_skills"][i]
            var = tk.StringVar(value=default)
            self.priority_skill_vars.append(var)
            combo = ttk.Combobox(
                self.root,
                textvariable=var,
                values=[""] + skill_names,
                width=12,
                state="readonly",
            )
            combo.grid(row=SKILL_ROW_BASE + i, column=1, padx=10, pady=3, sticky=tk.W)
            combo.bind("<<ComboboxSelected>>", self.on_skill_selected)
            self.priority_skill_combos.append(combo)

            deriv_frame = ttk.Frame(self.root)
            deriv_frame.grid(row=SKILL_ROW_BASE + i, column=2, padx=5, pady=3, sticky=tk.W)
            ttk.Label(deriv_frame, text=f"P{i+1}衍生").pack(side=tk.LEFT, padx=(0, 4))
            row_vars, row_combos = [], []
            for j in range(3):
                dvar = tk.StringVar(value="")
                dcombo = ttk.Combobox(
                    deriv_frame,
                    textvariable=dvar,
                    values=[""],
                    width=9,
                    state="readonly",
                )
                dcombo.pack(side=tk.LEFT, padx=1)
                row_vars.append(dvar)
                row_combos.append(dcombo)
            self.priority_deriv_vars.append(row_vars)
            self.priority_deriv_combos.append(row_combos)
            if default:
                self._fill_derivative_defaults(i, default, force=True)

        # 按钮框架
        button_frame = ttk.Frame(self.root)
        button_frame.grid(row=SKILL_ROW_BASE + PRIORITY_SLOT_COUNT, column=0, columnspan=3, padx=10, pady=20)

        # 开始按钮
        self.start_btn = ttk.Button(
            button_frame, text="开始", command=self.start_bot, width=15
        )
        self.start_btn.pack(side=tk.LEFT, padx=10)

        # 停止按钮
        self.stop_btn = ttk.Button(
            button_frame,
            text="停止",
            command=self.stop_bot,
            width=15,
            state=tk.DISABLED,
        )
        self.stop_btn.pack(side=tk.LEFT, padx=10)

        # 调整窗口大小按钮
        self.resize_btn = ttk.Button(
            button_frame, text="调整窗口大小", command=self.resize_window, width=15
        )
        self.resize_btn.pack(side=tk.LEFT, padx=10)

        # 导出日志按钮
        self.export_log_btn = ttk.Button(
            button_frame, text="导出日志", command=self.export_log, width=15
        )
        self.export_log_btn.pack(side=tk.LEFT, padx=10)

        # 退出按钮
        self.quit_btn = ttk.Button(
            button_frame, text="退出", command=self.quit_app, width=15
        )
        self.quit_btn.pack(side=tk.LEFT, padx=10)

        # 状态标签
        self.status_var = tk.StringVar(value="就绪")
        ttk.Label(self.root, textvariable=self.status_var, foreground="green").grid(
            row=SKILL_ROW_BASE + PRIORITY_SLOT_COUNT + 1, column=0, columnspan=3, padx=10, pady=10, sticky=tk.W
        )

        # 战斗次数标签
        self.battle_count_var = tk.StringVar(value="战斗次数: 0")
        ttk.Label(
            self.root, textvariable=self.battle_count_var, foreground="blue"
        ).grid(row=SKILL_ROW_BASE + PRIORITY_SLOT_COUNT + 2, column=0, columnspan=3, padx=10, pady=5, sticky=tk.W)

        # 提示标签
        ttk.Label(self.root, text="提示: 按ESC键暂停脚本", foreground="blue").grid(
            row=SKILL_ROW_BASE + PRIORITY_SLOT_COUNT + 3, column=0, columnspan=3, padx=10, pady=5, sticky=tk.W
        )

        # 控制台输出区域
        console_row = SKILL_ROW_BASE + PRIORITY_SLOT_COUNT + 4
        console_frame = ttk.LabelFrame(self.root, text="控制台输出")
        console_frame.grid(row=console_row, column=0, columnspan=3, padx=10, pady=10, sticky=tk.W + tk.E + tk.N + tk.S)
        self.root.grid_rowconfigure(console_row, minsize=150)

        self.console_text = scrolledtext.ScrolledText(
            console_frame, width=70, height=8, state=tk.NORMAL, wrap=tk.WORD
        )
        self.console_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

    def _fill_derivative_defaults(self, row_index, skill_name, force=True):
        """切换大类时填充该行 3 个偏好衍生；force=False 时仅空位才填默认。"""
        choices = [""] + derivative_choices_for(skill_name)
        defaults = list(SKILL_DEFAULT_DERIVATIVES.get(skill_name, []))[:3]
        while len(defaults) < 3:
            defaults.append("")
        for j, dcombo in enumerate(self.priority_deriv_combos[row_index]):
            dcombo["values"] = choices
            cur = self.priority_deriv_vars[row_index][j].get()
            if force or not cur:
                want = defaults[j]
                if want and want not in choices:
                    # 默认名偶发未进折叠表时仍写入，便于 OCR 子串匹配
                    dcombo["values"] = choices + [want]
                self.priority_deriv_vars[row_index][j].set(want if skill_name else "")
            elif cur and cur not in dcombo["values"]:
                dcombo["values"] = list(dcombo["values"]) + [cur]

    def on_skill_selected(self, event):
        """技能选择：互斥大类选项，并按大类刷新/填入默认偏好衍生。"""
        selected_skills = [var.get() for var in self.priority_skill_vars if var.get()]
        all_skills = [skill["name"] for skill in SKILL_LIST]
        changed_row = None
        if event is not None:
            for i, combo in enumerate(self.priority_skill_combos):
                if event.widget == combo:
                    changed_row = i
                    break
        for i, combo in enumerate(self.priority_skill_combos):
            current_value = self.priority_skill_vars[i].get()
            available = [""] + [
                s for s in all_skills if s not in selected_skills or s == current_value
            ]
            combo["values"] = available
            if changed_row is None or changed_row == i:
                self._fill_derivative_defaults(
                    i, current_value, force=(changed_row == i)
                )

    def _update_battle_count(self, count):
        """更新战斗次数显示（线程安全）"""
        self.root.after(0, lambda: self.battle_count_var.set(f"战斗次数: {count}"))

    def _redirect_output(self):
        """重定向print输出到控制台文本框，并写入bot.log"""
        self._stdout_redirector = OutputRedirector(
            self.console_text, max_lines=100, log_file=LOG_FILE
        )
        sys.stdout = self._stdout_redirector

    def export_log(self):
        """把当前运行日志另存到用户选择的位置，便于发给作者排查。"""
        if not os.path.isfile(LOG_FILE) or os.path.getsize(LOG_FILE) == 0:
            messagebox.showinfo("导出日志", "当前还没有运行日志，请先启动一次脚本。")
            return

        default_name = "运行日志_%s.log" % time.strftime("%Y%m%d_%H%M%S")
        save_path = filedialog.asksaveasfilename(
            title="导出运行日志",
            defaultextension=".log",
            initialfile=default_name,
            filetypes=[("日志文件", "*.log"), ("所有文件", "*.*")],
        )
        if not save_path:  # 用户取消
            return
        try:
            shutil.copyfile(LOG_FILE, save_path)
            # 若存在上一份运行日志，提示用户可一并导出
            tail = ""
            if os.path.isfile(LOG_BACKUP):
                tail = "\n\n提示：同目录还有上一份日志 %s，如需也一并发送可再次导出。" % LOG_BACKUP
            messagebox.showinfo("导出日志", "日志已导出到：\n%s%s" % (save_path, tail))
            self.status_var.set("日志已导出")
        except OSError as exc:
            messagebox.showerror("导出日志", "导出失败：%s" % exc)

    def on_mode_changed(self, event):
        """模式选择事件，控制土豪/穷B单选框、征途勾选和秒退选项显示"""
        mode = self.mode_var.get()
        # 仅环球、普通远征显示消费模式选项
        if mode in ["环球", "普通远征"]:
            self.zhentu_g_label.grid_remove()
            self.zhentu_g_frame.grid_remove()
            self.rich_mode_label.grid(row=2, column=0, padx=10, pady=5, sticky=tk.W)
            self.rich_mode_frame.grid(row=2, column=1, columnspan=2, padx=10, pady=5, sticky=tk.W)
            # 远征不支持单人/互环/蹭票：隐藏并回退到出票模式，避免旧配置仍按单人逻辑跑
            if mode == "普通远征":
                self.rich_single_radio.pack_forget()
                self.rich_mutual_radio.pack_forget()
                self.rich_hitchhike_radio.pack_forget()
                if self.rich_mode_var.get() in (2, 3, 4):
                    self.rich_mode_var.set(0)
            else:
                self.rich_single_radio.pack(side=tk.LEFT, padx=5, before=self.rich_poor_radio)
                self.rich_mutual_radio.pack(side=tk.LEFT, padx=5, before=self.rich_normal_radio)
                self.rich_hitchhike_radio.pack(side=tk.LEFT, padx=5, before=self.rich_normal_radio)
        elif mode == "寰球征途":
            self.rich_mode_label.grid_remove()
            self.rich_mode_frame.grid_remove()
            self.zhentu_g_label.grid(row=2, column=0, padx=10, pady=5, sticky=tk.W)
            self.zhentu_g_frame.grid(row=2, column=1, columnspan=2, padx=10, pady=5, sticky=tk.W)
        else:
            self.rich_mode_label.grid_remove()
            self.rich_mode_frame.grid_remove()
            self.zhentu_g_label.grid_remove()
            self.zhentu_g_frame.grid_remove()

        # 仅主线显示秒退选项；普通远征已取消秒退
        if mode == "主线":
            self.quick_exit_label.grid(row=3, column=0, padx=10, pady=5, sticky=tk.W)
            self.quick_exit_check.grid(row=3, column=1, padx=10, pady=5, sticky=tk.W)
            self.mainline_auto_next_label.grid(row=2, column=0, padx=10, pady=5, sticky=tk.W)
            self.mainline_auto_next_check.grid(row=2, column=1, padx=10, pady=5, sticky=tk.W)
        else:
            self.quick_exit_label.grid_remove()
            self.quick_exit_check.grid_remove()
            self.mainline_auto_next_label.grid_remove()
            self.mainline_auto_next_check.grid_remove()

        self.on_rich_mode_changed()

    def on_rich_mode_changed(self):
        """环球下：土豪出票/互环/蹭票都显示好友名；互环和蹭票必填且隐藏勾选框。"""
        rich = self.rich_mode_var.get()
        show_friend = self.mode_var.get() == "环球" and rich in (0, 3, 4)
        if show_friend:
            self.friend_invite_frame.grid(row=1, column=0, sticky=tk.W, pady=(4, 0))
            # 互环/蹭票必填好友名，勾选框无意义；土豪出票保留勾选
            if rich in (3, 4):
                self.friend_invite_check.pack_forget()
            elif self.friend_invite_check.winfo_manager() != "pack":
                self.friend_invite_check.pack(side=tk.LEFT, padx=(5, 2), before=self.friend_name_entry)
        else:
            self.friend_invite_frame.grid_remove()

    def start_bot(self):
        """开始运行游戏机器人"""
        try:
            # 获取界面参数
            game_title = self.game_title_var.get()
            mode_text = self.mode_var.get()
            mode_map = {"环球": 0, "主线": 1, "普通远征": 2, "深渊挑战": 4, "元素试炼": 5, "寰球征途": 6}
            mode = mode_map.get(mode_text, 0)
            if mode == 1:
                print(
                    f"[主线] 启动参数：自动下一关={bool(self.mainline_auto_next_var.get())} "
                    f"秒退={bool(self.quick_exit_var.get())}"
                )
            max_battle_count = self.max_battle_count_var.get()
            battle_time = self.battle_time_var.get()
            rich_mode = self.rich_mode_var.get()
            quick_exit = self.quick_exit_var.get()
            # 队伍内等待上限：默认 60 秒；征途放宽到 3 分钟（等队友凑齐更久）
            wait_time = 60
            # 寰球征途只走组队大厅快速加入：不出票、不秒退，避免旧配置残留影响
            zhentu_gs = [
                g for g in ZHENTU_G_ORDER if self.zhentu_g_vars[g].get()
            ]
            if mode == 6:
                rich_mode = 0
                quick_exit = False
                wait_time = ZHENTU_TEAM_WAIT_SECONDS
                if not zhentu_gs:
                    messagebox.showerror("错误", "请至少勾选一个征途副本（G1–G4）")
                    return
                titles, missing = zhentu_titles_for_gs(zhentu_gs)
                if not titles:
                    messagebox.showerror(
                        "错误",
                        "已勾选档位尚无标题模板可用。\n"
                        "请确认 templates/ 下对应 zhentu-title-*.png 存在。",
                    )
                    return
                if missing:
                    print(
                        "[征途] 启动：已勾选但缺模板的档位将跳过识别: "
                        + ", ".join(g for g, _ in missing)
                    )
                print(f"[征途] 队伍等待上限 {wait_time} 秒")
            # 普通/困难远征 11-30 起取消秒退，避免 config 里 quick_exit=true 残留生效
            if mode in (2, 3):
                quick_exit = False
            # 指定好友仅环球 + 土豪出票有效
            friend_invite_enabled = bool(
                self.friend_invite_var.get() and mode == 0 and rich_mode == 0
            )
            friend_name = self.friend_name_var.get().strip()
            mutual_mode = mode == 0 and rich_mode == 3
            hitchhike_mode = mode == 0 and rich_mode == 4
            if (mutual_mode or hitchhike_mode) and not friend_name:
                messagebox.showerror("错误", "互环 / 蹭好友票必须填写对方游戏昵称")
                return
            # 互环/蹭票好友名必填，勾选框已隐藏，忽略其残留状态
            if not (mutual_mode or hitchhike_mode):
                if self.friend_invite_var.get() and not friend_name:
                    messagebox.showerror("错误", "已勾选「指定好友」，请输入好友昵称")
                    return
                if self.friend_invite_var.get() and not friend_invite_enabled:
                    messagebox.showerror(
                        "错误", "「指定好友」仅支持环球模式 + 我是土豪（出票）"
                    )
                    return

            # 获取5个优先技能（将中文名称转换为模板文件名）
            priority_skills = []
            for var in self.priority_skill_vars:
                skill_name = var.get()
                if skill_name:
                    template = self.get_skill_template_by_name(skill_name)
                    if template:
                        priority_skills.append(template)

            # 保存配置
            self.save_config()

            # 验证参数
            if not game_title:
                messagebox.showerror("错误", "请输入游戏窗口标题")
                return

            # 创建GameBot实例
            priority_derivatives = self._collect_priority_derivatives()
            exclude_ammo = self.exclude_ammo_var.get()
            self.bot = GameBot(
                game_title,
                battle_time,
                max_battle_count,
                mode,
                priority_skills,
                rich_mode,
                wait_time,
                quick_exit,
                self.background_mode_var.get(),
                self.match_log_var.get(),
                False,
                self.recruit_interval_var.get(),
                priority_derivatives,
                exclude_ammo,
                False,
                friend_invite_enabled,
                friend_name,
                zhentu_allowed_gs=zhentu_gs if mode == 6 else None,
                mainline_auto_next=(
                    bool(self.mainline_auto_next_var.get()) if mode == 1 else False
                ),
                window_channel=self.window_channel_var.get(),
            )
            self.bot.on_battle_count_changed = self._update_battle_count
            # 正确识别/点击依赖固定客户区尺寸，开始前必须先调整
            if not self.bot.resize_game_window():
                messagebox.showerror(
                    "错误",
                    "未找到游戏窗口，无法调整大小。\n请先打开游戏窗口后再点开始。",
                )
                self.bot = None
                return
            if self.match_log_var.get():
                print("[匹配日志] 已开启：模板匹配分数将记录到 bot.log")
            print(
                f"[抢队] 点间隔 {self.recruit_interval_var.get():.2f}s，"
                f"按新队伍出现统计抢中率"
            )
            if friend_invite_enabled:
                print(f"[好友] 已开启指定好友：{friend_name}（邀请冷却 60s）")
            if mutual_mode:
                print(f"[互环] 已开启：对方「{friend_name}」，默认我先拉（对局中启动则按画面房主判定）")
            if hitchhike_mode:
                print(f"[蹭票] 已开启：只等「{friend_name}」邀请，进错房离开")
            if exclude_ammo:
                print("[选技能] 已开启：排除枪械「元素弹药」")
            print(f"[技能方案] 当前使用方案{getattr(self, '_current_preset', 1)}")
            for fam, names in priority_derivatives.items():
                prefs = [n for n in names if n]
                if prefs:
                    print(f"[选技能] {fam} 偏好衍生: {', '.join(prefs)}")

            self.status_var.set("运行中...")
            self.battle_count_var.set("战斗次数: 0")
            self.start_btn.config(state=tk.DISABLED)
            self.stop_btn.config(state=tk.NORMAL)

            # 禁用所有参数控件
            self.game_title_entry.config(state=tk.DISABLED)
            self.window_channel_wechat.config(state=tk.DISABLED)
            self.window_channel_androws.config(state=tk.DISABLED)
            self.mode_combo.config(state=tk.DISABLED)
            for radio in (
                self.rich_normal_radio,
                self.rich_single_radio,
                self.rich_poor_radio,
                self.rich_mutual_radio,
                self.rich_hitchhike_radio,
            ):
                radio.config(state=tk.DISABLED)
            self.friend_invite_check.config(state=tk.DISABLED)
            self.friend_name_entry.config(state=tk.DISABLED)
            self.quick_exit_check.config(state=tk.DISABLED)
            self.mainline_auto_next_check.config(state=tk.DISABLED)
            self.background_mode_check.config(state=tk.DISABLED)
            self.match_log_check.config(state=tk.DISABLED)
            self.exclude_ammo_check.config(state=tk.DISABLED)
            self.max_battle_count_spinbox.config(state=tk.DISABLED)
            self.battle_time_spinbox.config(state=tk.DISABLED)
            self.recruit_interval_spinbox.config(state=tk.DISABLED)
            for combo in self.priority_skill_combos:
                combo.config(state=tk.DISABLED)
            for row in self.priority_deriv_combos:
                for dcombo in row:
                    dcombo.config(state=tk.DISABLED)
            for radio in self.preset_radios:
                radio.config(state=tk.DISABLED)
            self.resize_btn.config(state=tk.DISABLED)

            # 创建并启动线程
            self.bot_thread = threading.Thread(target=self.run_bot, daemon=True)
            self.bot_thread.start()

        except Exception as e:
            messagebox.showerror("错误", f"启动失败: {str(e)}")
            self.status_var.set("就绪")

    def run_bot(self):
        """运行游戏机器人主循环"""
        try:
            # main_loop 内部 while self.running 自行节流；返回即表示已停止
            if self.bot and self.bot.running:
                self.bot.main_loop()
        except Exception as e:
            print(f"运行出错: {str(e)}")
        finally:
            # 停止运行
            self.root.after(0, self.stop_bot)

    def stop_bot(self):
        """停止游戏机器人"""
        if self.bot:
            self.bot.running = False
            # 单步模式下线程可能阻塞在 step_event.wait()，唤醒它以便线程退出
            self.bot.step_event.set()
            if self.bot._recruit_new:
                self.bot._print_recruit_stats("本轮汇总")
            self.bot = None

        # 更新状态
        self.status_var.set("已停止")
        self.start_btn.config(state=tk.NORMAL)
        self.stop_btn.config(state=tk.DISABLED)

        # 启用所有参数控件
        self.game_title_entry.config(state=tk.NORMAL)
        self.window_channel_wechat.config(state=tk.NORMAL)
        self.window_channel_androws.config(state=tk.NORMAL)
        self.mode_combo.config(state=tk.NORMAL)
        for radio in (
            self.rich_normal_radio,
            self.rich_single_radio,
            self.rich_poor_radio,
            self.rich_mutual_radio,
            self.rich_hitchhike_radio,
        ):
            radio.config(state=tk.NORMAL)
        self.friend_invite_check.config(state=tk.NORMAL)
        self.friend_name_entry.config(state=tk.NORMAL)
        self.quick_exit_check.config(state=tk.NORMAL)
        self.mainline_auto_next_check.config(state=tk.NORMAL)
        self.background_mode_check.config(state=tk.NORMAL)
        self.match_log_check.config(state=tk.NORMAL)
        self.exclude_ammo_check.config(state=tk.NORMAL)
        self.max_battle_count_spinbox.config(state=tk.NORMAL)
        self.battle_time_spinbox.config(state=tk.NORMAL)
        self.recruit_interval_spinbox.config(state=tk.NORMAL)
        for combo in self.priority_skill_combos:
            combo.config(state=tk.NORMAL)
        for row in self.priority_deriv_combos:
            for dcombo in row:
                dcombo.config(state="readonly")
        for radio in self.preset_radios:
            radio.config(state=tk.NORMAL)
        self.resize_btn.config(state=tk.NORMAL)

    def resize_window(self):
        """调整游戏窗口大小"""
        try:
            # 创建临时GameBot实例来调整窗口大小
            game_title = self.game_title_var.get()
            temp_bot = GameBot(
                game_title=game_title,
                window_channel=self.window_channel_var.get(),
            )
            if temp_bot.resize_game_window():
                self.status_var.set("窗口大小已调整为542*1010")
            else:
                self.status_var.set("未找到游戏窗口，无法调整大小")
        except Exception as e:
            self.status_var.set(f"调整窗口大小失败: {e}")

    def _copy_activation_request(self):
        """复制完整激活请求（SZREQ），发给软件方签发激活码。"""
        from licensing import license_core
        req = license_core.build_request()
        self.root.clipboard_clear()
        self.root.clipboard_append(req)
        self.status_var.set("激活请求已复制（长度 %d）" % len(req))

    def _import_license(self):
        """已激活后仍可粘贴一张新的激活码，按新码的时长重新起算。"""
        from licensing import activation_ui, license_core
        if not activation_ui.show_license_import_dialog(self.root):
            return
        text = license_core.expiry_text()
        base = self.root.title().split(" — ")[0]
        self.root.title("%s — %s" % (base, text))
        self.status_var.set("已导入新激活码：%s" % text)

    def _open_refund(self):
        """激活之后做授权注销；回执关掉后退出，避免停用后还能继续用。"""
        from licensing import activation_ui
        activation_ui.show_revocation_dialog(self.root, on_disabled=self.quit_app)

    def quit_app(self):
        """退出应用程序"""
        if self.bot:
            self.bot.running = False
            self.bot.step_event.set()  # 唤醒单步阻塞，让线程尽快退出
        # 恢复标准输出
        if hasattr(self, '_stdout_redirector'):
            sys.stdout = sys.__stdout__
        self.root.quit()


if __name__ == "__main__":
    # 创建主窗口
    root = tk.Tk()

    # 设置窗口图标（可选）
    try:
        root.iconbitmap(default=None)
    except:
        pass

    # 创建GUI实例
    app = GameBotGUI(root)

    # 运行主循环
    root.mainloop()

# 使用说明:
# 1. 安装必要的依赖: pip install pyautogui opencv-python pillow pywin32
# 2. 替换脚本中的游戏窗口标题为你的游戏窗口标题
# 3. 在 templates 文件夹中添加游戏界面元素的截图作为模板
# 4. 运行脚本: python game_bot.py
# 5. 脚本会自动查找游戏窗口，开始战斗，收集奖励
#
# 注意事项:
# - 本脚本仅提供基础框架，需要根据具体游戏进行调整
# - 为了提高识别准确率，建议使用游戏窗口的原始分辨率
# - 使用时请确保游戏窗口未被遮挡
# - 可以通过添加更多的模板和状态判断来提高脚本的智能性
# - 游戏过程中尽量不要操作鼠标和键盘，以免干扰脚本运行
