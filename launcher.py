"""发布包入口：零侵入接入 game_bot.py。

与主程序之间只有三条契约（见 docs/授权与打包方案.md）：
  1. 打包入口用本文件，而不是 game_bot.py；
  2. frozen 时把工作目录切到 %APPDATA%\\jiangshikaipao，
     解决 config.json 与 screenshots 相对路径写不了；
  3. 以 templates/ 是否真实存在为判据补齐 sys._MEIPASS，保证模板加载。

开发模式（python launcher.py）不切工作目录，方便调试。
"""
from __future__ import annotations

import os
import sys

from licensing import clock, license_core, state_store

# 时间校准类失败只提示、不累计到强制退出：CMOS 没电 / 系统时间被误设的
# 付费客户应该能继续用，而不是 3 分钟后被踢出程序。
_TIME_CALIBRATION_REASONS = ("回拨", "校准", "联网")
WATCHDOG_INTERVAL_MS = 10 * 60 * 1000  # 运行中授权复查间隔
MAX_CALIBRATION_GRACE_TICKS = 1         # 时间校准类失败豁免 1 次（约 10 分钟），不能无限豁免

# OpenCV 在 Windows 上用 cv2.imread 读中文路径会静默返回 None（imread_ 用
# 窄字符 API 打不开），客户把程序装到中文目录时 115 张模板会全部加载失败。
# 发布入口统一打补丁：ASCII 路径保持原函数，非 ASCII 路径改用 np.fromfile +
# imdecode（走宽字符文件 API）。不改 game_bot.py，维持零侵入接入。
_ORIGINAL_IMREAD = None


def imread_unicode(path, *args, **kwargs):
    """兼容中文路径的图片读取，行为对齐 cv2.imread。"""
    global _ORIGINAL_IMREAD
    import cv2
    import numpy as np
    if _ORIGINAL_IMREAD is None:
        _ORIGINAL_IMREAD = cv2.imread
    # 只有路径含非 ASCII 字符才走 imdecode；ASCII 路径完全保持原语义。
    if isinstance(path, str) and path.isascii():
        return _ORIGINAL_IMREAD(path, *args, **kwargs)
    try:
        data = np.fromfile(path, dtype=np.uint8)
        if data.size == 0:
            return None
        return cv2.imdecode(data, cv2.IMREAD_COLOR if not args else args[0])
    except (OSError, ValueError, cv2.error):
        return None


def patch_cv2_imread() -> None:
    """把 cv2.imread 换成支持中文路径的版本（幂等）。"""
    global _ORIGINAL_IMREAD
    import cv2
    if cv2.imread is imread_unicode:
        return  # 已打过补丁
    if _ORIGINAL_IMREAD is None:
        _ORIGINAL_IMREAD = cv2.imread
    cv2.imread = imread_unicode


def restore_cv2_imread() -> None:
    """恢复原始 cv2.imread（供测试隔离）。"""
    global _ORIGINAL_IMREAD
    import cv2
    if _ORIGINAL_IMREAD is not None:
        cv2.imread = _ORIGINAL_IMREAD
        _ORIGINAL_IMREAD = None


def _report_startup_error(message: str, show_dialog: bool = True) -> None:
    """公钥自检/资源定位失败时给出可读提示，避免客户只看到进程闪退。"""
    try:
        base = state_store.app_dir()
        os.makedirs(base, exist_ok=True)
        with open(os.path.join(base, "startup_error.log"), "a",
                  encoding="utf-8") as fh:
            fh.write(message + "\n")
    except OSError:
        pass
    if show_dialog:
        try:
            from tkinter import messagebox
            messagebox.showerror("启动失败",
                                message + "\n请联系作者并提供 startup_error.log")
        except Exception:
            pass


def _prepare_paths() -> None:
    compiled = getattr(sys, "__compiled__", None)
    frozen = getattr(sys, "frozen", False) or compiled is not None
    if not frozen:
        return

    # 关键：所有候选路径必须在 chdir 之前用绝对路径算好，否则相对 argv[0] /
    # __file__ 会被解析到 %APPDATA% 下（第三轮工程 review H3）。
    candidates = [
        getattr(sys, "_MEIPASS", ""),
        os.path.dirname(os.path.abspath(sys.argv[0])),
        os.path.dirname(os.path.abspath(__file__)),
    ]
    # Nuitka onefile 会把 include-data-dir 解压到临时目录；它是实验性档位，
    # 这里尽力补齐常见候选，仍需干净虚拟机实测。
    for env_name in ("NUITKA_ONEFILE_TEMP", "_NUITKA_ONEFILE_TEMP"):
        value = os.environ.get(env_name)
        if value:
            candidates.append(value)

    match = next((base for base in candidates
                  if base and os.path.isdir(os.path.join(base, "templates"))), None)

    work_dir = state_store.app_dir()
    try:
        os.chdir(work_dir)
    except OSError as exc:
        message = "无法切换工作目录到 %s：%s" % (work_dir, exc)
        _report_startup_error(message)
        raise RuntimeError(message)

    if match:
        sys._MEIPASS = match
        # game_bot.py 只认 sys.frozen；Nuitka 未必设置它，这里对齐（不改主程序）。
        if compiled is not None and not getattr(sys, "frozen", False):
            sys.frozen = True
        return

    message = "模板目录未找到，候选路径：%s" % " | ".join(str(c) for c in candidates)
    _report_startup_error(message)
    raise RuntimeError(message)


def _shutdown(root, gui) -> None:
    """看门狗退出：先让 GameBotGUI 停机器人线程、恢复 stdout，再退主循环。"""
    try:
        cleanup = getattr(gui, "quit_app", None) if gui is not None else None
        if callable(cleanup):
            cleanup()
            return
    except Exception:
        pass
    try:
        root.quit()
    except Exception:
        pass


def _verify_release_secrets() -> bool:
    """启动自检：公钥自洽 + frozen 产物确实带上了状态封装密钥。

    公钥自检在第二轮 review 已补；这里补的是第六轮 M-1：若构建漏掉
    ``--hidden-import licensing.state_secret``，state_store 会静默退回
    DEV-ONLY 派生密钥，老客户 state.json 解不开 → 变成「尚未激活」，
    而激活窗口早已过期 → 无法重新激活，是最严重的覆盖安装事故。
    """
    if not license_core.public_key_is_consistent():
        _report_startup_error("内置公钥校验失败，可能被替换")
        return False
    frozen = (getattr(sys, "frozen", False) or
              getattr(sys, "__compiled__", None) is not None)
    if frozen and not state_store.state_secret_is_release():
        _report_startup_error("发布包缺少状态封装密钥模块，请联系作者重新下载安装包")
        return False
    return True


def _make_watchdog(root, gui):
    """每 10 分钟复查授权；连续 3 次**非时间校准类**失败才退出。

    时间校准类失败只豁免 1 次（避免「回拨」类 reason 被无限豁免，
    让已到期/被撤销的程序一直跑），且任何异常都不能让看门狗静默死亡。
    ``clock.start_time_refresher()`` 在启动前已同步预热并交给后台线程刷新，
    这里 ``check_license()`` 永远只做内存计算，不会卡住 Tk 主线程。
    """
    failures = {"count": 0, "grace": 0, "stopped": False}

    def _watch():
        # 停机闩：一旦触发退出，任何残留/重复的 after 回调都不得再次执行，
        # 否则会重复调用 GameBotGUI.quit_app()（重复停线程、重复恢复 stdout）。
        if failures["stopped"]:
            return
        try:
            ok, reason = license_core.check_license()
            calibration = any(key in reason
                              for key in _TIME_CALIBRATION_REASONS)
            if ok:
                failures["count"] = 0
                failures["grace"] = 0
            elif calibration and failures["grace"] < MAX_CALIBRATION_GRACE_TICKS:
                failures["grace"] += 1
                failures["count"] = 0
            else:
                failures["count"] += 1
                if failures["count"] >= 3:
                    failures["stopped"] = True
                    _shutdown(root, gui)
                    return
        except Exception as exc:
            # 只写日志、不弹窗：一次偶发异常不应让授权复查永久停摆
            _report_startup_error("授权复查异常：%r" % (exc,), show_dialog=False)
        if not failures["stopped"]:
            root.after(WATCHDOG_INTERVAL_MS, _watch)

    return _watch


def _attach_license_controls(root) -> None:
    """主界面标题上显示到期时间。退款入口在界面按钮上，不再挂菜单栏。"""
    try:
        text = license_core.expiry_text()
    except Exception:
        text = ""
    if text:
        root.title("%s — %s" % (root.title(), text))


_INSTANCE_MUTEX = None
_HEARTBEAT_MUTEX = None
_SINGLE_INSTANCE_PREFIX = "Local\\ShootAtZombies.SingleInstance"
_HEARTBEAT_MUTEX_NAME = "Local\\ShootAtZombies.LicenseHeartbeat"


def _create_named_mutex(name: str):
    """CreateMutexW；返回 (handle|None, already_exists: bool)。"""
    if sys.platform != "win32":
        return object(), False
    import ctypes
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    kernel32.CloseHandle.restype = ctypes.c_int
    kernel32.SetLastError.argtypes = [ctypes.c_uint]
    kernel32.SetLastError.restype = None
    kernel32.SetLastError(0)
    handle = kernel32.CreateMutexW(None, 0, name)
    if not handle:
        return None, False
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        return handle, True
    return handle, False


def _acquire_single_instance(name: str) -> bool:
    """渠道级命名互斥。同渠道已有实例返回 False；本进程已持有则返回 True。

    微信 / 应用宝用不同 mutex 名，允许同机双开；同渠道仍禁止，避免抢同一窗。
    """
    global _INSTANCE_MUTEX
    if _INSTANCE_MUTEX:
        return True
    handle, exists = _create_named_mutex(name)
    if handle is None:
        return True
    if exists:
        if sys.platform == "win32":
            import ctypes
            ctypes.WinDLL("kernel32").CloseHandle(handle)
        return False
    _INSTANCE_MUTEX = handle
    return True


def _try_own_heartbeat(name: str = _HEARTBEAT_MUTEX_NAME) -> bool:
    """全机只允许一个进程累加 used_seconds；第二实例跳过心跳。"""
    global _HEARTBEAT_MUTEX
    if _HEARTBEAT_MUTEX:
        return True
    handle, exists = _create_named_mutex(name)
    if handle is None:
        return True
    if exists:
        if sys.platform == "win32":
            import ctypes
            ctypes.WinDLL("kernel32").CloseHandle(handle)
        return False
    _HEARTBEAT_MUTEX = handle
    return True


def _normalize_channel(channel) -> str:
    """与 game_bot.normalize_window_channel 对齐；避免抢互斥前 import game_bot。"""
    text = str(channel or "").strip().lower()
    raw = str(channel or "").strip()
    if text in ("androws", "appbao", "yingyongbao") or raw == "应用宝":
        return "androws"
    return "wechat"


def resolve_launch_channel(config: dict | None = None) -> str:
    """启动渠道：--channel 优先，否则读 config.window_channel，默认微信。"""
    import argparse

    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--channel", default=None)
    args, _unknown = parser.parse_known_args()
    if args.channel:
        return _normalize_channel(args.channel)
    if config and config.get("window_channel"):
        return _normalize_channel(config.get("window_channel"))
    return "wechat"


def _load_launch_config() -> dict:
    """读 config.json（发布版在 %APPDATA%，开发态在 CWD）。失败返回 {}。"""
    import json
    path = os.path.join(os.getcwd(), "config.json")
    app_path = os.path.join(state_store.app_dir(), "config.json")
    for candidate in (path, app_path):
        try:
            if os.path.isfile(candidate):
                with open(candidate, "r", encoding="utf-8") as fh:
                    data = json.load(fh)
                if isinstance(data, dict):
                    return data
        except (OSError, ValueError, TypeError):
            continue
    return {}


def _channel_instance_mutex_name(channel: str) -> str:
    return "%s.%s" % (_SINGLE_INSTANCE_PREFIX, _normalize_channel(channel))


def _warn_instance_exists(channel: str) -> None:
    label = "应用宝" if _normalize_channel(channel) == "androws" else "微信"
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(
            0,
            "「%s」渠道已有助手在运行。\n"
            "同机双开请让两个实例分别选微信 / 应用宝，"
            "或用 --channel androws 启动第二份。" % label,
            "无法启动",
            0x10,
        )
    except Exception:
        pass


def main() -> int:
    # 先解析渠道再抢互斥：微信与应用宝可并存；同渠道第二份直接退出。
    channel = resolve_launch_channel(_load_launch_config())
    if not _acquire_single_instance(_channel_instance_mutex_name(channel)):
        _warn_instance_exists(channel)
        return 0
    _prepare_paths()
    # 中文安装路径兼容：必须在 import game_bot 之前打补丁，
    # 否则 game_bot 模块加载的模板会走有缺陷的 cv2.imread。
    patch_cv2_imread()
    import tkinter as tk

    root = tk.Tk()
    root.withdraw()
    owns_heartbeat = False
    try:
        if not _verify_release_secrets():
            raise RuntimeError("启动自检失败，详见 startup_error.log")
        # 后台 NTP 刷新：启动同步预热一次，之后主线程不再做网络 I/O
        clock.start_time_refresher()
        if not license_core.ensure_license(parent=root):
            return 0
        owns_heartbeat = _try_own_heartbeat()
        if owns_heartbeat:
            license_core.start_heartbeat()
        root.deiconify()
        import game_bot
        gui = game_bot.GameBotGUI(root)
        # 启动参数/配置的渠道写入 GUI，避免与互斥名不一致
        try:
            gui.window_channel_var.set(
                game_bot.normalize_window_channel(channel))
        except Exception:
            pass
        _attach_license_controls(root)

        # 运行中限时到期或撤销令生效会主动退出，不依赖用户重启，
        # 且完全不改 game_bot.py。每 10 分钟复查，连续 3 次确认到期/作废才退出。
        root.after(WATCHDOG_INTERVAL_MS, _make_watchdog(root, gui))
        root.mainloop()
    finally:
        # 先停心跳并等写线程收尾，避免退出时与状态写入竞态
        if owns_heartbeat:
            license_core.stop_heartbeat()
        clock.stop_time_refresher()
        try:
            root.destroy()
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
