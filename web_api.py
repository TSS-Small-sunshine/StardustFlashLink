# -*- coding: utf-8 -*-
"""web_api.py — HTTP 路由层（薄薄一层）。

职责范围：
    - HTTP 响应辅助（_send_json / _send_bytes / _read_json_body_safe）
    - 所有 api_* 函数（HTTP 路由处理）
    - _Handler 类（do_GET / do_POST 调度）
    - _HTML_PAGE（单页应用，全部内联 CSS/JS）

设计：
    - 不持有业务逻辑；调用 protocol / auto_update / eula 模块
    - 与 main() 解耦：main() 通过 ThreadingHTTPServer((host, port), _Handler) 注入 handler
    - 共用共享资源（STATE / cfg / logger / 常量）通过 _attach() 由 联网_service.py 注入

依赖：仅 Python 3 标准库。
"""

import errno
import io
import json
import logging
import os
import platform
import re
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import zipfile
import zlib
from datetime import datetime
from http.server import BaseHTTPRequestHandler

from version import VERSION, VERSION_FULL, CODENAME, CODENAME_CN
import eula as _eula_mod


# ============================================================
# 配置导入/导出常量
# ============================================================
CONFIG_EXPORT_SCHEMA_VERSION = 1
CONFIG_EXPORT_TOOL = "DrcomAutoLogin-Windows"
CONFIG_IMPORT_MAX_BYTES = 4 * 1024 * 1024  # 4MB 安全上限
# v2.0.14.0（P1-6）：**解压后**的体积也要限 —— 一个几百 KB 的 zip 可以解出几十 GB
# （zip 炸弹），只卡上传体积是拦不住的 ✗。
CONFIG_IMPORT_MAX_UNCOMPRESSED_BYTES = 8 * 1024 * 1024    # 全部成员解压后之和
CONFIG_IMPORT_MAX_MEMBER_BYTES = 4 * 1024 * 1024          # 单个成员上限


# ============================================================
# 运行时引用（由 联网_service.py 在 import 时注入）
# ============================================================
def _attach(*, logger, run_lock, base_dir, log_file, log_dir,
            # 字典（直接挂到本模块 globals，API 代码用原名访问）
            state, state_lock, pwd_lock,
            # v2.x 维护：config.json「读-改-写」互斥锁（不传则本模块自建一把，
            # 保证单独挂 web_api 做冒烟时也不会 AttributeError）
            config_lock=None,
            config_file, password_file, upgrade_log_file,
            default_config,
            allowed_suffixes, allowed_intervals, allowed_update_intervals,
            # 函数（直接挂到本模块 globals，API 代码用原名访问）
            load_config, save_config, save_password_to_disk,
            validate_config, snapshot_state, get_password, now_iso,
            stop_event, run_once_fn,
            # v2.1.3.0：方案专属密码（每方案一个 password.<方案名>.txt）
            profile_has_own_password=None, remove_profile_password=None,
            load_password_from_disk=None,
            # 注入到 web_api 模块命名空间，标志 / 兼容别名
            eula_api_get_changelog=None,
            # auto_update 模块的可选注入（commit 5 才存在；现 commit 4 暂不引用）
            auto_update_mod=None,
            # metrics 模块的可选注入（v2.0.8.0 连接质量面板）
            metrics_mod=None,
            # profiles 模块的可选注入（v2.0.9.0 配置方案）
            profiles_mod=None,
            # v2.1.7.0（issue #93 ④）：各日志的实际轮转上限 —— 面板文案从真实常量渲染，
            # 不再手抄一份展示串（改常量后文案自动跟着变）。None = 用本模块默认值。
            log_rotate_max_bytes=None, log_rotate_backups=None,
            upgrade_log_max_bytes=None, upgrade_log_backups=None,
            installer_log_max_bytes=None, installer_log_backups=None,
            # v2.1.9.0（issue #93 ⑦）：运行时日志级别开关（必须自动回落；由服务注入）
            set_log_level=None, get_log_level_info=None):
    """由 联网_service.py 调用，注入共享对象到本模块命名空间。

    设计要点：
        - 把所有共享名字直接绑到本模块 globals，让原 API 函数体里的 STATE / STOP_EVENT
          / BASE_DIR / UPGRADE_LOG_FILE 等**裸名引用**无须重写即可工作。
        - 与 联网_service.py 的解耦只通过 _attach() 一个入口完成。
    """
    g = globals()
    # 日志
    g["logger"] = logger
    # 字典与锁
    g["STATE"] = state
    g["STATE_LOCK"] = state_lock
    g["BACKOFF"] = state.get  # 占位，web_api 不直接读 BACKOFF
    g["RUN_LOCK"] = run_lock
    g["PWD_LOCK"] = pwd_lock
    # v2.x 维护（审计 C-06）：配置「读 → 改 → 写」整段互斥；服务层注入的是 RLock，
    # 单独挂 web_api 跑冒烟时自建一把（不影响行为）。
    g["CONFIG_LOCK"] = config_lock if config_lock is not None else threading.RLock()
    # 路径常量
    g["BASE_DIR"] = base_dir
    g["CONFIG_FILE"] = config_file
    g["PASSWORD_FILE"] = password_file
    g["LOG_FILE"] = log_file
    g["LOG_DIR"] = log_dir
    g["UPGRADE_LOG_FILE"] = upgrade_log_file
    # 字典常量
    g["DEFAULT_CONFIG"] = default_config
    g["ALLOWED_SUFFIXES"] = allowed_suffixes
    g["ALLOWED_INTERVALS"] = allowed_intervals
    g["ALLOWED_UPDATE_INTERVALS"] = allowed_update_intervals
    # 函数（保持原名以便 API 函数体无须改写）
    g["_load_config"] = load_config
    g["_save_config"] = save_config
    g["_save_password_to_disk"] = save_password_to_disk
    # v2.1.3.0：方案专属密码的读写帮手（都由 联网_service.py 注入；没注入就优雅降级）
    g["_profile_has_own_password"] = profile_has_own_password
    g["_remove_profile_password"] = remove_profile_password
    g["_load_password_from_disk"] = load_password_from_disk
    g["_validate_config"] = validate_config
    g["_snapshot_state"] = snapshot_state
    g["_get_password"] = get_password
    g["_now_iso"] = now_iso
    g["STOP_EVENT"] = stop_event
    g["run_once"] = run_once_fn
    # eula 模块的 api_get_changelog
    if eula_api_get_changelog is None:
        from eula import api_get_changelog as eula_api_get_changelog  # noqa: E402
    g["api_get_changelog"] = eula_api_get_changelog
    # auto_update 模块（v2.0.2 解耦后注入到 _auto_update_mod; 调用其函数请用 _auto_update_mod._func_name()）
    g["_auto_update_mod"] = auto_update_mod
    # metrics 模块（v2.0.8.0 连接质量面板；调用走 _metrics_mod.api_get_metrics()）
    if metrics_mod is None:
        try:
            import metrics as metrics_mod  # noqa: E402
        except ImportError:
            metrics_mod = None
    g["_metrics_mod"] = metrics_mod
    # profiles 模块（v2.0.9.0 配置方案；调用走 _profiles_mod.*）
    if profiles_mod is None:
        try:
            import profiles as profiles_mod  # noqa: E402
        except ImportError:
            profiles_mod = None
    g["_profiles_mod"] = profiles_mod
    # v2.1.7.0（issue #93 ④）：日志轮转上限（只覆盖「服务里真实的那几个常量」）
    for _name, _value in (("LOG_ROTATE_MAX_BYTES", log_rotate_max_bytes),
                          ("LOG_ROTATE_BACKUPS", log_rotate_backups),
                          ("UPGRADE_LOG_MAX_BYTES", upgrade_log_max_bytes),
                          ("UPGRADE_LOG_BACKUPS", upgrade_log_backups),
                          ("INSTALLER_LOG_MAX_BYTES", installer_log_max_bytes),
                          ("INSTALLER_LOG_BACKUPS", installer_log_backups)):
        if _value is not None:
            g[_name] = _value
    # v2.1.9.0（issue #93 ⑦）：运行时日志级别控制（服务未注入时 API 只读返回 available=false）
    g["set_log_level"] = set_log_level
    g["get_log_level_info"] = get_log_level_info


def _log(msg, *args, level=logging.INFO):
    """薄薄的 logger 包装；logger 未注入时静默。"""
    log = globals().get("logger")
    if log is None:
        return
    if level == logging.INFO:
        log.info(msg, *args)
    elif level == logging.WARNING:
        log.warning(msg, *args)
    elif level == logging.ERROR:
        log.error(msg, *args)
    elif level == logging.DEBUG:
        log.debug(msg, *args)
    else:
        log.log(level, msg, *args)


# ============================================================
# 原 Web API / _Handler（从 联网_service.py 逐字搬入）
# ============================================================
# ============================================================
# 安全响应头 + 请求体上限（v2.0.13.0 / P3-6）
# ============================================================
# Web UI 是**全内联**页面（无 CDN / 无外部字体 / 无第三方脚本），所以 CSP 可以收得很紧：
#   default-src 'none'                   默认什么都不许
#   script-src / style-src 'unsafe-inline'  页面就是内联的（唯一的放宽点）
#   img-src 'self' data:                 /branding/* 与内联小图标
#   connect-src 'self'                   fetch 只打本机
#   base-uri / form-action 'none'        禁基址注入、禁表单外发
#   frame-ancestors 'none'               禁被任何页面嵌框（配合 X-Frame-Options: DENY）
# JSON / zip 响应带这些头同样无害，所以统一加，不搞两套 ✓。
SECURITY_HEADERS = (
    ("X-Content-Type-Options", "nosniff"),
    ("X-Frame-Options", "DENY"),
    ("Referrer-Policy", "no-referrer"),
    ("Permissions-Policy", "geolocation=(), camera=(), microphone=()"),
    ("Content-Security-Policy",
     "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
     "img-src 'self' data:; connect-src 'self'; base-uri 'none'; form-action 'none'; "
     "frame-ancestors 'none'"),
)
MAX_JSON_BODY_BYTES = 1024 * 1024        # JSON 端点 1 MB 上限（zip 导入另有 CONFIG_IMPORT_MAX_BYTES）
BODY_DRAIN_MAX_BYTES = 4 * 1024 * 1024   # 拒收时最多「排空」这么多字节（见 _drain_body 的注释）
# v2.x 维护（审计 C-06）：config.json「读 → 改 → 写」互斥；服务启动时 _attach() 会
# 注入服务层那把（RLock，与 profiles 共用），这里先给一个默认值，保证单独挂 web_api
# 做冒烟 / 预览时裸名引用不会 NameError。
CONFIG_LOCK = threading.RLock()

# 配置页表单能提交的键（页面 collectConfig 的范围）。
# 审计 P1-1：保存时**只覆盖这些键**，其余键（profiles / active_profile /
# profiles_auto_switch / 升级设置…）保持原值 —— 旧实现直接 _save_config(payload)，
# 内部按 DEFAULT_CONFIG 补缺失键，于是"改个检查间隔再保存"会把方案全部清空 ✗。
_CONFIG_FORM_KEYS = (
    "host", "port", "account", "suffix",
    "auto_check_enabled", "auto_check_interval_min", "network_wait_timeout_sec",
    "network_guard_enabled", "guard_allowed_ssids", "guard_allowed_subnets",
    "ui_port",
    "auto_update_enabled", "update_check_interval_hours", "update_min_free_disk_mb",
)


def _add_security_headers(handler):
    for _name, _value in SECURITY_HEADERS:
        handler.send_header(_name, _value)


def _drain_body(handler, length, cap=BODY_DRAIN_MAX_BYTES):
    """拒收请求体前，把它先读掉（最多 cap 字节）。

    为什么必须读掉：Windows 上**带着未读数据关连接会发 RST**，那个 RST 会把刚写出去的
    响应本身一起冲掉 ✗ —— 表现就是「明明该收到 413，客户端却报连接被重置」。
    有界排空（cap）保证既不会把资源交出去，也能让 413 稳稳送达 ✓；
    超出 cap 的荒唐体积直接放弃（那已经不是正常客户端了）。
    """
    remaining = min(int(length or 0), cap)
    while remaining > 0:
        try:
            chunk = handler.rfile.read(min(65536, remaining))
        except OSError:
            return
        if not chunk:
            return
        remaining -= len(chunk)


# ============================================================
# 客户端提前断开：不是服务错误（v2.1.3.13 / 审计 P3 边角）
# ============================================================
# 真机证据（2026-11-21，logs/campus_login.log）：面板每 2 秒轮询 /api/metrics，
# 用户切走页面 / 关标签 / 浏览器提前释放连接时，写响应会抛 WinError 10053
# （WSAECONNABORTED，「你的主机中的软件中止了一个已建立的连接」）。当天出现 3 次：
#     [ERROR] GET /api/metrics 异常: [WinError 10053] ...
# 旧实现把它当服务错误记 ERROR，然后再写一次 500；第二次写同样失败
# （ConnectionAbortedError）时 traceback 会直接打到 service_stderr.log ✗。
# 这不是服务错误，也不该污染用户日志 —— 统一判定为「客户端提前断开」：
# INFO 一行 + 静默收尾（不再写 500）。
_DISCONNECT_WINERRORS = frozenset((10053, 10054, 10058, 10061))
_DISCONNECT_ERRNOS = frozenset(
    _code for _code in (
        getattr(errno, "ECONNRESET", None),
        getattr(errno, "EPIPE", None),
        getattr(errno, "ESHUTDOWN", None),
        getattr(errno, "ECONNABORTED", None),
        10053, 10054, 10058, 10061,   # 非 Windows 上手工构造 OSError(10053) 也认
    ) if isinstance(_code, int)
)


def _is_client_disconnect(exc):
    """True = 客户端提前断开（不是服务错误）：调用方应静默收尾、不要再写 500。

    判据：
      1) 标准库的断连异常类型：ConnectionAbortedError / ConnectionResetError / BrokenPipeError；
      2) 其它 OSError：winerror 是 10053 / 10054 / 10058 / 10061
         （WSAECONNABORTED / WSAECONNRESET / WSAESHUTDOWN / WSAECONNREFUSED），
         或 errno 是 ECONNRESET / EPIPE / ESHUTDOWN / ECONNABORTED。
    **不**把 TimeoutError 当断开（本机读写超时更可能是服务侧问题，仍按 ERROR 处理）。
    """
    if isinstance(exc, (ConnectionAbortedError, ConnectionResetError, BrokenPipeError)):
        return True
    if not isinstance(exc, OSError):
        return False
    winerror = getattr(exc, "winerror", None)
    if isinstance(winerror, int) and winerror in _DISCONNECT_WINERRORS:
        return True
    code = getattr(exc, "errno", None)
    return isinstance(code, int) and code in _DISCONNECT_ERRNOS


def _send_json(handler, status, payload, close=False):
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    try:
        handler.send_response(status)
        handler.send_header("Content-Type", "application/json; charset=utf-8")
        handler.send_header("Content-Length", str(len(body)))
        handler.send_header("Cache-Control", "no-store")
        if close:
            handler.send_header("Connection", "close")   # 顺带把 close_connection 置上 ✓
        _add_security_headers(handler)
        handler.end_headers()
        handler.wfile.write(body)
    except OSError as exc:
        # v2.1.3.13：成功响应的半路上客户端走了（切页面 / 关标签 / 连接重置）——
        # 不是服务错误：INFO 一行、静默收尾，别让上层再记 ERROR / 再写 500。
        if _is_client_disconnect(exc):
            _log("响应 %s 时客户端提前断开（不是服务错误，已静默收尾）", status,
                 level=logging.INFO)
            return
        raise


def _send_bytes(handler, status, content_type, body, filename=None):
    try:
        handler.send_response(status)
        handler.send_header("Content-Type", content_type)
        handler.send_header("Content-Length", str(len(body)))
        if filename:
            handler.send_header("Content-Disposition", 'attachment; filename="{}"'.format(filename))
        handler.send_header("Cache-Control", "no-store")
        _add_security_headers(handler)
        handler.end_headers()
        handler.wfile.write(body)
    except OSError as exc:
        # 同 _send_json：下载 / 导出这类成功响应写一半被断开，也只记 INFO。
        if _is_client_disconnect(exc):
            _log("响应 %s（%s）时客户端提前断开（不是服务错误，已静默收尾）",
                 status, content_type, level=logging.INFO)
            return
        raise


def _protocol():
    """拿协议模块：优先用注入的 ✓，没有就同目录直接导入 ✓ —— **绝不抛异常** ✗。"""
    mod = globals().get("_protocol_mod")
    if mod is not None:
        return mod
    try:
        import protocol as fallback       # 同目录，导入安全 ✓（单测 / 预览也用得上 ✓）
        return fallback
    except Exception:  # noqa: BLE001
        return None


def api_get_wifi():
    """GET /api/wifi — 当前 / 已保存 / 附近可见的 Wi-Fi 名（v2.1.1.0）。

    给配置页用：把当前 SSID 显示出来 ✓，并把能选的名字列出来让人**点一下就填** ✓
    （守卫白名单 / 方案匹配名，手打差一个字母就永远不命中 ✗）。
    读不到就回空列表 —— **绝不 500** ✗。
    """
    empty = {"ok": True, "current": "", "known": [], "visible": []}
    mod = _protocol()
    if mod is None:
        return {"ok": False, "error": "协议模块不可用", "current": "", "known": [], "visible": []}
    try:
        current = mod.get_current_ssid() or ""
    except Exception as exc:  # noqa: BLE001
        logger.exception("读当前 Wi-Fi 名失败: %s", exc)
        current = ""
    known, visible = [], []
    for key, func in (("known", mod.known_ssids), ("visible", mod.visible_ssids)):
        try:
            values = func() or []
        except Exception as exc:  # noqa: BLE001 —— 单项失败不影响其它两栏 ✓
            logger.exception("读 %s Wi-Fi 列表失败: %s", key, exc)
            values = []
        if key == "known":
            known = values
        else:
            visible = values
    empty.update({"current": current, "known": known, "visible": visible})
    return empty


def api_get_profiles():
    """GET /api/profiles — 配置方案列表（方案 = 位置相关字段的快照）。

    v2.1.3.0：每项多一个 `has_own_password`（该方案有没有自己的
    `password.<方案名>.txt`）—— 界面上要能一眼看出「这个方案的密码是独立的，
    还是跟别的方案共用公共 password.txt」✓。
    """
    mod = globals().get("_profiles_mod")
    if mod is None:
        return {"ok": False, "error": "方案模块未就绪", "items": []}
    try:
        data = mod.list_profiles()
    except Exception as exc:  # noqa: BLE001 —— 面板坏了不影响配置页其它部分
        logger.exception("读取配置方案失败: %s", exc)
        return {"ok": False, "error": "读取方案失败：{}".format(exc), "items": []}
    has_own = globals().get("_profile_has_own_password")
    if has_own is not None and isinstance(data, dict):
        for item in (data.get("items") or []):
            try:
                item["has_own_password"] = bool(has_own(item.get("name")))
            except Exception:       # noqa: BLE001 —— 判不出来就当没有，别把接口打崩
                item["has_own_password"] = False
    return data


def api_post_profiles_save(payload):
    """POST /api/profiles/save — {name, match_ssids?, values?}。

    不给 `values` 时 = **把当前配置存成方案**（最自然的用法：调好配置 → 存成「教室」）。
    """
    mod = globals().get("_profiles_mod")
    if mod is None:
        return 503, {"ok": False, "error": "方案模块未就绪"}
    payload = payload if isinstance(payload, dict) else {}
    values = payload.get("values")
    if not isinstance(values, dict):
        try:
            values = mod.snapshot(_load_config())
        except Exception as exc:  # noqa: BLE001
            return 400, {"ok": False, "error": "读取当前配置失败：{}".format(exc)}
    result = mod.save_profile(payload.get("name"), values, payload.get("match_ssids"))
    return (200 if result.get("ok") else 400), result


def api_post_profiles_activate(payload):
    """POST /api/profiles/activate — {name}：应用方案（先全量校验，再写盘）。"""
    mod = globals().get("_profiles_mod")
    if mod is None:
        return 503, {"ok": False, "error": "方案模块未就绪"}
    payload = payload if isinstance(payload, dict) else {}
    result = mod.activate(payload.get("name"))
    return (200 if result.get("ok") else 400), result


def api_post_profiles_delete(payload):
    """POST /api/profiles/delete — {name}：删方案（删当前方案只清标记，配置值不动）。

    维护第四轮（审计 C-26）：删方案时一并删掉它的专属密码文件 `password.<方案名>.txt` ——
    否则「删掉 → 再建同名方案」会静默继承旧密码（用户看不到这条凭据还留着）。
    返回体只**新增**字段 `password_removed`（既有字段一个没动）。
    """
    mod = globals().get("_profiles_mod")
    if mod is None:
        return 503, {"ok": False, "error": "方案模块未就绪"}
    payload = payload if isinstance(payload, dict) else {}
    name = payload.get("name")
    result = mod.remove(name)
    if not result.get("ok"):
        return 400, result
    result = dict(result)
    pwd_removed = False
    has_own = globals().get("_profile_has_own_password")
    remover = globals().get("_remove_profile_password")
    if has_own is not None and remover is not None and name:
        try:
            if has_own(name):
                pwd_removed = bool(remover(name))
                if pwd_removed:
                    # 方案已删 → active_profile 清空，当前生效密码应回落到公共 password.txt。
                    # 重读失败不算删除失败（配置已经删好了），记一条日志即可。
                    reloader = globals().get("_load_password_from_disk")
                    if reloader is not None:
                        try:
                            reloader()
                        except Exception as exc:      # noqa: BLE001
                            _log("删除方案后重载密码失败：%s", exc, level=logging.WARNING)
                    _log("已删除方案「%s」的专属密码文件", name)
        except Exception as exc:                  # noqa: BLE001 —— 清密码失败别把删除搞失败
            _log("删除方案后清理专属密码失败：%s", exc, level=logging.WARNING)
    result["password_removed"] = pwd_removed
    return 200, result


def api_post_profiles_auto(payload):
    """POST /api/profiles/auto — {enabled}：按 Wi-Fi 名自动切换方案的总开关。

    v2.1.3.13（审计 P3-11）：「读配置 → 改开关 → 写盘」整段持服务层注入的
    CONFIG_LOCK（RLock，与 profiles / 配置页保存 / 凭据保存共用同一把）——
    以前这里是唯一一个没套锁的读-改-写：与配置页保存并发时可能把对方的改动覆盖掉。
    """
    payload = payload if isinstance(payload, dict) else {}
    if not isinstance(payload.get("enabled"), bool):
        return 400, {"ok": False, "error": "enabled 必须是布尔值"}
    try:
        with CONFIG_LOCK:
            cfg = dict(_load_config() or {})
            cfg["profiles_auto_switch"] = payload["enabled"]
            errors = _validate_config(cfg)
            if errors:
                return 400, {"ok": False, "error": "；".join(errors)}
            _save_config(cfg)
    except Exception as exc:  # noqa: BLE001
        logger.exception("切换自动方案开关失败: %s", exc)
        return 500, {"ok": False, "error": "保存失败：{}".format(exc)}
    return 200, {"ok": True, "auto_switch": payload["enabled"]}


def api_post_credentials(payload):
    """POST /api/credentials — 一次保存「账号 / 运营商 / 密码」（v2.1.3.0）。

    body:
        scope:   "current"（默认）| "profile"
        name:    方案名（scope=profile 时必填）
        account: 账号（可留空 = 还没定 / 校内直连；给了就必须是纯数字）
        suffix:  运营商后缀（必须是 空 / @yd / @dx / @lt 之一）
        password: 新密码（给了就写；不传 / 空 = 不动密码）
        clear_password: true = 删掉该方案的专属密码（回落公共 password.txt，仅 profile）

    两个范围的区别（这是「多网络多账号」能用的关键）：
        - **current**：改顶层配置的账号 / 后缀（状态页那张「账户与登录密码」卡），
          密码写「当前生效的密码文件」—— 当前方案有专属文件就是它，否则公共 `password.txt` ✓；
        - **profile**：改**该方案**的账号 / 后缀（**合并**进方案 values，网关、检查间隔、
          守卫白名单一个都不动 ✓），密码写该方案专属的 `password.<方案名>.txt` ✓。
          于是「宿舍一套账号密码、教学楼另一套」切方案 = 连账号带密码一起换 ✓。
          ⚠️ 界面把账号填进状态卡（scope=current）时是改**顶层**的 —— 方案里存过的账号
          不会跟着变（方案仍然是它自己那一套 ✓），这正是「多账号」想要的行为。

    铁律不变：密码**永远不写进 config.json** ✗ —— 只落密码文件，
    所以导出配置、诊断包、`_smoke_static.py` 的隐私断言全都照常成立 ✓。
    """
    payload = payload if isinstance(payload, dict) else {}
    scope = payload.get("scope") or "current"
    if scope not in ("current", "profile"):
        return 400, {"ok": False, "error": "scope 只能是 current / profile"}
    mod = globals().get("_profiles_mod")
    name = payload.get("name") or ""
    if scope == "profile":
        if mod is None:
            return 503, {"ok": False, "error": "方案模块未就绪"}
        if not isinstance(name, str) or not name.strip():
            return 400, {"ok": False, "error": "scope=profile 时必须给方案名"}
        # 方案必须**已经存在** ✓ —— 否则「只给密码不给账号」时会给一个不存在的方案
        # 写出一个 password.<名字>.txt 野文件（还看不出错，因为登录时会静默回落公共文件 ✗）。
        key = mod.normalize_name(name)
        if not key:
            return 400, {"ok": False, "error": "方案名不合法（≤24 字符，且不含 \\ / : * ? \" < > |）"}
        try:
            _profiles_now = (_load_config() or {}).get("profiles") or {}
        except Exception:       # noqa: BLE001 —— 读不到就当没有，宁可拒了也别写野文件
            _profiles_now = {}
        if key not in _profiles_now:
            return 400, {"ok": False, "error": "没有这个方案：{}".format(key)}

    # —— 1. 账号 / 后缀：先做形状校验（数值范围交给 _validate_config / 方案校验）——
    account = payload.get("account")
    if account is not None:
        if not isinstance(account, str):
            return 400, {"ok": False, "error": "account 必须是字符串"}
        account = account.strip()
        if account and not account.isdigit():
            return 400, {"ok": False, "error": "账号只能是数字（学号 / 工号），或留空"}
    suffix = payload.get("suffix")
    if suffix is not None and suffix not in ALLOWED_SUFFIXES:
        return 400, {"ok": False, "error": "suffix 必须是 空 / @yd / @dx / @lt 之一"}

    saved_account = account if account is not None else None
    saved_suffix = suffix if suffix is not None else None

    if scope == "current":
        # 部分更新：**基于现有配置**改这两个键 ✓ ——
        # 绝不能只把 {account, suffix} 丢给 _save_config：它会用 DEFAULT_CONFIG 把
        # 其它字段补成默认值，等于把网关 / 端口 / 间隔一起重置 ✗。
        # 整段持 CONFIG_LOCK：与「配置页保存 / 方案自动切换」互斥（审计 C-06 丢更新）。
        try:
            with CONFIG_LOCK:
                cfg = dict(_load_config() or {})
                if account is not None:
                    cfg["account"] = account
                if suffix is not None:
                    cfg["suffix"] = suffix
                errors = _validate_config(cfg)
                if errors:
                    return 400, {"ok": False, "error": "；".join(errors)}
                _save_config(cfg)
        except ValueError as exc:
            return 400, {"ok": False, "error": str(exc)}
        except OSError as exc:
            _log("写 config.json 失败: %s", exc, level=logging.ERROR)
            return 500, {"ok": False, "error": "写文件失败"}
        except Exception as exc:  # noqa: BLE001
            return 500, {"ok": False, "error": "读取配置失败：{}".format(exc)}
        saved_account = cfg.get("account", "")
        saved_suffix = cfg.get("suffix", "")
    else:
        values = {}
        if account is not None:
            values["account"] = account
        if suffix is not None:
            values["suffix"] = suffix
        if values:
            result = mod.update_profile_values(name, values)
            if not result.get("ok"):
                return 400, {"ok": False, "error": result.get("error") or "保存方案失败"}
            saved_account = result["values"].get("account", "")
            saved_suffix = result["values"].get("suffix", "")
            # 改的是**当前方案** → 顺手把它重新应用一遍 ✓：否则「方案里改了账号、
            # 状态页还显示旧账号」，用户只能再点一次「应用」才发现改对了 ✗。
            # activate() 同时负责重载密码文件（方案可能刚有了自己的 password.<方案名>.txt）✓。
            try:
                cfg_now = _load_config() or {}
            except Exception:       # noqa: BLE001 —— 读不到就不重应用，别把保存搞失败
                cfg_now = {}
            if mod.normalize_name(name) == (cfg_now.get("active_profile") or ""):
                applied = mod.activate(name)
                if not applied.get("ok"):
                    _log("改完方案凭据后重新应用失败：%s", applied.get("error"),
                         level=logging.WARNING)

    # —— 2. 密码：写 / 删（都不碰 config.json）——
    pwd = payload.get("password")
    pwd_state = "unchanged"
    if isinstance(pwd, str) and pwd:
        try:
            _save_password_to_disk(pwd, profile=(name if scope == "profile" else None))
        except ValueError as exc:
            return 400, {"ok": False, "error": str(exc)}
        except OSError as exc:
            _log("写密码文件失败: %s", exc, level=logging.ERROR)
            return 500, {"ok": False, "error": "写密码文件失败"}
        pwd_state = "set"
    elif pwd is not None and not isinstance(pwd, str):
        return 400, {"ok": False, "error": "password 必须是字符串"}
    elif scope == "profile" and payload.get("clear_password"):
        remover = globals().get("_remove_profile_password")
        if remover is None or not remover(name):
            return 400, {"ok": False, "error": "该方案没有自己的密码文件（本来就共用公共密码）"}
        pwd_state = "removed"
        # 删掉的可能正是「当前生效」的那个文件（当前方案 + 无公共文件）→ 重读一次，
        # 别让服务继续拿着已删文件的旧密码去登录 ✗。
        reload_pwd = globals().get("_load_password_from_disk")
        if reload_pwd is not None:
            try:
                reload_pwd()
            except Exception as exc:  # noqa: BLE001 —— 重读失败不该让保存整体失败
                _log("删除方案密码后重载密码失败：%s", exc, level=logging.WARNING)

    _log("凭据已更新（scope=%s%s）", scope,
         "，方案「{}」".format(name) if scope == "profile" else "")
    return 200, {"ok": True, "scope": scope,
                 "name": (mod.normalize_name(name) if scope == "profile" else ""),
                 "account": "" if saved_account is None else saved_account,
                 "suffix": "" if saved_suffix is None else saved_suffix,
                 "password": pwd_state}


def api_get_status():
    return _snapshot_state()


# ============================================================
# 首次运行引导（OOBE，v2.1.4.0）
# ============================================================
def api_get_oobe():
    """GET /api/oobe — 首次打开面板时要不要走「三步上手」引导（v2.1.4.0）。

    只回答一件事：**账号 / 密码是不是还没配齐**。刻意不落任何新状态文件 ——
    配齐了它自己就「不需要」了，删掉密码 / 重装后又会「需要」，
    不存在「引导标记与真实配置不一致」这种只能靠用户手动清的坑。

    读配置 / 读密码都可能因为模块没注入或磁盘异常失败：一律按「缺」处理并记
    WARNING —— 引导只是提示，绝不能把 /api/oobe 打成 500 卡住首屏。
    """
    account = ""
    pwd_set = False
    try:
        cfg = _load_config() or {}
        account = str(cfg.get("account") or "").strip()
    except Exception as exc:  # noqa: BLE001 —— 引导页不因读配置失败而 500
        _log("读取配置失败（OOBE 按「未配置」处理）: %s", exc, level=logging.WARNING)
    try:
        pwd_set = _get_password() is not None
    except Exception as exc:  # noqa: BLE001
        _log("读取密码状态失败（OOBE 按「未配置」处理）: %s", exc, level=logging.WARNING)
    reasons = []
    if not account:
        reasons.append("account_missing")
    if not pwd_set:
        reasons.append("password_missing")
    return {
        "needed": bool(reasons),
        "reasons": reasons,
        "account_set": bool(account),
        "password_set": pwd_set,
        "steps": ["account", "verify", "done"],
    }

def api_get_metrics(days=7):
    """GET /api/metrics — 连接质量（近 N 天）：从 logs/campus_login.log 现算。

    刻意不落新状态文件：日志本来就在记录每个检查周期的走向，重启不清零、升级不丢。
    面板属于「锦上添花」—— 日志被删、模块没注入、统计炸了，都只回一份空指标，
    绝不把状态页打成 500。
    """
    mod = globals().get("_metrics_mod")
    if mod is None:
        return {"ok": False, "error": "统计模块未就绪", "checks": 0, "series": []}
    try:
        data = mod.api_get_metrics(days=days)
    except Exception as exc:  # noqa: BLE001 —— 面板崩了不该影响状态页
        logger.exception("连接质量统计失败: %s", exc)
        return {"ok": False, "error": "统计失败：{}".format(exc), "checks": 0, "series": []}
    data["ok"] = True
    return data


def api_get_config():
    cfg = _load_config()
    cfg = {k: cfg[k] for k in DEFAULT_CONFIG if k in cfg}
    # ⚠️ 不要在这里套 `with PWD_LOCK:` —— _get_password() 内部已经加锁了。
    # PWD_LOCK 是不可重入的 threading.Lock，同一线程二次获取 = 永久死锁：
    #   GET /api/config 会挂住不返回（配置页字段全空、徽标「状态未知」、保存请求也一起卡住），
    #   而且周期性自检线程同样卡在 _get_password() 上 → 自动登录停摆。
    # v1.x 单文件版这里是直接读 _PWD_VALUE；模块化拆分后成了回归，v2.0.4.1 修。
    pwd_set = _get_password() is not None
    return {
        **cfg,
        "password_status": "set" if pwd_set else "missing",
    }


def api_post_config(payload):
    """配置页保存 = **部分更新**：只合并表单键，其它键原样保留（审计 P1-1）。"""
    try:
        cfg_in = _read_json_body_safe(payload)
    except ValueError as exc:
        return 400, {"ok": False, "error": str(exc)}
    if not isinstance(cfg_in, dict):
        return 400, {"ok": False, "error": "请求体必须是 JSON 对象"}
    if not cfg_in:
        # 审计 P2-2：空 body 以前会被当成"保存默认配置"，把 host / account 清空 ✗
        return 400, {"ok": False, "error": "请求体不能为空（没有要更新的字段）"}
    try:
        with CONFIG_LOCK:
            cur = dict(_load_config() or {})
            changed = 0
            for key in _CONFIG_FORM_KEYS:
                if key in cfg_in:
                    cur[key] = cfg_in[key]
                    changed += 1
            if changed == 0:
                return 400, {"ok": False, "error": "请求体里没有任何可保存的配置字段"}
            _save_config(cur)
    except ValueError as exc:
        return 400, {"ok": False, "error": str(exc)}
    except OSError as exc:
        _log("写 config.json 失败: %s", exc, level=logging.ERROR)
        return 500, {"ok": False, "error": "写配置文件失败（文件可能被其它程序占用，请稍后重试）"}
    _log("配置已更新")
    return 200, {"ok": True}


def _read_json_body_safe(payload):
    """payload 已是 dict（do_POST 已解析）。重复保险：再校验一次。"""
    if not isinstance(payload, dict):
        raise ValueError("请求体必须是 JSON 对象")
    return payload


def api_post_password(payload):
    if not isinstance(payload, dict):
        return 400, {"ok": False, "error": "请求体必须是 JSON 对象"}
    pwd = payload.get("password")
    if not isinstance(pwd, str) or len(pwd) < 1:
        return 400, {"ok": False, "error": "password 必须是非空字符串"}
    try:
        _save_password_to_disk(pwd)
    except (OSError, ValueError) as exc:
        logger.error("写 password.txt 失败: %s", exc)
        return 500, {"ok": False, "error": "写文件失败"}
    logger.info("密码已更新")
    return 200, {"ok": True}


# 审计 P3-9：连点「立即登录」的 TOCTOU 闸门。STATE["login_in_progress"] 是
# protocol.run_once **抢到 RUN_LOCK 之后**才置位的；两个 HTTP 请求同时到达时会
# 一起读到 False → 两个线程都起、两个响应都是 triggered:true。后一个线程其实
# 在抢锁时空转返回（不会重复登录），但前端不知道，会干等 120 秒超时 ✗。
# 现在在 STATE_LOCK 下先占位：第二个请求立刻拿到 already_in_progress；
# run_once 返回（包括抢不到锁空转）时在 finally 里释放。只增字段、不改字段名（I5）。
_login_submit_pending = False


def api_post_login():
    """异步触发 run_once('manual')；同一时刻只接受一个手动触发（审计 P3-9）。"""
    global _login_submit_pending
    with STATE_LOCK:
        if STATE["login_in_progress"] or _login_submit_pending:
            return 200, {"triggered": False, "reason": "already_in_progress"}
        _login_submit_pending = True

    def _runner():
        global _login_submit_pending
        try:
            run_once("manual")
        finally:
            # 周期自检抢着跑 / run_once 空转返回时，它自己不会清这个占位
            with STATE_LOCK:
                _login_submit_pending = False

    try:
        threading.Thread(target=_runner, daemon=True).start()
    except Exception:  # noqa: BLE001 —— 线程起不来必须把闸门放掉，否则永远 already_in_progress
        with STATE_LOCK:
            _login_submit_pending = False
        raise
    return 200, {"triggered": True}


# —— 日志等级正则：从行内提取 [LEVEL] 前缀（用于按等级过滤 / 配色） ——
_LOG_LEVEL_RE = re.compile(r"\[(DEBUG|INFO|WARNING|ERROR|CRITICAL)\]")
_VALID_LOG_LEVELS = ("debug", "info", "warning", "error", "critical")
# 审计 P3-2：单次日志读取的字节上限 —— 一次轮询最多读 4MB。旧实现从 offset
# 一路 read() 到文件末尾，20MB 日志会被整份读进内存、再 split 成行 ✗。
LOG_TAIL_MAX_BYTES = 4 * 1024 * 1024


def _parse_log_level(line):
    """从日志行提取等级；不识别返回 None。"""
    if not isinstance(line, str):
        return None
    m = _LOG_LEVEL_RE.search(line)
    return m.group(1).lower() if m else None


def api_get_log_tail(offset, max_lines, level=None, name=None):
    """返回日志尾部。

    level: None/空 = 不过滤；否则必须是 debug/info/warning/error/critical 之一。
    name:  v2.1.7.0（issue #93 ①）要看的日志名（_log_paths() 白名单）；空 = 业务日志（旧行为）。
    返回 {"lines": [...], "next_offset": int, "total_size": int, "level_filter": str|None,
          "name": str, "error"?: str}；非法 level / 未知日志名通过 raise ValueError 让上层返 400。
    """
    offset = max(0, int(offset or 0))
    max_lines = max(1, min(int(max_lines or 200), 5000))
    level_filter = None
    if level is not None:
        level_str = str(level).strip().lower()
        if level_str:
            if level_str not in _VALID_LOG_LEVELS:
                raise ValueError("level 必须是 {} 之一".format("/".join(_VALID_LOG_LEVELS)))
            level_filter = level_str
    log_name, log_path = _resolve_log_path(name)
    if not log_path or not os.path.isfile(log_path):
        return {"lines": [], "next_offset": 0, "total_size": 0, "level_filter": level_filter,
                "name": log_name}
    total = os.path.getsize(log_path)
    if offset > total:
        # 审计 P3-2：offset 比文件还大 = 日志轮转了（旧文件被截断 / 换成了新文件）。
        # 旧实现返回 next_offset = total，新文件开头的内容就会被永久跳过，
        # 用户得手动点「刷新」才看得到 ✗。视为轮转 → 回 0，下一轮轮询从头补 ✓。
        return {"lines": [], "next_offset": 0, "total_size": total, "level_filter": level_filter,
                "name": log_name}
    if offset == total:
        return {"lines": [], "next_offset": total, "total_size": total, "level_filter": level_filter,
                "name": log_name}
    read_len = min(total - offset, LOG_TAIL_MAX_BYTES)
    try:
        with open(log_path, "rb") as f:
            f.seek(offset)
            data = f.read(read_len)
    except OSError as exc:
        return {"lines": [], "next_offset": offset, "total_size": total, "error": str(exc),
                "level_filter": level_filter, "name": log_name}
    # 被字节上限截断时，截断点大概率落在半行 / 半个 UTF-8 字符上：
    # 退回到最后一个换行符，让下一轮从整行边界继续，前端不会拼出半截行 ✓
    if offset + len(data) < total:
        _nl = data.rfind(b"\n")
        if _nl >= 0:
            data = data[: _nl + 1]
    # 拆分行为保留最后 max_lines 行
    try:
        text = data.decode("utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        text = data.decode("latin-1", errors="replace")
    lines = text.splitlines()
    if level_filter:
        lines = [ln for ln in lines if _parse_log_level(ln) == level_filter]
    if len(lines) > max_lines:
        lines = lines[-max_lines:]
    # 本次真正消费到的字节位置（未被字节上限截断时恰好等于 total）。
    # 不能在被截断时直接跳到 total，否则中间内容会被整段跳过 ✗
    next_offset = offset + len(data)
    return {"lines": lines, "next_offset": next_offset, "total_size": total,
            "level_filter": level_filter, "name": log_name}


def api_get_log_file_path():
    return {"path": LOG_FILE}


def api_get_log_download(name=None):
    """下载完整日志（v2.1.7.0 / issue #93 ① 支持按 name 选文件；空 = 业务日志，旧行为）。"""
    log_name, log_path = _resolve_log_path(name)
    if not log_path or not os.path.isfile(log_path):
        return None, b""
    try:
        with open(log_path, "rb") as f:
            data = f.read()
    except OSError:
        return None, b""
    stem = log_name if log_name.endswith(".log") else log_name + ".log"
    stem = re.sub(r"[^0-9A-Za-z._-]", "_", stem)[:60]
    return "{}_{}.log".format(stem[: -len(".log")] or "log",
                              datetime.now().strftime("%Y%m%d_%H%M%S")), data


# ============================================================
# 运行时日志级别（v2.1.9.0 / issue #93 ⑦）
#   DEBUG 只用于排障、**必须自动回落**（由服务端 Timer 保证）；面板只负责显示剩余时间。
#   接口只增不改：GET /api/log_level（读）+ POST /api/log_level（写）。
# ============================================================
def api_get_log_level():
    """GET /api/log_level — 当前级别 + 自动回落剩余秒数。"""
    fn = globals().get("get_log_level_info")
    if not callable(fn):
        return 200, {"ok": True, "available": False, "level": "info", "base_level": "info",
                     "remaining_sec": 0, "auto_revert_sec": 0, "expires_at": None,
                     "error": "日志级别控制未就绪"}
    try:
        info = fn() or {}
    except Exception as exc:  # noqa: BLE001 —— 读级别失败不该影响日志页
        return 500, {"ok": False, "error": "读取日志级别失败：{}".format(exc)}
    body = {"ok": True, "available": True}
    body.update(info)
    return 200, body


def api_post_log_level(payload):
    """POST /api/log_level {"level": "debug"} — 切运行时级别（服务端保证到点自动回落）。"""
    fn = globals().get("set_log_level")
    if not callable(fn):
        return 503, {"ok": False, "error": "日志级别控制未就绪（服务端未注入）"}
    data = payload if isinstance(payload, dict) else {}
    level = data.get("level")
    if not isinstance(level, str) or not level.strip():
        return 400, {"ok": False, "error": "level 必须是字符串（如 debug / info）"}
    try:
        info = fn(level, data.get("duration_sec"))
    except ValueError as exc:
        return 400, {"ok": False, "error": str(exc)}
    except Exception as exc:  # noqa: BLE001
        return 500, {"ok": False, "error": "设置日志级别失败：{}".format(exc)}
    body = {"ok": True, "available": True}
    body.update(info or {})
    return 200, body


# ============================================================
# 安装方式识别（v2.1.2.0）—— 「卸载服务」得说对话
#
# 以前点「卸载服务」永远只弹一句写死的话：「请以管理员身份运行程序目录下的
# uninstall.bat」。可安装包装的用户**没有**那个 bat（Inno 生成的卸载器是
# unins000.exe，正路是「设置 → 应用」）；源码跑的用户又没有安装器卸载项。
# 一句话两边都不对，用户只能自己猜。这里按证据判三种情形，提示分别给。
#
# 判据只用「不会误判」的事实（命中即定）：
#   1) 程序目录里有 Inno 卸载器 unins*.exe        → installer（安装包）
#   2) 注册表有本产品卸载项（AppId 是不变量 I1）  → installer
#   3) 目录里带 .git / packaging/setup.iss        → source（源码或绿色部署）
#   4) 都不是                                     → unknown（两种提示都给）
# ============================================================
INNO_UNINSTALL_APPID = "{A8F2E3D1-7C4B-4F89-9D5E-1A2B3C4D5E6F}"  # 与 packaging/setup.iss 一致（不变量 I1）
_UNINSTALL_REG_KEYS = (
    "SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\" + INNO_UNINSTALL_APPID + "_is1",
    "SOFTWARE\\WOW6432Node\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\" + INNO_UNINSTALL_APPID + "_is1",
)
_SERVICE_REG_KEY = "SYSTEM\\CurrentControlSet\\Services\\DrcomAutoLogin"


class _OsProbe:
    """真机探测实现（测试注入替身，见 `_detect_install_mode` 的 `probe` 参数）。"""

    @staticmethod
    def isfile(path):
        return os.path.isfile(path)

    @staticmethod
    def isdir(path):
        return os.path.isdir(path)

    @staticmethod
    def find_uninstaller(app_dir):
        """程序目录里的 Inno 卸载器（unins000.exe / unins001.exe …）→ 文件名或 None。"""
        try:
            names = os.listdir(app_dir)
        except OSError:
            return None
        for name in sorted(names):
            low = name.lower()
            if low.startswith("unins") and low.endswith(".exe"):
                return name
        return None

    @staticmethod
    def reg_exists(subkey):
        """HKLM 下某子键是否存在；非 Windows / 无权限 / 被拒一律 False（绝不抛）。"""
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, subkey):
                return True
        except Exception:  # noqa: BLE001  OSError / ImportError / PermissionError
            return False


def _detect_install_mode(app_dir, probe=None):
    """判断**当前这份代码**是怎么装的，并给出对应的卸载指引。

    优先级（越靠前证据越硬，且都是「这份目录」自己的证据）：
      1) 程序目录里有 Inno 卸载器 unins*.exe        → installer（这份目录就是安装目录本体）
      2) 目录里带 .git / packaging/setup.iss        → source（源码 / 绿色部署跑起来的）
      3) 注册表有本产品的卸载项（AppId 是不变量 I1）→ installer（目录被改名 / 卸载器被删）
      4) 都不是                                     → unknown（两种途径都提示）

    第 2 条**必须优先于**第 3 条 —— 真机实测（v2.1.2.0 开发机上）就撞到这个组合：
    本机装过安装包（注册表有卸载项），但当前跑的是源码工作区。若按注册表判成
    「安装包安装」，用户会被引到「设置 → 应用」去卸载**根本没在跑的那一份** ✗。
    现在这种情况判 source，并附一句「本机另有安装包安装的副本」，两条路都说清楚。

    返回 dict：mode（installer / source / unknown）、evidence（判据，给人看）、
    uninstall_hint（前端直接显示，不再写死）。
    """
    probe = probe or _OsProbe()
    evidence = []

    uninstaller = probe.find_uninstaller(app_dir)
    if uninstaller:
        evidence.append("程序目录里有安装器卸载器 {}".format(uninstaller))

    git_dir = os.path.join(app_dir, ".git")
    source_like = bool(
        probe.isdir(git_dir) or probe.isfile(git_dir)
        or probe.isfile(os.path.join(app_dir, "packaging", "setup.iss")))
    if source_like:
        evidence.append("程序目录里带着 .git / packaging/setup.iss（源码树特征）")

    reg_hit = next((k for k in _UNINSTALL_REG_KEYS if probe.reg_exists(k)), None)
    if reg_hit:
        evidence.append("注册表里有本产品的卸载项（{}）—— 本机装过安装包".format(
            "WOW6432Node" if "WOW6432Node" in reg_hit else "64 位视图"))

    if uninstaller:
        mode = "installer"
    elif source_like:
        mode = "source"
    elif reg_hit:
        mode = "installer"
    else:
        mode = "unknown"

    if mode == "installer":
        target = os.path.join(app_dir, uninstaller) if uninstaller else "安装目录里的卸载程序"
        hint = ("本机是安装包安装的（{}）。请到「设置 → 应用 → 已安装的应用」里卸载「星尘闪连」，"
                "或直接双击 {}。".format(uninstaller or "注册表里有卸载项", target))
    elif mode == "source":
        hint = ("当前跑的是源码 / 绿色部署（这份目录里没找到安装器卸载器）。请以管理员身份运行 {}"
                "—— 它会停止并移除 Windows 服务；只是试跑的话，停掉进程、删掉程序目录即可。".format(
                    os.path.join(app_dir, "uninstall.bat")))
        if reg_hit:
            hint += " 另外：本机还检测到安装包安装的副本（注册表里有卸载项），要卸载那一份请到「设置 → 应用」。"
    else:
        hint = ("没认出安装方式：若是用安装包装的，请到「设置 → 应用」里卸载；"
                "若是源码 / 解压部署，请以管理员身份运行程序目录下的 uninstall.bat。")

    service_installed = probe.reg_exists(_SERVICE_REG_KEY)
    if not service_installed:
        hint += " 另外：当前没检测到 Windows 服务（可能不是以服务方式运行）。"

    return {
        "mode": mode,
        "app_dir": app_dir,
        "uninstaller": uninstaller,
        "service_installed": service_installed,
        "evidence": evidence,
        "uninstall_hint": hint,
    }


def api_get_about():
    s = _snapshot_state()
    try:
        install = _detect_install_mode(BASE_DIR)
    except Exception as exc:  # noqa: BLE001  识别失败不该把「关于」页打成 500
        logger.warning("安装方式识别失败: %s", exc)
        install = {"mode": "unknown", "app_dir": BASE_DIR, "uninstaller": None,
                   "service_installed": False, "evidence": [],
                   "uninstall_hint": "安装方式识别失败，请按程序目录下的 uninstall.bat 卸载。"}
    return {
        "version": VERSION,
        "version_full": VERSION_FULL,
        "codename": CODENAME,
        "codename_cn": CODENAME_CN,
        "service_started_at": s.get("service_started_at"),
        "service_uptime_sec": s.get("service_uptime_sec"),
        "data_dir": BASE_DIR,
        "log_file": LOG_FILE,
        "config_file": CONFIG_FILE,
        "password_file": PASSWORD_FILE,
        "log_dir": str(LOG_DIR),
        "install": install,
    }


def api_get_changelog():
    """CHANGELOG IO 已迁移到 eula.py（v2.0.2 解耦）。
    
    此函数由 _Handler.do_GET 调用，保留为薄壳以减少 do_GET 路由改动。
    commit 4 抽出 web_api.py 时将整体迁移。
    """
    return _eula_mod.api_get_changelog()


# ============================================================
# 「重启服务」（P0-7 / v2.1.3.10 重写：服务不能自己停自己，也不能「静默没执行」）
#
# 两轮真机根因（2026-11-20）：
#   ① 旧实现让服务**同步**跑 `nssm restart DrcomAutoLogin`：nssm restart 的 stop 半程
#      会让 NSSM 结束当前 Python 进程（以及它拉起的 nssm.exe 子进程），start 半程永远跑不到。
#      真机日志：`nssm restart 返回码 3221225786（STATUS_CONTROL_C_EXIT），退回 os._exit(0)`
#      → 服务永久 STOPPED（AppExit=Ignore，NSSM 不会自己拉起）✗。
#   ② v2.1.3.9 改成「任务计划程序的一次性任务」但把 .cmd 放在**安装目录\logs**（路径含空格）：
#      任务**创建成功、/run 成功、脚本却根本没执行** —— A/B 实测同样脚本放 C:\Windows\Temp
#      1 秒就跑完、放 "D:\Program Files\..." 6 秒后毫无输出。于是本进程退出、服务留下
#      「NSSM wrapper RUNNING 但里面的 Python 没了」的假运行状态 ✗。
#
# v2.1.3.10 的修法（三条一起）：
#   a) 执行器放到**不含空格**的临时目录（优先 %SystemRoot%\Temp，其次无空格的 %TEMP%）；
#   b) **本进程不再主动退出**：由任务里的 sc stop 停它（SIGINT → 正常收尾）。这样即使任务
#      没执行，服务也**保持原样**（fail-safe），不会出现「按钮一按服务没了」；
#   c) 执行器里 stop 要**等真的 STOPPED** 再 start，start 有界重试；都不行就按 PID 杀掉本服务的
#      nssm 进程再起一次；全过程写 `logs\restart_service.log` 方便排障。
# ============================================================
RESTART_TASK_NAME = "DrcomAutoLogin-Restart"
RESTART_SERVICE_NAME = "DrcomAutoLogin"
RESTART_SCRIPT_NAME = "drcom_restart_service.cmd"
#: 给启动钩子的标记：这次重启是用户主动点的 → 新进程启动时要把托盘拉回本会话 ✓
RESTART_TRAY_MARKER_NAME = ".tray_relaunch_requested"
_SYSTEM32 = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32")
SC_EXE = os.path.join(_SYSTEM32, "sc.exe")
SCHTASKS_EXE = os.path.join(_SYSTEM32, "schtasks.exe")
#: 一次性任务里「等一拍」的秒数（ping 当 sleep；旧进程退出 + SCM 收尾都要时间 ✓）
RESTART_WAIT_TICKS = 8
#: 调度后多久本进程还活着 → 认为任务没执行（只记日志，绝不杀自己 ✗）
RESTART_WATCHDOG_SECS = 25


class _ServiceCtlProbe:
    """服务控制探针：只读查询 + 调度一次性任务（测试用替身注入，见 _restart_service_soon ✓）。"""

    @staticmethod
    def query_state(sc_exe=SC_EXE, service_name=RESTART_SERVICE_NAME):
        """`sc query` 的 STATE 关键词（RUNNING / STOPPED / START_PENDING …）；查不到返回 None。

        只读、**不需要管理员** ✓（服务本体是 LocalSystem，但查询谁都能做）。
        """
        try:
            proc = subprocess.run([sc_exe, "query", service_name],
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  timeout=10, check=False)
        except (OSError, subprocess.SubprocessError):
            return None
        text = (proc.stdout or b"").decode("mbcs", "replace")
        match = re.search(r"STATE\s*:\s*\d+\s+([A-Z_]+)", text)
        return match.group(1) if match else None

    @staticmethod
    def schedule(task_name, script_path, schtasks_exe=SCHTASKS_EXE):
        """建一次性任务并立刻 /run；返回 (是否成功, 说明) ✓。

        `/run` 失败时必须**先删任务**再报错 —— `/sc once /st 00:00` 会留在计划程序里，
        否则次日 00:00 会莫名其妙把服务再重启一次（与审计 E1 同一类坑 ✗）。
        """
        try:
            create = subprocess.run(
                [schtasks_exe, "/create", "/tn", task_name, "/tr", script_path,
                 "/sc", "once", "/st", "00:00", "/ru", "SYSTEM", "/rl", "HIGHEST", "/f"],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=20, check=False)
        except (OSError, subprocess.SubprocessError) as exc:
            return False, "schtasks /create 失败: {}".format(exc)
        if create.returncode != 0:
            return False, "schtasks /create 返回 {}".format(create.returncode)
        try:
            run = subprocess.run([schtasks_exe, "/run", "/tn", task_name],
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                 timeout=20, check=False)
        except (OSError, subprocess.SubprocessError) as exc:
            run = None
            detail = "schtasks /run 失败: {}".format(exc)
        if run is not None and run.returncode == 0:
            return True, "restart-task"
        if run is not None:
            detail = "schtasks /run 返回 {}".format(run.returncode)
        subprocess.run([schtasks_exe, "/delete", "/tn", task_name, "/f"],
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       timeout=20, check=False)
        return False, detail


def _restart_script_dir_candidates():
    r"""执行器候选目录：**必须不含空格**（含空格的任务计划程序 /tr 会「成功但不执行」✗）。

    真机 A/B（2026-11-20）：同一份 .cmd 放 `C:\Windows\Temp` → 1 秒内跑完；
    放 `D:\Program Files\DrcomAutoLogin\logs` → `schtasks /create` 与 `/run` 都返回成功，
    但脚本**根本没被执行**（等 6 秒也没有任何输出）。原因：任务计划程序执行 .cmd 时会用
    `cmd /c <路径>` 之类包装，含空格的 /tr 被拆开就找不到文件 —— 却不会报错 ✗。
    """
    candidates = []
    root = os.environ.get("SystemRoot", r"C:\Windows")
    if root:
        candidates.append(os.path.join(root, "Temp"))
    try:
        tmp = tempfile.gettempdir()
    except Exception:  # noqa: BLE001  —— 拿不到就只看下一个候选
        tmp = ""
    if tmp and tmp not in candidates:
        candidates.append(tmp)
    # 空格会被任务计划程序拆开；& | < > ^ % ! 会被 cmd 解释 —— 都不行 ✓
    return [directory for directory in candidates
            if directory and not re.search(r"[\s&|<>^%!]", directory)]


def _restart_service_script(svc_name=RESTART_SERVICE_NAME, sc_exe=SC_EXE,
                            schtasks_exe=SCHTASKS_EXE, task_name=RESTART_TASK_NAME,
                            wait_ticks=RESTART_WAIT_TICKS, log_path=""):
    """**纯函数**：生成「重启服务」执行器 .cmd（CRLF）✓。

    顺序：等旧进程 → `sc stop` 并**等真的 STOPPED** → `sc start`（有界重试）→
    兜底按 PID 杀掉本服务的 nssm 再起一次 → 写日志、删任务、删自己 ✓。
    `sc start` 必须等 stop 真正收尾（STOP_PENDING 时 start 一定失败，重试即可）。
    """
    wait = 'ping -n {} 127.0.0.1 >nul 2>&1'.format(int(wait_ticks) + 1)
    quick = 'ping -n 4 127.0.0.1 >nul 2>&1'
    lines = [
        "@echo off",
        "rem === 星尘闪连「重启服务」执行器（由 web_api.py 生成；跑完自删）===",
        "rem 由任务计划程序以 SYSTEM 拉起：不在 NSSM 的 Job Object 里，服务停自己不会连带杀掉它。",
        "rem v2.1.3.10：脚本必须放在**不含空格**的临时目录 —— 含空格的 /tr 会「成功但不执行」✗。",
        "setlocal",
        'set "SVC=' + svc_name + '"',
        'set "RLOG=' + log_path + '"',
        "rem ---- 1) 等旧进程自己退出（ping 当 sleep；SYSTEM 会话里没有可用的 timeout） ----",
        wait,
        "call :wlog start",
        "rem ---- 2) 停服务，并等它真的停（STOP_PENDING 时不能急着 start） ----",
        '"' + sc_exe + '" stop %SVC% >nul 2>&1',
        "set /a _stop=0",
        ":stop_wait",
        quick,
        '"' + sc_exe + '" query %SVC% | find /i "STOPPED" >nul 2>&1',
        "if not errorlevel 1 goto start_phase",
        "set /a _stop+=1",
        "if %_stop% lss 8 goto stop_wait",
        "call :wlog stop-timeout",
        ":start_phase",
        "rem ---- 3) 起服务（有界重试：停还在收尾时 start 会失败，几秒后重试即可） ----",
        "set /a _try=0",
        ":start_try",
        "set /a _try+=1",
        '"' + sc_exe + '" query %SVC% | find /i "RUNNING" >nul 2>&1',
        "if not errorlevel 1 goto done_ok",
        '"' + sc_exe + '" start %SVC% >nul 2>&1',
        quick,
        "if %_try% lss 6 goto start_try",
        "rem ---- 4) 兜底：还是没起来 -> 按 PID 杀掉本服务的 nssm（不动别的服务）再起一次 ----",
        "call :wlog kill-fallback",
        "for /f \"tokens=3\" %%p in ('sc.exe queryex %SVC% ^| find /i \"PID\"') do taskkill /f /pid %%p >nul 2>&1",
        quick,
        '"' + sc_exe + '" start %SVC% >nul 2>&1',
        wait,
        '"' + sc_exe + '" query %SVC% | find /i "RUNNING" >nul 2>&1',
        "if errorlevel 1 (call :wlog FATAL-not-running) else (call :wlog OK-after-fallback)",
        "goto cleanup",
        ":done_ok",
        "call :wlog OK",
        ":cleanup",
        "rem ---- 5) 收尾：删任务、删自己（删不掉不打扰用户；下次 /create /f 会覆盖 ✓） ----",
        '"' + schtasks_exe + '" /delete /tn "' + task_name + '" /f >nul 2>&1',
        'del /f /q "%~f0" >nul 2>&1',
        "exit /b 0",
        ":wlog",
        'if defined RLOG >>"%RLOG%" echo [%DATE% %TIME%] restart=%~1',
        "exit /b 0",
    ]
    return "\r\n".join(lines) + "\r\n"


def _write_restart_script(path, script):
    """落盘执行器（与自动升级执行器同一套编码策略）✓。

    .cmd 由任务计划程序以 SYSTEM 拉起，cmd.exe 按**系统 ANSI 代码页**解析 ——
    非 ASCII 安装目录下若按 UTF-8 写，`if exist` / 中文判断会全判错 ✗。
    优先 mbcs；系统代码页表示不了中文时退回 UTF-8 + 首行 chcp 65001 ✓。
    """
    try:
        with open(path, "w", encoding="mbcs", newline="") as handle:
            handle.write(script)
    except (LookupError, UnicodeEncodeError):
        with open(path, "w", encoding="utf-8", newline="") as handle:
            handle.write("@chcp 65001 >nul\r\n" + script)


def cleanup_restart_task():
    """清掉上一次「重启服务」遗留的一次性任务（**每次服务启动时调一次** ✓）。

    为什么会有遗留：执行器在任务**还在运行**时调 `schtasks /delete`，任务计划程序可能拒绝；
    遗留任务的 /sc once /st 00:00「下次运行时间」是 N/A，**不会自己再跑**（无害），
    但会出现在任务计划程序里 —— 启动时顺手删掉，别让用户看到来路不明的任务 ✓。
    失败不抛、不打扰用户（删除本来就需要管理员；服务跑在 SYSTEM 下没问题）。
    """
    try:
        subprocess.run([SCHTASKS_EXE, "/delete", "/tn", RESTART_TASK_NAME, "/f"],
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       timeout=10, check=False)
    except (OSError, subprocess.SubprocessError):
        pass


def _restart_service_watchdog():
    """调度后 25 秒本进程还活着 → 一次性任务很可能没执行（例如被安全策略禁用）。

    只记日志，**绝不接管去杀自己** —— 旧实现的 os._exit 正是「服务永久停死」的根因 ✗。
    """
    time.sleep(RESTART_WATCHDOG_SECS)
    log = globals().get("logger") or logging.getLogger(__name__)
    log.warning("重启服务：%d 秒后本进程仍在运行 —— 一次性任务可能没有执行"
                "（请检查任务计划程序）；服务未受影响，可手动重启",
                int(RESTART_WATCHDOG_SECS))


def _restart_service_soon(probe=None, watchdog=None):
    """调度一次「重启服务」；成功返回 None，失败返回**可读原因**（绝不静默 ✗）。

    关键设计（v2.1.3.10）：
      - 只在「服务确实是 RUNNING」时才调度；查不到 / 非 RUNNING 一律返回可读原因；
      - 执行器写到**不含空格**的临时目录（含空格的 /tr 会「成功但不执行」✗）；
      - **本进程不主动退出**：由执行器的 `sc stop` 停掉（SIGINT → 正常收尾）。
        这样即使任务没执行，服务保持原样（fail-safe），不会「按钮一按服务没了」✗。
    """
    probe = probe or _ServiceCtlProbe()
    state = probe.query_state()
    if state is None:
        return ("查不到系统服务 {} 的状态 —— 本程序可能不是以服务方式安装的，无法自动重启；"
                "请手动关闭并重新打开程序").format(RESTART_SERVICE_NAME)
    if state != "RUNNING":
        return ("系统服务 {} 当前是 {}（不是运行中）—— 请先在「服务」里手动启动它，再点重启"
                ).format(RESTART_SERVICE_NAME, state)
    log_path = os.path.join(LOG_DIR, "restart_service.log") if "LOG_DIR" in globals() else ""
    script_text = _restart_service_script(log_path=log_path)
    script_path = ""
    last_error = None
    for directory in _restart_script_dir_candidates():
        candidate = os.path.join(directory, RESTART_SCRIPT_NAME)
        try:
            _write_restart_script(candidate, script_text)
        except OSError as exc:
            last_error = exc
            continue
        script_path = candidate
        break
    if not script_path:
        return "找不到可写的无空格临时目录（{}）—— 请手动重启服务".format(last_error)
    ok, detail = probe.schedule(RESTART_TASK_NAME, script_path)
    # 冒烟会在 _attach() 之前直接调本函数（离线决策断言）→ logger 可能还没注入 ✗
    log = globals().get("logger") or logging.getLogger(__name__)
    if not ok:
        log.warning("重启服务：调度一次性任务失败（%s）", detail)
        return "提不起重启任务（{}）—— 请到「服务」里手动重启 {}".format(detail, RESTART_SERVICE_NAME)
    log.info("重启服务：已调度一次性任务 %s（执行器 %s，约 %d 秒后 sc stop / sc start）",
             RESTART_TASK_NAME, script_path, int(RESTART_WAIT_TICKS) + 2)
    # v2.1.3.11：服务重启会连带结束托盘（托盘由服务跨会话拉起、在它的进程树里；
    # 真机 2026-11-20 复现「重启后托盘又不见了」）→ 留标记给新进程的启动钩子消费，
    # 由它把托盘拉回本会话。只在用户**主动点重启**时写，绝不复活用户主动退出的托盘 ✓。
    marker = os.path.join(LOG_DIR, RESTART_TRAY_MARKER_NAME) if "LOG_DIR" in globals() else ""
    if marker:
        try:
            with open(marker, "w", encoding="utf-8") as handle:
                handle.write("restart-requested\n")
        except OSError as exc:
            log.warning("重启服务：写托盘拉起标记失败（%s）；重启后托盘可能需要手动打开", exc)
    threading.Thread(target=watchdog or _restart_service_watchdog, daemon=True).start()
    return None


def api_post_restart():
    """重启服务（P0-7 / v2.1.3.9 重写：调度一次性任务，由它 sc stop → sc start）。

    v2.1.3.13（审计 P3-10）：形参 handler 从来没用过 —— 重启逻辑不需要 handler，
    对外契约只有「返回 (status, body)」，这里去掉未使用形参，调用点同步。
    """
    error = _restart_service_soon()
    if error:
        return 409, {"ok": False, "error": error}
    return 200, {
        "ok": True,
        "message": "服务将在约 {} 秒内重启（页面会短暂不可用，之后自动恢复）".format(
            int(RESTART_WAIT_TICKS) + 8),
    }


# ============================================================
# 版本回滚 API（v2.0.11.0 / P6-6）
# ============================================================
def api_get_rollback():
    """GET /api/rollback — 可回滚的版本列表（薄壳，业务逻辑在 auto_update）。"""
    try:
        return _auto_update_mod.api_get_rollback()
    except Exception as exc:  # noqa: BLE001  面板坏了不该拖垮配置页
        logger.exception("读取回滚备份失败: %s", exc)
        return 500, {"ok": False, "error": "读取备份列表失败：{}".format(exc), "backups": []}


def api_post_rollback(payload):
    """POST /api/rollback — {version?}：把代码回滚到备份版本，成功后重启服务。

    只还原代码文件（配置 / 密码不动）；回滚成功必须重启 —— 当前进程内存里还是新代码。
    """
    status, body = _auto_update_mod.api_post_rollback(payload)
    if status == 200 and isinstance(body, dict) and body.get("ok"):
        # v2.1.3.9：重启改成「调度一次性任务」，失败会返回可读原因 —— 不能吞掉 ✗
        warn = _restart_service_soon()
        if warn:
            body = dict(body)
            body["warning"] = "回滚已生效，但自动重启没提起来：{}".format(warn)
    return status, body


# ============================================================
# 自动升级 API（v1.3 新增）
# ============================================================
def _int_or(value, default=0):
    """安全转 int：脏值（None / 非数字字符串 / 列表…）一律回落 default，绝不抛。

    审计 P3-8：手改过 / 从旧版沿用的 config.json 里，数值字段可能是字符串；
    api_get_update_status 旧实现直接 int()，一个 "abc" 就能把 GET 打成 500 ✗。
    只数字字符串（"12"）照常转换，容错不等于丢掉合法值。
    """
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def api_get_update_status():
    """GET /api/update/status — 当前升级状态快照。"""
    _auto_update_mod._schedule_success_clear()  # 顺手清理过期绿 banner（v2.0.2.3.2 fix: 解耦后跨模块调用走 _auto_update_mod 注入）
    cfg = _load_config()
    snap = _snapshot_state()
    return {
        "enabled": bool(cfg.get("auto_update_enabled", True)),
        "local_version": VERSION,
        "latest_version": snap.get("update_latest_version"),
        "latest_url": snap.get("update_latest_url"),
        "update_available": bool(snap.get("update_available")),
        "state": snap.get("update_state"),
        "progress_pct": _int_or(snap.get("update_progress"), 0),
        "progress_message": snap.get("update_progress_message") or "",
        "last_check_at": snap.get("update_last_check_at"),
        "last_error": snap.get("update_last_error"),
        "target_version": snap.get("update_target_version"),
        "check_interval_hours": _int_or(cfg.get("update_check_interval_hours"), 6),
        "min_free_disk_mb": _int_or(cfg.get("update_min_free_disk_mb"), 200),
    }


def api_post_update_check(payload):
    """POST /api/update/check — 立即触发一次 GitHub 检查（不等后台线程）。"""
    # v2.0.6.3：先看有没有任务在跑 —— 否则后台线程会被 _acquire_update_lock 挡掉，
    # 而 HTTP 早已回了「已提交检查任务」，用户看到成功、实际什么都没发生（假成功）
    _busy = _auto_update_mod.update_busy_message()
    if _busy:
        return 409, {"ok": False, "error": "任务进行中（{}），请稍候再试".format(_busy)}
    # 异步执行，避免阻塞 HTTP 响应
    # P0-1：解耦后跨模块调用必须走 _auto_update_mod（原裸名 _do_check_now 会 NameError）
    def _runner():
        try:
            _auto_update_mod._do_check_now()
        except Exception as exc:  # noqa: BLE001
            _auto_update_mod._log_upgrade("ERROR", "手动检查异常: {}".format(exc))
    threading.Thread(target=_runner, daemon=True).start()
    return 200, {"ok": True, "message": "已提交检查任务"}


def api_post_update_install(payload):
    """POST /api/update/install — 立即开始升级。"""
    # 维护第三轮（审计 F2）：payload 只增字段 reset_attempt —— 显式清掉「同一版本连续失败 3 次
    # 后的自动重试熔断」，否则用户在界面上没有任何重置入口，只能手工删 logs/update_attempt.json。
    if isinstance(payload, dict) and payload.get("reset_attempt") is True:
        try:
            _auto_update_mod.reset_update_attempt("通过 /api/update/install 的 reset_attempt 重置")
        except (AttributeError, OSError, ValueError) as exc:  # noqa: BLE001 —— 重置失败不该挡升级
            _log("重置自动升级熔断失败: %s", exc, level=logging.ERROR)
    # v2.0.6.3：同上 —— 升级锁被占时直接说清「谁在跑」，不再先回「已提交」再静默丢弃
    _busy = _auto_update_mod.update_busy_message()
    if _busy:
        return 409, {"ok": False, "error": "任务进行中（{}），请稍候再试".format(_busy)}
    # 异步执行完整升级流程（耗时较长，HTTP 先返回）
    # P0-1：同上，_do_update_now / _log_upgrade / _set_update_state 全走 _auto_update_mod
    def _runner():
        try:
            _auto_update_mod._do_update_now()
        except Exception as exc:  # noqa: BLE001
            _auto_update_mod._log_upgrade("ERROR", "手动升级异常: {}".format(exc))
            _auto_update_mod._set_update_state(
                update_state="error", update_progress=0,
                update_progress_message="升级异常：{}".format(exc),
                update_last_error=str(exc))
    threading.Thread(target=_runner, daemon=True).start()
    return 200, {"ok": True, "message": "已提交升级任务"}


def api_post_update_toggle(payload):
    """POST /api/update/toggle — 切换 auto_update_enabled（payload: {enabled}）。"""
    if not isinstance(payload, dict):
        return 400, {"ok": False, "error": "请求体必须是 JSON 对象"}
    enabled = payload.get("enabled")
    if not isinstance(enabled, bool):
        return 400, {"ok": False, "error": "enabled 必须是布尔值"}
    try:
        with CONFIG_LOCK:
            cfg = _load_config()
            cfg["auto_update_enabled"] = enabled
            _save_config(cfg)
    except (ValueError, OSError) as exc:
        return 400, {"ok": False, "error": str(exc)}
    _auto_update_mod._log_upgrade("INFO", "auto_update_enabled 改为 {}".format(enabled))
    return 200, {"ok": True, "auto_update_enabled": enabled}


def api_get_update_history():
    """GET /api/update/history — 返回 logs/upgrade.log 最后 UPGRADE_HISTORY_MAX_LINES 行。"""
    lines = []
    if os.path.isfile(UPGRADE_LOG_FILE):
        try:
            with open(UPGRADE_LOG_FILE, "r", encoding="utf-8", errors="replace") as f:
                all_lines = f.readlines()
            lines = [ln.rstrip("\r\n") for ln in all_lines[-_auto_update_mod.UPGRADE_HISTORY_MAX_LINES:]]
        except OSError as exc:
            return {"lines": [], "error": str(exc), "path": UPGRADE_LOG_FILE}
    return {"lines": lines, "path": UPGRADE_LOG_FILE}


# ============================================================
# 配置导入/导出（zip）
# ============================================================
def _build_config_export_zip():
    """把当前 config.json + manifest.json 打包成 bytes。

    P1-4：**不再**打包明文 password.txt —— README 承诺「接口永不回传密码原文」，
    之前这个端点直接证伪了该承诺。改为在 manifest 里记录密码是否已设置。
    """
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as zf:
        manifest = {
            "schema_version": CONFIG_EXPORT_SCHEMA_VERSION,
            "exported_at": _now_iso(),
            "service_version": VERSION,
            "tool": CONFIG_EXPORT_TOOL,
        }
        pwd_path = os.path.join(BASE_DIR, "password.txt")
        manifest["password_status"] = (
            "set" if os.path.isfile(pwd_path) and os.path.getsize(pwd_path) > 0 else "missing"
        )
        zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
        config_path = os.path.join(BASE_DIR, "config.json")
        if os.path.isfile(config_path):
            with open(config_path, "rb") as f:
                zf.writestr("config.json", f.read())
    return buf.getvalue()


# ============================================================
# 日志与诊断（v2.0.12.0）
# ============================================================
_LOG_NAMES = ("campus_login.log", "upgrade.log", "service_stderr.log",
              "service_stdout.log", "installer-silent.log")
# v2.1.7.0（issue #93 ①）：给文件下拉框用的中文短名（只用于展示；文件名仍是权威键）
_LOG_LABELS = {
    "campus_login.log": "业务日志",
    "upgrade.log": "升级流水",
    "service_stderr.log": "服务错误输出",
    "service_stdout.log": "服务标准输出",
    "installer-silent.log": "安装日志",
    "tray.log": "托盘日志",
}
# —— 轮转上限的默认值（v2.1.7.0 / issue #93 ④）——
# 服务启动时 _attach() 会用各模块里的**真实常量**覆盖；这里只是「单独挂 web_api 跑冒烟 /
# 前端预览」时的兜底，保证文案总有值 ✓（不再手抄一份会漂移的展示串）。
LOG_ROTATE_MAX_BYTES = 5 * 1024 * 1024
LOG_ROTATE_BACKUPS = 3
UPGRADE_LOG_MAX_BYTES = 2 * 1024 * 1024
UPGRADE_LOG_BACKUPS = 2
INSTALLER_LOG_MAX_BYTES = 1 * 1024 * 1024
INSTALLER_LOG_BACKUPS = 1
# NSSM 的 stdout / stderr 轮转：install.bat 与 packaging/setup.iss 两处都写 1 MB（冒烟有同步断言）
NSSM_LOG_MAX_BYTES = 1024 * 1024
# tray.log 由 tray.py 自己轮转（1 MB）；该文件不在 LOG_DIR，见 _tray_log_dirs()
_TRAY_LOG_MAX_BYTES = 1024 * 1024
_TRAY_LOG_BACKUPS = 1
DIAGNOSTIC_TAIL_BYTES = 512 * 1024        # 诊断包里每个日志最多带 512 KB 尾部
DIAGNOSTIC_MAX_FILES = 12


def _fmt_budget(max_bytes, backups):
    """1048576, 3 → '1 MB × 3'（面板文案；0 / None → ''）。"""
    try:
        n = int(max_bytes or 0)
    except (TypeError, ValueError):
        return ""
    if n <= 0:
        return ""
    if n >= 1024 * 1024:
        size = "{:.0f} MB".format(n / (1024.0 * 1024.0))
    elif n >= 1024:
        size = "{:.0f} KB".format(n / 1024.0)
    else:
        size = "{} B".format(n)
    try:
        keep = int(backups or 0)
    except (TypeError, ValueError):
        keep = 0
    return "{} × {}".format(size, keep) if keep else size


def _rotate_hints():
    """日志名 → 轮转上限文案（从**实际常量**渲染，v2.1.7.0 / issue #93 ④）。"""
    nssm = _fmt_budget(NSSM_LOG_MAX_BYTES, 1)
    hints = {
        "campus_login.log": _fmt_budget(LOG_ROTATE_MAX_BYTES, LOG_ROTATE_BACKUPS),
        "upgrade.log": _fmt_budget(UPGRADE_LOG_MAX_BYTES, UPGRADE_LOG_BACKUPS),
        "installer-silent.log": _fmt_budget(INSTALLER_LOG_MAX_BYTES, INSTALLER_LOG_BACKUPS),
        "service_stdout.log": nssm + "（NSSM）" if nssm else "",
        "service_stderr.log": nssm + "（NSSM）" if nssm else "",
        "tray.log": _fmt_budget(_TRAY_LOG_MAX_BYTES, _TRAY_LOG_BACKUPS),
    }
    return {k: v for k, v in hints.items() if v}


def _tray_log_dirs():
    """托盘日志可能所在的目录（v2.1.7.0 / issue #93 ②）。

    服务以 LocalSystem 跑：自己的 LOCALAPPDATA 指向 systemprofile，而托盘日志写在
    **登录用户**的 %LOCALAPPDATA%\\DrcomAutoLogin\\tray.log —— 两份来源都收：
      ① 当前进程的 LOCALAPPDATA（用户态直跑 / 前端预览）；
      ② 活动控制台用户的 LOCALAPPDATA（WTSQueryUserToken + 用户配置目录，拿不到就没有）。
    只读、不创建目录；任何失败只跳过，不影响主功能 ✓。
    """
    out = []

    def _add(base):
        if not base:
            return
        p = os.path.join(base, "DrcomAutoLogin")
        if p not in out:
            out.append(p)

    _add(os.environ.get("LOCALAPPDATA"))
    helper = getattr(globals().get("_auto_update_mod"), "active_user_localappdata", None)
    if callable(helper):
        try:
            _add(helper() or "")
        except Exception:  # noqa: BLE001 —— 日志目录探测失败不许影响面板
            pass
    return out


def _resolve_log_path(name):
    """把面板传进来的日志名解析成 (名字, 绝对路径)（白名单；不含任何用户输入拼接）。

    v2.1.7.0（issue #93 ①）：日志页可以切换文件；**不带 name 仍是业务日志**（向后兼容 I5）。
    未知名字抛 ValueError（路由层转 400）。
    """
    wanted = str(name or "").strip()
    if not wanted:
        wanted = "campus_login.log"
    for _name, _path in _log_paths():
        if _name == wanted:
            return wanted, _path
    if wanted == "campus_login.log":
        # 兜底：LOG_DIR 未注入 / 文件暂不存在时仍按注入的 LOG_FILE 走（旧行为）
        return wanted, (globals().get("LOG_FILE") or "")
    raise ValueError("未知的日志文件：{}".format(wanted))
_MAC_RE = re.compile(r"\b(?:[0-9A-Fa-f]{2}[-:]){5}[0-9A-Fa-f]{2}\b|\b[0-9A-Fa-f]{12}\b")


def _log_paths():
    """要展示 / 打包的日志文件（名字 → 路径），含轮转出来的 `.1`~`.3`。

    取不到 `LOG_DIR`（未经 _attach 注入，例如前端预览）时返回空表 ——
    面板少一块，也不该把整个页面打成 500 ✓。
    v2.1.7.0（issue #93 ②）：托盘日志在**用户目录**（不在 LOG_DIR），单独收集；
    顺序上「当前日志」在前、轮转档在后 —— 诊断包 12 个文件上限会先保当前那几份 ✓。
    """
    log_dir = globals().get("LOG_DIR") or ""
    if not log_dir:
        return []
    out = []
    for name in _LOG_NAMES:
        p = os.path.join(log_dir, name)
        if os.path.isfile(p):
            out.append((name, p))
    tray_path = ""
    for _base in _tray_log_dirs():
        _cand = os.path.join(_base, "tray.log")
        if os.path.isfile(_cand):
            tray_path = _cand
            break
    if tray_path:
        out.append(("tray.log", tray_path))
    # —— 轮转档（当前文件都列完之后）——
    for name in _LOG_NAMES:
        p = os.path.join(log_dir, name)
        for i in range(1, 4):
            q = "{}.{}".format(p, i)
            if os.path.isfile(q):
                out.append(("{}.{}".format(name, i), q))
    if tray_path:
        for i in range(1, 4):
            q = "{}.{}".format(tray_path, i)
            if os.path.isfile(q):
                out.append(("tray.log.{}".format(i), q))
    return out


def _human_size(n):
    """1536 → '1.5 KB'（面板用）。"""
    n = float(n or 0)
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return "{:.0f} {}".format(n, unit) if unit == "B" else "{:.1f} {}".format(n, unit)
        n /= 1024.0


def _mask_account(text, account):
    """账号 → 「前 4 位 + ******」（太短的账号整体打码）。"""
    if not text or not account:
        return text
    keep = account[:4] if len(account) > 6 else ""
    return text.replace(account, keep + "*" * max(4, len(account) - len(keep)))


def _profile_accounts(cfg):
    """收集配置里的**所有**账号：顶层 + 每个方案里存的（v2.1.1.0 多网络多账号 ✓）。

    为什么要单独收集（安全冗余 ✓）：方案里可能存着**跟顶层不一样**的账号 ——
    只按顶层那一个做替换的话，方案里的账号会**原样进诊断包** ✗。
    """
    out = []
    top = str((cfg or {}).get("account") or "").strip()
    if top:
        out.append(top)
    profiles = (cfg or {}).get("profiles") or {}
    if isinstance(profiles, dict):
        for entry in profiles.values():
            values = entry.get("values") if isinstance(entry, dict) else None
            account = str((values or {}).get("account") or "").strip()
            if account and account not in out:
                out.append(account)
    return out


def _mask_every_account(text, accounts):
    """把文本里出现的**每一个**账号都打码 ✓（**长的先替** ✗ —— 否则短账号会把长账号截一半 ✗）。"""
    if not text:
        return text
    for account in sorted([str(a) for a in (accounts or []) if a], key=len, reverse=True):
        text = _mask_account(text, account)
    return text


def _mask_cfg_accounts(cfg, accounts):
    """诊断包专用：**深拷贝**配置并把所有账号打码（顶层 + 每个方案 ✓）。

    必须是深拷贝 ✗ —— 直接改 `cfg` 会把内存里的实时配置也改坏 ✓（老代码只改了自己那份副本的顶层字段 ✓）。
    """
    out = dict(cfg or {})
    if out.get("account"):
        out["account"] = _mask_every_account(str(out["account"]), accounts)
    profiles = out.get("profiles")
    if isinstance(profiles, dict):
        masked_profiles = {}
        for name, entry in profiles.items():
            if isinstance(entry, dict):
                entry = dict(entry)
                values = entry.get("values")
                if isinstance(values, dict):
                    values = dict(values)
                    if values.get("account"):
                        values["account"] = _mask_every_account(str(values["account"]), accounts)
                    entry["values"] = values
            masked_profiles[name] = entry
        out["profiles"] = masked_profiles
    return out


def _desensitize(text, account="", password="", accounts=None):
    """诊断包 / 日志展示前的脱敏（v2.0.12.0；v2.1.1.0 支持多账号 ✓）。

    - 账号 → 「前 4 位 + ******」✓ —— `accounts` 里的**每一个**都替换 ✓
    - 密码 → `***`（正常情况下日志里不该有；这是**兜底**，且它永远不会被写进包 ✓）
    - MAC → 前 4 位 + `********` ✓
    - **IP 保留**：校园网内网地址（172.16.x.x 那类网关）是排障必需 ——
      打包说明 `README.txt` 里会写明「可能含内网 IP 与 Wi-Fi 名」，由用户自己决定要不要外发 ✓
    """
    if not text:
        return text
    every = [account] + list(accounts or [])
    text = _mask_every_account(text, every)
    if password:
        text = text.replace(password, "***")
    return _MAC_RE.sub(lambda m: m.group(0)[:4] + "*" * (len(m.group(0)) - 4), text)


def api_get_logs():
    """GET /api/logs — 日志清单与体积（只读，供「关于」面板显示占用）。"""
    items = []
    total = 0
    for name, path in _log_paths():
        try:
            size = os.path.getsize(path)
        except OSError:
            continue
        total += size
        _base = name.split(".log")[0] + ".log"
        items.append({
            "name": name,
            "label": _LOG_LABELS.get(_base, ""),
            "size": size,
            "size_h": _human_size(size),
            "rotate_hint": _rotate_hints().get(_base, ""),
        })
    return 200, {
        "ok": True,
        "dir": globals().get("LOG_DIR") or "",
        "total_size": total,
        "total_h": _human_size(total),
        "items": items,
    }


def _diagnostic_read(path, limit=DIAGNOSTIC_TAIL_BYTES):
    """读日志尾部（最多 limit 字节），按整行切开。"""
    try:
        size = os.path.getsize(path)
        with open(path, "rb") as f:
            if size > limit:
                f.seek(size - limit)
                f.readline()          # 丢掉可能被切断的半行
            data = f.read()
    except OSError:
        return ""
    return data.decode("utf-8", errors="replace")


def _diagnostics_readme(summary):
    """诊断包里的 README.txt（告诉用户包里有什么、脱敏了什么）。"""
    return (
        "星尘闪连 (Stardust Flash Link) — 诊断包\r\n"
        "版本：{version}    生成时间：{generated}\r\n"
        "\r\n"
        "包含：\r\n"
        "  summary.json   版本 / 运行环境 / 服务状态 / 配置摘要（账号已打码）\r\n"
        "  config.json    当前配置（账号已打码；不含任何密码字段）\r\n"
        "  logs\\*         各日志的尾部（业务 / 升级 / 服务 stdout+stderr / 安装 / 托盘，\r\n"
        "                 每个最多 512 KB；已轮转的 .1~.3 也在内）\r\n"
        "\r\n"
        "已脱敏：账号（前 4 位 + ******）、MAC 地址（前 4 位 + ********）、"
        "密码（万一出现在日志里会替换成 ***）。\r\n"
        "未脱敏：校园网内网 IP、Wi-Fi 名称 —— 它们是排障的关键线索，"
        "但对外分享前请自行确认。\r\n"
        "不包含：password.txt、任何密码明文。\r\n"
        "\r\n"
        "用途：反馈问题时把它发给维护者，比截图和口述都准。\r\n"
    ).format(version=summary.get("version") or "?", generated=summary.get("generated_at") or "?")


def _build_diagnostics_zip():
    """组装诊断包（内存 zip）：摘要 + 脱敏配置 + 各日志尾部 + README。

    每个依赖单独兜底（「面板坏了不该影响主功能」的同一原则）：
    取不到配置 / 密码 / 状态也照样出包，只是那几项为空 ✓。
    """
    try:
        cfg = _load_config() or {}
    except Exception:  # noqa: BLE001
        cfg = {}
    account = str(cfg.get("account") or "")
    # v2.1.1.0（安全冗余 ✓）：方案里可能存着**别的**账号（多网络多账号 ✓）——
    # 全部收集起来一起脱敏，免得方案里的账号原样进包 ✗。
    accounts = _profile_accounts(cfg)
    password = ""
    try:
        password = _get_password() or ""   # 只为「万一被记进日志」兜底；它本身永不出现在包里
    except Exception:  # noqa: BLE001
        password = ""
    try:
        snap = _snapshot_state()
    except Exception:  # noqa: BLE001
        snap = {}
    masked_cfg = _mask_cfg_accounts(cfg, accounts)
    summary = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "version": VERSION,
        "version_full": VERSION_FULL,
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "hostname": platform.node(),
        "service": {
            "started_at": snap.get("service_started_at"),
            "uptime_sec": snap.get("service_uptime_sec"),
            "last_error": snap.get("last_error"),
            "current_ssid": snap.get("current_ssid"),
        },
        "update": {
            "state": snap.get("update_state"),
            "last_check_at": snap.get("update_last_check_at"),
            "last_error": snap.get("update_last_error"),
        },
        "has_password": bool(password),
        "config": masked_cfg,
        "logs": [{"name": name, "size_h": _human_size(os.path.getsize(path))}
                 for name, path in _log_paths()],
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("README.txt", _diagnostics_readme(summary))
        zf.writestr("summary.json", json.dumps(summary, ensure_ascii=False, indent=2))
        zf.writestr("config.json", json.dumps(masked_cfg, ensure_ascii=False, indent=2))
        for name, path in _log_paths()[:DIAGNOSTIC_MAX_FILES]:
            zf.writestr("logs/{}".format(name),
                        _desensitize(_diagnostic_read(path), account, password, accounts))
    return buf.getvalue()


def api_get_diagnostics(handler):
    """GET /api/diagnostics — 下载脱敏诊断包（zip）。"""
    try:
        data = _build_diagnostics_zip()
    except (OSError, zipfile.BadZipFile) as exc:
        logger.exception("diagnostics failed: %s", exc)
        _send_json(handler, 500, {"ok": False, "error": "生成诊断包失败：{}".format(exc)})
        return
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    _send_bytes(handler, 200, "application/zip", data,
                filename="drcom-diagnostics-v{}-{}.zip".format(VERSION, ts))


def api_get_config_export(handler):
    """GET /api/config/export — 导出 zip。"""
    try:
        data = _build_config_export_zip()
    except (OSError, zipfile.BadZipFile) as exc:
        logger.exception("config export failed: %s", exc)
        _send_json(handler, 500, {"ok": False, "error": "export failed: {}".format(exc)})
        return
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    fname = "config-export-{}.zip".format(ts)
    _send_bytes(handler, 200, "application/zip", data, filename=fname)


def api_post_config_import(handler):
    """POST /api/config/import — 上传 zip 应用配置。"""
    try:
        length = int(handler.headers.get("Content-Length", "0") or "0")
    except ValueError:
        length = 0
    if length <= 0:
        _send_json(handler, 400, {"ok": False, "error": "请求体为空（没有收到 zip 数据）"})
        return
    if length > CONFIG_IMPORT_MAX_BYTES:
        # 审计 P1-3：直接回 413 会让 Windows 在客户端仍在发 body 时关连接 → RST 把 413 冲掉，
        # 客户端只看到一个"连接被中止"。必须先有界排空再关连接（与 JSON 端点同一套做法）。
        _drain_body(handler, length)
        _send_json(handler, 413, {"ok": False,
                                  "error": "请求体过大（上限 {} 字节）".format(CONFIG_IMPORT_MAX_BYTES)},
                   close=True)
        return
    raw = handler.rfile.read(length)
    if not raw:
        _send_json(handler, 400, {"ok": False, "error": "请求体为空（没有收到 zip 数据）"})
        return
    applied = []
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            names = set(zf.namelist())
            # v2.0.14.0（P1-6）：先看**解压后**的体积（zip 炸弹拦截）——在任何 read() 之前 ✓
            _total = 0
            for _info in zf.infolist():
                if _info.file_size > CONFIG_IMPORT_MAX_MEMBER_BYTES:
                    _send_json(handler, 413, {"ok": False, "error": "单个成员解压后过大（上限 {} 字节）：{}".format(
                        CONFIG_IMPORT_MAX_MEMBER_BYTES, _info.filename)})
                    return
                _total += _info.file_size
            if _total > CONFIG_IMPORT_MAX_UNCOMPRESSED_BYTES:
                _send_json(handler, 413, {"ok": False, "error": "解压后总体积过大（上限 {} 字节）：{}".format(
                    CONFIG_IMPORT_MAX_UNCOMPRESSED_BYTES, _total)})
                return
            if "manifest.json" not in names:
                _send_json(handler, 400, {"ok": False, "error": "不是有效的配置备份包（缺少 manifest.json）"})
                return
            manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
            # v2.0.14.0（P1-6）：`schema_version` 可能是任何 JSON 类型 —— 旧实现直接 int()，
            # 传 `"abc"` / `[]` 会抛 TypeError/ValueError → 500（本该是 400 的「参数不合法」✗）
            try:
                _schema = int(manifest.get("schema_version", -1))
            except (TypeError, ValueError):
                _send_json(handler, 400, {"ok": False, "error": "schema_version 不是整数: {!r}".format(
                    manifest.get("schema_version"))})
                return
            if _schema != CONFIG_EXPORT_SCHEMA_VERSION:
                _send_json(handler, 400, {"ok": False, "error": "配置备份包的格式版本不受支持（schema_version={}）".format(manifest.get("schema_version"))})
                return
            if "config.json" not in names:
                _send_json(handler, 400, {"ok": False, "error": "不是有效的配置备份包（缺少 config.json）"})
                return
            cfg_text = zf.read("config.json").decode("utf-8")
            cfg_data = json.loads(cfg_text)
            errors = _validate_config(cfg_data)
            if errors:
                _send_json(handler, 400, {"ok": False, "error": "config 校验失败: " + "; ".join(errors)})
                return
            # 审计 P2-3：**先写密码、最后写配置** —— 密码写失败就整体失败，
            # 不会出现"配置已换、密码没换"的半应用（旧实现先写配置，密码失败后
            # 界面报"导入失败"，但配置其实已经生效 ✗）。
            pwd_to_write = None
            if "password.txt" in names:
                pwd_bytes = zf.read("password.txt")
                if pwd_bytes.strip():
                    pwd_to_write = pwd_bytes
                else:
                    _log("导入包里的 password.txt 是空的，已跳过", level=logging.WARNING)
            if pwd_to_write is not None:
                pwd_path = os.path.join(BASE_DIR, "password.txt")
                # 审计 C-01：唯一 tmp 名（pid 级名字同进程多线程会互相踩）
                _fd, _tmp = tempfile.mkstemp(prefix="password.", suffix=".tmp", dir=BASE_DIR)
                try:
                    with os.fdopen(_fd, "wb") as _fh:
                        _fh.write(pwd_to_write)
                        _fh.flush()
                        os.fsync(_fh.fileno())
                    os.replace(_tmp, pwd_path)
                finally:
                    try:
                        if os.path.exists(_tmp):
                            os.unlink(_tmp)
                    except OSError:
                        pass
                applied.append("password")
            with CONFIG_LOCK:
                _save_config(cfg_data)
            applied.append("config")
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError, EOFError, zlib.error,
            json.JSONDecodeError, UnicodeDecodeError, OSError,
            ValueError, TypeError, KeyError) as exc:
        # v2.0.14.0（P1-6）+ 审计 P1-2：把 ValueError / TypeError / KeyError 一起收进来；
        # 另补 RuntimeError（加密 zip）/ NotImplementedError（未知压缩方法）/ EOFError /
        # zlib.error —— 这些以前逃逸成 500，还把英文异常原文回显给界面 ✗。
        # 用户只该看到一句能懂的话；技术细节进日志。
        _log("配置导入失败: %s", exc, level=logging.ERROR)
        _send_json(handler, 400, {"ok": False,
                                  "error": "导入的 zip 无法解析（可能已加密、损坏，或压缩方式不受支持）"})
        return
    _send_json(handler, 200, {"ok": True, "applied": applied, "need_restart": True})


# ============================================================
# HTTP Handler
# ============================================================
class _Handler(BaseHTTPRequestHandler):
    server_version = "DrcomAutoLogin/{}".format(VERSION)

    # 静默 BaseHTTPRequestHandler 默认的 stderr 访问日志（避免污染 service_stderr.log）
    def log_message(self, format, *args):
        pass

    def handle_one_request(self):
        """v2.1.3.14：客户端在「读请求行 / 请求头」阶段提前断开也别把 traceback 打进 stderr。

        真机证据（2026-11-21 22:29，已装 v2.1.3.13）：连续制造连接重置后，
        service_stderr.log 又出现
            Exception occurred during processing of request from ('127.0.0.1', ...)
            ... http\\server.py, line 404, in handle_one_request ... ConnectionResetError
        原因：do_GET / do_POST 的兜底只管「路由之后」，而 BaseHTTPRequestHandler
        在读请求行时就会抛 ConnectionResetError —— 异常一路冒到
        socketserver.process_request_thread 的 handle_error，直接把 traceback 写进 stderr ✗。
        判据与响应阶段完全相同（`_is_client_disconnect`）；非断开异常照旧抛出去 ✓。
        """
        try:
            BaseHTTPRequestHandler.handle_one_request(self)
        except (ConnectionError, OSError) as exc:
            if not _is_client_disconnect(exc):
                raise
            _log("请求读取阶段客户端提前断开（不是服务错误，已静默收尾）", level=logging.INFO)
            self.close_connection = True

    def _parse_url(self):
        if "?" in self.path:
            path, qs = self.path.split("?", 1)
        else:
            path, qs = self.path, ""
        params = {}
        for kv in qs.split("&"):
            if not kv:
                continue
            if "=" in kv:
                k, v = kv.split("=", 1)
                try:
                    params[urllib.parse.unquote(k)] = urllib.parse.unquote(v)
                except Exception:  # noqa: BLE001
                    params[k] = v
        return path, params

    def _check_request(self):
        """P1-1：Host 白名单 + 写请求自定义头 + Origin 同源校验。返回 True = 放行。

        - Host 校验挡 DNS rebinding（攻击者域名解析到 127.0.0.1 后绕过同源）；
        - 写请求要求 `X-Requested-With: DrcomUI`（页面内脚本自动带），
          跨站页面无法伪造该头 —— 非简单请求会触发预检，而服务端不返回任何
          CORS 允许头，因此纯 CSRF 被阻断；
        - Origin 存在时必须是本机同源。
        """
        port = self.server.server_address[1]
        allowed_hosts = ("127.0.0.1:%d" % port, "localhost:%d" % port)
        host = self.headers.get("Host", "")
        if host not in allowed_hosts:
            _log("拒绝非法 Host 请求：%r（%s）", host, self.path, level=logging.WARNING)
            self.send_response(400)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return False
        if self.command == "POST":
            if self.headers.get("X-Requested-With") != "DrcomUI":
                _log("拒绝缺少 X-Requested-With 的写请求：%s", self.path, level=logging.WARNING)
                self.send_response(403)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return False
            origin = self.headers.get("Origin")
            allowed_origins = ("http://127.0.0.1:%d" % port, "http://localhost:%d" % port)
            if origin and origin not in allowed_origins:
                _log("拒绝跨源写请求：Origin=%r（%s）", origin, self.path, level=logging.WARNING)
                self.send_response(403)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return False
        return True

    def _serve_html(self):
        """返回内嵌的 SPA HTML 页面（注入写请求头包装脚本）。"""
        body = _HTML_PAGE.replace("<head>", "<head>\n" + _FETCH_HEADER_JS, 1).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        _add_security_headers(self)          # v2.0.13.0：CSP 等（页面全内联，可收得很紧）
        self.end_headers()
        self.wfile.write(body)

    def _serve_branding(self, path):
        """GET /branding/<name> —— 只服务图片类扩展名的白名单文件名。"""
        name = path[len("/branding/"):]
        if not _BRANDING_NAME_RE.match(name):
            self._send_empty(404)
            return
        target = None
        for folder in _branding_dirs():
            candidate = os.path.join(folder, name)
            if os.path.isfile(candidate):
                target = candidate
                break
        if target is None:
            self._send_empty(404)
            return
        try:
            with open(target, "rb") as fh:
                body = fh.read()
        except OSError:
            self._send_empty(404)
            return
        ctype = _BRANDING_CTYPES.get(os.path.splitext(name)[1].lower(),
                                     "application/octet-stream")
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "public, max-age=3600")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _send_empty(self, status):
        self.send_response(status)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        if not self._check_request():
            return
        path, params = self._parse_url()
        try:
            if path == "/" or path == "/index.html":
                self._serve_html()
                return
            if path.startswith("/branding/"):
                self._serve_branding(path)
                return
            if path == "/api/status":
                _send_json(self, 200, api_get_status())
                return
            if path == "/api/oobe":
                _send_json(self, 200, api_get_oobe())
                return
            if path == "/api/config":
                _send_json(self, 200, api_get_config())
                return
            if path == "/api/log_tail":
                offset = params.get("offset", "0")
                maxn = params.get("max", "200")
                level = params.get("level", "")
                log_name = params.get("name", "")
                try:
                    payload = api_get_log_tail(offset, maxn, level, log_name)
                except ValueError as exc:
                    _send_json(self, 400, {"error": str(exc)})
                    return
                _send_json(self, 200, payload)
                return
            if path == "/api/log_file_path":
                _send_json(self, 200, api_get_log_file_path())
                return
            if path == "/api/log_download":
                try:
                    fname, data = api_get_log_download(params.get("name", ""))
                except ValueError as exc:
                    _send_json(self, 400, {"error": str(exc)})
                    return
                if fname is None:
                    _send_json(self, 404, {"error": "log file not found"})
                else:
                    _send_bytes(self, 200, "text/plain; charset=utf-8", data, filename=fname)
                return
            if path == "/api/about":
                _send_json(self, 200, api_get_about())
                return
            # —— 更新日志（v2.0.0 新增）——
            if path == "/api/changelog":
                status, body = api_get_changelog()
                _send_json(self, status, body)
                return
            if path == "/api/health":
                _send_json(self, 200, {"ok": True, "version": VERSION})
                return
            # —— 自动升级（v1.3 新增）——
            if path == "/api/update/status":
                _send_json(self, 200, api_get_update_status())
                return
            if path == "/api/update/history":
                _send_json(self, 200, api_get_update_history())
                return
            if path == "/api/rollback":
                _status, _body = api_get_rollback()
                _send_json(self, _status, _body)
                return
            if path == "/api/logs":
                _status, _body = api_get_logs()
                _send_json(self, _status, _body)
                return
            if path == "/api/log_level":
                _status, _body = api_get_log_level()
                _send_json(self, _status, _body)
                return
            if path == "/api/diagnostics":
                api_get_diagnostics(self)      # 直接回 zip 字节流（Content-Disposition: attachment）
                return
            if path == "/api/metrics":
                _days = 7
                if "days=" in self.path:
                    try:
                        _days = int(self.path.split("days=", 1)[1].split("&", 1)[0])
                    except (TypeError, ValueError, IndexError):
                        _days = 7
                _send_json(self, 200, api_get_metrics(_days))
                return
            # —— Wi-Fi 名清单（v2.1.1.0）：当前 SSID + 可点选的名字 ✓ ——
            if path == "/api/wifi":
                _send_json(self, 200, api_get_wifi())
                return
            # —— 配置方案（v2.0.9.0 / B5）——
            if path == "/api/profiles":
                _send_json(self, 200, api_get_profiles())
                return
            # —— 配置导入/导出（zip）——
            if path == "/api/config/export":
                api_get_config_export(self)
                return
            _send_json(self, 404, {"error": "not found"})
        except Exception as exc:  # noqa: BLE001
            # v2.1.3.13：客户端提前断开不是服务错误 —— 真机 /api/metrics 每 2 秒轮询，
            # 切走页面时 3 次 [WinError 10053] 被当成 [ERROR] 打进 campus_login.log。
            # 判定为断开 → INFO + 直接收尾，**不再尝试写 500**（第二次写必然再炸）。
            if _is_client_disconnect(exc):
                _log("GET %s 客户端提前断开（不是服务错误）", path, level=logging.INFO)
                return
            # 审计 P2-1：这里以前裸用 logger —— 模块级没有 logger，只在 _attach() 里注入；
            # 在"只挂 web_api、没跑 _attach"的场景（冒烟 / 预览）会先 NameError 再把真正的
            # 异常盖住，客户端只看到连接被重置。do_POST 早已改用 _log，这里补齐。
            _log("GET %s 异常: %s", path, exc, level=logging.ERROR)
            try:
                _send_json(self, 500, {"error": "internal: {}".format(exc)})
            except (ConnectionError, OSError):
                # 500 也写不出去（连接已经断了）→ 静默：这里再抛只会把 traceback 打进 stderr
                pass

    def do_POST(self):
        if not self._check_request():
            return
        path, _params = self._parse_url()
        # —— 二进制上传（zip）在 JSON 解析之前专路分发 —— 现有 JSON 类端点行为零变更
        if path == "/api/config/import":
            try:
                api_post_config_import(self)
            except Exception as exc:  # noqa: BLE001
                if _is_client_disconnect(exc):
                    _log("POST %s 客户端提前断开（不是服务错误）", path, level=logging.INFO)
                    return
                logger.exception("POST %s 异常: %s", path, exc)
                try:
                    _send_json(self, 500, {"ok": False, "error": "internal: {}".format(exc)})
                except (ConnectionError, OSError):
                    pass
            return
        try:
            length = int(self.headers.get("Content-Length", "0") or "0")
        except ValueError:
            length = 0
        if length > MAX_JSON_BODY_BYTES:      # v2.0.13.0：JSON 端点也有体积上限
            _drain_body(self, length)         # 先排空（有界）再拒，否则响应会被 RST 冲掉
            _send_json(self, 413, {"ok": False,
                                   "error": "请求体过大（上限 {} 字节）".format(MAX_JSON_BODY_BYTES)},
                       close=True)
            return
        try:
            raw = self.rfile.read(length) if length > 0 else b""
        except OSError as exc:
            # 客户端发了 Content-Length 却在请求体发完之前走人（连接被重置）：
            # 这里以前会一路冒出 do_POST（BaseHTTPRequestHandler 打 traceback 到 stderr）。
            if _is_client_disconnect(exc):
                _log("POST %s 客户端提前断开（读请求体时，不是服务错误）", path,
                     level=logging.INFO)
                return
            raise
        try:
            payload = json.loads(raw.decode("utf-8")) if raw else {}
        except (json.JSONDecodeError, UnicodeDecodeError):
            _send_json(self, 400, {"ok": False, "error": "请求体不是合法 JSON"})
            return

        try:
            if path == "/api/login":
                status, body = api_post_login()
                _send_json(self, status, body)
                return
            if path == "/api/config":
                status, body = api_post_config(payload)
                _send_json(self, status, body)
                return
            if path == "/api/password":
                status, body = api_post_password(payload)
                _send_json(self, status, body)
                return
            if path == "/api/log_level":
                status, body = api_post_log_level(payload)
                _send_json(self, status, body)
                return
            # v2.1.3.0：账号 / 运营商 / 密码一次存（状态页凭据卡 + 配置页「方案凭据」）
            if path == "/api/credentials":
                status, body = api_post_credentials(payload)
                _send_json(self, status, body)
                return
            if path == "/api/restart":
                status, body = api_post_restart()
                _send_json(self, status, body)
                return
            # —— 自动升级（v1.3 新增）——
            if path == "/api/update/check":
                status, body = api_post_update_check(payload)
                _send_json(self, status, body)
                return
            if path == "/api/update/install":
                status, body = api_post_update_install(payload)
                _send_json(self, status, body)
                return
            if path == "/api/update/toggle":
                status, body = api_post_update_toggle(payload)
                _send_json(self, status, body)
                return
            if path == "/api/rollback":
                status, body = api_post_rollback(payload)
                _send_json(self, status, body)
                return
            # —— 配置方案（v2.0.9.0 / B5）——
            if path == "/api/profiles/save":
                status, body = api_post_profiles_save(payload)
                _send_json(self, status, body)
                return
            if path == "/api/profiles/activate":
                status, body = api_post_profiles_activate(payload)
                _send_json(self, status, body)
                return
            if path == "/api/profiles/delete":
                status, body = api_post_profiles_delete(payload)
                _send_json(self, status, body)
                return
            if path == "/api/profiles/auto":
                status, body = api_post_profiles_auto(payload)
                _send_json(self, status, body)
                return
            _send_json(self, 404, {"error": "not found"})
        except Exception as exc:  # noqa: BLE001
            # v2.1.3.13：客户端提前断开（写响应 / 读请求体途中）→ INFO 收尾，不写 500。
            if _is_client_disconnect(exc):
                _log("POST %s 客户端提前断开（不是服务错误）", path, level=logging.INFO)
                return
            # 走模块自带的 _log（logger 没注入时静默）—— 直接写 `logger.exception` 的话，
            # 在「只挂了 web_api、没跑 _attach」的场景（冒烟测试）里会 NameError，
            # 把真正的异常盖住 ✗，客户端只看到「连接被重置」。
            _log("POST %s 异常: %s", path, exc, level=logging.ERROR)
            try:
                _send_json(self, 500, {"ok": False, "error": "internal: {}".format(exc)})
            except (ConnectionError, OSError):
                # 500 也写不出去（连接已经断了）→ 静默
                pass


# ============================================================
# 品牌静态图片（v2.0.3.0）
# ============================================================
# Web UI 的 favicon / 顶栏 logo 指向 /branding/*.png；此前服务端只有 `/` 与
# `/api/*` 路由、安装包也没打这些 png，导致图片全 404（顶栏出现破图图标）。
# 这里只放行「字母数字._-」组成的文件名 + 图片类扩展名：文件名里不可能出现
# `/` 或 `..`，路径穿越被结构性阻断。
_BRANDING_NAME_RE = re.compile(
    r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}\.(?:png|ico|svg|jpe?g|webp|gif)$")
_BRANDING_CTYPES = {
    ".png": "image/png",
    ".ico": "image/x-icon",
    ".svg": "image/svg+xml",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
}


def _branding_dirs():
    """品牌图片查找目录（按优先级）。

    1. <数据目录>/branding           —— 安装包装完后的位置（setup.iss 会拷贝）
    2. <数据目录>/packaging/branding —— 仓库内直接跑源码时的位置
    3. <脚本目录>/packaging/branding —— sys.path 与数据目录不一致时的兜底
    """
    bases = []
    try:
        bases.append(BASE_DIR)
    except NameError:  # 未经 _attach 注入（例如单测直接 import）
        pass
    bases.append(os.path.dirname(os.path.abspath(__file__)))
    out = []
    for base in bases:
        for sub_dir in ("branding", os.path.join("packaging", "branding")):
            d = os.path.join(base, sub_dir)
            if d not in out:
                out.append(d)
    return out


# P1-1 前端配合：给页面内所有 fetch 自动补 `X-Requested-With: DrcomUI`。
# 服务端 do_POST 强制要求该头；跨站页面发不出非简单请求（会触发预检，
# 而服务端不返回任何 CORS 允许头），因此纯 CSRF 被阻断。
_FETCH_HEADER_JS = (
    "<script>/* DrcomAutoLogin: 同源写请求自动带 X-Requested-With */\n"
    "(function(){var f=window.fetch;if(!f){return;}"
    "window.fetch=function(u,o){o=o||{};var h=o.headers||{};"
    "if(typeof Headers!=='undefined'&&h instanceof Headers){h.set('X-Requested-With','DrcomUI');}"
    "else{h['X-Requested-With']='DrcomUI';}"
    "o.headers=h;return f.call(window,u,o);};})();</script>\n"
)

_HTML_PAGE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<meta name="theme-color" content="#f6f7f9" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#0f1013" media="(prefers-color-scheme: dark)">
<title>星尘闪连 (Stardust Flash Link) — Dr.COM 校园网自动登录</title>
<!-- 品牌图标：服务端 /branding/* 静态路由提供（安装包会随包拷贝 branding/*.png） -->
<link rel="icon" type="image/png" sizes="32x32" href="/branding/web-logo-32.png">
<link rel="icon" type="image/png" sizes="16x16" href="/branding/web-logo-16.png">
<link rel="apple-touch-icon" sizes="128x128" href="/branding/web-logo-128.png">
<style>
/* ============================================================
   星尘闪连 · Web UI 样式表（v2.1.6.0「安静克制」重做）

   设计约定：
   1) 全站只有一个强调色（靛蓝 --accent），语义色只用于状态，不拿来当按钮色；
   2) 画布浅灰 / 卡片纯白 + 1px 发丝边 + 极轻阴影；圆角 16（控件 10 / 药丸 999）；
   3) 字号阶梯 11 / 12 / 13 / 14 / 15 / 20 / 28 / 34，正文 14、次要 12.5-13、标题 600；
   4) 8px 间距网格；卡片内距 20；设置行纵向 12；区块间距 16；
   5) 动效只留 120-180ms 的 opacity / transform，不做无限循环（状态点脉冲除外）。
   ============================================================ */

/* ============================================================
   1. 设计令牌 — 亮色（画布 #f6f7f9 / 卡片 #ffffff）
   ============================================================ */
:root {
  color-scheme: light;

  /* —— 间距阶梯：8px 基准（4 / 8 / 12 / 16 / 20 / 24 / 32） —— */
  --sp-1: 4px;
  --sp-2: 8px;
  --sp-3: 12px;
  --sp-4: 16px;
  --sp-5: 20px;
  --sp-6: 24px;
  --sp-7: 32px;

  /* 语义间距 */
  --pad-card: 20px;             /* 卡片内距 */
  --gap-card: 16px;             /* 区块间距 */
  --gap-field: 12px;            /* 字段间距 */
  --pad-row: 12px 0;            /* 设置行纵向间距 */

  /* —— 字号阶梯（正文 14 / 次要 12.5-13 / 标题 600） —— */
  --fs-kicker: 11px;
  --fs-note: 12.5px;
  --fs-small: 13px;
  --fs-body: 14px;
  --fs-item: 14px;
  --fs-title: 15px;
  --fs-hero: 28px;
  --fs-metric: 20px;
  --fs-metric-sm: 15px;
  --fs-version: 20px;

  /* —— 字体（MiSans 已装就用，没装退回系统栈；不内嵌字体文件） —— */
  --font-ui: "MiSans", "MiSans VF", "MiSans Regular", "MiSans Normal",
             -apple-system, BlinkMacSystemFont, "SF Pro Text", "Segoe UI Variable Text",
             "Segoe UI", "PingFang SC", "Microsoft YaHei UI", "Microsoft YaHei", sans-serif;
  --font-mono: var(--font-ui);

  /* —— 画布与极淡背景雾 —— */
  --bg: #f6f7f9;
  --glow-a: rgba(76, 91, 230, 0.05);
  --glow-b: rgba(56, 189, 248, 0.05);
  --glow-c: transparent;

  /* —— 表面 —— */
  --material: #ffffff;
  --material-2: #f9fafb;
  --material-strong: #ffffff;
  --material-solid: #ffffff;
  --blur: saturate(140%) blur(14px);
  --highlight: inset 0 1px 0 rgba(255, 255, 255, 0.6);

  /* —— 填充 / 发丝线 —— */
  --fill: rgba(15, 23, 42, 0.035);
  --fill-2: rgba(15, 23, 42, 0.06);
  --fill-3: rgba(15, 23, 42, 0.12);
  --hairline: rgba(15, 23, 42, 0.06);
  --hairline-2: rgba(15, 23, 42, 0.12);

  /* —— 文字 —— */
  --text: #242936;
  --text-strong: #12151c;
  --text-2: #5b6474;
  --text-3: #6b7280;   /* v2.1.6.0（审计 P2-5）：12.5px 提示文字对比度 ≈3.2:1 → ≈4.6:1 */

  /* —— 强调色（全站唯一）：靛蓝 —— */
  --accent: #4C5BE6;
  --accent-hover: #3D4BD4;
  --accent-soft: rgba(76, 91, 230, 0.10);
  --accent-softer: rgba(76, 91, 230, 0.05);

  /* —— 语义色：只用于状态，不用于按钮 —— */
  --ok: #1E9E63;
  --ok-fill: rgba(30, 158, 99, 0.10);
  --warn: #B7791F;
  --warn-fill: rgba(183, 121, 31, 0.10);
  --err: #D64545;
  --err-fill: rgba(214, 69, 69, 0.08);
  --track: rgba(15, 23, 42, 0.16);

  /* —— 终端 —— */
  --terminal: #14161c;
  --terminal-text: #e6e8ee;
  --terminal-dim: #7d8394;

  /* —— 形状：卡片 16 / 控件 10 / 药丸 999 —— */
  --r-card: 16px;
  --r-xl: 18px;
  --r-lg: 14px;
  --r-md: 10px;
  --r-sm: 10px;
  --r-xs: 8px;
  --r-pill: 999px;

  /* —— 阴影：只保留一层极轻投影，hover 才加深 —— */
  --shadow-1: 0 1px 2px rgba(16, 24, 40, 0.04);
  --shadow-hover: 0 10px 24px -14px rgba(16, 24, 40, 0.18);
  --shadow-2: var(--shadow-hover);
  --shadow-lift: 0 12px 28px -18px rgba(16, 24, 40, 0.22);
  --shadow-pop: 0 24px 64px -28px rgba(16, 24, 40, 0.32);

  /* —— 动效节奏 —— */
  --ease: cubic-bezier(0.32, 0.72, 0, 1);
  --dur-1: 0.12s;   /* 悬停 / 按压 */
  --dur-2: 0.18s;   /* 折叠 / 弹层 */
  --dur-3: 0.24s;   /* 仅用于弹窗入场 */
}

/* ============================================================
   2. 设计令牌 — 深色（画布 #0f1013 / 卡片 #17181c）
   ============================================================ */
[data-theme="dark"] {
  color-scheme: dark;

  --bg: #0f1013;
  --glow-a: rgba(76, 91, 230, 0.10);
  --glow-b: rgba(56, 189, 248, 0.05);
  --glow-c: transparent;

  --material: #17181c;
  --material-2: #1c1e23;
  --material-strong: #17181c;
  --material-solid: #17181c;
  --highlight: inset 0 1px 0 rgba(255, 255, 255, 0.05);

  --fill: rgba(255, 255, 255, 0.045);
  --fill-2: rgba(255, 255, 255, 0.075);
  --fill-3: rgba(255, 255, 255, 0.14);
  --hairline: rgba(255, 255, 255, 0.07);
  --hairline-2: rgba(255, 255, 255, 0.14);

  --text: #e7e9ef;
  --text-strong: #f7f8fb;
  --text-2: #a3a9b8;
  --text-3: #858b9c;

  --accent: #4C5BE6;
  --accent-hover: #5C6AF0;
  --accent-soft: rgba(76, 91, 230, 0.22);
  --accent-softer: rgba(76, 91, 230, 0.12);

  --ok: #3FBE80;
  --ok-fill: rgba(63, 190, 128, 0.14);
  --warn: #D9A244;
  --warn-fill: rgba(217, 162, 68, 0.14);
  --err: #E56969;
  --err-fill: rgba(229, 105, 105, 0.14);
  --track: rgba(255, 255, 255, 0.20);

  --terminal: #0b0c10;
  --terminal-text: #dfe2ea;
  --terminal-dim: #767c8b;

  --shadow-1: 0 1px 2px rgba(0, 0, 0, 0.5);
  --shadow-hover: 0 12px 28px -16px rgba(0, 0, 0, 0.7);
  --shadow-2: var(--shadow-hover);
  --shadow-lift: 0 16px 32px -20px rgba(0, 0, 0, 0.8);
  --shadow-pop: 0 24px 64px -24px rgba(0, 0, 0, 0.85);
}

/* ============================================================
   2.5 设计令牌 — BakaXL 风（默认主题）：与亮色同一张画布，
   只在顶部加一点点极淡的青蓝雾；卡片仍是实心白。
   ============================================================ */
[data-theme="baka"] {
  color-scheme: light;

  --bg: #f6f7f9;
  --glow-a: rgba(76, 91, 230, 0.06);
  --glow-b: rgba(56, 189, 248, 0.09);
  --glow-c: transparent;

  --material: #ffffff;
  --material-2: #fafbfc;
  --material-strong: #ffffff;
  --material-solid: #ffffff;
  --highlight: inset 0 1px 0 rgba(255, 255, 255, 0.9);

  --fill: rgba(20, 24, 45, 0.035);
  --fill-2: rgba(20, 24, 45, 0.06);
  --fill-3: rgba(20, 24, 45, 0.14);
  --hairline: rgba(15, 23, 42, 0.06);
  --hairline-2: rgba(15, 23, 42, 0.13);

  --text: #1b1f2b;
  --text-strong: #0d1017;
  --text-2: #4f5769;
  --text-3: #667085;   /* 同 P2-5：baka 主题的提示文字也别发虚 */

  --accent: #4C5BE6;
  --accent-hover: #3D4BD4;
  --accent-soft: rgba(76, 91, 230, 0.10);
  --accent-softer: rgba(76, 91, 230, 0.05);
}

/* ============================================================
   3. 基础层：画布 / 字体 / 背景雾
   ============================================================ */
*, *::before, *::after { box-sizing: border-box; }
html { -webkit-text-size-adjust: 100%; }
body {
  margin: 0;
  min-height: 100vh;
  background-color: var(--bg);
  color: var(--text);
  font-family: var(--font-ui);
  font-size: 14px;
  line-height: 1.5;
  -webkit-font-smoothing: antialiased;
  -moz-osx-font-smoothing: grayscale;
  position: relative;
  overflow-x: hidden;
  transition: background-color 0.2s ease, color 0.2s ease;
}
/* 背景：三处极淡色晕（亮 / 暗共用；baka 见 §3.1） */
body::before {
  content: '';
  position: fixed;
  inset: -20% -10% -10% -10%;
  background:
    radial-gradient(46% 38% at 12% 0%, var(--glow-a) 0%, transparent 62%),
    radial-gradient(38% 34% at 88% 6%, var(--glow-b) 0%, transparent 60%),
    radial-gradient(50% 40% at 50% 104%, var(--glow-c) 0%, transparent 64%);
  filter: blur(8px);
  pointer-events: none;
  z-index: 0;
}

/* BakaXL 风：顶部一层极淡青蓝雾 + 画布纵向渐变（纯 CSS，不依赖图片文件） */
[data-theme="baka"] body::before {
  inset: 0;
  filter: none;
  z-index: -3;
  background:
    radial-gradient(900px 360px at 8% -10%, rgba(76, 91, 230, 0.07) 0%, rgba(76, 91, 230, 0) 62%),
    radial-gradient(820px 320px at 92% -8%, rgba(56, 189, 248, 0.08) 0%, rgba(56, 189, 248, 0) 60%),
    linear-gradient(180deg, #f7f9fb 0%, #f6f7f9 46%, #f4f5f8 100%);
}
/* 顶部渐隐遮罩：顶栏文字压在雾上也清楚，往下逐渐完全透出画布 */
[data-theme="baka"] body::after {
  content: '';
  position: fixed;
  inset: 0;
  z-index: -2;
  pointer-events: none;
  background: linear-gradient(180deg,
    rgba(255, 255, 255, 0.55) 0%,
    rgba(255, 255, 255, 0.22) 30%,
    rgba(255, 255, 255, 0) 100%);
}

h1, h2, h3 { margin: 0; font-weight: 600; letter-spacing: -0.01em; color: var(--text-strong); }
a { color: var(--accent); text-decoration: none; }
a:hover { color: var(--accent-hover); }
.mono, code, pre, .log-box, .update-modal-log, .changelog-body {
  font-family: var(--font-mono);
  font-variant-numeric: tabular-nums;
}
.muted { color: var(--text-2); }
.skip {
  position: absolute; left: -9999px; top: 0; z-index: 99;
  background: var(--material-solid); border: 1px solid var(--hairline);
  border-radius: 0 0 var(--r-sm) 0; padding: 8px 14px;
}
.skip:focus { left: 0; }
.wrap { max-width: 1080px; margin: 0 auto; padding: 20px 24px 40px; position: relative; z-index: 1; }

/* 细滚动条 */
* { scrollbar-width: thin; scrollbar-color: var(--fill-3) transparent; }
*::-webkit-scrollbar { width: 10px; height: 10px; }
*::-webkit-scrollbar-thumb { background: var(--fill-3); border-radius: 999px; border: 2px solid transparent; background-clip: content-box; }
*::-webkit-scrollbar-thumb:hover { background: var(--fill-2); background-clip: content-box; }
*::-webkit-scrollbar-track { background: transparent; }

/* ============================================================
   4. 顶栏：logo 26 + 名称 15/600 + 版本 pill；右侧状态 pill + 主题键
   ============================================================ */
.topbar {
  position: sticky; top: 0; z-index: 40;
  background: var(--material-strong);
  backdrop-filter: var(--blur);
  -webkit-backdrop-filter: var(--blur);
  border-bottom: 1px solid var(--hairline);
}
.topbar-inner {
  max-width: 1080px; margin: 0 auto; padding: 12px 24px 0;
  display: flex; align-items: center; justify-content: space-between; gap: 16px; flex-wrap: wrap;
}
.brand { display: flex; align-items: center; gap: 10px; min-width: 0; }
.brand-mark {
  width: 26px; height: 26px; flex: none;
  display: inline-flex; align-items: center; justify-content: center;
  border-radius: 7px; overflow: hidden;
  background: var(--fill);
}
.brand-mark img { width: 100%; height: 100%; display: block; object-fit: contain; }
.brand-text { display: flex; align-items: baseline; gap: 8px; min-width: 0; line-height: 1.2; }
.brand-name {
  font-size: 15px; font-weight: 600; letter-spacing: -0.01em; color: var(--text-strong);
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.brand-sub { font-size: 12px; color: var(--text-3); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.ver-badge {
  font-size: 11px; font-weight: 500; letter-spacing: 0.01em;
  color: var(--text-3); background: transparent;
  padding: 1px 7px; border-radius: var(--r-pill); white-space: nowrap;
  border: 1px solid var(--hairline);
  font-variant-numeric: tabular-nums;
}
.topbar-actions { display: flex; align-items: center; gap: 8px; }
.liveness {
  display: inline-flex; align-items: center; gap: 6px;
  font-size: 12px; color: var(--text-2);
  background: var(--fill); border: 1px solid var(--hairline);
  border-radius: var(--r-pill); padding: 4px 10px; white-space: nowrap;
  transition: background-color var(--dur-1) ease, border-color var(--dur-1) ease, color var(--dur-1) ease;
}
.dot { width: 7px; height: 7px; border-radius: 50%; flex: none; background: var(--text-3); transition: background-color var(--dur-1) ease; }
.dot-ok { background: var(--ok); box-shadow: 0 0 0 3px var(--ok-fill); }
.dot-err { background: var(--err); box-shadow: 0 0 0 3px var(--err-fill); }
.dot-warn { background: var(--warn); box-shadow: 0 0 0 3px var(--warn-fill); }
.dot-unknown { background: var(--text-3); box-shadow: 0 0 0 3px var(--fill); }
.dot-pulse { animation: pulseDot 2s ease-in-out infinite; }
@keyframes pulseDot { 0%, 100% { opacity: 1; transform: scale(1); } 50% { opacity: 0.45; transform: scale(0.86); } }
.icon-btn {
  width: 30px; height: 30px; flex: none;
  display: inline-flex; align-items: center; justify-content: center;
  border: 1px solid var(--hairline); border-radius: var(--r-xs);
  background: transparent; color: var(--text-2); cursor: pointer; padding: 0;
  transition: background-color var(--dur-1) ease, color var(--dur-1) ease;
}
.icon-btn:hover { background: var(--fill); color: var(--text); }
.icon-btn:active { transform: scale(0.96); }
.theme-icon { display: block; }
[data-theme="dark"] .theme-icon-sun { display: none; }
[data-theme="light"] .theme-icon-moon { display: none; }
[data-theme="baka"] .theme-icon-moon { display: none; }

/* 页签：文字 + 底部 2px 指示条（不再是「胶囊里套白药丸」） */
.topbar-nav { max-width: 1080px; margin: 0 auto; padding: 6px 24px 0; overflow-x: auto; }
.tablist { display: flex; gap: 24px; }
.tab {
  position: relative; display: inline-flex; align-items: center; gap: 6px;
  border: 0; background: transparent; color: var(--text-2);
  font: inherit; font-size: 14px; font-weight: 500;
  padding: 8px 1px 10px; cursor: pointer; white-space: nowrap;
  transition: color var(--dur-1) ease;
}
.tab:hover { color: var(--text); }
.tab[aria-selected="true"] { color: var(--text-strong); font-weight: 600; }
.tab::after {
  content: ''; position: absolute; left: 0; right: 0; bottom: -1px; height: 2px;
  border-radius: 2px; background: transparent;
  transition: background-color var(--dur-1) ease;
}
.tab[aria-selected="true"]::after { background: var(--accent); }
.tab-dot {
  width: 5px; height: 5px; border-radius: 50%; background: var(--accent); flex: none;
}
.tab-dot[hidden] { display: none; }
.tab[aria-selected="true"] .tab-dot { display: none; }
:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.tab:focus-visible, .icon-btn:focus-visible, .btn:focus-visible { outline: 2px solid var(--accent-soft); outline-offset: 2px; }

/* ============================================================
   5. 面板 / 卡片
   ============================================================ */
.panel { display: none; }
.panel.active { display: block; animation: fadeIn var(--dur-2) var(--ease); }
@keyframes fadeIn { from { opacity: 0; } to { opacity: 1; } }

.card {
  background: var(--material);
  border: 1px solid var(--hairline);
  border-radius: var(--r-card);
  box-shadow: var(--shadow-1);
  padding: var(--pad-card);
  transition: box-shadow var(--dur-2) var(--ease), border-color var(--dur-2) var(--ease);
}
.card:hover { box-shadow: var(--shadow-hover); }
.section { margin-bottom: var(--gap-card); }
.section-head { margin-bottom: var(--gap-field); }
.section-title { font-size: var(--fs-title); font-weight: 600; display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.section-desc { font-size: var(--fs-note); color: var(--text-2); margin: 6px 0 0; line-height: 1.45; }

.tone-ok { color: var(--ok); }
.tone-err { color: var(--err); }
.tone-warn { color: var(--warn); }
.tone-muted { color: var(--text-3); }

/* ============================================================
   6. 状态页：横向 hero + 3 枚 stat tile + 错误 banner + 紧凑底行
   ============================================================ */
.status-hero {
  display: grid; grid-template-columns: minmax(0, 0.95fr) minmax(0, 1.05fr) auto;
  align-items: center; gap: var(--sp-4) var(--sp-6);
  padding: var(--sp-5) var(--sp-6);
}
.status-hero-main { min-width: 0; }
.status-word {
  display: flex; align-items: center; gap: 10px;
  font-size: var(--fs-hero); font-weight: 600; letter-spacing: -0.02em; line-height: 1.1;
  color: var(--text-strong);
}
.status-word .dot { width: 12px; height: 12px; }
.status-line { margin: 6px 0 0; font-size: var(--fs-note); color: var(--text-2); }
.hero-account {
  display: flex; flex-direction: column; gap: 2px; min-width: 0;
  padding-left: var(--sp-6); border-left: 1px solid var(--hairline);
}
.hero-account-label { font-size: var(--fs-note); color: var(--text-2); }
.hero-account .stat-value {
  margin-top: 0; font-size: var(--fs-metric-sm); font-weight: 600; letter-spacing: -0.01em;
  color: var(--text-strong); word-break: break-all;
}
.hero-account .stat-sub { margin-top: 0; font-size: var(--fs-note); color: var(--text-3); }
.hero-login-at { margin-top: 4px; font-size: var(--fs-note); color: var(--text-3); }
.hero-login-at b { font-weight: 500; color: var(--text-2); }
.status-hero-act { display: flex; flex-direction: column; align-items: flex-end; gap: var(--sp-2); }
.hero-next { display: flex; flex-direction: column; align-items: flex-end; gap: 1px; }
.hero-next-label { font-size: var(--fs-kicker); letter-spacing: 0.04em; color: var(--text-3); }
.hero-next-time { font-size: var(--fs-metric); font-weight: 600; letter-spacing: -0.01em; line-height: 1.2; color: var(--text-strong); }
.hero-next-sub { font-size: var(--fs-note); color: var(--text-3); }
.status-hero-act .btn-lg { margin-top: 6px; min-width: 168px; }
.hero-hint { font-size: 12px; color: var(--text-3); text-align: right; max-width: 24ch; line-height: 1.4; }
.status-hero:has(.dot-ok) { border-color: rgba(30, 158, 99, 0.22); }
.status-hero:has(.dot-err) { border-color: rgba(214, 69, 69, 0.22); }

.stat-grid {
  display: grid; gap: var(--gap-card); grid-template-columns: repeat(3, minmax(0, 1fr));
  margin-top: var(--gap-card);
}
.stat-card { padding: var(--sp-4) var(--sp-5); }
.stat-label { font-size: var(--fs-note); font-weight: 500; color: var(--text-2); }
.stat-value {
  display: flex; align-items: center; flex-wrap: wrap; gap: var(--sp-2);
  margin-top: 6px;
  font-size: var(--fs-metric); font-weight: 600; letter-spacing: -0.01em; line-height: 1.2;
  color: var(--text-strong); word-break: break-word;
}
.stat-value.mono { font-size: var(--fs-metric-sm); }
.nb { white-space: nowrap; }
.stat-sub { margin-top: 2px; font-size: var(--fs-note); color: var(--text-3); line-height: 1.45; }

/* 错误 banner：只有 last_error 非空时才出现（不再做「上次错误：无」这种卡） */
.banner {
  display: flex; align-items: flex-start; gap: 10px;
  margin-top: var(--gap-card); padding: 12px 16px;
  border: 1px solid transparent; border-radius: var(--r-md);
  background: var(--fill);
}
.banner[hidden] { display: none; }
.banner-error { background: var(--err-fill); border-color: rgba(214, 69, 69, 0.18); }
.banner-icon { display: inline-flex; flex: none; color: var(--err); margin-top: 1px; }
.banner-title { font-size: 13px; font-weight: 600; color: var(--text-strong); }
.banner-text { margin-top: 2px; font-size: var(--fs-note); color: var(--text-2); line-height: 1.45; word-break: break-word; }
.banner-text #kpi-error { color: var(--err); }
#kpi-error-sub:not(:empty)::before { content: ' · '; }

/* 底行：当前 Wi-Fi / 守卫 / 运行时长（紧凑行，不是卡）+ 账号摘要卡 */
.status-lower {
  display: grid; gap: var(--gap-card); grid-template-columns: minmax(0, 1fr) 300px;
  align-items: start; margin-top: var(--gap-card);
}
.facts { padding: 0 var(--sp-1); }
.fact {
  display: flex; align-items: baseline; justify-content: space-between; gap: var(--sp-4);
  padding: 10px 0; border-top: 1px solid var(--hairline);
}
.fact:first-child { border-top: 0; }
.fact-label { font-size: var(--fs-note); color: var(--text-2); }
.fact-value { font-size: var(--fs-small); font-weight: 500; color: var(--text); text-align: right; }
.fact-value.tone-ok { color: var(--ok); }
.fact-value.tone-warn { color: var(--warn); }
.facts-diag { margin-top: var(--sp-2); }
.facts-diag .diag-summary { border-top: 1px solid var(--hairline); }
.metric-grid { display: grid; gap: var(--sp-3) var(--sp-5); grid-template-columns: repeat(2, minmax(0, 1fr)); padding-top: var(--sp-2); }
.metric-label { font-size: var(--fs-note); color: var(--text-2); }
.metric .stat-value { margin-top: 2px; font-size: var(--fs-metric-sm); }
.metric .stat-sub { font-size: 12px; }

.account-card { display: flex; flex-direction: column; padding: var(--sp-5); }
.account-card-head { display: flex; align-items: center; justify-content: space-between; gap: var(--sp-2); }
.account-card-title { font-size: var(--fs-title); font-weight: 600; }
.account-card-body { margin: var(--sp-3) 0 0; display: flex; flex-direction: column; gap: var(--sp-2); }
.account-row { display: flex; align-items: baseline; justify-content: space-between; gap: var(--sp-3); font-size: var(--fs-small); }
.account-row dt { color: var(--text-2); }
.account-row dd { margin: 0; color: var(--text); font-weight: 500; font-variant-numeric: tabular-nums; }
.account-card .btn { width: 100%; margin-top: var(--sp-4); }

/* ============================================================
   7. 按钮 / 表单 / 开关 / 徽章
   ============================================================ */
.btn {
  display: inline-flex; align-items: center; justify-content: center; gap: 6px;
  height: 36px; padding: 0 16px; border-radius: var(--r-md);
  border: 1px solid transparent; background: var(--accent); color: #ffffff;
  font: inherit; font-size: 13.5px; font-weight: 500; cursor: pointer; text-decoration: none;
  transition: background-color var(--dur-1) ease, border-color var(--dur-1) ease, color var(--dur-1) ease, opacity var(--dur-1) ease;
  white-space: nowrap;
}
.btn:hover:not(:disabled) { background: var(--accent-hover); }
.btn:active:not(:disabled) { transform: translateY(1px); }
.btn:disabled { opacity: 0.45; cursor: not-allowed; }
.btn-secondary {
  background: var(--material-solid); color: var(--text); border-color: var(--hairline);
}
.btn-secondary:hover:not(:disabled) { background: var(--fill); color: var(--text); }
.btn-danger { background: var(--material-solid); color: var(--err); border-color: var(--hairline); }
.btn-danger:hover:not(:disabled) { background: var(--err-fill); color: var(--err); border-color: rgba(214, 69, 69, 0.28); }
.btn-lg { height: 40px; padding: 0 20px; font-size: 14.5px; font-weight: 600; min-width: 160px; }
.btn-sm { height: 28px; padding: 0 12px; font-size: 13px; gap: 4px; }
.btn-spinner {
  display: none; width: 13px; height: 13px; border-radius: 50%;
  border: 2px solid rgba(255, 255, 255, 0.45); border-top-color: #ffffff;
  animation: spin 0.7s linear infinite;
}
.btn.loading .btn-spinner { display: inline-block; }
.btn-secondary .btn-spinner { border-color: var(--accent-soft); border-top-color: var(--accent); }
@keyframes spin { to { transform: rotate(360deg); } }
.btn-row { display: flex; gap: var(--sp-2); flex-wrap: wrap; }

.field { position: relative; margin-bottom: var(--gap-field); }
.field:last-child { margin-bottom: 0; }
.field > label:not(.switch) { display: block; font-size: var(--fs-small); font-weight: 500; margin-bottom: 6px; color: var(--text-2); }
.field input[type=text], .field input[type=number], .field input[type=password],
.field select, .log-toolbar input {
  width: 100%; padding: 9px 12px; font: inherit; font-size: var(--fs-body);
  color: var(--text); background: var(--material-solid);
  border: 1px solid var(--hairline); border-radius: var(--r-md);
  transition: border-color var(--dur-1) ease, box-shadow var(--dur-1) ease, background-color var(--dur-1) ease;
}
.field select {
  appearance: none; -webkit-appearance: none; padding-right: 34px;
  background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='8' viewBox='0 0 12 8'%3E%3Cpath d='M1 1.5 6 6.5l5-5' fill='none' stroke='%238a91a1' stroke-width='1.6' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E");
  background-repeat: no-repeat; background-position: right 12px center;
}
.field input:focus, .field select:focus, .log-toolbar input:focus {
  outline: none; border-color: var(--accent); background: var(--material-solid);
  box-shadow: 0 0 0 3px var(--accent-soft);
}
.field input.is-invalid, .field select.is-invalid { border-color: var(--err); box-shadow: 0 0 0 3px var(--err-fill); }
.field input[type=number].cfg-lg, .field input[type=text].cfg-lg { padding: 11px 13px; font-size: var(--fs-body); }
.hint { font-size: var(--fs-note); color: var(--text-3); margin-top: 6px; line-height: 1.45; }
.err { font-size: var(--fs-note); color: var(--err); margin-top: 6px; }
.err:empty { display: none; }
.field-foot { display: flex; align-items: center; justify-content: space-between; gap: var(--sp-3); flex-wrap: wrap; }
.field-foot > .hint { margin: 0; }

/* 密码框「显示 / 隐藏」（只切 input.type，不碰任何存储逻辑） */
.pwd-field { position: relative; display: flex; align-items: center; width: 100%; }
.pwd-field > input {
  width: 100%; padding: 8px 38px 8px 12px; font: inherit; font-size: var(--fs-body);
  color: var(--text); background: var(--material-solid);
  border: 1px solid var(--hairline); border-radius: var(--r-md);
  transition: border-color var(--dur-1) ease, box-shadow var(--dur-1) ease;
}
.pwd-field > input:focus { outline: none; border-color: var(--accent); box-shadow: 0 0 0 3px var(--accent-soft); }
.pwd-field > input.is-invalid { border-color: var(--err); box-shadow: 0 0 0 3px var(--err-fill); }
.pwd-toggle {
  position: absolute; right: 5px; width: 26px; height: 26px; padding: 0;
  display: inline-flex; align-items: center; justify-content: center;
  border: 0; background: transparent; color: var(--text-3); cursor: pointer; border-radius: var(--r-xs);
  transition: background-color var(--dur-1) ease, color var(--dur-1) ease;
}
.pwd-toggle:hover { background: var(--fill); color: var(--text); }
.pwd-toggle.is-on { color: var(--accent); }

.switch { position: relative; display: inline-flex; align-items: center; gap: 10px; cursor: pointer; user-select: none; }
.switch input { position: absolute; width: 1px; height: 1px; opacity: 0; margin: 0; }
.switch .track {
  position: relative; width: 40px; height: 23px; border-radius: var(--r-pill);
  background: var(--track); flex: none; transition: background-color var(--dur-2) ease;
}
.switch .track::after {
  content: ''; position: absolute; top: 2px; left: 2px;
  width: 19px; height: 19px; border-radius: 50%; background: #ffffff;
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.24); transition: transform var(--dur-2) var(--ease);
}
.switch input:checked + .track { background: var(--accent); }
.switch input:checked + .track::after { transform: translateX(17px); }
.switch input:focus-visible + .track { outline: 2px solid var(--accent-soft); outline-offset: 2px; }
.switch-label { font-size: var(--fs-small); color: var(--text); }

.badge {
  display: inline-flex; align-items: center; gap: 4px;
  font-size: 11.5px; font-weight: 500; padding: 2px 8px;
  border-radius: var(--r-pill); border: 1px solid transparent; white-space: nowrap;
}
.badge-ok { background: var(--ok-fill); color: var(--ok); }
.badge-err { background: var(--err-fill); color: var(--err); }
.badge-muted { background: var(--fill); color: var(--text-2); border-color: var(--hairline); }

/* ============================================================
   7.5 设置列表（一行一个设置项：标签 + 一行说明 / 右侧 300px 控件）
   ============================================================ */
.set-list { display: flex; flex-direction: column; }
.set-row {
  display: grid; grid-template-columns: minmax(0, 1fr) 300px;
  align-items: center; gap: var(--sp-2) var(--sp-5);
  padding: var(--pad-row);
  border-top: 1px solid var(--hairline);
}
.set-row:first-child { border-top: 0; padding-top: 0; }
.set-row:last-child { padding-bottom: 0; }
.set-main { min-width: 0; }
.set-label { display: block; font-size: var(--fs-item); font-weight: 500; color: var(--text); }
.set-hint { margin-top: 2px; font-size: var(--fs-note); color: var(--text-3); line-height: 1.45; }
.set-main .err { margin-top: var(--sp-1); }
.set-ctl { display: flex; align-items: center; justify-content: flex-end; gap: var(--sp-2); min-width: 0; }
.set-ctl > input[type=text], .set-ctl > input[type=number],
.set-ctl > input[type=password], .set-ctl > select, .set-ctl > .pwd-field {
  width: 100%; max-width: 320px; margin: 0;
  padding: 8px 12px; font: inherit; font-size: var(--fs-body); color: var(--text);
  background: var(--material-solid); border: 1px solid var(--hairline); border-radius: var(--r-md);
  transition: border-color var(--dur-1) ease, box-shadow var(--dur-1) ease;
}
.set-ctl > .pwd-field { padding: 0; border: 0; background: transparent; }
.set-ctl > select {
  appearance: none; -webkit-appearance: none; padding-right: 32px;
  background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='8' viewBox='0 0 12 8'%3E%3Cpath d='M1 1.5 6 6.5l5-5' fill='none' stroke='%238a91a1' stroke-width='1.6' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E");
  background-repeat: no-repeat; background-position: right 12px center;
}
.set-ctl > input[type=number] { max-width: 160px; text-align: left; }
.set-ctl > input:focus, .set-ctl > select:focus {
  outline: none; border-color: var(--accent); box-shadow: 0 0 0 3px var(--accent-soft);
}
.set-ctl > input.is-invalid, .set-ctl > select.is-invalid {
  border-color: var(--err); box-shadow: 0 0 0 3px var(--err-fill);
}
.set-ctl .switch { justify-content: flex-end; }
.set-ctl .switch .switch-label { display: none; }
.set-row-block { display: block; }
.set-row-block .set-ctl {
  flex-direction: column; align-items: stretch; justify-content: flex-start;
  margin-top: var(--sp-2);
}
.set-row-block .set-ctl > input[type=text], .set-row-block .set-ctl > select,
.set-row-block .set-ctl > .pwd-field { width: 100%; max-width: 100%; }
/* 块级行里的横排控件（输入框 + 药丸 + 按钮）仍是一行（选择器要压过 .set-row-block .set-ctl） */
.set-row-block .set-ctl.set-ctl-inline { flex-direction: row; align-items: center; flex-wrap: wrap; }
.set-row-block .set-ctl.set-ctl-inline > input[type=text] { width: auto; max-width: 100%; }
.set-ctl-inline { flex-direction: row; align-items: center; flex-wrap: wrap; }
.set-ctl-inline > input[type=text] { width: auto; }
.set-card > .set-list { margin-top: var(--sp-2); }

/* 可折叠的分区卡（进阶设置） */
.fold-card { padding: 0; }
.fold-card > summary {
  display: flex; align-items: center; gap: var(--sp-2); flex-wrap: wrap;
  padding: var(--sp-4) var(--sp-5); list-style: none; cursor: pointer; border-radius: var(--r-card);
}
.fold-card > summary::-webkit-details-marker { display: none; }
.fold-card > summary:hover { background: var(--fill); }
.fold-card-title { font-size: var(--fs-title); font-weight: 600; color: var(--text-strong); }
.fold-card-hint { font-size: var(--fs-note); color: var(--text-3); min-width: 0; }
.fold-card > summary .badge { margin-left: auto; }
.fold-card > summary .diag-caret { margin-left: 0; }
.fold-card[open] > summary { border-bottom: 1px solid var(--hairline); border-radius: var(--r-card) var(--r-card) 0 0; }
.fold-card-body { padding: var(--sp-4) var(--sp-5) var(--sp-5); }
.fold-card-body > .set-list { margin-top: 0; }

/* 折叠（details）通用 */
.diag { margin-top: var(--sp-3); }
.diag-summary {
  display: flex; align-items: center; gap: 8px; flex-wrap: wrap;
  padding: 10px 12px; list-style: none; cursor: pointer;
  background: transparent; border: 1px solid var(--hairline);
  border-radius: var(--r-md); box-shadow: none;
  font-size: var(--fs-small); font-weight: 500; color: var(--text);
  transition: background-color var(--dur-1) ease, border-color var(--dur-1) ease;
}
.diag-summary::-webkit-details-marker { display: none; }
.diag-summary:hover { background: var(--fill); border-color: var(--hairline-2); }
.diag-hint { font-size: 12px; font-weight: 400; color: var(--text-3); }
.diag-caret { margin-left: auto; display: inline-flex; color: var(--text-3); transition: transform var(--dur-2) ease; }
.diag[open] .diag-caret { transform: rotate(180deg); }
.fold-body { margin-top: var(--sp-2); }

/* Wi-Fi 名「点一下就填」 */
.ssid-bar { display: flex; align-items: center; gap: 10px; margin: 6px 0 2px; flex-wrap: wrap; font-size: var(--fs-note); color: var(--text-2); }
.ssid-bar b { font-weight: 600; color: var(--text); }
.ssid-bar button, .ssid-chips button {
  border: 1px solid var(--hairline); background: var(--material-solid);
  color: var(--text-2); border-radius: var(--r-pill); padding: 3px 10px; font-size: 12px; cursor: pointer;
  transition: border-color var(--dur-1) ease, color var(--dur-1) ease;
}
.ssid-bar button:hover, .ssid-chips button:hover { border-color: var(--hairline-2); color: var(--text); }
.ssid-chips { display: flex; flex-wrap: wrap; gap: 6px; margin: 4px 0 4px; }
.ssid-chips .ssid-hint { font-size: 12px; color: var(--text-3); }

/* ============================================================
   8. 配置页：单列主表单（最大 760）+ 页脚操作栏（不吸底）
   ============================================================ */
.cfg-wrap { max-width: 760px; margin: 0 auto; }
.cfg-wrap > .card.section, .cfg-wrap > .fold-card { margin-bottom: var(--gap-card); }
.config-io-row {
  display: flex; gap: var(--sp-2); margin: var(--sp-4) 0; flex-wrap: wrap; align-items: center;
}
.config-io-hint { font-size: var(--fs-note); color: var(--text-3); }
.save-bar {
  display: flex; align-items: center; justify-content: space-between; gap: var(--sp-4); flex-wrap: wrap;
  padding: var(--sp-3) var(--sp-4) var(--sp-3) var(--sp-5);
  background: var(--material); border: 1px solid var(--hairline);
  border-radius: var(--r-card); box-shadow: var(--shadow-1);
}
.save-status { display: flex; align-items: center; gap: 8px; min-width: 0; }
.save-status #config-state { font-size: 13px; color: var(--text-2); }
.save-status #config-state.is-dirty { color: var(--text-strong); font-weight: 500; }
.save-dirty { width: 7px; height: 7px; border-radius: 50%; background: var(--accent); flex: none; }
.save-dirty[hidden] { display: none; }
.save-actions { display: flex; align-items: center; gap: var(--sp-2); }

/* ============================================================
   9. 日志页：终端窗口（保留造型，只做得更紧凑）
   ============================================================ */
.log-window { padding: 0; overflow: hidden; }
.log-window-bar { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; padding: 10px 16px; border-bottom: 1px solid var(--hairline); }
.log-dots { display: inline-flex; gap: 5px; flex: none; }
.log-dots i { width: 8px; height: 8px; border-radius: 50%; background: var(--track); }
.log-dots i:nth-child(1) { background: #ff5f57; }
.log-dots i:nth-child(2) { background: #febc2e; }
.log-dots i:nth-child(3) { background: #28c840; }
.log-window-title { font-size: 12.5px; font-weight: 600; color: var(--text-2); }
.log-meta {
  display: flex; gap: 14px; flex-wrap: wrap; margin-left: auto;
  font-size: 12px; color: var(--text-3); font-variant-numeric: tabular-nums;
}
.log-toolbar {
  display: flex; gap: var(--sp-2); align-items: center; flex-wrap: wrap;
  margin: 0; padding: 10px 16px; background: transparent;
  border: 0; border-bottom: 1px solid var(--hairline); border-radius: 0;
}
.log-toolbar .grow { flex: 1 1 220px; min-width: 160px; }
.log-toolbar > input[type=text] {
  flex: 1 1 220px; width: auto; min-width: 160px; margin: 0;
  padding: 6px 12px; font: inherit; font-size: var(--fs-body); color: var(--text);
  background: var(--material-solid); border: 1px solid var(--hairline);
  border-radius: var(--r-md);
}
.log-toolbar > input[type=text]:focus { outline: none; border-color: var(--accent); box-shadow: 0 0 0 3px var(--accent-soft); }
.log-toolbar .btn { height: 30px; padding: 0 12px; font-size: 13px; }
.log-toolbar .switch .switch-label { font-size: 13px; font-weight: 400; color: var(--text-2); }
.segctl {
  display: inline-flex; align-items: center; gap: 2px; padding: 2px;
  background: var(--fill); border: 1px solid var(--hairline);
  border-radius: var(--r-pill);
}
.segctl .chip {
  display: inline-flex; align-items: center; justify-content: center; gap: 5px;
  border: 0; background: transparent; color: var(--text-2);
  font: inherit; font-size: 12.5px; font-weight: 500; line-height: 1.2;
  padding: 4px 11px; border-radius: var(--r-pill); cursor: pointer; user-select: none;
  transition: background-color var(--dur-1) ease, color var(--dur-1) ease;
}
.segctl .chip:hover { color: var(--text); }
.segctl .chip.chip-active { background: var(--accent-soft); color: var(--accent); font-weight: 600; }
.segctl .chip[data-level="warning"]::before,
.segctl .chip[data-level="error"]::before {
  content: ''; width: 5px; height: 5px; border-radius: 50%; flex: none;
}
.segctl .chip[data-level="warning"]::before { background: var(--warn); }
.segctl .chip[data-level="error"]::before { background: var(--err); }
.log-box {
  background: var(--terminal); color: var(--terminal-text);
  border: 0; border-radius: 0; margin: 0;
  padding: 14px; height: min(58vh, 520px); overflow: auto;
  font-size: 12.5px; line-height: 1.7; white-space: pre-wrap; word-break: break-all;
}
.log-box.is-empty { color: var(--terminal-dim); font-style: italic; }
.log-diag-cols { display: grid; gap: var(--gap-card); grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); }
.log-box.mini { height: auto; max-height: 220px; margin-top: var(--sp-2); font-size: 12px; border-radius: var(--r-md); padding: 12px 14px; }

/* ============================================================
   10. 关于页：一条横向版本卡 + 紧凑更新卡 + 两栏底部
   ============================================================ */
.about-hero {
  display: flex; align-items: center; gap: var(--sp-4); flex-wrap: wrap;
  padding: var(--sp-5) var(--sp-6);
}
.about-mark {
  width: 40px; height: 40px; flex: none; border-radius: 10px;
  display: inline-flex; align-items: center; justify-content: center;
  background: var(--fill); overflow: hidden;
}
.about-mark img { width: 30px; height: 30px; object-fit: contain; display: block; }
.about-mark svg { color: var(--accent); }
.about-hero-main { min-width: 0; flex: 1 1 260px; }
.about-name { font-size: var(--fs-note); color: var(--text-2); }
.about-ver-row { display: flex; align-items: baseline; gap: var(--sp-2); flex-wrap: wrap; margin-top: 2px; }
.about-ver {
  font-size: var(--fs-version); font-weight: 600; letter-spacing: -0.02em; line-height: 1.15;
  color: var(--text-strong); font-variant-numeric: tabular-nums;
}
.about-codename { font-size: var(--fs-note); color: var(--text-3); }
.about-tagline { margin: 4px 0 0; font-size: var(--fs-note); color: var(--text-2); }
.about-meta { margin: 6px 0 0; display: flex; align-items: center; gap: var(--sp-2); flex-wrap: wrap; }
.about-hero-side {
  display: flex; gap: var(--sp-6); flex: none;
  padding-left: var(--sp-5); border-left: 1px solid var(--hairline);
}
.about-stat { padding: 0; background: transparent; border: 0; border-radius: 0; }
.about-stat-label { font-size: var(--fs-note); color: var(--text-3); }
.about-stat-value { margin-top: 2px; font-size: var(--fs-small); font-weight: 600; color: var(--text); word-break: break-word; }
.about-stats {
  display: grid; grid-template-columns: repeat(3, minmax(0, 1fr));
  margin: var(--sp-2) 0 var(--sp-4); padding: var(--sp-3) 0;
  border: 1px solid var(--hairline); border-radius: var(--r-md);
}
.about-stats .about-stat { padding: 0 var(--sp-4); border-left: 1px solid var(--hairline); }
.about-stats .about-stat:first-child { border-left: 0; }
.about-callout {
  display: flex; align-items: flex-start; gap: var(--sp-2);
  padding: 10px 14px; border-radius: var(--r-md);
  background: var(--accent-softer); border: 1px solid var(--accent-soft);
  font-size: var(--fs-small); color: var(--text); line-height: 1.45;
}
.about-callout.is-ok { background: var(--ok-fill); border-color: rgba(30, 158, 99, 0.22); }
.about-callout.is-warn { background: var(--warn-fill); border-color: rgba(183, 121, 31, 0.22); }
.about-callout.is-err { background: var(--err-fill); border-color: rgba(214, 69, 69, 0.22); }
.about-callout svg { flex: none; margin-top: 1px; }
.about-log-head { display: flex; align-items: center; justify-content: space-between; gap: var(--sp-2); margin-top: var(--sp-4); }
.about-log-head .diag-hint { margin-left: auto; }
.about-cols { display: grid; gap: var(--gap-card); grid-template-columns: repeat(auto-fit, minmax(340px, 1fr)); align-items: start; }

/* 数据与文件位置：左标签 / 右内容的列表行 */
.info { margin: 0; font-size: var(--fs-body); }
.info-row {
  display: grid; grid-template-columns: 92px minmax(0, 1fr);
  gap: var(--sp-2) var(--sp-4); align-items: start;
  padding: var(--pad-row); border-top: 1px solid var(--hairline);
}
.info-row:first-child { border-top: 0; padding-top: 0; }
.info dt { color: var(--text-2); font-size: var(--fs-note); line-height: 1.7; }
.info dd { margin: 0; word-break: break-all; color: var(--text); }
code.path {
  display: block;
  background: var(--fill); border: 1px solid var(--hairline); border-radius: var(--r-xs);
  padding: 4px 9px; font-size: 12.5px; color: var(--text-2);
  line-height: 1.5;
}
code.path .seg { display: inline-block; max-width: 100%; overflow-wrap: anywhere; vertical-align: top; }

/* ============================================================
   11. Toast / 升级横幅
   ============================================================ */
.toasts {
  position: fixed; top: 14px; right: 14px; z-index: 100;
  display: flex; flex-direction: column; gap: 8px;
  max-width: min(92vw, 360px); pointer-events: none;
}
.toast {
  display: flex; gap: 8px; align-items: flex-start;
  background: var(--material-strong); border: 1px solid var(--hairline);
  border-radius: var(--r-md); box-shadow: var(--shadow-lift);
  backdrop-filter: var(--blur); -webkit-backdrop-filter: var(--blur);
  padding: 10px 14px; font-size: 13px; color: var(--text);
  animation: toastIn 0.16s var(--ease);
}
.toast.out { animation: toastOut 0.16s ease forwards; }
.toast-icon { display: inline-flex; flex: none; margin-top: 1px; color: var(--accent); }
.toast.success .toast-icon { color: var(--ok); }
.toast.error .toast-icon { color: var(--err); }
.toast.warn .toast-icon { color: var(--warn); }
.toast-msg { word-break: break-word; }
@keyframes toastIn { from { opacity: 0; transform: translateX(12px); } to { opacity: 1; transform: none; } }
@keyframes toastOut { to { opacity: 0; transform: translateX(12px); } }

.update-banner {
  display: flex; align-items: flex-start; gap: 12px;
  padding: 12px 16px; margin-bottom: var(--gap-card);
  background: var(--material); border: 1px solid var(--hairline);
  border-radius: var(--r-card); box-shadow: var(--shadow-1);
}
.update-banner[hidden] { display: none; }
.update-banner-icon {
  width: 28px; height: 28px; flex: none;
  display: inline-flex; align-items: center; justify-content: center;
  background: var(--fill); color: var(--text-2); border-radius: 8px;
}
.update-banner-body { flex: 1 1 auto; min-width: 0; }
.update-banner-title { font-size: 13.5px; font-weight: 600; color: var(--text-strong); margin-bottom: 2px; }
.update-banner-desc { font-size: var(--fs-note); color: var(--text-2); word-break: break-word; }
.update-progress { margin-top: 8px; height: 4px; border-radius: var(--r-pill); background: var(--fill-2); overflow: hidden; }
.update-progress[hidden] { display: none; }
.update-progress-bar { height: 100%; background: var(--accent); border-radius: var(--r-pill); transition: width 0.2s ease; }
.update-banner-action {
  flex: none; height: 28px; padding: 0 12px; border-radius: var(--r-md);
  border: 1px solid var(--hairline); background: var(--material-solid); color: var(--text);
  font: inherit; font-size: 13px; font-weight: 500; cursor: pointer;
  transition: background-color var(--dur-1) ease;
}
.update-banner-action[hidden] { display: none; }
.update-banner-action:hover { background: var(--fill); }
.update-banner-dismiss {
  flex: none; width: 26px; height: 26px; padding: 0;
  display: inline-flex; align-items: center; justify-content: center;
  border: 0; background: transparent; color: var(--text-3);
  cursor: pointer; border-radius: var(--r-xs);
}
.update-banner-dismiss:hover { background: var(--fill-2); color: var(--text); }
.update-banner.warn { border-color: rgba(183, 121, 31, 0.28); }
.update-banner.warn .update-banner-icon { background: var(--warn-fill); color: var(--warn); }
.update-banner.warn .update-progress-bar { background: var(--warn); }
.update-banner.error { border-color: rgba(214, 69, 69, 0.28); }
.update-banner.error .update-banner-icon { background: var(--err-fill); color: var(--err); }
.update-banner.success { border-color: rgba(30, 158, 99, 0.28); }
.update-banner.success .update-banner-icon { background: var(--ok-fill); color: var(--ok); }
.update-banner-link { font-size: 13px; font-weight: 500; }

/* ============================================================
   12. 动效：状态变化脉冲 + 数值闪烁 + 折叠淡入（不做卡片入场）
   ============================================================ */
@keyframes statePulse {
  0% { box-shadow: 0 0 0 0 var(--accent-soft), var(--shadow-1); }
  70% { box-shadow: 0 0 0 12px rgba(76, 91, 230, 0), var(--shadow-1); }
  100% { box-shadow: 0 0 0 0 rgba(76, 91, 230, 0), var(--shadow-1); }
}
#card-online.flash { animation: statePulse 0.9s var(--ease); }
@keyframes valueFlash { 0% { color: var(--accent); } 100% { color: inherit; } }
.stat-value.flash, .status-word.flash { animation: valueFlash 0.5s ease; }
@keyframes foldIn { from { opacity: 0; transform: translateY(-3px); } to { opacity: 1; transform: none; } }
details[open] > .fold-body, details.fold-card[open] > .fold-card-body { animation: foldIn var(--dur-2) var(--ease); }

/* ============================================================
   13. 响应式：<=900 设置行上下两行；<=720 单列；<=480 更紧凑
   ============================================================ */
@media (max-width: 900px) {
  .set-row { grid-template-columns: minmax(0, 1fr); gap: var(--sp-2); padding: var(--sp-3) 0; }
  .set-ctl { justify-content: stretch; }
  .set-ctl > input[type=text], .set-ctl > input[type=number],
  .set-ctl > input[type=password], .set-ctl > select, .set-ctl > .pwd-field { max-width: 100%; }
  .set-ctl > input[type=number] { max-width: 200px; }
  .set-ctl .switch { justify-content: flex-start; }
  .status-hero { grid-template-columns: minmax(0, 1fr); gap: var(--sp-4); }
  .hero-account { padding-left: 0; border-left: 0; padding-top: var(--sp-3); border-top: 1px solid var(--hairline); }
  .status-hero-act { align-items: stretch; }
  .hero-next { align-items: flex-start; }
  .hero-hint { text-align: left; max-width: none; }
  .status-lower { grid-template-columns: minmax(0, 1fr); }
  .account-card .btn { width: auto; }
  .about-hero-side { padding-left: 0; border-left: 0; }
}
@media (max-width: 720px) {
  .wrap { padding: var(--sp-4) var(--sp-4) var(--sp-6); }
  .topbar-inner { padding: 10px 16px 0; }
  .topbar-nav { padding: 4px 16px 0; }
  .brand-sub { display: none; }
  .stat-grid { grid-template-columns: minmax(0, 1fr); }
  .metric-grid { grid-template-columns: minmax(0, 1fr); }
  .about-cols { grid-template-columns: minmax(0, 1fr); }
  .about-stats { grid-template-columns: minmax(0, 1fr); gap: var(--sp-3); }
  .about-stats .about-stat { border-left: 0; }
  .info-row { grid-template-columns: minmax(0, 1fr); gap: var(--sp-1); }
  .btn-lg { width: 100%; }
  .log-toolbar > input[type=text] { flex: 1 1 100%; }
  .save-bar { padding: var(--sp-3) var(--sp-3) var(--sp-3) var(--sp-4); }
}
@media (max-width: 480px) {
  body { font-size: 13.5px; }
  .wrap { padding: var(--sp-3) var(--sp-3) var(--sp-5); }
  .card { padding: var(--sp-4); border-radius: var(--r-card); }
  .fold-card { padding: 0; }
  .tablist { gap: 18px; }
  .save-bar { flex-direction: column; align-items: stretch; }
  .save-actions { justify-content: flex-end; }
  .log-meta { gap: var(--sp-2); font-size: 11px; }
}

@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after { animation-duration: 0.001ms !important; transition-duration: 0.001ms !important; }
}
.inline-check { display: inline-flex; align-items: center; gap: 6px; font-size: var(--fs-small); color: var(--text-2); }
.inline-check input { accent-color: var(--accent); }
input[type=checkbox] { accent-color: var(--accent); }

</style>
<script>
/* 首屏主题：默认 BakaXL 风（baka）；用户手动选过就以用户为准
   （在 <style> 之后、body 之前执行，避免闪烁） */
(function () {
  var theme = 'baka';
  try {
    var saved = localStorage.getItem('drcom-theme');
    if (saved === 'baka' || saved === 'dark' || saved === 'light') theme = saved;
  } catch (e) { /* 隐私模式下 localStorage 不可用，用默认主题 */ }
  document.documentElement.setAttribute('data-theme', theme);
})();
</script>
</head>
<body>
<a class="skip" href="#main">跳到主要内容</a>

<header class="topbar">
  <div class="topbar-inner">
    <div class="brand">
      <span class="brand-mark" aria-hidden="true"><img id="brand-logo" src="/branding/web-logo-64.png" alt=""></span>
      <span class="brand-text">
        <span class="brand-name">星尘闪连</span>
        <span class="brand-sub">Dr.COM 校园网自动登录</span>
      </span>
      <span class="ver-badge" id="ver-badge">v-</span>
    </div>
    <div class="topbar-actions">
      <span class="liveness" role="status" aria-live="polite" title="服务实时状态">
        <span class="dot dot-unknown dot-pulse" id="liveness-dot" aria-hidden="true"></span>
        <span id="liveness-text">连接中…</span>
      </span>
      <button class="icon-btn" id="btn-theme" type="button" aria-label="切换主题" title="切换主题">
        <svg class="theme-icon theme-icon-sun" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" aria-hidden="true">
          <circle cx="12" cy="12" r="4"></circle>
          <path d="M12 2v2M12 20v2M2 12h2M20 12h2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M19.1 4.9l-1.4 1.4M6.3 17.7l-1.4 1.4"></path>
        </svg>
        <svg class="theme-icon theme-icon-moon" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
          <path d="M20 14.5A8.5 8.5 0 1 1 9.5 4a7 7 0 0 0 10.5 10.5z"></path>
        </svg>
      </button>
    </div>
  </div>
  <div class="topbar-nav">
    <div class="tablist" role="tablist" aria-label="功能分区">
      <button class="tab" id="tab-status" role="tab" type="button" aria-selected="true" aria-controls="panel-status" data-tab="status"><span>状态</span><span class="tab-dot" id="tab-dot-status" hidden></span></button>
      <button class="tab" id="tab-config" role="tab" type="button" aria-selected="false" tabindex="-1" aria-controls="panel-config" data-tab="config"><span>配置</span><span class="tab-dot" id="tab-dot-config" hidden></span></button>
      <button class="tab" id="tab-log" role="tab" type="button" aria-selected="false" tabindex="-1" aria-controls="panel-log" data-tab="log"><span>日志</span><span class="tab-dot" id="tab-dot-log" hidden></span></button>
      <button class="tab" id="tab-about" role="tab" type="button" aria-selected="false" tabindex="-1" aria-controls="panel-about" data-tab="about"><span>关于</span><span class="tab-dot" id="tab-dot-about" hidden></span></button>
    </div>
  </div>
</header>

<main class="wrap" id="main">

  <!-- ============ 状态 ============ -->
  <section class="panel active" id="panel-status" role="tabpanel" aria-labelledby="tab-status" tabindex="-1">
    <div id="update-banner" class="update-banner" hidden>
      <div class="update-banner-icon" id="update-banner-icon" aria-hidden="true"><svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M12 19.5V6.9M6.2 12.4 12 6.6l5.8 5.8"/></svg></div>
      <div class="update-banner-body">
        <div class="update-banner-title" id="update-banner-title">检查更新...</div>
        <div class="update-banner-desc" id="update-banner-desc"></div>
        <div class="update-progress" id="update-progress" hidden>
          <div class="update-progress-bar" id="update-progress-bar" style="width:0%"></div>
        </div>
      </div>
      <button class="update-banner-action" id="update-banner-action" type="button" hidden></button>
      <button class="update-banner-dismiss" id="update-banner-dismiss" type="button" aria-label="关闭横幅"><svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M6.4 6.4 17.6 17.6M17.6 6.4 6.4 17.6"/></svg></button>
    </div>

    <!-- 横向 hero：左「状态词」/ 中「当前账号」/ 右「下次检查 + 立即登录」 -->
    <article class="card status-hero" id="card-online">
      <div class="status-hero-main">
        <div class="status-word" id="kpi-online">
          <span class="dot dot-unknown" id="kpi-online-dot" aria-hidden="true"></span>
          <span id="kpi-online-text">未知</span>
        </div>
        <p class="status-line" id="kpi-online-sub">登录结果：-</p>
      </div>
      <div class="hero-account" id="card-account">
        <span class="hero-account-label">当前账号</span>
        <span class="stat-value mono" id="kpi-account">-</span>
        <span class="stat-sub" id="kpi-account-sub">来自配置文件</span>
        <span class="hero-login-at">上次登录 <b class="mono" id="hero-last-login">-</b></span>
      </div>
      <div class="status-hero-act">
        <div class="hero-next">
          <span class="hero-next-label">下次检查</span>
          <span class="hero-next-time mono" id="kpi-next">未计划</span>
          <span class="hero-next-sub" id="kpi-next-sub">-</span>
        </div>
        <button class="btn btn-lg" id="btn-login" type="button">
          <span class="btn-spinner" aria-hidden="true"></span>
          <span id="btn-login-label">立即登录</span>
        </button>
        <span class="hero-hint" id="login-hint">点一下立即触发完整的检查与登录</span>
      </div>
    </article>

    <div class="stat-grid">
      <div class="card stat-card" id="card-net">
        <div class="stat-label">网络可达性</div>
        <div class="stat-value" id="kpi-net"><span class="dot dot-unknown" id="kpi-net-dot" aria-hidden="true"></span><span id="kpi-net-text">未知</span></div>
        <div class="stat-sub" id="kpi-net-sub">等待首次检查</div>
      </div>
      <div class="card stat-card" id="card-lastlogin">
        <div class="stat-label">上次登录</div>
        <div class="stat-value mono" id="kpi-lastlogin">从未</div>
        <div class="stat-sub" id="kpi-lastlogin-sub">尚无登录记录</div>
      </div>
      <div class="card stat-card" id="card-next">
        <div class="stat-label">下次检查</div>
        <div class="stat-value mono" id="kpi-next-tile">-</div>
        <div class="stat-sub" id="kpi-next-tile-sub">-</div>
      </div>
    </div>

    <!-- 错误只在 last_error 非空时出现（不再有「上次错误：无」的卡） -->
    <div class="banner banner-error" id="error-banner" hidden>
      <span class="banner-icon" aria-hidden="true"><svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3.4 2.6 20h18.8L12 3.4z"/><path d="M12 10.2v4.4M12 17.6v.1"/></svg></span>
      <div class="banner-body">
        <div class="banner-title">上次检查出错</div>
        <div class="banner-text"><span id="kpi-error"></span><span id="kpi-error-sub"></span></div>
      </div>
    </div>

    <div class="status-lower">
      <div class="facts">
        <div class="fact"><span class="fact-label">当前 Wi-Fi</span><span class="fact-value" id="status-ssid">读取中…</span></div>
        <div class="fact"><span class="fact-label">网络位置守卫</span><span class="fact-value" id="status-guard">-</span></div>
        <div class="fact"><span class="fact-label">服务运行时长</span><span class="fact-value mono" id="status-svc-uptime">-</span></div>
        <details class="diag fold facts-diag">
          <summary class="diag-summary">
            <span>近 7 天运行统计</span>
            <span class="diag-hint">在线率 · 掉线重登 · 恢复耗时 · 延迟</span>
            <span class="diag-caret" aria-hidden="true"><svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M6 9.5 12 15.5 18 9.5"/></svg></span>
          </summary>
          <div class="fold-body">
            <div class="metric-grid">
              <div class="metric" id="card-uptime"><div class="metric-label">在线率（近 7 天）</div><div class="stat-value" id="kpi-uptime">-</div><div class="stat-sub" id="kpi-uptime-sub">等待统计</div></div>
              <div class="metric" id="card-relogin"><div class="metric-label">掉线重登</div><div class="stat-value" id="kpi-relogin">-</div><div class="stat-sub" id="kpi-relogin-sub">近 7 天</div></div>
              <div class="metric" id="card-recover"><div class="metric-label">平均恢复耗时</div><div class="stat-value" id="kpi-recover">-</div><div class="stat-sub" id="kpi-recover-sub">从开始检查到登录成功</div></div>
              <div class="metric" id="card-latency"><div class="metric-label">当前延迟</div><div class="stat-value" id="kpi-latency">-</div><div class="stat-sub" id="kpi-latency-sub">到校园网关的 TCP 握手</div></div>
            </div>
          </div>
        </details>
      </div>

      <!-- 状态页只留「账号与密码」摘要；改账号 / 密码请去配置页 -->
      <aside class="card account-card" id="card-password">
        <div class="account-card-head">
          <h2 class="account-card-title">账号与密码</h2>
          <span class="badge badge-muted" id="pwd-badge">状态未知</span>
        </div>
        <dl class="account-card-body">
          <div class="account-row"><dt>账号</dt><dd id="cred-account">-</dd></div>
          <div class="account-row"><dt>密码</dt><dd id="cred-pwd">状态未知</dd></div>
        </dl>
        <button class="btn btn-secondary" id="btn-goto-config" type="button">去配置修改</button>
      </aside>
    </div>
  </section>

  <!-- ============ 配置（单列主表单，最大 760） ============ -->
  <section class="panel" id="panel-config" role="tabpanel" aria-labelledby="tab-config" tabindex="-1">
    <div class="cfg-wrap">

      <!-- (1) 账号与密码 -->
      <div class="card section set-card" id="card-credentials">
        <div class="section-head">
          <h2 class="section-title">账号与密码</h2>
          <p class="section-desc">登录校园网用的账号；密码只存在本机密码文件里。</p>
        </div>
        <div class="set-list">
          <div class="set-row">
            <div class="set-main">
              <label class="set-label" for="cfg-account">账号</label>
              <div class="set-hint" title="只填学号 / 工号本身；点「保存账号与密码」时留空 = 不改已保存的账号；页脚的「保存配置」要求这一项非空">学号 / 工号，纯数字；留空 = 不改（页脚保存需填）</div>
              <div class="err" id="err-account" role="alert"></div>
            </div>
            <div class="set-ctl"><input type="text" id="cfg-account" placeholder="学号 / 工号（纯数字）" autocomplete="off" spellcheck="false" inputmode="numeric"></div>
          </div>
          <div class="set-row">
            <div class="set-main">
              <label class="set-label" for="cfg-suffix">运营商</label>
              <div class="set-hint">宽带运营商不同，认证域名后缀也不同</div>
            </div>
            <div class="set-ctl">
              <select id="cfg-suffix">
                <option value="">校园用户（无后缀）</option>
                <option value="@yd">中国移动 @yd</option>
                <option value="@dx">中国电信 @dx</option>
                <option value="@lt">中国联通 @lt</option>
              </select>
            </div>
          </div>
          <div class="set-row">
            <div class="set-main">
              <label class="set-label" for="pwd-new">账户登录密码</label>
              <div class="set-hint">留空 = 不改密码</div>
            </div>
            <div class="set-ctl">
              <div class="pwd-field">
                <input type="password" id="pwd-new" autocomplete="new-password">
                <button class="pwd-toggle" type="button" data-pwd="pwd-new" aria-label="显示密码" title="显示密码"><svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2.5 12S6 5.8 12 5.8 21.5 12 21.5 12 18 18.2 12 18.2 2.5 12 2.5 12z"/><circle cx="12" cy="12" r="2.6"/></svg></button>
              </div>
            </div>
          </div>
          <div class="set-row">
            <div class="set-main">
              <label class="set-label" for="pwd-confirm">再次输入密码</label>
              <div class="set-hint">两次一致才保存</div>
              <div class="err" id="err-pwd" role="alert"></div>
            </div>
            <div class="set-ctl">
              <div class="pwd-field">
                <input type="password" id="pwd-confirm" autocomplete="new-password">
                <button class="pwd-toggle" type="button" data-pwd="pwd-confirm" aria-label="显示密码" title="显示密码"><svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2.5 12S6 5.8 12 5.8 21.5 12 21.5 12 18 18.2 12 18.2 2.5 12 2.5 12z"/><circle cx="12" cy="12" r="2.6"/></svg></button>
              </div>
            </div>
          </div>
        </div>
        <div class="field-foot" style="margin-top:var(--sp-4);">
          <span class="hint">保存后立即生效，无需重启服务。</span>
          <button class="btn btn-secondary" id="btn-save-pwd" type="button">保存账号与密码</button>
        </div>
        <div class="hint" id="cred-scope">保存范围：账号与运营商进本机配置；密码进当前生效的密码文件（当前方案有自己的密码就是它，否则公共 <span class="mono">password.txt</span>）——<b>密码永不写进配置文件</b>。</div>
      </div>

      <!-- (2) 认证网关 -->
      <div class="card section set-card" id="card-gateway">
        <div class="section-head">
          <h2 class="section-title">认证网关</h2>
          <p class="section-desc">校园网认证服务器地址与端口，以及本管理页面监听的端口。</p>
        </div>
        <div class="set-list">
          <div class="set-row">
            <div class="set-main">
              <label class="set-label" for="cfg-host">认证服务器地址</label>
              <div class="set-hint">认证网关的 IP 或域名</div>
              <div class="err" id="err-host" role="alert"></div>
            </div>
            <div class="set-ctl"><input type="text" id="cfg-host" placeholder="例如 172.16.80.3" autocomplete="off" spellcheck="false"></div>
          </div>
          <div class="set-row">
            <div class="set-main">
              <label class="set-label" for="cfg-port">认证端口</label>
              <div class="set-hint">1-65535，通常为 80</div>
              <div class="err" id="err-port" role="alert"></div>
            </div>
            <div class="set-ctl"><input type="number" id="cfg-port" min="1" max="65535" step="1" inputmode="numeric"></div>
          </div>
          <div class="set-row">
            <div class="set-main">
              <label class="set-label" for="cfg-ui-port">管理页面监听端口</label>
              <div class="set-hint">1024-65535，仅监听 127.0.0.1，默认 8848；改后需重启服务</div>
              <div class="err" id="err-ui-port" role="alert"></div>
            </div>
            <div class="set-ctl"><input type="number" id="cfg-ui-port" min="1024" max="65535" step="1" inputmode="numeric"></div>
          </div>
        </div>
      </div>

      <!-- (3) 自动化 -->
      <div class="card section set-card" id="card-auto">
        <div class="section-head">
          <h2 class="section-title">自动化</h2>
          <p class="section-desc">后台按间隔自动检查网络，掉线即重新登录。</p>
        </div>
        <div class="set-list">
          <div class="set-row">
            <div class="set-main">
              <span class="set-label">启用周期自检</span>
              <div class="set-hint">关闭后仅在启动时与手动点击时检查</div>
            </div>
            <div class="set-ctl">
              <label class="switch" for="cfg-auto-enabled">
                <input type="checkbox" id="cfg-auto-enabled">
                <span class="track" aria-hidden="true"></span>
                <span class="switch-label">启用周期自检</span>
              </label>
            </div>
          </div>
          <div class="set-row">
            <div class="set-main">
              <label class="set-label" for="cfg-auto-interval">检查间隔</label>
              <div class="set-hint">连续失败会自动退避（5 → 60 分钟）</div>
            </div>
            <div class="set-ctl">
              <select id="cfg-auto-interval">
                <option value="5">5 分钟</option>
                <option value="15">15 分钟</option>
                <option value="30">30 分钟</option>
                <option value="60">60 分钟</option>
                <option value="120">120 分钟</option>
              </select>
            </div>
          </div>
          <div class="set-row">
            <div class="set-main">
              <label class="set-label" for="cfg-network-timeout">网络等待超时（秒）</label>
              <div class="set-hint">每次检查等待校园网可达的最长时间，10-300 秒</div>
              <div class="err" id="err-timeout" role="alert"></div>
            </div>
            <div class="set-ctl"><input type="number" id="cfg-network-timeout" min="10" max="300" step="1" inputmode="numeric"></div>
          </div>
        </div>
      </div>

      <!-- (4) 网络位置守卫（进阶，默认折叠） -->
      <details class="card section set-card fold-card" id="card-guard">
        <summary class="fold-card-head">
          <span class="fold-card-title">网络位置守卫</span>
          <span class="fold-card-hint">进阶 · 只在校园网内登录</span>
          <span class="diag-caret" aria-hidden="true"><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M6 9.5 12 15.5 18 9.5"/></svg></span>
        </summary>
        <div class="fold-card-body">
          <div class="set-list">
            <div class="set-row">
              <div class="set-main">
                <span class="set-label">只在校园网内登录</span>
                <div class="set-hint" id="guard-summary-hint">Wi-Fi 名或本机网段命中任一白名单时才执行登录检查</div>
              </div>
              <div class="set-ctl">
                <label class="switch" for="cfg-guard-enabled">
                  <input type="checkbox" id="cfg-guard-enabled">
                  <span class="track" aria-hidden="true"></span>
                  <span class="switch-label">只在校园网内登录</span>
                </label>
              </div>
            </div>
            <div class="set-row set-row-block">
              <div class="set-main">
                <label class="set-label" for="cfg-guard-ssids">允许的 Wi-Fi 名称（SSID）</label>
                <div class="set-hint">逗号分隔（中英文都认）；留空 = 不按 Wi-Fi 判断</div>
              </div>
              <div class="set-ctl">
                <input type="text" id="cfg-guard-ssids" placeholder="例如 Campus-WiFi,Dorm-WiFi" autocomplete="off">
                <div class="ssid-bar">
                  <span>当前 Wi-Fi：<b id="ssid-now">读取中…</b></span>
                  <button type="button" id="ssid-refresh">重新读取</button>
                </div>
                <div class="ssid-chips" id="ssid-chips"></div>
              </div>
            </div>
            <div class="set-row set-row-block">
              <div class="set-main">
                <label class="set-label" for="cfg-guard-subnets">允许的网段（CIDR）</label>
                <div class="set-hint">逗号分隔；宿舍有线也适用。留空 = 不按网段判断</div>
                <div class="err" id="err-guard" role="alert"></div>
              </div>
              <div class="set-ctl">
                <input type="text" id="cfg-guard-subnets" placeholder="例如 172.16.0.0/12,10.0.0.0/8" autocomplete="off">
              </div>
            </div>
          </div>
        </div>
      </details>

      <!-- (5) 配置方案（进阶，默认折叠） -->
      <details class="card section set-card fold-card" id="card-profiles">
        <summary class="fold-card-head">
          <span class="fold-card-title">配置方案</span>
          <span class="fold-card-hint">进阶 · 按 Wi-Fi 名切换位置相关设置</span>
          <span class="badge badge-muted" id="profile-badge">未使用</span>
          <span class="diag-caret" aria-hidden="true"><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M6 9.5 12 15.5 18 9.5"/></svg></span>
        </summary>
        <div class="fold-card-body">
          <div class="hint" id="profile-hint" style="margin-top:0;">还没有方案 —— 调好配置后点下面的「用当前配置保存」建一个（例如「教室」「宿舍」「家里」）。</div>
          <div class="set-list" style="margin-top:var(--sp-3);">
            <div class="set-row">
              <div class="set-main">
                <label class="set-label" for="profile-select">选择方案</label>
                <div class="set-hint">切换方案只改「位置相关设置」，账号、密码、升级设置一律不动</div>
              </div>
              <div class="set-ctl"><select id="profile-select"></select></div>
            </div>
          </div>
          <div class="btn-row" style="margin-top:var(--sp-3);">
            <button class="btn btn-secondary" id="btn-profile-apply" type="button" disabled>应用选中方案</button>
            <button class="btn btn-danger" id="btn-profile-delete" type="button" disabled>删除选中方案</button>
            <label class="inline-check"><input type="checkbox" id="profile-auto-switch"> 按 Wi-Fi 名自动切换</label>
          </div>
          <div class="err" id="err-profile" role="alert"></div>
          <details class="diag fold">
            <summary class="diag-summary">
              <span>新建 / 覆盖方案</span>
              <span class="diag-hint">方案名 + 自动匹配的 Wi-Fi 名</span>
              <span class="diag-caret" aria-hidden="true"><svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M6 9.5 12 15.5 18 9.5"/></svg></span>
            </summary>
            <div class="fold-body">
              <div class="set-list">
                <div class="set-row set-row-block">
                  <div class="set-main">
                    <label class="set-label" for="profile-new-name">方案名</label>
                    <div class="set-hint">填了「自动匹配的 Wi-Fi 名」= 自动方案：打开自动切换后，一连上这个 Wi-Fi 就切过去</div>
                  </div>
                  <div class="set-ctl set-ctl-inline">
                    <input type="text" id="profile-new-name" style="flex:1 1 150px;" placeholder="方案名（例如 家里）" autocomplete="off" spellcheck="false" maxlength="24">
                    <input type="text" id="profile-match-ssids" style="flex:2 1 210px;" placeholder="自动匹配的 Wi-Fi 名（可选，逗号分隔）" autocomplete="off" spellcheck="false">
                    <div class="ssid-chips" style="margin:0;">
                      <button type="button" id="profile-use-current-ssid">用当前 Wi-Fi</button>
                    </div>
                    <button class="btn btn-secondary btn-sm" id="btn-profile-save" type="button">用当前配置保存</button>
                  </div>
                </div>
              </div>
            </div>
          </details>
          <details class="diag fold">
            <summary class="diag-summary">
              <span>选中方案的账号与密码</span>
              <span class="diag-hint" id="profile-cred-hint">选中方案后可在这里给它单独设账号 / 密码</span>
              <span class="diag-caret" aria-hidden="true"><svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M6 9.5 12 15.5 18 9.5"/></svg></span>
            </summary>
            <div class="fold-body">
              <div class="set-list">
                <div class="set-row">
                  <div class="set-main">
                    <label class="set-label" for="profile-account">账号</label>
                    <div class="set-hint">只填数字；留空 = 这个方案不带账号（沿用顶层的）</div>
                    <div class="err" id="err-profile-account" role="alert"></div>
                  </div>
                  <div class="set-ctl"><input type="text" id="profile-account" placeholder="学号 / 工号（纯数字）" autocomplete="off" spellcheck="false" inputmode="numeric"></div>
                </div>
                <div class="set-row">
                  <div class="set-main">
                    <label class="set-label" for="profile-suffix">运营商</label>
                    <div class="set-hint">宽带运营商不同，认证域名后缀也不同</div>
                  </div>
                  <div class="set-ctl">
                    <select id="profile-suffix">
                      <option value="">校园用户（无后缀）</option>
                      <option value="@yd">中国移动 @yd</option>
                      <option value="@dx">中国电信 @dx</option>
                      <option value="@lt">中国联通 @lt</option>
                    </select>
                  </div>
                </div>
                <div class="set-row">
                  <div class="set-main">
                    <label class="set-label" for="profile-pwd">该方案的专属密码</label>
                    <div class="set-hint">留空 = 不改；填了就写进 <span class="mono">password.&lt;方案名&gt;.txt</span></div>
                  </div>
                  <div class="set-ctl"><input type="password" id="profile-pwd" autocomplete="new-password"></div>
                </div>
                <div class="set-row">
                  <div class="set-main">
                    <label class="set-label" for="profile-pwd-confirm">再次输入密码</label>
                    <div class="set-hint">两次一致才保存</div>
                    <div class="err" id="err-profile-pwd" role="alert"></div>
                  </div>
                  <div class="set-ctl"><input type="password" id="profile-pwd-confirm" autocomplete="new-password"></div>
                </div>
              </div>
              <div class="field-foot" style="margin-top:var(--sp-4);">
                <label class="inline-check"><input type="checkbox" id="profile-pwd-clear"> 删除该方案的专属密码（改用公共密码）</label>
                <button class="btn btn-secondary" id="btn-profile-cred-save" type="button">保存到选中方案</button>
              </div>
            </div>
          </details>
        </div>
      </details>

      <!-- (6) 导入 / 导出（页面底部次要按钮行） -->
      <div class="config-io-row">
        <button class="btn btn-secondary" id="btn-config-export" type="button">导出配置</button>
        <button class="btn btn-secondary" id="btn-config-import" type="button">导入配置</button>
        <input type="file" id="config-import-file" accept=".zip" style="display:none">
        <span class="config-io-hint">备份 / 迁移用；导入后需重启服务生效</span>
      </div>

      <!-- 页脚操作栏：页面最后一个块（不吸底、不遮任何输入框） -->
      <footer class="save-bar" id="save-bar">
        <div class="save-status">
          <span class="save-dirty" id="config-dirty-dot" aria-hidden="true" hidden></span>
          <span id="config-state">配置在打开本页时读取</span>
        </div>
        <div class="save-actions">
          <button class="btn btn-secondary" id="btn-config-reset" type="button" disabled>撤销修改</button>
          <button class="btn btn-lg" id="btn-save-config" type="button"><span class="btn-spinner" aria-hidden="true"></span><span>保存配置</span></button>
        </div>
      </footer>
    </div>
  </section>

  <!-- ============ 日志 ============ -->
  <section class="panel" id="panel-log" role="tabpanel" aria-labelledby="tab-log" tabindex="-1">
    <div class="card log-window">
      <div class="log-window-bar">
        <span class="log-dots" aria-hidden="true"><i></i><i></i><i></i></span>
        <span class="log-window-title" id="log-file-name">campus_login.log</span>
        <span class="log-meta">
          <span id="log-count">0 行</span>
          <span id="log-offset">offset 0</span>
          <span id="log-size">0 字节</span>
          <span id="log-updated">未更新</span>
        </span>
      </div>
      <div class="log-toolbar">
        <!-- v2.1.7.0（issue #93 ①）：可切换日志文件（业务 / 升级 / 服务输出 / 安装 / 托盘） -->
        <select id="log-file" aria-label="选择要查看的日志文件" style="max-width:210px;" title="切换要查看的日志文件">
          <option value="campus_login.log">业务日志（campus_login.log）</option>
        </select>
        <!-- v2.1.9.0（issue #93 ⑦）：运行时日志级别 —— DEBUG 自动回落，避免日志被刷爆 -->
        <select id="log-runtime-level" aria-label="运行时日志级别（DEBUG 会自动回落）" style="max-width:150px;" title="运行时日志级别：DEBUG 仅排障用，到点自动回落到 INFO">
          <option value="info">日志级别：INFO</option>
          <option value="debug">日志级别：DEBUG</option>
        </select>
        <span id="log-runtime-hint" class="hint" style="white-space:nowrap;"></span>
        <input type="text" class="grow" id="log-filter" placeholder="过滤关键字（留空显示全部）" aria-label="日志关键字过滤" autocomplete="off" spellcheck="false">
        <div class="segctl" id="log-level-filter" role="group" aria-label="日志等级筛选">
          <button class="chip chip-level chip-active" data-level="" type="button" aria-pressed="true">全部</button>
          <button class="chip chip-level" data-level="info" type="button" aria-pressed="false">INFO</button>
          <button class="chip chip-level" data-level="debug" type="button" aria-pressed="false">DEBUG</button>
          <button class="chip chip-level" data-level="warning" type="button" aria-pressed="false">WARN</button>
          <button class="chip chip-level" data-level="error" type="button" aria-pressed="false">ERROR</button>
        </div>
        <button class="btn btn-secondary btn-sm" id="btn-log-refresh" type="button">刷新</button>
        <a class="btn btn-secondary btn-sm" href="/api/diagnostics" title="下载脱敏诊断包（各日志尾部 + 脱敏配置）">诊断包</a>
        <button class="btn btn-secondary btn-sm" id="btn-log-download" type="button">下载日志</button>
        <label class="switch" for="log-autoscroll">
          <input type="checkbox" id="log-autoscroll" checked>
          <span class="track" aria-hidden="true"></span>
          <span class="switch-label">自动滚动</span>
        </label>
      </div>
      <div class="log-box is-empty" id="log-box" role="log" aria-live="off" tabindex="0">暂无日志</div>
    </div>

    <div class="card section">
      <div class="section-head">
        <h2 class="section-title">日志占用与诊断包</h2>
        <p class="section-desc">各日志都会自动轮转（业务 5 MB × 3、升级 2 MB × 2、服务输出 1 MB、安装 / 托盘 1 MB），不必手动清理；上限见下方每条后面的括号。</p>
      </div>
      <div class="log-diag-cols">
        <div>
          <div class="stat-label">当前日志文件</div>
          <div id="log-list" class="hint" style="margin:6px 0 0;">正在读取日志占用...</div>
          <div class="btn-row" style="margin-top:12px;">
            <button class="btn btn-secondary btn-sm" id="btn-logs-refresh" type="button">刷新占用</button>
          </div>
        </div>
        <div>
          <div class="stat-label">诊断包（反馈问题时发这个）</div>
          <p class="hint" style="margin:6px 0 0;">
            版本 / 运行环境 / 服务状态 + 脱敏配置 + 各日志尾部（每个 ≤ 512 KB）。
            账号与 MAC 已打码、<strong>不含密码</strong>；校园网内网 IP 与 Wi-Fi 名保留（排障需要）。
          </p>
          <div class="btn-row" style="margin-top:12px;">
            <a class="btn btn-secondary btn-sm" href="/api/diagnostics">下载诊断包（已脱敏）</a>
          </div>
        </div>
      </div>
    </div>
  </section>

  <!-- ============ 关于 ============ -->
  <section class="panel" id="panel-about" role="tabpanel" aria-labelledby="tab-about" tabindex="-1">
    <!-- 版本区：一条横向卡（logo 40 + 名称 / 版本 / 代号 + 右侧启动于 / 已运行） -->
    <div class="card about-hero">
      <span class="about-mark" aria-hidden="true"><img id="about-logo" src="/branding/web-logo-64.png" alt=""></span>
      <div class="about-hero-main">
        <div class="about-name">星尘闪连</div>
        <div class="about-ver-row">
          <span class="about-ver" id="about-version">-</span>
          <span class="about-codename" id="about-codename"></span>
        </div>
        <p class="about-tagline">Dr.COM 校园网自动登录 · 全程本机运行，密码不出这台电脑</p>
        <p class="about-meta"><span class="badge badge-muted" id="about-mode-badge" title="">识别安装方式…</span></p>
      </div>
      <div class="about-hero-side">
        <div class="about-stat"><div class="about-stat-label">启动于</div><div class="about-stat-value" id="about-started">-</div></div>
        <div class="about-stat"><div class="about-stat-label">已运行</div><div class="about-stat-value mono" id="about-uptime">-</div></div>
      </div>
    </div>

    <!-- 更新：三列紧凑数据 + 结论 banner + 按钮行 + 进阶折叠 -->
    <div class="card section set-card" id="card-update">
      <div class="section-head">
        <h2 class="section-title">更新</h2>
        <p class="section-desc">检查 GitHub 最新版并一键升级；升级期间服务会短暂中断。</p>
      </div>
      <div class="about-stats">
        <div class="about-stat"><div class="about-stat-label">当前版本</div><div class="about-stat-value mono" id="about-upd-local">-</div></div>
        <div class="about-stat"><div class="about-stat-label">远端最新</div><div class="about-stat-value mono" id="about-upd-latest">-</div></div>
        <div class="about-stat"><div class="about-stat-label">最近一次检查</div><div class="about-stat-value" id="about-upd-checked">尚未检查</div></div>
      </div>
      <div class="about-callout" id="about-upd-callout">
        <span id="about-upd-icon" aria-hidden="true"></span>
        <span id="about-upd-result">还没检查过 —— 点下面的「立即检查更新」。</span>
      </div>
      <div class="btn-row" style="margin-top:var(--sp-4);">
        <button class="btn btn-secondary" id="btn-update-check-now" type="button">立即检查更新</button>
        <button class="btn btn-secondary" id="btn-update-install-now" type="button">立即升级</button>
        <button class="btn btn-secondary" id="btn-about-history" type="button">查看升级历史</button>
      </div>
      <p class="hint" style="margin-top:var(--sp-3);">升级前会自动停服务，约 30-60 秒后页面自动恢复。</p>

      <details class="diag fold">
        <summary class="diag-summary">
          <span>升级设置（进阶）</span>
          <span class="diag-hint">自动检查新版 · 检查间隔 · 磁盘余量</span>
          <span class="diag-caret" aria-hidden="true"><svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M6 9.5 12 15.5 18 9.5"/></svg></span>
        </summary>
        <div class="fold-body">
          <div class="set-list">
            <div class="set-row">
              <div class="set-main">
                <span class="set-label">启用自动升级（GitHub 检测）</span>
                <div class="set-hint">关闭后仅在启动时与手动点击时检查</div>
              </div>
              <div class="set-ctl">
                <label class="switch" for="cfg-auto-update-enabled">
                  <input type="checkbox" id="cfg-auto-update-enabled">
                  <span class="track" aria-hidden="true"></span>
                  <span class="switch-label">启用自动升级</span>
                </label>
              </div>
            </div>
            <div class="set-row">
              <div class="set-main">
                <label class="set-label" for="cfg-update-interval">自动检查间隔</label>
                <div class="set-hint">未认证的 GitHub API 限 60 次/小时</div>
              </div>
              <div class="set-ctl">
                <select id="cfg-update-interval">
                  <option value="6">6 小时</option>
                  <option value="12">12 小时</option>
                  <option value="24">24 小时</option>
                </select>
              </div>
            </div>
            <div class="set-row">
              <div class="set-main">
                <label class="set-label" for="cfg-update-disk">下载前最小剩余磁盘（MB）</label>
                <div class="set-hint">50-10240 MB，默认 200</div>
              </div>
              <div class="set-ctl"><input type="number" id="cfg-update-disk" min="50" max="10240" step="1" inputmode="numeric"></div>
            </div>
          </div>
          <div class="field-foot" style="margin-top:var(--sp-4);">
            <span class="hint">升级把服务弄挂时的退路在下面「回滚历史」里。</span>
            <button class="btn btn-secondary" id="btn-save-update-settings" type="button">保存升级设置</button>
          </div>
        </div>
      </details>

      <details class="diag fold">
        <summary class="diag-summary">
          <span>回滚历史（进阶）</span>
          <span class="diag-hint" id="rollback-hint">正在读取备份列表...</span>
          <span class="diag-caret" aria-hidden="true"><svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M6 9.5 12 15.5 18 9.5"/></svg></span>
        </summary>
        <div class="fold-body">
          <div class="set-list">
            <div class="set-row">
              <div class="set-main">
                <label class="set-label" for="rollback-version">回滚到版本</label>
                <div class="set-hint">只还原代码文件，配置与密码一律不动</div>
              </div>
              <div class="set-ctl set-ctl-inline">
                <select id="rollback-version" style="flex:1 1 160px;"></select>
                <button class="btn btn-secondary btn-sm" id="btn-rollback-now" type="button">回滚</button>
                <button class="btn btn-secondary btn-sm" id="btn-rollback-refresh" type="button">刷新</button>
              </div>
            </div>
          </div>
        </div>
      </details>

      <details class="diag fold">
        <summary class="diag-summary">
          <span>升级流水</span>
          <span class="diag-hint">logs/upgrade.log 尾部</span>
          <span class="diag-caret" aria-hidden="true"><svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M6 9.5 12 15.5 18 9.5"/></svg></span>
        </summary>
        <div class="fold-body">
          <div class="about-log-head">
            <span class="diag-hint" style="margin-left:0;">最近 14 行</span>
            <button class="btn btn-secondary btn-sm" id="btn-about-log-refresh" type="button">刷新</button>
          </div>
          <pre class="log-box mini" id="about-update-log">正在读取…</pre>
        </div>
      </details>
    </div>

    <div class="about-cols">
      <div class="card section">
        <div class="section-head">
          <h2 class="section-title">数据与文件位置</h2>
        </div>
        <dl class="info">
          <div class="info-row"><dt>配置文件</dt><dd id="about-config"><code class="path">-</code></dd></div>
          <div class="info-row"><dt>日志文件</dt><dd id="about-log"><code class="path">-</code></dd></div>
          <div class="info-row"><dt>数据目录</dt><dd id="about-data"><code class="path">-</code></dd></div>
        </dl>
      </div>

      <div class="card section">
        <div class="section-head">
          <h2 class="section-title">服务与维护</h2>
          <p class="section-desc">卸载的说法按识别出的安装方式给（安装包装的没有 uninstall.bat，源码部署的没有卸载器）。</p>
        </div>
        <div class="btn-row">
          <button class="btn btn-sm btn-secondary" id="btn-restart" type="button">重启服务</button>
          <button class="btn btn-sm btn-danger" id="btn-uninstall" type="button">卸载服务</button>
          <button class="btn btn-sm btn-secondary" id="btn-update-history" type="button">查看升级历史</button>
          <button class="btn btn-sm btn-secondary" id="btn-changelog" type="button">查看更新日志</button>
        </div>
        <p class="hint" id="admin-hint" style="margin-top:14px;"></p>
      </div>
    </div>
  </section>
</main>

<div class="toasts" id="toasts" role="region" aria-live="polite" aria-label="通知"></div>

<!-- v2.1.4.0：首次运行引导（OOBE）—— 装完第一次打开面板，三步把「账号 → 登录 → 完成」走完，
     不用先读 README 再自己找「状态」页那张「账户与登录密码」卡。
     只在「账号或密码还没配齐」时出现（后端 /api/oobe 判定），配好之后不再打扰；
     「稍后再说」只隐藏本次会话（sessionStorage），下次打开仍未配齐会再出现。 -->
<div class="update-modal oobe" id="oobe" hidden role="dialog" aria-modal="true" aria-labelledby="oobe-title">
  <div class="update-modal-backdrop" id="oobe-backdrop"></div>
  <div class="update-modal-card oobe-card" role="document">
    <div class="oobe-head">
      <div class="oobe-head-main">
        <h2 class="oobe-title" id="oobe-title">三步开始自动登录</h2>
        <p class="oobe-sub" id="oobe-sub">这台电脑还没配好账号与密码，填一次以后就由服务自动登录。</p>
      </div>
      <div class="oobe-steps" id="oobe-steps" aria-hidden="true">
        <span class="oobe-step-dot is-on"></span>
        <span class="oobe-step-dot"></span>
        <span class="oobe-step-dot"></span>
      </div>
    </div>

    <div class="oobe-body">
      <!-- 第 1 步：账号 / 运营商 / 密码 -->
      <div class="oobe-panel is-on" id="oobe-panel-1">
        <div class="field">
          <label for="oobe-account">账号（学号 / 工号）</label>
          <input type="text" id="oobe-account" class="cfg-lg" placeholder="纯数字，例如 2023123456" autocomplete="off" spellcheck="false" inputmode="numeric">
          <div class="hint">只填数字，不带运营商后缀</div>
          <div class="err" id="oobe-err-account" role="alert"></div>
        </div>
        <div class="field">
          <label for="oobe-suffix">运营商</label>
          <select id="oobe-suffix">
            <option value="">校园用户（无后缀）</option>
            <option value="@yd">中国移动 @yd</option>
            <option value="@dx">中国电信 @dx</option>
            <option value="@lt">中国联通 @lt</option>
          </select>
          <div class="hint">选错了通常提示「账号或密码错误」或「不在营业范围」</div>
        </div>
        <div class="field">
          <label for="oobe-pwd">账户登录密码</label>
          <input type="password" id="oobe-pwd" autocomplete="new-password">
          <div class="hint">只写进本机密码文件，不进配置文件、不上传</div>
        </div>
        <div class="field">
          <label for="oobe-pwd2">再次输入密码</label>
          <input type="password" id="oobe-pwd2" autocomplete="new-password">
          <div class="err" id="oobe-err-pwd" role="alert"></div>
        </div>
      </div>

      <!-- 第 2 步：保存并验证登录 -->
      <div class="oobe-panel" id="oobe-panel-2" hidden>
        <div class="oobe-status">
          <span class="oobe-spinner" id="oobe-spinner" aria-hidden="true"></span>
          <div class="oobe-status-main">
            <div class="oobe-status-title" id="oobe-verify-title">正在保存并验证登录…</div>
            <p class="oobe-status-desc" id="oobe-verify-desc">通常几秒内出结果；如果校园网要求先连 Wi-Fi，请确认已连上校园网。</p>
          </div>
        </div>
        <div class="oobe-result" id="oobe-result" hidden role="status">
          <div class="oobe-result-title" id="oobe-result-title"></div>
          <p class="oobe-result-desc" id="oobe-result-desc"></p>
        </div>
      </div>

      <!-- 第 3 步：完成 -->
      <div class="oobe-panel" id="oobe-panel-3" hidden>
        <div class="oobe-done-mark" aria-hidden="true">
          <svg width="34" height="34" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M4.5 12.5 9.5 17.5 19.5 6.8"/></svg>
        </div>
        <div class="oobe-status-title">已经配置好，服务会持续自动登录</div>
        <p class="oobe-status-desc">以后断线会自动重连；想改账号 / 密码，就在「配置」页的「账号与密码」里改。</p>
      </div>
    </div>

    <div class="oobe-foot">
      <button class="btn btn-secondary" id="oobe-skip" type="button">稍后再说</button>
      <div class="oobe-foot-main">
        <button class="btn btn-secondary" id="oobe-retry" type="button" hidden>重新验证</button>
        <button class="btn" id="oobe-next" type="button">下一步</button>
      </div>
    </div>
  </div>
</div>

<!-- v1.3 新增：升级历史弹窗（默认隐藏，由 JS 控制） -->
<div id="update-history-modal" class="update-modal" hidden role="dialog" aria-modal="true" aria-labelledby="update-history-title">
  <div class="update-modal-backdrop" id="update-history-backdrop"></div>
  <div class="update-modal-card card">
    <div class="section-head" style="display:flex;align-items:center;justify-content:space-between;gap:12px;">
      <h2 class="section-title" id="update-history-title">升级历史</h2>
      <button class="icon-btn" id="update-history-close" type="button" aria-label="关闭"><svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true"><path d="M6.4 6.4 17.6 17.6M17.6 6.4 6.4 17.6"/></svg></button>
    </div>
    <p class="hint" id="update-history-path" style="margin:0 0 10px;"></p>
    <pre class="update-modal-log" id="update-history-log">加载中…</pre>
    <div class="btn-row" style="margin-top:14px;justify-content:flex-end;">
      <button class="btn btn-secondary" id="update-history-refresh" type="button">刷新</button>
      <button class="btn" id="update-history-close-btn" type="button">关闭</button>
    </div>
  </div>
</div>

<!-- v2.0.0 新增：更新日志弹窗（默认隐藏，由 JS 控制） -->
<div class="changelog-modal" id="changelog-modal" hidden role="dialog" aria-modal="true" aria-labelledby="changelog-title">
  <div class="changelog-backdrop" id="changelog-backdrop"></div>
  <div class="changelog-dialog" role="document">
    <div class="changelog-header">
      <h2 class="changelog-title" id="changelog-title">更新日志</h2>
      <button class="changelog-close" id="changelog-close" type="button" aria-label="关闭"><svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true"><path d="M6.4 6.4 17.6 17.6M17.6 6.4 6.4 17.6"/></svg></button>
    </div>
    <pre class="changelog-body" id="changelog-body">加载中...</pre>
  </div>
</div>

<style>
/* ============================================================
   弹窗（升级历史 / 更新日志）— 与主样式同一套亚克力语言
   放在 body 末尾，避免影响首屏关键样式解析
   ============================================================ */
.update-modal { position: fixed; inset: 0; z-index: 200; display: flex; align-items: center; justify-content: center; padding: 24px; }
.update-modal[hidden] { display: none; }
.update-modal-backdrop {
  position: absolute; inset: 0;
  background: rgba(0, 0, 0, 0.32);
  backdrop-filter: saturate(140%) blur(16px);
  -webkit-backdrop-filter: saturate(140%) blur(16px);
  animation: modalFade 0.22s ease;
}
[data-theme="dark"] .update-modal-backdrop { background: rgba(0, 0, 0, 0.58); }
.update-modal-card {
  position: relative; z-index: 1;
  width: min(760px, 100%); max-height: 82vh;
  display: flex; flex-direction: column;
  background: var(--material-solid);
  border-radius: var(--r-xl);
  box-shadow: var(--shadow-pop);
  animation: modalRise 0.26s cubic-bezier(0.32, 0.72, 0, 1);
}
.update-modal-log {
  flex: 1 1 auto; min-height: 260px; max-height: 58vh; overflow: auto;
  background: var(--terminal); color: var(--terminal-text);
  border: 1px solid var(--hairline); border-radius: var(--r-md);
  padding: 14px 16px;
  font-size: 12.5px; line-height: 1.65; white-space: pre-wrap; word-break: break-all;
  margin: 0;
}
@keyframes modalFade { from { opacity: 0; } to { opacity: 1; } }
@keyframes modalRise { from { opacity: 0; transform: translateY(10px) scale(0.99); } to { opacity: 1; transform: none; } }

.changelog-modal { position: fixed; inset: 0; z-index: 300; display: flex; align-items: center; justify-content: center; padding: 24px; }
.changelog-modal[hidden] { display: none; }
.changelog-backdrop {
  position: absolute; inset: 0;
  background: rgba(0, 0, 0, 0.32);
  backdrop-filter: saturate(140%) blur(16px);
  -webkit-backdrop-filter: saturate(140%) blur(16px);
  animation: modalFade 0.22s ease;
}
[data-theme="dark"] .changelog-backdrop { background: rgba(0, 0, 0, 0.58); }
.changelog-dialog {
  position: relative; width: min(760px, 100%); max-height: 82vh;
  display: flex; flex-direction: column; overflow: hidden;
  background: var(--material-solid);
  border: 1px solid var(--hairline);
  border-radius: var(--r-xl);
  box-shadow: var(--shadow-pop);
  animation: modalRise 0.26s cubic-bezier(0.32, 0.72, 0, 1);
}
.changelog-header {
  display: flex; align-items: center; justify-content: space-between; gap: 12px;
  padding: 16px 18px; border-bottom: 1px solid var(--hairline);
}
.changelog-title { font-size: 16px; font-weight: 600; margin: 0; color: var(--text-strong); letter-spacing: -0.01em; }
.changelog-close, .update-modal-card .icon-btn {
  width: 32px; height: 32px; padding: 0;
  display: inline-flex; align-items: center; justify-content: center;
  background: var(--fill); border: 0; border-radius: 50%;
  color: var(--text-2); font-size: 13px; cursor: pointer;
  transition: background-color 0.16s, color 0.16s;
}
.changelog-close:hover, .update-modal-card .icon-btn:hover { background: var(--fill-2); color: var(--text); }
.changelog-body {
  flex: 1 1 auto; overflow: auto; padding: 18px 20px; margin: 0;
  font-size: 12.5px; line-height: 1.65; white-space: pre-wrap;
  color: var(--text); background: transparent;
}
/* v2.0.4.0：更新日志缺失时的兜底链接（后端返回 url 字段时才出现） */
.changelog-link {
  display: inline-block; margin-top: 12px;
  color: var(--accent); font-weight: 500; text-decoration: none;
}
.changelog-link:hover { text-decoration: underline; }

/* ============================================================
   v2.1.4.0：首次运行引导（OOBE）—— 复用上面弹窗的亚克力底与外层动画，
   只补卡片宽度 / 步骤点 / 内边距，不引入第二套视觉语言
   ============================================================ */
.oobe-card { width: min(560px, 100%); max-height: 88vh; overflow: auto; }
.oobe-head {
  display: flex; align-items: flex-start; justify-content: space-between; gap: 16px;
  padding: 22px 24px 0;
}
.oobe-title { margin: 0; font-size: 19px; font-weight: 600; color: var(--text-strong); letter-spacing: -0.01em; }
.oobe-sub { margin: 8px 0 0; font-size: 13px; color: var(--text-2); line-height: 1.5; }
.oobe-steps { display: flex; gap: 7px; padding-top: 8px; flex: none; }
.oobe-step-dot {
  width: 8px; height: 8px; border-radius: 50%;
  background: var(--fill-2);
  transition: background-color 0.2s ease, transform 0.2s ease;
}
.oobe-step-dot.is-on { background: var(--accent); transform: scale(1.15); }
.oobe-body { padding: 18px 24px 4px; }
.oobe-panel[hidden] { display: none; }
.oobe-foot {
  display: flex; align-items: center; justify-content: space-between; gap: 12px;
  padding: 16px 24px 22px;
}
/* .btn 自己是 inline-flex，会覆盖 hidden 属性的 display:none —— 引导页的
   「重新验证 / 下一步」按步骤切换显示，必须显式尊重 hidden。 */
.oobe .btn[hidden] { display: none; }
.oobe-foot-main { display: flex; gap: 10px; }
.oobe-status { display: flex; align-items: flex-start; gap: 14px; }
.oobe-spinner {
  flex: none; width: 18px; height: 18px; margin-top: 2px;
  border: 2px solid var(--accent-soft); border-top-color: var(--accent);
  border-radius: 50%;
  animation: oobeSpin 0.9s linear infinite;
}
@keyframes oobeSpin { to { transform: rotate(360deg); } }
.oobe-status-title { font-size: 15px; font-weight: 600; color: var(--text-strong); }
.oobe-status-desc { margin: 6px 0 0; font-size: 13px; color: var(--text-2); line-height: 1.5; }
.oobe-result { margin-top: 16px; padding: 12px 14px; border-radius: var(--r-md); background: var(--fill); }
.oobe-result-title { font-size: 13.5px; font-weight: 600; color: var(--text-strong); }
.oobe-result-desc { margin: 6px 0 0; font-size: 12.5px; color: var(--text-2); line-height: 1.5; }
.oobe-result.is-error { background: var(--err-fill); }
.oobe-result.is-error .oobe-result-title { color: var(--err); }
.oobe-done-mark {
  width: 56px; height: 56px; margin: 6px auto 14px;
  display: flex; align-items: center; justify-content: center;
  border-radius: 50%; background: var(--ok-fill); color: var(--ok);
}
#oobe-panel-3 { text-align: center; padding-bottom: 6px; }
</style>

<script>
(function () {
  'use strict';

  /* ============================================================
     分区 1/6 · 工具函数
     ============================================================ */
  var THEME_KEY = 'drcom-theme';
  var POLL_STATUS_MS = 3000;
  var POLL_LOG_MS = 2000;
  var LOG_MAX_LINES = 4000;

  function $(id) { return document.getElementById(id); }

  /* —— 图标（内联 SVG，替代 emoji：风格与系统线性图标一致，且不受 emoji 字体影响）—— */
  var _ICO = {
    check: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 6.4 9.6 16.8 4 11.2"/></svg>',
    cross: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6.2 6.2 17.8 17.8M17.8 6.2 6.2 17.8"/></svg>',
    warn: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3.4 2.6 20h18.8L12 3.4z"/><path d="M12 10.2v4.4M12 17.6v.1"/></svg>',
    info: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 11.2v5.4M12 7.8v.1"/></svg>',
    down: '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 4.5v12.6M6.2 11.6 12 17.4l5.8-5.8"/></svg>',
    search: '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="10.8" cy="10.8" r="6.4"/><path d="M15.6 15.6 20.4 20.4"/></svg>',
    gear: '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="3.3"/><path d="M12 2.6v3M12 18.4v3M2.6 12h3M18.4 12h3M5.3 5.3l2.1 2.1M16.6 16.6l2.1 2.1M18.7 5.3l-2.1 2.1M7.4 16.6l-2.1 2.1"/></svg>'
  };

  function esc(s) {
    if (s === null || s === undefined) return '';
    return String(s).replace(/[&<>"']/g, function (c) {
      return ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c];
    });
  }

  function text(el, v) { if (el) el.textContent = v; }

  /* 路径渲染（四轮修）：长路径以前在窄卡片里会被硬断出「…\config.js / on」这种
     半截文件名。现在把每一段（含末尾分隔符）包成 inline-block、只在分隔符之后换行；
     段本身超长时才退化成段内断字。这些都是元素，复制出来的仍是干净的整条路径。 */
  function pathHtml(p) {
    var parts = esc(p).split(/([\\/])/);
    var html = '';
    for (var i = 0; i < parts.length; i++) {
      html += '<span class="seg">' + parts[i] + '</span>' + (i % 2 ? '<wbr>' : '');
    }
    return '<code class="path">' + html + '</code>';
  }

  /* v2.1.3.13（审计 P3-3）：绝对路径不整条上屏 —— 只显示「…\最后两级」。
     窄卡片里 D:\Program Files\DrcomAutoLogin\logs\campus_login.log 会被折成三四行、
     甚至从文件名中间断开；完整路径放进 title（鼠标悬停 / 读屏可核对）。
     所有展示路径的地方都走这一个 helper，别各写一套。 */
  function shortPath(p) {
    var s = (p === null || p === undefined) ? '' : String(p).trim();
    if (!s) return '';
    var sep = s.indexOf('\\') >= 0 ? '\\' : '/';
    var parts = s.split(/[\\/]+/).filter(function (x) { return x; });
    if (!parts.length) return '';
    if (parts.length <= 2) return s;
    return '…' + sep + parts[parts.length - 2] + sep + parts[parts.length - 1];
  }

  /* 统一的路径展示口：折叠路径进内容，完整路径进 title（后端字段名不变，I5）。 */
  function showPath(el, p) {
    if (!el || !p) return;
    el.innerHTML = pathHtml(shortPath(p));
    el.title = String(p);
  }

  /* 窄格子里的日期值：把「日期」「时间」两段各自包成 .nb（nowrap，见 CSS），
     要折就折成两行，不再从 `-` 中间断开成三行。 */
  function isoValueHtml(iso) {
    var parts = fmtIso(iso).split(' ');
    var html = '';
    for (var i = 0; i < parts.length; i++) {
      html += (i ? ' ' : '') + '<span class="nb">' + esc(parts[i]) + '</span>';
    }
    return html;
  }

  function fmtIso(iso) {
    if (!iso) return '-';
    return String(iso).replace('T', ' ');
  }

  function fmtTimeOnly(iso) {
    if (!iso || typeof iso !== 'string') return '-';
    var i = iso.indexOf('T');
    var s = i >= 0 ? iso.slice(i + 1) : iso;
    return s.length >= 8 ? s.slice(0, 8) : s;
  }

  function fmtDuration(sec) {
    sec = Math.max(0, Math.floor(Number(sec) || 0));
    var d = Math.floor(sec / 86400);
    var h = Math.floor((sec % 86400) / 3600);
    var m = Math.floor((sec % 3600) / 60);
    var s = sec % 60;
    var out = [];
    if (d) out.push(d + ' 天');
    if (d || h) out.push(h + ' 小时');
    out.push(m + ' 分');
    out.push(s + ' 秒');
    return out.join(' ');
  }

  function fmtCountdown(sec) {
    sec = Math.max(0, Math.floor(Number(sec) || 0));
    var h = Math.floor(sec / 3600);
    var m = Math.floor((sec % 3600) / 60);
    var s = sec % 60;
    function pad(n) { return (n < 10 ? '0' : '') + n; }
    return (h > 0 ? pad(h) + ':' : '') + pad(m) + ':' + pad(s);
  }

  function fmtBytes(n) {
    n = Number(n) || 0;
    if (n < 1024) return n + ' 字节';
    if (n < 1048576) return (n / 1024).toFixed(1) + ' KB';
    return (n / 1048576).toFixed(2) + ' MB';
  }

  function nowClock() {
    var d = new Date();
    function pad(n) { return (n < 10 ? '0' : '') + n; }
    return pad(d.getHours()) + ':' + pad(d.getMinutes()) + ':' + pad(d.getSeconds());
  }

  /* Toast：右上角浮出，默认 3 秒自动消失 */
  function toast(msg, type, ms) {
    var box = $('toasts');
    if (!box) return;
    var el = document.createElement('div');
    var icon = type === 'success' ? _ICO.check : (type === 'error' ? _ICO.cross : (type === 'warn' ? _ICO.warn : _ICO.info));
    el.className = 'toast ' + (type || 'info');
    el.setAttribute('role', type === 'error' ? 'alert' : 'status');
    el.innerHTML = '<span class="toast-icon" aria-hidden="true">' + icon + '</span>' +
                   '<span class="toast-msg">' + esc(msg) + '</span>';
    /* 审计 P2-7：最多同时 3 条 —— 连点按钮 / Wi-Fi 药丸时别叠成一摞 */
    var alive = box.querySelectorAll('.toast:not(.out)');
    if (alive.length >= 3) {
      var oldest = alive[0];
      if (oldest && oldest.parentNode) oldest.parentNode.removeChild(oldest);
    }
    box.appendChild(el);
    var life = ms || 3000;
    setTimeout(function () { el.classList.add('out'); }, life);
    setTimeout(function () { if (el.parentNode) el.parentNode.removeChild(el); }, life + 260);
  }

  /* ============================================================
     分区 2/6 · API 客户端（路径 / 方法 / 字段严格对应后端）
     ============================================================ */
  /* 审计 P3-4：统一判断 HTTP 状态码。旧实现四个 helper 都只 r.json() ——
     非 2xx 的 JSON（{"ok": false, "error": "..."}）被当成成功解析，调用点再各自
     看 body.ok；漏看的调用点（例如 fetchLog 对 /api/log_tail 的 400）就把错误
     静默吞掉，界面既不报错也不刷新。现在非 2xx 一律 throw：
     Error 文案优先用 body.error（服务端已中文化），没有就用 HTTP 状态。 */
  function _readJsonResponse(r) {
    return r.json().catch(function () { return null; }).then(function (body) {
      if (!r.ok) {
        throw new Error((body && body.error) || ('请求失败（HTTP ' + r.status + '）'));
      }
      return body;
    });
  }

  function getJson(url) {
    return fetch(url, { cache: 'no-store' }).then(_readJsonResponse);
  }

  function postJson(url, body) {
    var opt = { method: 'POST', cache: 'no-store', headers: { 'Content-Type': 'application/json' } };
    if (body !== undefined) opt.body = JSON.stringify(body);
    return fetch(url, opt).then(_readJsonResponse);
  }

  /* v2.1.1.0：最近一次 /api/wifi 的结果（给「用当前 Wi-Fi」这类按钮复用） */
  var lastWifi = null;

  var API = {
    status: getJson.bind(null, '/api/status'),
    config: getJson.bind(null, '/api/config'),
    /* v2.1.1.0：当前 SSID + 已保存 / 可见的 Wi-Fi 名（给「点一下就填」用） */
    wifi: getJson.bind(null, '/api/wifi'),
    about: getJson.bind(null, '/api/about'),
    logPath: getJson.bind(null, '/api/log_file_path'),
    /* v2.1.7.0（issue #93 ①）：日志文件清单（含托盘日志 / 轮转档） */
    logs: getJson.bind(null, '/api/logs'),
    /* v2.1.9.0（issue #93 ⑦）：运行时日志级别（DEBUG 自动回落） */
    logLevelInfo: getJson.bind(null, '/api/log_level'),
    setLogLevel: function (level) { return postJson('/api/log_level', { level: level }); },
    logTail: function (offset, max, level, name) {
      var url = '/api/log_tail?offset=' + encodeURIComponent(offset) + '&max=' + encodeURIComponent(max);
      if (level) url += '&level=' + encodeURIComponent(level);
      if (name) url += '&name=' + encodeURIComponent(name);
      return getJson(url);
    },
    login: function () { return postJson('/api/login'); },
    saveConfig: function (cfg) { return postJson('/api/config', cfg); },
    savePassword: function (pwd) { return postJson('/api/password', { password: pwd }); },
    /* v2.1.3.0：账号 / 运营商 / 密码一次存（scope=current 状态页；scope=profile 方案） */
    saveCredentials: function (body) { return postJson('/api/credentials', body || {}); },
    /* v2.1.4.0：首次运行引导（OOBE）判定 —— 只读，按「账号 / 密码是否配齐」回答 */
    oobe: getJson.bind(null, '/api/oobe'),
    restart: function () { return postJson('/api/restart'); }
  };

  /* ============================================================
     分区 3/6 · 主题
     ============================================================ */
  /* 三种主题循环：BakaXL 风 → 亮色 → 暗色（不再跟随系统：默认就是 baka，跟随会把默认盖掉） */
  var THEMES = ['baka', 'light', 'dark'];
  var THEME_LABEL = { baka: '星尘主题', light: '亮色主题', dark: '暗色主题' };

  function applyTheme(theme, persist) {
    document.documentElement.setAttribute('data-theme', theme);
    var btn = $('btn-theme');
    if (btn) {
      var next = THEMES[(THEMES.indexOf(theme) + 1) % THEMES.length];
      btn.setAttribute('aria-label', '切换到' + THEME_LABEL[next]);
      btn.setAttribute('title', '当前：' + THEME_LABEL[theme] + '（点击切换）');
    }
    if (persist) {
      try { localStorage.setItem(THEME_KEY, theme); } catch (e) { /* 忽略隐私模式限制 */ }
    }
  }

  function currentTheme() {
    var t = document.documentElement.getAttribute('data-theme');
    return THEMES.indexOf(t) >= 0 ? t : 'baka';
  }

  function bindTheme() {
    /* 首屏先同步一次：按钮的 aria-label / title 要跟「当前真实主题」一致
       （三态之后光靠点击才更新会滞后一屏，读屏会念错） */
    applyTheme(currentTheme(), false);
    var btn = $('btn-theme');
    if (btn) {
      btn.addEventListener('click', function () {
        var next = THEMES[(THEMES.indexOf(currentTheme()) + 1) % THEMES.length];
        applyTheme(next, true);
        toast('已切换到' + THEME_LABEL[next], 'info', 2000);
      });
    }
  }

  /* ============================================================
     分区 4/6 · 状态刷新
     ============================================================ */
  var statusTimer = null;
  var countdownDeadline = null;
  var countdownAt = '';
  var loginWatch = null;

  function setDot(id, tone, pulse) {
    var el = $(id);
    if (!el) return;
    el.className = 'dot dot-' + tone + (pulse ? ' dot-pulse' : '');
  }

  function setLiveness(tone, msg, pulse) {
    setDot('liveness-dot', tone, pulse);
    text($('liveness-text'), msg);
  }

  function isNum(v) { return typeof v === 'number' && isFinite(v); }

  function renderStatus(s) {
    if (!s || typeof s !== 'object') { setLiveness('unknown', '状态未知', true); return; }

    /* —— 顶栏实时状态 —— */
    if (s.online === true) setLiveness('ok', '已登录', false);
    else if (s.online === false) setLiveness('err', '未登录', false);
    else setLiveness('unknown', '状态未知', true);

    /* —— 网络可达性（tile 1） —— */
    if (s.network_reachable === true) {
      setDot('kpi-net-dot', 'ok', false);
      text($('kpi-net-text'), '可达');
      $('kpi-net').className = 'stat-value tone-ok';
    } else if (s.network_reachable === false) {
      setDot('kpi-net-dot', 'err', false);
      text($('kpi-net-text'), '不可达');
      $('kpi-net').className = 'stat-value tone-err';
    } else {
      setDot('kpi-net-dot', 'unknown', true);
      text($('kpi-net-text'), '未知');
      $('kpi-net').className = 'stat-value tone-muted';
    }
    text($('kpi-net-sub'), '上次检查 ' + fmtTimeOnly(s.last_check_at));

    /* —— 在线状态（hero 左） —— */
    if (s.online === true) {
      setDot('kpi-online-dot', 'ok', false);
      text($('kpi-online-text'), '已登录');
      $('kpi-online').className = 'status-word tone-ok';
    } else if (s.online === false) {
      setDot('kpi-online-dot', 'err', false);
      text($('kpi-online-text'), '未登录');
      $('kpi-online').className = 'status-word tone-err';
    } else {
      setDot('kpi-online-dot', 'unknown', true);
      text($('kpi-online-text'), '未知');
      $('kpi-online').className = 'status-word tone-muted';
    }
    text($('kpi-online-sub'), '登录结果：' + (s.last_login_success === true ? '成功' : (s.last_login_success === false ? '失败' : '-')));

    /* —— 当前账号 + 上次登录时间（hero 中） —— */
    text($('kpi-account'), s.current_account ? s.current_account : '未配置');
    $('kpi-account').className = 'stat-value mono' + (s.current_account ? '' : ' tone-muted');
    text($('kpi-account-sub'), s.current_account ? '账号 + 运营商后缀' : '到「配置」页填写账号');
    text($('cred-account'), s.current_account ? s.current_account : '未配置');
    text($('hero-last-login'), s.last_login_at ? fmtIso(s.last_login_at).slice(5, 16) : '从未');

    /* —— 上次登录（tile 2） —— */
    $('kpi-lastlogin').innerHTML = s.last_login_at ? isoValueHtml(s.last_login_at) : '从未';
    $('kpi-lastlogin').className = 'stat-value mono' + (s.last_login_at ? '' : ' tone-muted');
    text($('kpi-lastlogin-sub'), s.last_login_at ? '最近一次登录尝试' : '尚无登录记录');

    /* —— 上次错误：只在有值时以浅红 banner 出现（不再有「上次错误：无」的卡） —— */
    var banner = $('error-banner');
    if (s.last_error) {
      if (banner) banner.hidden = false;
      text($('kpi-error'), s.last_error);
      text($('kpi-error-sub'), '发生于 ' + fmtTimeOnly(s.last_check_at));
    } else {
      if (banner) banner.hidden = true;
      text($('kpi-error'), '');
      text($('kpi-error-sub'), '');
    }

    /* —— 下次检查：记录截止时间，由前端每秒倒计时（不再请求后端） —— */
    if (s.next_check_at && isNum(s.next_check_in_sec)) {
      countdownDeadline = Date.now() + Math.max(0, s.next_check_in_sec) * 1000;
      countdownAt = s.next_check_at;
    } else {
      countdownDeadline = null;
      countdownAt = '';
    }
    tickCountdown();

    /* —— 底行紧凑信息：当前 Wi-Fi / 守卫 / 服务运行时长 —— */
    text($('status-ssid'), s.current_ssid ? s.current_ssid : '未连接 Wi-Fi');
    var guardEl = $('status-guard');
    if (guardEl) {
      if (s.guard_allowed === false) {
        text(guardEl, '已跳过（不在白名单）');
        guardEl.className = 'fact-value tone-warn';
      } else if (s.guard_allowed === true) {
        text(guardEl, '允许登录');
        guardEl.className = 'fact-value tone-ok';
      } else {
        text(guardEl, '未启用 / 未知');
        guardEl.className = 'fact-value tone-muted';
      }
    }
    if (isNum(s.service_uptime_sec)) {
      statusUptimeBase = { sec: Math.max(0, s.service_uptime_sec), at: Date.now() };
      renderStatusUptime();
    }

    /* —— 登录按钮 —— */
    if (loginWatch) {
      if (s.login_in_progress) loginWatch.sawProgress = true;
      /* 审计 P3-6：baseCheckAt 为 null（基线还没取到 / 取基线失败）时**不比** ——
         否则「null !== 上次检查时间」恒为真，登录刚触发就会误报「已完成」。 */
      else if (loginWatch.sawProgress ||
               (loginWatch.baseCheckAt && s.last_check_at &&
                s.last_check_at !== loginWatch.baseCheckAt)) {
        finishLogin('登录流程已完成，请查看上方状态与日志。', 'success');
      } else if (Date.now() > loginWatch.deadline) {
        finishLogin('等待登录结果超时，请查看日志确认。', 'warn');
      }
    }
    var btn = $('btn-login');
    if (btn) btn.disabled = !!s.login_in_progress || !!loginWatch;
  }

  function tickCountdown() {
    var el = $('kpi-next');
    if (!el) return;
    var tile = $('kpi-next-tile');
    if (countdownDeadline === null) {
      el.textContent = '未计划';
      el.className = 'hero-next-time mono tone-muted';
      text($('kpi-next-sub'), '周期自检未启用');
      if (tile) { tile.textContent = '未计划'; tile.className = 'stat-value mono tone-muted'; }
      text($('kpi-next-tile-sub'), '周期自检未启用或尚未排期');
      return;
    }
    var left = Math.max(0, Math.round((countdownDeadline - Date.now()) / 1000));
    var hm = fmtTimeOnly(countdownAt);
    if (hm.length > 5) hm = hm.slice(0, 5);
    el.textContent = hm;
    el.className = 'hero-next-time mono' + (left <= 10 ? ' tone-warn' : '');
    text($('kpi-next-sub'), '剩 ' + left + ' 秒');
    if (tile) {
      /* tile 里只放「还剩多久」（22:00 那种 mm:ss 会被误读成钟点） */
      var mins = Math.ceil(left / 60);
      tile.textContent = left < 60 ? (left + ' 秒') : (mins + ' 分钟');
      tile.className = 'stat-value mono' + (left <= 10 ? ' tone-warn' : '');
    }
    text($('kpi-next-tile-sub'), '预计 ' + hm + ' 执行');
  }

  /* v2.1.2.0 动效：数值/状态变了就眨一下 —— 每 3 秒轮询一次，光盯着数字很难发现变化。
     只在「文本真的变了」时触发；倒计时（kpi-next）刻意排除，否则每秒都在闪。 */
  var _lastSeen = {};
  var _FLASH_IDS = ['kpi-online-text', 'kpi-net-text', 'kpi-latency', 'kpi-account', 'kpi-uptime', 'kpi-error'];

  function markValues() {
    _FLASH_IDS.forEach(function (id) {
      var el = $(id);
      if (!el) return;
      var v = el.textContent;
      if (_lastSeen[id] !== undefined && _lastSeen[id] !== v) {
        var box = el.closest ? (el.closest('.status-word, .stat-value') || el) : el;
        box.classList.remove('flash');
        void box.offsetWidth;            /* 强制重排，动画才能重播 */
        box.classList.add('flash');
        if (id === 'kpi-online-text') {
          /* 登录状态变了：让首屏那张主卡也脉冲一圈（「通了 / 断了」要有存在感） */
          var card = $('card-online');
          if (card) { card.classList.remove('flash'); void card.offsetWidth; card.classList.add('flash'); }
        }
      }
      _lastSeen[id] = v;
    });
  }

  function pollStatus() {
    if (document.hidden) return;
    API.status().then(function (s) { renderStatus(s); markValues(); }).catch(function () {
      setLiveness('unknown', '服务无响应', true);
    });
  }

  function finishLogin(msg, type) {
    loginWatch = null;
    var btn = $('btn-login');
    if (btn) { btn.classList.remove('loading'); btn.disabled = false; }
    text($('btn-login-label'), '立即登录');
    text($('login-hint'), msg || '点一下立即触发完整的检查与登录');
    if (type) toast(msg, type);
  }

  function bindLogin() {
    var btn = $('btn-login');
    if (!btn) return;
    btn.addEventListener('click', function () {
      if (loginWatch) return;
      btn.classList.add('loading');
      btn.disabled = true;
      text($('btn-login-label'), '正在登录…');
      text($('login-hint'), '已提交登录请求，正在等待服务端返回结果…');
      loginWatch = {
        deadline: Date.now() + 120000,
        sawProgress: false,
        baseCheckAt: null
      };
      /* 审计 P3-6：先取「登录前」的 last_check_at 当基线，再触发登录（then 链）。
         以前 status 与 login 并行发，status 没回来时 baseCheckAt 还是 null，
         首个状态轮询就把「null !== last_check_at」当成登录完成。 */
      API.status().then(function (s) {
        if (loginWatch) loginWatch.baseCheckAt = (s && s.last_check_at) || null;
      }).catch(function () {
        /* 取不到基线就不比，交给 sawProgress / 120 秒超时收尾（绝不当「已完成」） */
      }).then(function () {
        return API.login();
      }).then(function (r) {
        if (r && r.triggered) {
          toast('已触发登录检查', 'success');
        } else if (r && r.reason === 'already_in_progress') {
          finishLogin('服务端已有登录流程在执行，请稍候。', 'warn');
        } else {
          finishLogin('登录请求被忽略：' + ((r && r.reason) || '未知原因'), 'warn');
        }
      }).catch(function () {
        finishLogin('登录请求失败，请检查服务是否在运行。', 'error');
      });
    });
  }

  function startStatusPolling() {
    if (statusTimer) return;
    pollStatus();
    statusTimer = setInterval(pollStatus, POLL_STATUS_MS);
  }

  /* ============================================================
     分区 5/6 · 配置读写
     ============================================================ */
  function clearErrors() {
    ['err-host', 'err-port', 'err-account', 'err-timeout', 'err-ui-port', 'err-pwd'].forEach(function (id) {
      text($(id), '');
    });
    ['cfg-host', 'cfg-port', 'cfg-account', 'cfg-network-timeout', 'cfg-ui-port', 'pwd-new', 'pwd-confirm'].forEach(function (id) {
      var el = $(id);
      if (el) el.classList.remove('is-invalid');
    });
  }

  function setFieldError(fieldId, errId, msg) {
    text($(errId), msg);
    var el = $(fieldId);
    if (el) el.classList.toggle('is-invalid', !!msg);
  }

  function isIntString(v) { return /^\d+$/.test(v); }
  function inRange(v, lo, hi) { var n = Number(v); return isFinite(n) && n >= lo && n <= hi; }

  function setPwdBadge(status) {
    var badge = $('pwd-badge');
    var set = (status === 'set');
    if (badge) {
      badge.textContent = set ? '已设置' : '未设置';
      badge.className = 'badge ' + (set ? 'badge-ok' : 'badge-err');
    }
    text($('cred-pwd'), set ? '已设置' : '未设置');
  }

  function loadConfig() {
    return API.config().then(function (c) {
      if (!c || typeof c !== 'object') throw new Error('bad payload');
      $('cfg-host').value = c.host || '';
      $('cfg-port').value = (typeof c.port === 'number') ? c.port : 80;
      $('cfg-account').value = c.account || '';
      $('cfg-suffix').value = c.suffix || '';
      $('cfg-auto-enabled').checked = !!c.auto_check_enabled;
      $('cfg-auto-interval').value = String(c.auto_check_interval_min || 30);
      $('cfg-network-timeout').value = c.network_wait_timeout_sec || 60;
      $('cfg-ui-port').value = c.ui_port || 8848;
      /* v2.0.5.0：网络位置守卫 */
      $('cfg-guard-enabled').checked = !!c.network_guard_enabled;
      $('cfg-guard-ssids').value = c.guard_allowed_ssids || '';
      $('cfg-guard-subnets').value = c.guard_allowed_subnets || '';
      loadWifi();                                   /* v2.1.1.0：顺便把当前 SSID 与候选名字读出来 */
      setPwdBadge(c.password_status);
      /* v2.1.3.13（审计 P3-14）：升级设置以前在 loadConfig 之外再发一次 /api/config
         （切一次配置页 = 两次请求）。现在合进同一次响应，只发一次。 */
      var au = $('cfg-auto-update-enabled');
      if (au) au.checked = !!c.auto_update_enabled;
      var iv = $('cfg-update-interval');
      if (iv) iv.value = String(c.update_check_interval_hours || 6);
      var diskEl = $('cfg-update-disk');
      if (diskEl) diskEl.value = String(c.update_min_free_disk_mb || 200);
      clearErrors();
      captureCfgBaseline();
    }).catch(function () {
      toast('读取配置失败，请稍后重试', 'error');
    });
  }

  /* v2.1.1.0：Wi-Fi 名「读出来 + 点一下就填」。
     背景：白名单与方案匹配名以前只能手打 —— 差一个字母就永远不命中，
     而用户完全不知道为什么守卫不生效。现在把当前 SSID 显示出来，
     并把「保存过的 / 附近可见的」名字做成可点的药丸，点一下就追加进输入框。 */
  function loadWifi() {
    var now = $('ssid-now');
    var chips = $('ssid-chips');
    if (!now || !chips) return;
    if (!now.dataset.bound) {                     /* 刷新按钮只绑一次 */
      var btn = $('ssid-refresh');
      if (btn) btn.addEventListener('click', loadWifi);
      now.dataset.bound = '1';
    }
    now.textContent = '读取中…';
    chips.textContent = '';
    API.wifi().then(function (w) {
      if (!w || w.ok === false) { now.textContent = '读不到'; return; }
      lastWifi = w;
      now.textContent = w.current ? w.current : '读不到（有线 / 没连 Wi-Fi）';
      var names = [];
      (w.known || []).forEach(function (n) { if (n && names.indexOf(n) < 0) names.push(n); });
      (w.visible || []).forEach(function (n) { if (n && names.indexOf(n) < 0) names.push(n); });
      if (!names.length) {
        var hint = document.createElement('span');
        hint.className = 'ssid-hint';
        hint.textContent = '没读到可选的 Wi-Fi 名，直接手填也行';
        chips.appendChild(hint);
        return;
      }
      names.forEach(function (name) {
        var btn = document.createElement('button');
        btn.type = 'button';
        btn.textContent = name;
        btn.addEventListener('click', function () { addSsidToGuard(name); });
        chips.appendChild(btn);
      });
    }).catch(function () { now.textContent = '读不到'; });
  }

  /* 把一个 SSID 追加进「允许的 Wi-Fi 名称」输入框（去重，中英文逗号都用） */
  function addSsidToGuard(name) {
    var box = $('cfg-guard-ssids');
    if (!box) return;
    var parts = box.value.replace(/，/g, ',').split(',').map(function (s) { return s.trim(); })
      .filter(function (s) { return s; });
    if (parts.indexOf(name) >= 0) { toast('“' + name + '”已经在里面了', 'success'); return; }
    parts.push(name);
    box.value = parts.join(',');
    toast('已加入：' + name, 'success');
  }

  function collectConfig() {
    return {
      host: $('cfg-host').value.trim(),
      port: parseInt($('cfg-port').value, 10),
      account: $('cfg-account').value.trim(),
      suffix: $('cfg-suffix').value,
      auto_check_enabled: $('cfg-auto-enabled').checked,
      auto_check_interval_min: parseInt($('cfg-auto-interval').value, 10),
      network_wait_timeout_sec: parseInt($('cfg-network-timeout').value, 10),
      ui_port: parseInt($('cfg-ui-port').value, 10),
      /* v2.0.5.0：网络位置守卫 */
      network_guard_enabled: $('cfg-guard-enabled').checked,
      guard_allowed_ssids: $('cfg-guard-ssids').value.trim(),
      guard_allowed_subnets: $('cfg-guard-subnets').value.trim()
    };
  }

  /* v2.1.4.0（审计 W-2）：只收集「关于 → 升级设置」折叠区的三项（后端按白名单合并） */
  function collectUpdateSettings() {
    return {
      auto_update_enabled: $('cfg-auto-update-enabled').checked,
      update_check_interval_hours: parseInt($('cfg-update-interval').value, 10),
      update_min_free_disk_mb: parseInt($('cfg-update-disk').value, 10)
    };
  }

  /* 纯前端校验，不通过则不发请求 */
  function validateConfig() {
    var ok = true;
    var host = $('cfg-host').value.trim();
    var port = $('cfg-port').value.trim();
    var account = $('cfg-account').value.trim();
    var timeout = $('cfg-network-timeout').value.trim();
    var uiPort = $('cfg-ui-port').value.trim();

    ['err-host', 'err-port', 'err-account', 'err-timeout', 'err-ui-port'].forEach(function (id) { text($(id), ''); });
    ['cfg-host', 'cfg-port', 'cfg-account', 'cfg-network-timeout', 'cfg-ui-port'].forEach(function (id) {
      var el = $(id); if (el) el.classList.remove('is-invalid');
    });

    if (!host) { setFieldError('cfg-host', 'err-host', '认证服务器地址不能为空'); ok = false; }
    if (!isIntString(port) || !inRange(port, 1, 65535)) {
      setFieldError('cfg-port', 'err-port', '端口必须是 1-65535 之间的整数'); ok = false;
    }
    if (!account) { setFieldError('cfg-account', 'err-account', '账号不能为空'); ok = false; }
    else if (!isIntString(account)) { setFieldError('cfg-account', 'err-account', '账号只能是数字（学号 / 工号）'); ok = false; }
    if (!isIntString(timeout) || !inRange(timeout, 10, 300)) {
      setFieldError('cfg-network-timeout', 'err-timeout', '超时必须是 10-300 之间的整数'); ok = false;
    }
    if (!isIntString(uiPort) || !inRange(uiPort, 1024, 65535)) {
      setFieldError('cfg-ui-port', 'err-ui-port', 'UI 端口必须是 1024-65535 之间的整数'); ok = false;
    }
    return ok;
  }

  /* 保存配置：配置页吸底条与「关于 → 更新 → 升级设置」共用同一份实现。
     为什么带 skipValidate：从「关于」保存升级设置时，认证服务器 / 账号可能还没填
     （新装用户先来这里开自动升级是常见路径），不该被「账号不能为空」拦住。 */
  function saveConfigFrom(btn, skipValidate) {
    if (!skipValidate && !validateConfig()) {
      toast('表单校验未通过，请修正标红字段', 'warn');
      return;
    }
    if (btn) { btn.disabled = true; btn.classList.add('loading'); }
    /* v2.1.4.0（审计 W-2）：关于页的「保存升级设置」只该提交升级三项。
       以前整表 collectConfig() 一起发：没打开过配置页时 host / port / timeout / ui_port
       都是空 → 后端校验必 400，「新装用户先开自动升级」这条路根本走不通。 */
    API.saveConfig(skipValidate ? collectUpdateSettings() : collectConfig()).then(function (r) {
      if (r && r.ok) {
        toast('配置已保存', 'success');
        cfgSavedAt = nowClock();
        captureCfgBaseline();
      } else {
        toast('保存失败：' + ((r && r.error) || '未知错误'), 'error');
      }
    }).catch(function (err) {
      toast('保存失败：' + ((err && err.message) || '请求失败，请检查服务状态'), 'error');
    }).then(function () { if (btn) { btn.disabled = false; btn.classList.remove('loading'); } });
  }

  /* v2.1.6.0（审计 P1-3）：保存账号 / 密码后只刷新凭据相关显示，*不* 整表重读配置。
     账号栏与运营商栏本身是配置的一部分 —— 保存成功后同步基线里的这两项，
     免得页脚把「刚保存的账号」还当成未保存改动。 */
  function refreshAfterCredentialSave(account, savedPwd) {
    if (account) {
      var sfx = $('cfg-suffix') ? $('cfg-suffix').value : '';
      text($('cred-account'), account + (sfx || ''));
      if (cfgBaseline) { cfgBaseline['cfg-account'] = account; cfgBaseline['cfg-suffix'] = sfx; }
    }
    if (savedPwd) setPwdBadge('set');
    renderCfgState();
  }

  function bindConfig() {
    var saveBtn = $('btn-save-config');
    if (saveBtn) saveBtn.addEventListener('click', function () { saveConfigFrom(saveBtn, false); });
    var saveUpd = $('btn-save-update-settings');
    if (saveUpd) saveUpd.addEventListener('click', function () { saveConfigFrom(saveUpd, true); });
    /* 审计 P2-4：输入框里按 Enter = 点对应的保存按钮（账号卡走「保存账号与密码」，
       配置页其余项走页脚「保存配置」；中文输入法组字期间的 Enter 不算） */
    document.addEventListener('keydown', function (ev) {
      if (ev.key !== 'Enter' || ev.isComposing) return;
      var t = ev.target;
      if (!t || t.tagName !== 'INPUT') return;
      if (t.type === 'checkbox' || t.type === 'radio' || t.type === 'file') return;
      if (t.closest && t.closest('#card-credentials')) {
        ev.preventDefault(); var pb = $('btn-save-pwd'); if (pb && !pb.disabled) pb.click();
      } else if (t.closest && t.closest('#panel-config')) {
        ev.preventDefault(); var cb = $('btn-save-config'); if (cb && !cb.disabled) cb.click();
      }
    });

    var pwdBtn = $('btn-save-pwd');
    if (pwdBtn) {
      pwdBtn.addEventListener('click', function () {
        /* v2.1.3.0：这张卡以前**只**存密码 —— 帐号 / 运营商在界面上能改、点了保存却没反应
           （「保存账户登录密码」只 POST /api/password）→ 看着像「改了没保存」。
           现在一次存三样：账号 + 运营商 + 密码（密码留空 = 不改）。 */
        var accEl = $('cfg-account');
        var account = accEl ? accEl.value.trim() : '';
        var suffix = $('cfg-suffix') ? $('cfg-suffix').value : '';
        var p1 = $('pwd-new').value;
        var p2 = $('pwd-confirm').value;
        text($('err-pwd'), '');
        if ($('err-account')) text($('err-account'), '');
        if (account && !isIntString(account)) {
          setFieldError('cfg-account', 'err-account', '账号只能是数字（学号 / 工号），或留空');
          return;
        }
        if (p1 || p2) {
          if (!p1) { setFieldError('pwd-new', 'err-pwd', '要改密码的话密码不能为空'); return; }
          if (p1 !== p2) { setFieldError('pwd-confirm', 'err-pwd', '两次输入的账户登录密码不一致'); return; }
        }
        /* v2.1.4.0（审计 W-1）：账号框留空 = 不改账号。
           以前空值也照样提交 → 把已保存的账号 / 运营商覆盖成空串（静默清空，
           下一轮周期检查就因「账号未设置」跳过登录）。 */
        if (!account && !p1) {
          setFieldError('pwd-new', 'err-pwd', '没有要保存的内容：请填账号或密码');
          return;
        }
        var body = { scope: 'current' };
        if (account) { body.account = account; body.suffix = suffix; }
        if (p1) body.password = p1;
        pwdBtn.disabled = true;
        API.saveCredentials(body).then(function (r) {
          if (r && r.ok) {
            toast(p1 ? '账号与密码已保存' : '账号已保存', 'success');
            $('pwd-new').value = '';
            $('pwd-confirm').value = '';
            clearErrors();
            /* v2.1.6.0（审计 P1-3）：这里以前整表 loadConfig() —— 同页「认证网关 / 自动化」
               里未保存的改动会被服务端旧值静默覆盖，脏标记也一起清掉。只刷新凭据相关显示。 */
            refreshAfterCredentialSave(account, p1 ? 'set' : '');
          } else {
            setFieldError('pwd-new', 'err-pwd', (r && r.error) || '保存失败');
          }
        }).catch(function (err) {
          setFieldError('pwd-new', 'err-pwd', (err && err.message) || '请求失败，请检查服务状态');
        }).then(function () { pwdBtn.disabled = false; });
      });
    }
  }

  /* ============================================================
     分区 5.5 · 配置页交互（v2.1.6.0 重做）
     —— 未保存提示 / 撤销修改 / 密码可见性 / 状态页「去配置」
     都只碰界面状态：不改 API、不改后端、不改任何存储逻辑。
     ============================================================ */
  var CFG_FORM_IDS = ['cfg-host', 'cfg-port', 'cfg-account', 'cfg-suffix',
    'cfg-auto-enabled', 'cfg-auto-interval', 'cfg-network-timeout', 'cfg-ui-port',
    'cfg-guard-enabled', 'cfg-guard-ssids', 'cfg-guard-subnets'];
  var cfgBaseline = null;
  var cfgSavedAt = '';

  function cfgFormSnapshot() {
    var o = {};
    CFG_FORM_IDS.forEach(function (id) {
      var el = $(id);
      if (!el) return;
      o[id] = (el.type === 'checkbox') ? !!el.checked : String(el.value);
    });
    return o;
  }

  function cfgSame(a, b) {
    if (!a || !b) return true;
    for (var i = 0; i < CFG_FORM_IDS.length; i++) {
      var k = CFG_FORM_IDS[i];
      if (String(a[k]) !== String(b[k])) return false;
    }
    return true;
  }

  function cfgHasUnsaved() { return !!cfgBaseline && !cfgSame(cfgFormSnapshot(), cfgBaseline); }

  /* 读取 / 保存成功后记一次基线：之后任何表单改动都会让页脚变成「有未保存改动」 */
  function captureCfgBaseline() { cfgBaseline = cfgFormSnapshot(); renderCfgState(); }

  function renderCfgState() {
    var dirty = cfgHasUnsaved();
    var dot = $('config-dirty-dot');
    if (dot) dot.hidden = !dirty;
    var reset = $('btn-config-reset');
    if (reset) reset.disabled = !dirty;
    var st = $('config-state');
    if (st) {
      st.textContent = dirty ? '有未保存改动'
        : (cfgSavedAt ? ('已保存 · ' + cfgSavedAt) : '已从服务端读取');
      st.classList.toggle('is-dirty', dirty);
    }
    /* 离开配置页时，页签上留一个小圆点（提示还有没保存的东西） */
    var tabDot = $('tab-dot-config');
    if (tabDot) tabDot.hidden = !dirty;
  }

  function applyCfgToForm(snap) {
    if (!snap) return;
    Object.keys(snap).forEach(function (id) {
      var el = $(id);
      if (!el) return;
      if (el.type === 'checkbox') el.checked = !!snap[id];
      else el.value = snap[id];
    });
  }

  function bindCfgDirty() {
    var panel = $('panel-config');
    if (!panel) return;
    function onEdit(ev) {
      var t = ev.target;
      if (!t || !t.id || CFG_FORM_IDS.indexOf(t.id) < 0) return;
      renderCfgState();
    }
    panel.addEventListener('input', onEdit);
    panel.addEventListener('change', onEdit);
    var reset = $('btn-config-reset');
    if (reset) reset.addEventListener('click', function () {
      if (!cfgBaseline) return;
      applyCfgToForm(cfgBaseline);
      clearErrors();
      renderCfgState();
      toast('已撤销未保存的修改', 'info', 2000);
    });
  }

  /* 密码框「显示 / 隐藏」：只切 input.type，不改校验、不改提交、不碰存储 */
  function bindPwdToggles() {
    var btns = document.querySelectorAll('.pwd-toggle');
    Array.prototype.forEach.call(btns, function (btn) {
      btn.addEventListener('click', function () {
        var el = $(btn.getAttribute('data-pwd'));
        if (!el) return;
        var show = el.type === 'password';
        el.type = show ? 'text' : 'password';
        btn.classList.toggle('is-on', show);
        btn.setAttribute('aria-label', show ? '隐藏密码' : '显示密码');
        btn.title = show ? '隐藏密码' : '显示密码';
      });
    });
  }

  /* 状态页「去配置修改」：切到配置页 + 聚焦账号输入框（并把它滚进视野） */
  function bindAccountSummary() {
    var btn = $('btn-goto-config');
    if (!btn) return;
    btn.addEventListener('click', function () {
      activateTab('config', false);
      var card = $('card-credentials');
      if (card && card.scrollIntoView) card.scrollIntoView({ block: 'center' });
      var el = $('cfg-account');
      if (el && el.focus) { try { el.focus(); el.select(); } catch (e) { /* 忽略 */ } }
    });
  }

  /* 状态页底行「服务运行时长」：/api/about 给一次，本地每秒走字 */
  var statusUptimeBase = null;
  function renderStatusUptime() {
    if (!statusUptimeBase) return;
    text($('status-svc-uptime'),
         fmtDuration(statusUptimeBase.sec + (Date.now() - statusUptimeBase.at) / 1000));
  }
  /* ============================================================
     分区 6/6 · 日志 / 关于 / 启动
     ============================================================ */
  var logOffset = 0;
  var logLines = [];
  var logTimer = null;
  var logUpdatedAt = null;
  var logLevel = '';  /* 当前等级筛选：'' 表示全部 */
  var logSeq = 0;     /* 审计 P3-5：请求序号 —— 只有最新一次请求的响应允许落地 */
  var logStick = true; /* v2.1.6.0（审计 P1-1）：用户是否停在日志底部（上滑 = 暂停吸底） */
  /* v2.1.7.0（issue #93 ①）：当前查看的日志文件；空 = 业务日志（旧行为） */
  var logFile = 'campus_login.log';

  function syncLogFileUi() {
    text($('log-file-name'), logFile || 'campus_login.log');
    var sel = $('log-file');
    if (!sel) return;
    var found = false;
    for (var i = 0; i < sel.options.length; i++) {
      if (sel.options[i].value === logFile) { found = true; break; }
    }
    if (!found) logFile = 'campus_login.log';
    sel.value = logFile;
  }

  function selectLogFile(name) {
    var next = String(name || '').trim() || 'campus_login.log';
    if (next === logFile) { syncLogFileUi(); return; }
    logFile = next;
    syncLogFileUi();
    /* 切换文件 = 换一条流：offset / 已加载行必须清掉，不能把两个文件拼在一起。 */
    logOffset = 0;
    logLines = [];
    if ($('log-box')) $('log-box').textContent = '正在读取日志...';
    reloadLog();
  }

  function loadLogFiles() {
    var sel = $('log-file');
    if (!sel) return Promise.resolve();
    return fetch('/api/logs', { cache: 'no-store', headers: { 'Accept': 'application/json' } })
      .then(function (r) { return r.json(); })
      .then(function (data) {
        var items = (data && data.ok && data.items) || [];
        var keep = logFile;
        sel.innerHTML = '';
        var seen = false;
        items.forEach(function (it) {
          var name = String(it.name || '');
          if (!name) return;
          var opt = document.createElement('option');
          opt.value = name;
          opt.textContent = (it.label ? it.label + '（' + name + '）' : name)
            + (it.size_h ? ' · ' + it.size_h : '');
          sel.appendChild(opt);
          if (name === keep) seen = true;
        });
        if (!items.length) {
          var only = document.createElement('option');
          only.value = 'campus_login.log';
          only.textContent = '业务日志（campus_login.log）';
          sel.appendChild(only);
        }
        logFile = seen ? keep : 'campus_login.log';
        syncLogFileUi();
      })
      .catch(function () { /* 读不到清单就保留默认业务日志 */ });
  }

  /* v2.1.9.0（issue #93 ⑦）：运行时日志级别 —— DEBUG 只排障用，服务端到点自动回落 */
  var logRuntimeLevel = 'info';
  var logRuntimeRemainSec = 0;
  var logRuntimeTimer = null;

  function renderRuntimeLevel() {
    var sel = $('log-runtime-level');
    if (sel && sel.value !== logRuntimeLevel) sel.value = logRuntimeLevel;
    var hint = $('log-runtime-hint');
    if (!hint) return;
    if (logRuntimeLevel === 'debug' && logRuntimeRemainSec > 0) {
      var m = Math.floor(logRuntimeRemainSec / 60);
      var s = logRuntimeRemainSec % 60;
      hint.textContent = 'DEBUG · 剩余 ' + m + ':' + (s < 10 ? '0' : '') + s + '（自动回落）';
    } else if (logRuntimeLevel === 'debug') {
      hint.textContent = 'DEBUG';
    } else {
      hint.textContent = '';
    }
  }

  function applyRuntimeLevelState(info) {
    if (info && typeof info.level === 'string') {
      logRuntimeLevel = info.level.toLowerCase() === 'debug' ? 'debug' : 'info';
    }
    logRuntimeRemainSec = Math.max(0, Number(info && info.remaining_sec) || 0);
    renderRuntimeLevel();
    if (logRuntimeTimer) { clearInterval(logRuntimeTimer); logRuntimeTimer = null; }
    if (logRuntimeLevel === 'debug') {
      logRuntimeTimer = setInterval(function () {
        if (logRuntimeRemainSec > 0) logRuntimeRemainSec -= 1;
        renderRuntimeLevel();
        if (logRuntimeRemainSec <= 0) {
          if (logRuntimeTimer) { clearInterval(logRuntimeTimer); logRuntimeTimer = null; }
          loadRuntimeLevel();
        }
      }, 1000);
    }
  }

  function loadRuntimeLevel() {
    return API.logLevelInfo().then(function (r) {
      if (r && r.ok) applyRuntimeLevelState(r);
      return r;
    }).catch(function () { return null; });
  }

  function setRuntimeLevel(level) {
    var sel = $('log-runtime-level');
    if (sel) sel.disabled = true;
    return API.setLogLevel(level).then(function (r) {
      if (!r || !r.ok) throw new Error((r && r.error) || '设置失败');
      applyRuntimeLevelState(r);
      toast(level === 'debug'
        ? '已开启 DEBUG（' + Math.round((r.auto_revert_sec || 600) / 60) + ' 分钟后自动回落到 INFO）'
        : '日志级别已恢复 INFO', 'info', 4000);
      return r;
    }).catch(function (err) {
      toast('切换日志级别失败：' + ((err && err.message) || '服务未响应'), 'error', 4000);
      loadRuntimeLevel();
      return null;
    }).then(function (res) {
      if (sel) sel.disabled = false;
      return res;
    });
  }

  function renderLog() {
    var box = $('log-box');
    if (!box) return;
    var keep = box.scrollTop;
    var keyword = ($('log-filter').value || '').trim().toLowerCase();
    var view = logLines;
    if (keyword) {
      view = logLines.filter(function (l) { return l.toLowerCase().indexOf(keyword) !== -1; });
    }
    box.textContent = view.length ? view.join('\n') : '暂无日志';
    box.className = 'log-box' + (view.length ? '' : ' is-empty');
    /* v2.1.6.0（审计 P1-1）：以前无条件吸底 —— 用户上滑看历史，每 2 秒轮询都会把视图拽回底部。
       现在只有「自动滚动开着 + 用户自己停在底部」才吸底；上滑即暂停，滚回底部自动恢复。 */
    box.scrollTop = ($('log-autoscroll').checked && logStick) ? box.scrollHeight : keep;
    text($('log-count'), (keyword ? view.length + ' / ' + logLines.length : view.length) + ' 行');
  }

  /* 增量拉取：只追加新内容，保留已有滚动位置。
     审计 P3-5：请求没回来时 logOffset 还没推进，2 秒后又发一次 —— 两个在途请求
     用的是同一个 offset，响应各自 concat → 同一段日志被重复追加。reloadLog(force)
     与在途请求交叉时还会错位 / 丢行。现在每次请求先领一个递增序号（logSeq），
     只有「最新序号」的响应才允许改 logLines / logOffset / 渲染；过期响应直接丢弃。
     这样即使服务器慢到两次请求都在飞，落地也只有最后一棒。 */
  function fetchLog(force) {
    if (document.hidden && !force) return Promise.resolve();
    var seq = ++logSeq;
    if (force) { logOffset = 0; logLines = []; }
    var reqOffset = logOffset;
    var reqFile = logFile;
    return API.logTail(reqOffset, 500, logLevel, reqFile).then(function (r) {
      if (seq !== logSeq) return;   /* 过期响应：已有更新的一次请求在路上 / 已落地 */
      if (!r || typeof r !== 'object') return;
      if (reqFile !== logFile) return;   /* 切过文件：旧文件的响应不许落地 */
      if (r.name && r.name !== logFile) { logFile = String(r.name); syncLogFileUi(); }
      var incoming = r.lines || [];
      if (incoming.length) {
        logLines = logLines.concat(incoming);
        if (logLines.length > LOG_MAX_LINES) logLines = logLines.slice(logLines.length - LOG_MAX_LINES);
      }
      if (isNum(r.next_offset)) logOffset = r.next_offset;
      logUpdatedAt = nowClock();
      renderLog();
      text($('log-offset'), 'offset ' + logOffset);
      text($('log-size'), fmtBytes(r.total_size || 0));
      text($('log-updated'), '更新于 ' + logUpdatedAt);
    }).then(function () { return true; }).catch(function () {
      if (seq !== logSeq) return false;   /* 过期请求的失败也别覆盖最新状态 */
      text($('log-updated'), '拉取失败');
      return false;   /* 审计 P2-6：把结果交给调用方，失败别再弹「刷新成功」 */
    });
  }

  function reloadLog() { return fetchLog(true); }

  function bindLog() {
    var filter = $('log-filter');
    if (filter) filter.addEventListener('input', renderLog);
    var auto = $('log-autoscroll');
    if (auto) auto.addEventListener('change', function () {
      if (auto.checked) { logStick = true; renderLog(); }
    });
    /* 用户一上滑就暂停吸底；滚回底部再恢复（不强行改用户的勾选） */
    var logBox = $('log-box');
    if (logBox) logBox.addEventListener('scroll', function () {
      logStick = logBox.scrollHeight - logBox.scrollTop - logBox.clientHeight <= 24;
    });
    var refresh = $('btn-log-refresh');
    if (refresh) refresh.addEventListener('click', function () {
      loadLogFiles();
      reloadLog().then(function (ok) {
        if (ok === false) toast('日志刷新失败（服务没响应？）', 'error', 4000);
        else toast('日志已刷新', 'success', 2000);
      });
    });
    /* v2.1.7.0（issue #93 ①）：切换要查看的日志文件 */
    var fileSel = $('log-file');
    if (fileSel) fileSel.addEventListener('change', function () { selectLogFile(fileSel.value); });
    /* v2.1.9.0（issue #93 ⑦）：切运行时日志级别（服务端保证自动回落） */
    var runtimeSel = $('log-runtime-level');
    if (runtimeSel) runtimeSel.addEventListener('change', function () { setRuntimeLevel(runtimeSel.value); });
    var dl = $('btn-log-download');
    if (dl) dl.addEventListener('click', function () {
      var a = document.createElement('a');
      a.href = '/api/log_download' + (logFile ? '?name=' + encodeURIComponent(logFile) : '');
      a.rel = 'noopener';
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      toast('已开始下载完整日志（' + logFile + '）', 'info', 2000);
    });
    /* —— 等级 chip 筛选：切 chip → 重拉（level 不同了 offset 不能再叠加） —— */
    var group = $('log-level-filter');
    if (group) {
      var chips = Array.prototype.slice.call(group.querySelectorAll('.chip-level'));
      chips.forEach(function (chip) {
        chip.addEventListener('click', function () {
          var picked = chip.getAttribute('data-level') || '';
          if (picked === logLevel) return;
          chips.forEach(function (c) {
            var on = c === chip;
            c.classList.toggle('chip-active', on);
            c.setAttribute('aria-pressed', on ? 'true' : 'false');
          });
          logLevel = picked;
          reloadLog();
        });
      });
    }
  }

  function startLogPolling() {
    if (logTimer) return;
    syncLogFileUi();
    loadRuntimeLevel();      /* v2.1.9.0：同步运行时日志级别（DEBUG 剩余时间 / 是否已回落） */
    loadLogFiles();          /* v2.1.7.0：先同步可切换的文件清单（失败也照旧看业务日志） */
    fetchLog(true);
    logTimer = setInterval(function () { fetchLog(false); }, POLL_LOG_MS);
  }

  /* v2.1.3.13（审计 P3-13）：离开「日志」页就停轮询 —— 以前 boot 无条件 start：
     用户在「状态 / 配置 / 关于」页时面板不可见，仍然每 2 秒拉一次日志。 */
  function stopLogPolling() {
    if (logTimer) { clearInterval(logTimer); logTimer = null; }
    if (logRuntimeTimer) { clearInterval(logRuntimeTimer); logRuntimeTimer = null; }
  }

  var uptimeBase = null; /* { sec: 服务端返回的秒数, at: 本地读取时刻 } */

  function loadAbout() {
    return API.about().then(function (r) {
      if (!r || typeof r !== 'object') return;
      text($('ver-badge'), 'v' + (r.version || '-') + (r.codename ? ' ' + r.codename : ''));
      if (r.version_full) $('ver-badge').setAttribute('title', r.version_full);
      /* v2.1.5.0：版本大卡 —— 版本号大字，代号单独一行小字 */
      text($('about-version'), 'v' + (r.version || '-'));
      text($('about-codename'), (r.codename || '') + (r.codename_cn ? '（' + r.codename_cn + '）' : ''));
      text($('about-started'), fmtIso(r.service_started_at));
      uptimeBase = { sec: Number(r.service_uptime_sec) || 0, at: Date.now() };
      text($('about-uptime'), fmtDuration(uptimeBase.sec));
      statusUptimeBase = { sec: uptimeBase.sec, at: uptimeBase.at };
      renderStatusUptime();
      if (r.install && r.install.mode) renderInstallMode(r.install);
      /* v2.1.3.13（P3-3）：三条绝对路径只上屏折叠路径（完整路径进 title） */
      showPath($('about-config'), r.config_file);
      showPath($('about-data'), r.data_dir);
      showPath($('about-log'), r.log_file);
    }).catch(function () {
      text($('about-version'), '读取失败');
      var vb = $('ver-badge');
      if (vb && vb.textContent === 'v-') vb.textContent = '版本未知';
    }).then(function () {
      /* /api/log_file_path 提供日志文件的绝对路径，作为权威来源优先展示 */
      return API.logPath().then(function (p) {
        showPath($('about-log'), p && p.path);
      }).catch(function () { /* 关于信息已由 /api/about 兜底 */ });
    });
  }

  /* —— v2.1.2.0：这份程序是怎么装的（安装包 / 源码）+ 更新结果与升流 —— */

  var installInfo = null;
  var INSTALL_MODE_TEXT = { installer: '安装包安装', source: '源码 / 绿色部署', unknown: '安装方式未识别' };

  /* 安装方式由后端按证据判定（程序目录里的 unins*.exe / 注册表卸载项 / .git …），
     前端只负责显示 —— 这样「卸载服务」才能按情形说对话，而不是永远一句写死的
     「运行 uninstall.bat」（安装包装的用户根本找不到那个文件）。 */
  function renderInstallMode(info) {
    installInfo = info;
    var badge = $('about-mode-badge');
    if (badge) text(badge, INSTALL_MODE_TEXT[info.mode] || INSTALL_MODE_TEXT.unknown);
    /* v2.1.2.0 四轮：判据不上屏（用户：这类说明是给我看的，不该出现在界面）——
       改成徽标的悬停提示，鼠标停上去仍能核对；判据本身照旧由 _detect_install_mode()
       返回、由断言盯着，功能一点没少。 */
    if (badge && info.evidence && info.evidence.length) {
      badge.setAttribute('title', '判据：' + info.evidence.join('；'));
    }
  }

  /* 「我点了检查更新，结果呢？」—— 结论用一条带色的结论条表示：
     进行中复用状态横幅那套文案（单一来源），空闲时按 last_check_at / latest_version /
     last_error 直接给结论；三种色调分别对应「好 / 谨慎 / 出错」。 */
  function renderAboutUpdate() {
    var localEl = $('about-upd-local');
    var atEl = $('about-upd-checked');
    var latestEl = $('about-upd-latest');
    var resEl = $('about-upd-result');
    var callout = $('about-upd-callout');
    var icon = $('about-upd-icon');
    if (!localEl || !resEl) return;

    function show(kind, svg, msg) {
      if (callout) callout.className = 'about-callout' + (kind ? ' is-' + kind : '');
      if (icon) icon.innerHTML = svg || '';
      text(resEl, msg);
    }

    return getUpdateJson('/api/update/status').then(function (r) {
      if (!r || typeof r !== 'object') { show('err', _ICO.cross, '读取失败（服务没响应？）'); return; }
      updateStateCache = r;
      text(localEl, 'v' + (r.local_version || '-'));
      text(latestEl, r.latest_version ? 'v' + r.latest_version : '未知');
      text(atEl, r.last_check_at ? fmtIso(r.last_check_at) : '尚未检查');
      /* 审计 P2-2：更新按钮跟着状态走 —— 已是最新时「立即升级」禁用；
         检查 / 下载 / 升级进行中两个按钮都禁用（以前能连点，后端回 409 才报错）。 */
      var checkBtn0 = $('btn-update-check-now');
      var installBtn0 = $('btn-update-install-now');
      if (checkBtn0) checkBtn0.disabled = !!r.state;
      if (installBtn0) installBtn0.disabled = !r.update_available || !!r.state;
      if (r.state) {
        renderUpdateBanner(r);
        var t = $('update-banner-title');
        var d = $('update-banner-desc');
        var kind = r.state === 'downloading' ? 'warn'
          : (r.state === 'upgrading' || r.state === 'error') ? 'err'
            : r.state === 'success' ? 'ok' : '';
        show(kind, r.state === 'success' ? _ICO.check : _ICO.gear,
             (t ? t.textContent : '') + (d && d.textContent ? '：' + d.textContent : ''));
      } else if (r.last_error) {
        show('err', _ICO.warn, '上次检查失败：' + r.last_error);
      } else if (r.update_available) {
        show('warn', _ICO.down, '发现新版本 v' + (r.latest_version || '?') + '（当前 v' +
             (r.local_version || '?') + '）—— 点下面的「立即升级」');
      } else if (r.last_check_at) {
        show('ok', _ICO.check, '已是最新' + (r.latest_version ? '（远端 v' + r.latest_version + '）' : ''));
      } else {
        show('', _ICO.search, '还没检查过 —— 点下面的「立即检查更新」。');
      }
    }).catch(function () { show('err', _ICO.cross, '读取失败（服务没响应？）'); });
  }

  /* 升流小窗：upgrade.log 尾部若干行，省得用户自己去翻文件 */
  function loadAboutLog() {
    var box = $('about-update-log');
    if (!box) return;
    box.textContent = '读取中…';
    getUpdateJson('/api/update/history').then(function (r) {
      var lines = (r && r.lines) || [];
      box.textContent = lines.length
        ? lines.slice(-14).join('\n')
        : '暂无升级流水（第一次自动升级成功后才会有）';
    }).catch(function () { box.textContent = '读取失败'; });
  }

  function bindAboutUpdate() {
    /* 「立即检查更新 / 立即升级」现在是关于页自己的按钮（#btn-update-check-now /
       #btn-update-install-now，从配置页整块搬过来的），绑定在 update 那一段里，
       这里不再需要「代理点击配置页按钮」的绕路写法。 */
    var btnHistory = $('btn-about-history');
    if (btnHistory) btnHistory.addEventListener('click', openUpdateHistoryModal);
    var btnLog = $('btn-about-log-refresh');
    if (btnLog) btnLog.addEventListener('click', loadAboutLog);
  }

  function bindAbout() {
    /* v2.1.2.0：原来这里会把「本机管理页面」链接改成本页地址 —— 「访问入口」整块已删
       （用户原话：「关于的访问入口有存在的必要吗」），本页地址栏里就有。 */
    var btnRestart = $('btn-restart');
    if (btnRestart) btnRestart.addEventListener('click', function () {
      if (!window.confirm('确认重启服务？服务会先停止再自动启动，本页面约 10~15 秒不可用，之后会自动恢复。')) return;
      API.restart().then(function (r) {
        toast((r && r.message) || '服务正在重启，3 秒后请刷新页面', 'success');
      }).catch(function (err) { toast((err && err.message) || '重启请求失败', 'error'); });
    });
    var btnUninstall = $('btn-uninstall');
    if (btnUninstall) btnUninstall.addEventListener('click', function () {
      /* v2.1.2.0：按安装方式说对话（以前永远一句「运行 uninstall.bat」，
         安装包装的用户根本没有那个文件）。判据也一并给出来，方便用户核对。 */
      var hint = (installInfo && installInfo.uninstall_hint)
        || '请以管理员身份运行程序目录下的 uninstall.bat 完成卸载。';
      var ev = installInfo && installInfo.evidence && installInfo.evidence.length
        ? '（判据：' + installInfo.evidence.join('；') + '）' : '';
      text($('admin-hint'), hint + ev);
    });
  }

  /* —— 标签页（分段控件，支持键盘左右方向键） —— */
  var currentTab = 'status';   /* v2.1.3.13（P3-13）：当前面板名，决定日志轮询启停 */

  function activateTab(name, focus) {
    var tabs = Array.prototype.slice.call(document.querySelectorAll('.tab'));
    tabs.forEach(function (t) {
      var on = t.dataset.tab === name;
      t.setAttribute('aria-selected', on ? 'true' : 'false');
      t.tabIndex = on ? 0 : -1;
      if (on && focus) t.focus();
    });
    ['status', 'config', 'log', 'about'].forEach(function (n) {
      var p = $('panel-' + n);
      if (p) p.classList.toggle('active', n === name);
    });
    currentTab = name;   /* v2.1.3.13（P3-13）：记住当前页，visibilitychange 靠它判断是否补拉日志 */
    /* v2.1.3.13（P3-13）：日志轮询跟着「日志」页走 —— 进入就开（顺手首拉），
       离开就停；其它页（状态 / 配置 / 关于）不再白白每 2 秒拉一次日志。 */
    if (name === 'log') startLogPolling();
    else stopLogPolling();
    /* v2.1.6.0：配置页有未保存改动时，切回来不重新读服务端（改动不会被静默冲掉） */
    if (name === 'config') { if (cfgHasUnsaved()) renderCfgState(); else loadConfig(); }
    else if (name === 'about') { loadAbout(); renderAboutUpdate(); }
  }

  function bindTabs() {
    var tabs = Array.prototype.slice.call(document.querySelectorAll('.tab'));
    tabs.forEach(function (tab, idx) {
      tab.addEventListener('click', function () { activateTab(tab.dataset.tab, false); });
      tab.addEventListener('keydown', function (ev) {
        var next = null;
        if (ev.key === 'ArrowRight' || ev.key === 'ArrowDown') next = (idx + 1) % tabs.length;
        else if (ev.key === 'ArrowLeft' || ev.key === 'ArrowUp') next = (idx - 1 + tabs.length) % tabs.length;
        else if (ev.key === 'Home') next = 0;
        else if (ev.key === 'End') next = tabs.length - 1;
        if (next === null) return;
        ev.preventDefault();
        activateTab(tabs[next].dataset.tab, true);
      });
    });
  }

  var _LOGO_STAR = '<svg width="20" height="20" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">'
    + '<path d="M12 2.2l1.9 6.1a2 2 0 0 0 1.3 1.3l6.1 1.9-6.1 1.9a2 2 0 0 0-1.3 1.3L12 20.8l-1.9-6.1a2 2 0 0 0-1.3-1.3L2.7 11.5l6.1-1.9a2 2 0 0 0 1.3-1.3L12 2.2z"/></svg>';

  /* 品牌图兜底：/branding/* 取不到（手工拷贝文件等）时改用内联星芒标记，避免破图。
     顶栏与「关于」页共用（关于页的图更大，按尺寸换一份 SVG）。 */
  function bindLogoFallback(img, size) {
    if (!img || !img.addEventListener) return;
    img.addEventListener('error', function () {
      var mark = img.parentNode;
      if (!mark) return;
      mark.style.color = 'var(--accent)';
      mark.innerHTML = size >= 32
        ? _LOGO_STAR.replace('width="20" height="20"', 'width="30" height="30"')
        : _LOGO_STAR;
    }, { once: true });
  }

  function bindBrand() {
    bindLogoFallback($('brand-logo'), 20);
    bindLogoFallback($('about-logo'), 40);
  }

  /* ============================================================
     分区 8 · 首次运行引导（OOBE，v2.1.4.0）
     ------------------------------------------------------------
     装完第一次打开面板的人，不该先读 README 才知道「账号 / 密码填哪」。
     这里用「三步」把最短成功路径走完：填账号密码 → 保存并验证登录 → 完成。
     判定交给后端 /api/oobe（账号或密码缺一 = 需要引导）：
       - 不落任何新状态文件 —— 配齐了自然不再出现，删密码 / 重装又会出现；
       - 「稍后再说」只在本标签页会话内隐藏（sessionStorage），不改配置；
       - 第 2 步失败可原地重试，退出去也能在「配置」页里手改。
     ============================================================ */
  var OOBE_DISMISS_KEY = 'drcom-oobe-dismissed';
  var OOBE_VERIFY_MS = 30000;   /* v2.1.6.2：验证时按 network_wait_timeout_sec 动态放宽（见 oobeVerify） */
  var oobeStep = 1;
  var oobeTimer = null;
  var oobeClosed = false;   /* 审计 P2-9：弹层被关掉后，迟到的验证回调不许再改界面 / 起轮询 */
  var oobeDeadline = 0;
  var oobeBaselineCheckAt = null;

  function oobeSetStep(step) {
    oobeStep = step;
    [1, 2, 3].forEach(function (n) {
      var panel = $('oobe-panel-' + n);
      if (panel) panel.hidden = (n !== step);
    });
    var dots = document.querySelectorAll('#oobe-steps .oobe-step-dot');
    for (var i = 0; i < dots.length; i++) {
      dots[i].className = 'oobe-step-dot' + (i < step ? ' is-on' : '');
    }
    var skip = $('oobe-skip');
    var next = $('oobe-next');
    var retry = $('oobe-retry');
    if (skip) skip.textContent = (step === 3) ? '关闭' : '稍后再说';
    if (retry) retry.hidden = (step !== 2);
    if (next) {
      next.hidden = (step === 2);
      next.textContent = (step === 3) ? '完成' : '下一步';
    }
    text($('oobe-sub'), step === 1
      ? '这台电脑还没配好账号与密码，填一次以后就由服务自动登录。'
      : (step === 2
          ? '正在用刚保存的账号试一次登录，成功后自动登录就配好了。'
          : '配置已经生效，之后开机与断线都会自动重连。'));
  }

  function oobePrefill() {
    API.status().then(function (s) {
      if (!s || oobeStep !== 1) return;
      var acc = String(s.current_account || '');
      if (!acc) return;
      var suffix = '';
      var at = acc.indexOf('@');
      if (at > 0) {
        suffix = acc.slice(at);
        acc = acc.slice(0, at);
      }
      var accEl = $('oobe-account');
      var sufEl = $('oobe-suffix');
      if (accEl && !accEl.value) accEl.value = acc;
      if (sufEl && suffix) sufEl.value = suffix;
    }).catch(function () { /* 预填失败不影响手填 */ });
  }

  function oobeOpen() {
    var el = $('oobe');
    if (!el || !el.hidden) return;
    oobeClosed = false;
    oobeSetStep(1);
    var accEl = $('oobe-account');
    var p1 = $('oobe-pwd');
    var p2 = $('oobe-pwd2');
    if (accEl) accEl.value = '';
    if (p1) p1.value = '';
    if (p2) p2.value = '';
    text($('oobe-err-account'), '');
    text($('oobe-err-pwd'), '');
    var result = $('oobe-result');
    if (result) { result.hidden = true; result.className = 'oobe-result'; }
    openModal(el, accEl);
    oobePrefill();
  }

  function oobeClose(dismiss) {
    oobeClosed = true;
    if (oobeTimer) { clearInterval(oobeTimer); oobeTimer = null; }
    var el = $('oobe');
    if (el) closeModal(el);
    if (dismiss) {
      try { sessionStorage.setItem(OOBE_DISMISS_KEY, '1'); } catch (e) { /* 隐私模式忽略 */ }
    }
  }

  function oobeSubmit() {
    var accEl = $('oobe-account');
    var account = accEl ? accEl.value.trim() : '';
    var suffix = $('oobe-suffix') ? $('oobe-suffix').value : '';
    var p1 = $('oobe-pwd') ? $('oobe-pwd').value : '';
    var p2 = $('oobe-pwd2') ? $('oobe-pwd2').value : '';
    text($('oobe-err-account'), '');
    text($('oobe-err-pwd'), '');
    if (!account) {
      setFieldError('oobe-account', 'oobe-err-account', '请先填账号（学号 / 工号）');
      return;
    }
    if (!isIntString(account)) {
      setFieldError('oobe-account', 'oobe-err-account', '账号只能是数字（学号 / 工号）');
      return;
    }
    if (!p1) {
      setFieldError('oobe-pwd', 'oobe-err-pwd', '请填账户登录密码');
      return;
    }
    if (p1 !== p2) {
      setFieldError('oobe-pwd2', 'oobe-err-pwd', '两次输入的密码不一致');
      return;
    }
    var btn = $('oobe-next');
    if (btn) btn.disabled = true;
    API.saveCredentials({ scope: 'current', account: account, suffix: suffix, password: p1 }).then(function (r) {
      if (!r || !r.ok) throw new Error((r && r.error) || '保存失败');
      if ($('oobe-pwd')) $('oobe-pwd').value = '';
      if ($('oobe-pwd2')) $('oobe-pwd2').value = '';
      oobeVerify();
    }).catch(function (err) {
      setFieldError('oobe-pwd', 'oobe-err-pwd', (err && err.message) || '保存失败');
    }).then(function () { if (btn) btn.disabled = false; });
  }

  function oobeVerify() {
    if (oobeClosed) return;
    if (oobeTimer) { clearInterval(oobeTimer); oobeTimer = null; }
    oobeSetStep(2);
    oobeBaselineCheckAt = null;
    var spinner = $('oobe-spinner');
    if (spinner) spinner.hidden = false;
    text($('oobe-verify-title'), '正在保存并验证登录…');
    text($('oobe-verify-desc'), '通常几秒内出结果；如果校园网要求先连 Wi-Fi，请确认已连上校园网。');
    var result = $('oobe-result');
    if (result) { result.hidden = true; result.className = 'oobe-result'; }
    /* v2.1.6.2（issue #92 顺带）：超时不能写死 30 秒 —— run_once 的 wait_network 最长可等
       network_wait_timeout_sec（默认 60 秒），一次「慢但合法」的首查会在 30 秒被误报成失败。
       读一次配置按「等待预算 + 15 秒」算；读不到配置就退回 30 秒默认值。 */
    OOBE_VERIFY_MS = 30000;
    oobeDeadline = Date.now() + OOBE_VERIFY_MS;
    API.config().then(function (c) {
      var waitSec = Number(c && c.network_wait_timeout_sec);
      if (!isFinite(waitSec) || waitSec <= 0) waitSec = 60;
      OOBE_VERIFY_MS = Math.max(30000, waitSec * 1000 + 15000);
      oobeDeadline = Date.now() + OOBE_VERIFY_MS;
    }).catch(function () { /* 读不到配置就按默认 30 秒 */ });
    API.status().then(function (s) {
      oobeBaselineCheckAt = (s && s.last_check_at) || '';
      return API.login();
    }).then(function (r) {
      if (r && r.triggered === false) {
        text($('oobe-verify-desc'), '服务正在跑这一轮检查，正在等它的结果…');
      }
    }).catch(function (err) {
      oobeFail('触发登录失败：' + ((err && err.message) || '请求失败'));
    });
    oobeTimer = setInterval(oobePoll, 1200);
    oobePoll();
  }

  function oobePoll() {
    if (oobeClosed || oobeStep !== 2) return;
    if (Date.now() > oobeDeadline) {
      oobeFail('等了 ' + Math.round(OOBE_VERIFY_MS / 1000) + ' 秒还没拿到登录结果');
      return;
    }
    API.status().then(function (s) {
      if (!s || oobeStep !== 2) return;
      if (s.online === true) { oobeDone(); return; }
      if (s.last_login_success === false
          && s.last_check_at && s.last_check_at !== oobeBaselineCheckAt
          && s.login_in_progress !== true) {
        oobeFail(String(s.last_error || '登录没有成功'));
      }
    }).catch(function () { /* 轮询失败不算失败：等下一跳 */ });
  }

  function oobeFail(msg) {
    if (oobeTimer) { clearInterval(oobeTimer); oobeTimer = null; }
    var spinner = $('oobe-spinner');
    if (spinner) spinner.hidden = true;
    text($('oobe-verify-title'), '这次没有验证成功');
    text($('oobe-verify-desc'), '账号 / 密码 / 运营商可能有一项不对；也可以先跳过，稍后在「配置」页里改。');
    var result = $('oobe-result');
    var title = $('oobe-result-title');
    var desc = $('oobe-result-desc');
    if (result) { result.hidden = false; result.className = 'oobe-result is-error'; }
    text(title, msg);
    text(desc, '详细原因同时写进了日志；点「重新验证」可以再试一次。');
  }

  function oobeDone() {
    if (oobeClosed) return;
    if (oobeTimer) { clearInterval(oobeTimer); oobeTimer = null; }
    if (oobeStep === 3) return;
    var spinner = $('oobe-spinner');
    if (spinner) spinner.hidden = true;
    oobeSetStep(3);
    try { sessionStorage.removeItem(OOBE_DISMISS_KEY); } catch (e) { /* 忽略 */ }
    loadConfig();
    pollStatus();
  }

  function oobeMaybeShow() {
    var dismissed = false;
    try { dismissed = sessionStorage.getItem(OOBE_DISMISS_KEY) === '1'; } catch (e) { /* 忽略 */ }
    if (dismissed) return;
    API.oobe().then(function (r) {
      if (!r || !r.needed) return;
      var el = $('oobe');
      if (el && el.hidden) oobeOpen();
    }).catch(function () { /* 读不到就不打扰首屏 */ });
  }

  function bindOobe() {
    var next = $('oobe-next');
    if (next) next.addEventListener('click', function () {
      if (oobeStep === 3) {
        oobeClose(false);
        toast('已配置完成，之后会自动登录', 'success');
        return;
      }
      if (oobeStep === 2) return;
      oobeSubmit();
    });
    var retry = $('oobe-retry');
    if (retry) retry.addEventListener('click', oobeVerify);
    var skip = $('oobe-skip');
    if (skip) skip.addEventListener('click', function () { oobeClose(true); });
    var backdrop = $('oobe-backdrop');
    if (backdrop) backdrop.addEventListener('click', function () { oobeClose(true); });
    document.addEventListener('keydown', function (ev) {
      var el = $('oobe');
      if (ev.key === 'Escape' && el && !el.hidden) oobeClose(true);
    });
  }

  function boot() {
    bindBrand();
    bindTheme();
    bindTabs();
    bindLogin();
    bindConfig();
    bindCfgDirty();
    bindPwdToggles();
    bindAccountSummary();
    bindLog();
    bindAbout();
    bindAboutUpdate();
    bindUpdate();
    bindOobe();

    startStatusPolling();
    /* v2.1.3.13（P3-13）：日志轮询不在 boot 启动 —— 只在「日志」页可见时轮询
       （参见 activateTab 的 startLogPolling / stopLogPolling）。 */
    startUpdatePolling();
    loadAbout();
    renderAboutUpdate();   /* 启动就把「更新」块的结论填上，切到「关于」不该先看到一排「-」 */
    loadAboutLog();        /* 升流小窗也一起读，省得用户点一下才看见内容 */
    /* v2.1.4.0（审计 W-1/W-2）：boot 必须先把配置灌进表单。
       以前只有「切到配置页」才 loadConfig()，而状态页凭据卡 / 关于页升级设置
       直接读这些表单 → 一打开页面就保存，账号、运营商、升级设置全是空值：
       账号被清空（自动登录停摆）、升级设置必然 400。
       现在首屏统一灌一次（顺带刷新密码徽标），用户不切页也能从正确状态开始。 */
    loadConfig();

    /* v2.1.4.0：首屏渲染完再问一次「要不要引导」，不挡首屏、不打断状态轮询 */
    oobeMaybeShow();

    setInterval(tickCountdown, 1000);
    setInterval(function () {
      if (document.hidden) return;
      if (uptimeBase) text($('about-uptime'), fmtDuration(uptimeBase.sec + (Date.now() - uptimeBase.at) / 1000));
      renderStatusUptime();
    }, 1000);

    document.addEventListener('visibilitychange', function () {
      if (document.hidden) return;
      pollStatus();
      if (currentTab === 'log') fetchLog(false);   /* 只有日志页才补拉日志（P3-13） */
      pollUpdate();
    });
  }

  /* ============================================================
     分区 7/7 · 自动升级（v1.3 新增）— 状态轮询 / 横幅渲染 / 按钮
     ============================================================ */
  var updateTimer = null;
  var updateStateCache = null;
  var updateSuccessHideAt = 0;
  var updateHideState = null;       /* 上一次渲染到的 state —— 只在「进入 success」时重置 7 秒计时（审计 P1-2） */
  var updateBannerDismissed = false; /* 用户点过 × / 知道了：同一状态周期内不再弹回来 */
  var POLL_UPDATE_MS = 5000;

  function getUpdateJson(url) {
    return fetch(url, { cache: 'no-store' }).then(_readJsonResponse);
  }
  function postUpdateJson(url, body) {
    var opt = { method: 'POST', cache: 'no-store', headers: { 'Content-Type': 'application/json' } };
    if (body !== undefined) opt.body = JSON.stringify(body);
    return fetch(url, opt).then(_readJsonResponse);
  }

  function renderUpdateBanner(data) {
    var banner = $('update-banner');
    if (!banner) return;
    var state = data && data.state;
    if (!state) {
      banner.hidden = true;
      updateHideState = null;
      updateBannerDismissed = false;
      return;
    }
    /* 审计 P1-2：以前每次轮询都重设 7 秒隐藏计时 → 横幅永远关不掉；点过「知道了」5 秒后又弹回。
       现在只在「状态发生变化」时重置计时与「已关闭」标记。 */
    if (state !== updateHideState) {
      updateHideState = state;
      updateBannerDismissed = false;
      if (state === 'success') updateSuccessHideAt = Date.now() + 7000;
    }
    if (updateBannerDismissed && state === 'success') { banner.hidden = true; return; }
    banner.hidden = false;
    banner.classList.remove('warn', 'error', 'success');
    var icon = $('update-banner-icon');
    var title = $('update-banner-title');
    var desc = $('update-banner-desc');
    var progress = $('update-progress');
    var pbar = $('update-progress-bar');
    var action = $('update-banner-action');
    action.hidden = true;
    progress.hidden = true;

    var ver = data.target_version || data.latest_version || '';
    var verStr = ver ? 'v' + ver : '';

    if (state === 'downloading') {
      banner.classList.add('warn');
      icon.innerHTML = _ICO.down;
      title.textContent = '正在下载新版本 ' + verStr;
      desc.textContent = data.progress_message || ('下载完成后将自动升级，服务将短暂中断约 60 秒');
      progress.hidden = false;
      pbar.style.width = (data.progress_pct || 0) + '%';
    } else if (state === 'checking') {
      icon.innerHTML = _ICO.search;
      title.textContent = '正在检查更新';
      desc.textContent = data.progress_message || '正在访问 GitHub API...';
    } else if (state === 'upgrading') {
      banner.classList.add('error');
      icon.innerHTML = _ICO.gear;
      title.textContent = '正在升级到 ' + verStr;
      desc.textContent = data.progress_message || '请稍候（约 60 秒）...';
    } else if (state === 'success') {
      banner.classList.add('success');
      icon.innerHTML = _ICO.check;
      title.textContent = '已升级到 ' + verStr;
      desc.textContent = data.progress_message || ('升级成功（' + fmtTimeOnly(data.last_check_at) + '）');
      action.hidden = false;
      action.textContent = '知道了';
      // v2.0.0 新增：在 action 按钮旁加一个「查看更新日志」快捷链接
      ensureChangelogShortcut(banner, action);
      /* 7 秒后自动隐藏（由上面的状态变化分支统一计时；服务端 5 分钟清理兜底） */
    } else if (state === 'error') {
      banner.classList.add('error');
      icon.innerHTML = _ICO.cross;
      title.textContent = '升级失败';
      desc.textContent = data.progress_message || data.last_error || '未知错误';
      action.hidden = false;
      action.textContent = '查看详情';
    } else {
      banner.hidden = true;
    }
  }

  function pollUpdate() {
    if (document.hidden) return;
    getUpdateJson('/api/update/status').then(function (r) {
      if (!r || typeof r !== 'object') return;
      updateStateCache = r;
      renderUpdateBanner(r);
      // 7 秒后自动隐藏绿 banner（前端兜底）
      if (r.state === 'success' && updateSuccessHideAt && Date.now() > updateSuccessHideAt) {
        updateBannerDismissed = true;   /* 自动隐藏后，同一状态周期内别再弹回来 */
        var bnr = $('update-banner');
        if (bnr) bnr.hidden = true;
      }
    }).catch(function () { /* 静默：升级状态非关键 */ });
  }

  function startUpdatePolling() {
    if (updateTimer) return;
    pollUpdate();
    updateTimer = setInterval(pollUpdate, POLL_UPDATE_MS);
  }

  function bindUpdate() {
    // 关闭按钮（仅 success / error 时有效）
    var dismiss = $('update-banner-dismiss');
    if (dismiss) dismiss.addEventListener('click', function () {
      updateBannerDismissed = true;
      var b = $('update-banner'); if (b) b.hidden = true;
    });
    // 横幅 action 按钮（success=知道了 → 隐藏；error=查看详情 → 打开历史弹窗）
    var action = $('update-banner-action');
    if (action) action.addEventListener('click', function () {
      var s = updateStateCache && updateStateCache.state;
      if (s === 'success') {
        updateBannerDismissed = true;
        var b = $('update-banner'); if (b) b.hidden = true;
      } else if (s === 'error') {
        openUpdateHistoryModal();
      }
    });
    // 升级历史按钮（关于面板）
    var btnHistory = $('btn-update-history');
    if (btnHistory) btnHistory.addEventListener('click', openUpdateHistoryModal);
    // 更新日志按钮（关于面板，v2.0.0 新增）
    var btnCl = $('btn-changelog');
    if (btnCl) btnCl.addEventListener('click', openChangelogModal);
    // 弹窗关闭
    var modalClose = $('update-history-close');
    var modalCloseBtn = $('update-history-close-btn');
    var backdrop = $('update-history-backdrop');
    function _closeModal() {
      closeModal($('update-history-modal'));
    }
    if (modalClose) modalClose.addEventListener('click', _closeModal);
    if (modalCloseBtn) modalCloseBtn.addEventListener('click', _closeModal);
    if (backdrop) backdrop.addEventListener('click', _closeModal);
    // 弹窗刷新
    var refreshBtn = $('update-history-refresh');
    if (refreshBtn) refreshBtn.addEventListener('click', function () {
      loadUpdateHistoryLines();
    });
    // ESC 关闭弹窗
    document.addEventListener('keydown', function (ev) {
      if (ev.key === 'Escape') {
        var m = $('update-history-modal');
        if (m && !m.hidden) closeModal(m);
        var cm = $('changelog-modal');
        if (cm && !cm.hidden) closeModal(cm);
      }
    });
    // 更新日志弹窗关闭按钮（v2.0.0 新增）
    var clClose = $('changelog-close');
    var clBackdrop = $('changelog-backdrop');
    if (clClose) clClose.addEventListener('click', closeChangelogModal);
    if (clBackdrop) clBackdrop.addEventListener('click', closeChangelogModal);
  }

  function loadUpdateHistoryLines() {
    var log = $('update-history-log');
    if (log) log.textContent = '加载中…';
    return getUpdateJson('/api/update/history').then(function (r) {
      if (!r || typeof r !== 'object') {
        if (log) log.textContent = '加载失败';
        return;
      }
      if (r.path) {
        /* v2.1.3.13（P3-10 / P3-3）：/api/update/history 的 path 字段保留不变，
           前端只显示折叠路径（完整路径进 title）。 */
        var p = $('update-history-path');
        if (p) {
          p.textContent = '日志路径：' + shortPath(r.path);
          p.title = String(r.path);
        }
      }
      var lines = r.lines || [];
      if (log) {
        log.textContent = lines.length ? lines.join('\n') : '（暂无升级日志）';
        log.scrollTop = log.scrollHeight;
      }
    }).catch(function () {
      if (log) log.textContent = '加载失败，请稍后重试';
    });
  }

  /* ============================================================
     弹窗焦点管理（审计 P3-12）
     两个弹窗以前只切 hidden：打开后焦点还留在背景按钮上（Tab 会继续走到背景控件），
     关闭后焦点也回不到触发它的按钮 —— 键盘 / 读屏用户基本没法用。
     统一走这一对 helper：打开时记住触发元素并把焦点送到「关闭」按钮，
     关闭时把焦点还给触发元素（opener 可显式传入，默认用打开时记住的那个）。
     ============================================================ */
  function openModal(el, focusEl) {
    if (!el) return;
    el._modalOpener = document.activeElement || null;
    el.hidden = false;
    if (focusEl && typeof focusEl.focus === 'function') {
      try { focusEl.focus(); } catch (e) { /* 元素不可聚焦时忽略 */ }
    }
  }

  function closeModal(el, opener) {
    if (!el) return;
    el.hidden = true;
    var back = opener || el._modalOpener;
    el._modalOpener = null;
    if (back && typeof back.focus === 'function') {
      try { back.focus(); } catch (e) { /* 触发元素已不在文档里时忽略 */ }
    }
  }

  function openUpdateHistoryModal() {
    var m = $('update-history-modal'); if (!m) return;
    openModal(m, $('update-history-close'));
    loadUpdateHistoryLines();
  }

  // —— 更新日志（v2.0.0 新增）——
  function openChangelogModal() {
    var modal = $('changelog-modal');
    var body = $('changelog-body');
    if (!modal || !body) return;
    body.textContent = '加载中...';
    openModal(modal, $('changelog-close'));
    fetch('/api/changelog').then(function (r) { return r.json(); }).then(function (data) {
      if (data && data.content) {
        body.textContent = data.content;
        return;
      }
      // v2.0.4.0：安装包未随附 CHANGELOG.md 时给中文提示 + 可点的仓库链接
      // （后端 eula.py 在找不到文件时返回 url 字段；用 DOM API 拼装，不拼字符串 HTML）
      body.textContent = '加载失败：' + ((data && data.error) || '未知错误');
      var url = (data && data.url) || '';
      if (!url) return;
      var link = document.createElement('a');
      link.className = 'changelog-link';
      link.href = url;
      link.target = '_blank';
      link.rel = 'noopener noreferrer';
      link.textContent = '在仓库查看完整更新日志 →';
      body.appendChild(link);
    }).catch(function () {
      body.textContent = '请求失败，请检查服务状态';
    });
  }

  function closeChangelogModal() {
    closeModal($('changelog-modal'));
  }

  // 在升级成功横幅 action 按钮旁动态插入一个「查看更新日志」快捷链接
  function ensureChangelogShortcut(banner, action) {
    if (!banner || !action) return;
    var link = banner.querySelector('.changelog-shortcut');
    if (link) return;
    link = document.createElement('button');
    link.className = 'update-banner-link changelog-shortcut';
    link.type = 'button';
    link.textContent = '查看更新日志';
    link.style.cssText = 'margin-left:8px;background:transparent;border:0;color:var(--accent);cursor:pointer;font-size:13px;text-decoration:none;padding:6px 2px;';
    link.addEventListener('click', function (ev) {
      ev.stopPropagation();
      openChangelogModal();
    });
    if (action.parentNode) {
      action.parentNode.insertBefore(link, action.nextSibling);
    }
  }

  /* —— 把升级字段纳入 collectConfig —— */
  /* v2.1.3.13（P3-14）：升级字段的「读」已合进 loadConfig 的唯一一次 /api/config，
     这里只剩「写」：保存时把三项拼进表单 payload。 */
  var _origCollectConfig = collectConfig;
  collectConfig = function () {
    var cfg = _origCollectConfig();
    cfg.auto_update_enabled = !!(($('cfg-auto-update-enabled') || {}).checked);
    var iv = parseInt(($('cfg-update-interval') || {}).value, 10);
    cfg.update_check_interval_hours = (iv === 12 || iv === 24) ? iv : 6;
    var disk = parseInt(($('cfg-update-disk') || {}).value, 10);
    cfg.update_min_free_disk_mb = (typeof disk === 'number' && !isNaN(disk) && disk >= 50 && disk <= 10240) ? disk : 200;
    return cfg;
  };

  // —— 配置导入导出 ——
  (function () {
    var exportBtn = $('btn-config-export');
    if (exportBtn) exportBtn.addEventListener('click', function () {
      window.location.href = '/api/config/export';
    });
    var importBtn = $('btn-config-import');
    var fileInput = $('config-import-file');
    if (importBtn && fileInput) {
      importBtn.addEventListener('click', function () { fileInput.click(); });
      fileInput.addEventListener('change', function () {
        var f = fileInput.files && fileInput.files[0];
        if (!f) return;
        toast('正在导入配置...', 'warn', 4000);
        fetch('/api/config/import', { method: 'POST', body: f })
          .then(function (r) { return r.json().then(function (b) { return { ok: r.ok, body: b }; }); })
          .then(function (r) {
            if (r.ok && r.body && r.body.ok) {
              var applied = (r.body.applied || []).join(', ');
              toast('导入成功（' + applied + '）。需重启服务生效。', 'success', 6000);
            } else {
              toast('导入失败: ' + ((r.body && r.body.error) || '未知错误'), 'error', 6000);
            }
          })
          .catch(function () { toast('请求失败，请检查服务状态', 'error', 6000); })
          .then(function () { fileInput.value = ''; });
      });
    }
  })();

  // —— 手动触发更新（v1.3.5 新增）——
  // 复用 /api/update/check 与 /api/update/install 端点（v1.3 已有）。
  (function () {
    var checkBtn = $('btn-update-check-now');
    var installBtn = $('btn-update-install-now');
    function setUpdBtn(btn, busy) {
      if (!btn) return;
      btn.disabled = busy;
      btn.classList.toggle('loading', busy);
    }
    if (checkBtn) checkBtn.addEventListener('click', function () {
      if (checkBtn.disabled) return;   /* 审计 P2-7：防连点 */
      setUpdBtn(checkBtn, true);
      toast('正在检查 GitHub 最新版本...', 'warn');
      postUpdateJson('/api/update/check')
        .then(function (data) {
          if (data && data.ok) {
            toast('检查完成：' + (data.message || 'OK'), 'success', 4000);
          } else {
            toast('检查失败: ' + ((data && data.error) || '未知错误'), 'error', 6000);
          }
          if (typeof pollUpdate === 'function') pollUpdate();
        })
        .catch(function (err) { toast('检查失败：' + ((err && err.message) || '请求失败，请检查服务状态'), 'error', 6000); })
        .then(function () { setUpdBtn(checkBtn, false); if (typeof renderAboutUpdate === 'function') renderAboutUpdate(); });
    });
    if (installBtn) installBtn.addEventListener('click', function () {
      if (installBtn.disabled) return;   /* 审计 P2-7：防连点 */
      if (!confirm('确认立即升级？\n\n升级期间（约 30-60 秒）：\n- 服务会短暂停止\n- Web UI 不可用\n- 进度通过升级状态横幅实时显示\n\n继续？')) return;
      toast('正在触发升级...', 'warn', 4000);
      postUpdateJson('/api/update/install')
        .then(function (data) {
          if (data && data.ok) {
            toast('升级已启动，请稍候（约 60 秒）', 'success', 6000);
          } else {
            toast('升级启动失败: ' + ((data && data.error) || '未知错误'), 'error', 6000);
          }
          if (typeof pollUpdate === 'function') pollUpdate();
        })
        .catch(function (err) { toast('升级启动失败：' + ((err && err.message) || '请求失败'), 'error', 6000); })
        .then(function () { setUpdBtn(installBtn, false); if (typeof renderAboutUpdate === 'function') renderAboutUpdate(); });
    });
  })();

  // —— 版本回滚（v2.0.11.0 / P6-6）：列出升级前的备份，一键回退 ——
  // 回滚只还原代码文件；config.json / password.txt 一律不动（服务端保证）。
  (function () {
    var sel = $('rollback-version');
    var hint = $('rollback-hint');
    if (!sel || !hint) return;

    function render(data) {
      var items = (data && data.ok && data.backups) ? data.backups : [];
      sel.innerHTML = '';
      if (!items.length) {
        var empty = document.createElement('option');
        empty.value = '';
        empty.textContent = '（暂无备份）';
        sel.appendChild(empty);
        hint.textContent = '暂无可用备份：第一次自动升级成功后才会生成（每份含全部代码文件 + 逐个 sha256）。';
        return;
      }
      items.forEach(function (b) {
        var opt = document.createElement('option');
        opt.value = b.version;
        opt.textContent = 'v' + b.version
          + (b.created_at ? '（' + String(b.created_at).replace('T', ' ') + '）' : '')
          + (b.current ? ' · 当前' : '');
        opt.disabled = !!b.current;
        sel.appendChild(opt);
      });
      var pick = items.filter(function (b) { return !b.current; })[0];
      if (pick) sel.value = pick.version;
      hint.textContent = '当前 v' + ((data && data.current_version) || '?')
        + '；备份保留 ' + ((data && data.retention_days) || 7) + ' 天（至少留 '
        + ((data && data.keep_min) || 2) + ' 份）。回滚只还原代码文件，配置与密码不动。';
    }

    function load() {
      hint.textContent = '正在读取备份列表...';
      fetch('/api/rollback', { cache: 'no-store', headers: { 'Accept': 'application/json' } })
        .then(function (r) { return r.json(); })
        .then(render)
        .catch(function () { hint.textContent = '读取备份列表失败（服务未响应？）'; });
    }

    var refreshBtn = $('btn-rollback-refresh');
    if (refreshBtn) refreshBtn.addEventListener('click', load);

    var rollbackBtn = $('btn-rollback-now');
    if (rollbackBtn) rollbackBtn.addEventListener('click', function () {
      var v = sel.value;
      if (!v) { toast('没有可回滚的版本', 'warn', 4000); return; }
      if (!confirm('确认回滚到 v' + v + '？\n\n- 只还原代码文件：配置、密码、方案都不动\n'
                 + '- 服务会重启，Web UI 约 15 秒不可用\n'
                 + '- 回滚后如需再升级，点「立即升级」即可\n\n继续？')) return;
      toast('正在回滚到 v' + v + '...', 'warn', 4000);
      postUpdateJson('/api/rollback', { version: v })
        .then(function (data) {
          if (data && data.ok) {
            toast(data.message || '已回滚，服务正在重启', 'success', 8000);
          } else {
            toast('回滚失败: ' + ((data && data.error) || '未知错误'), 'error', 8000);
          }
          if (typeof pollUpdate === 'function') pollUpdate();
        })
        .catch(function (err) { toast('回滚失败：' + ((err && err.message) || '请求失败（服务可能正在重启）'), 'error', 6000); });
    });

    load();
  })();

  // —— 日志与诊断（v2.0.12.0）：显示日志占用；诊断包走 <a href> 直接下载（下面这个 IIFE 只管占用）——
  (function () {
    var box = $('log-list');
    if (!box) return;
    /* v2.1.3.13（审计 P3-7）：旧实现把 it.name / it.size_h / it.rotate_hint 直接拼进
       innerHTML —— 文件名理论上来自磁盘，但这条路径没有转义，属于「裸拼 HTML」。
       改成 createElement + textContent（不拼字符串、不解释 HTML），显示结果一字不差。 */
    function render(data) {
      var items = (data && data.ok && data.items) || [];
      box.textContent = '';
      if (!items.length) { box.textContent = '暂无日志文件。'; return; }
      var head = document.createElement('span');
      head.textContent = '共 ' + ((data && data.total_h) || '?') + ' —— ';
      box.appendChild(head);
      items.forEach(function (it) {
        var span = document.createElement('span');
        span.style.marginRight = '14px';
        span.style.whiteSpace = 'nowrap';
        span.textContent = String(it.name) + '：' + String(it.size_h)
          + (it.rotate_hint ? '（上限 ' + String(it.rotate_hint) + '）' : '');
        /* v2.1.7.0（issue #93 ①）：点一下就在上面的窗口里看这份日志 */
        span.style.cursor = 'pointer';
        span.title = '点击在日志窗口查看 ' + String(it.name);
        span.addEventListener('click', function () { selectLogFile(String(it.name)); });
        box.appendChild(span);
      });
    }
    function load() {
      box.textContent = '正在读取日志占用...';
      fetch('/api/logs', { cache: 'no-store', headers: { 'Accept': 'application/json' } })
        .then(function (r) { return r.json(); })
        .then(render)
        .catch(function () { box.textContent = '读取日志占用失败（服务未响应？）'; });
    }
    var refresh = $('btn-logs-refresh');
    if (refresh) refresh.addEventListener('click', load);
    load();
  })();

  /* ===== 配置方案（v2.0.9.0 / B5）：教室 / 宿舍 / 家里 ===== */
  /* v2.1.3.0：缓存最近一次列表 —— 选中方案时要拿它回填「账号与密码」编辑框 */
  var lastProfileItems = [];
  function renderProfiles(p) {
    var sel = $('profile-select');
    var items = (p && p.ok && p.items) ? p.items : [];
    lastProfileItems = items;
    if (sel) {
      sel.innerHTML = '';
      if (!items.length) {
        var empty = document.createElement('option');
        empty.value = '';
        empty.textContent = '（还没有方案）';
        sel.appendChild(empty);
      }
      items.forEach(function (it) {
        var opt = document.createElement('option');
        opt.value = it.name;
        /* v2.1.1.0：方案里现在带账号与后缀（多网络多账号）→ 列表里就能看出用的是哪个 */
        var acc = (it.values && it.values.account) ? String(it.values.account) : '';
        var suf = (it.values && it.values.suffix) ? String(it.values.suffix) : '';
        opt.textContent = it.name + (it.active ? '（当前）' : '') + (it.auto ? ' · 自动' : '')
          + (acc ? (' · ' + acc + suf) : '') + (it.has_own_password ? ' · 专属密码' : '');
        sel.appendChild(opt);
      });
    }
    var cur = null;
    items.forEach(function (it) { if (it.active) cur = it; });
    var badge = $('profile-badge');
    if (badge) {
      badge.textContent = cur ? ('当前：' + cur.name) : (items.length ? (items.length + ' 个方案') : '未使用');
      badge.className = 'badge ' + (cur ? 'badge-ok' : 'badge-muted');
    }
    text($('profile-hint'), cur
      ? ('当前方案：' + cur.name + ' —— ' + cur.desc
         + ((cur.values && cur.values.account)
            ? (' · 账号 ' + cur.values.account + (cur.values.suffix || '')) : '')
         + (cur.match_ssids.length ? (' · 自动匹配 ' + cur.match_ssids.join('、')) : ' · 手动方案'))
      : (items.length
         ? '在列表里选一个方案，点「应用选中方案」即可切换 —— 账号与后缀会一起切过来。'
         : '还没有方案 —— 调好配置后点下面的「用当前配置保存」建一个（例如「教室」「宿舍」「家里」）。'));
    var auto = $('profile-auto-switch');
    if (auto) auto.checked = !!(p && p.auto_switch);
    fillProfileCreds();   /* v2.1.3.0：把选中方案自己的账号 / 后缀回填进编辑框 */
  }

  /* v2.1.3.0：把「选中方案」的账号 / 后缀 / 有没有专属密码填进编辑区。
     密码框永远留空（接口从不回传密码原文），只用提示说明它有没有独立密码文件。 */
  function fillProfileCreds() {
    var sel = $('profile-select');
    var name = sel ? sel.value : '';
    var it = null;
    lastProfileItems.forEach(function (x) { if (x.name === name) it = x; });
    var acc = $('profile-account');
    if (acc) acc.value = (it && it.values && it.values.account) ? String(it.values.account) : '';
    var suf = $('profile-suffix');
    if (suf) suf.value = (it && it.values && it.values.suffix) ? String(it.values.suffix) : '';
    if ($('profile-pwd')) $('profile-pwd').value = '';
    if ($('profile-pwd-confirm')) $('profile-pwd-confirm').value = '';
    if ($('profile-pwd-clear')) $('profile-pwd-clear').checked = false;
    ['err-profile-account', 'err-profile-pwd'].forEach(function (id) {
      if ($(id)) text($(id), '');
    });
    text($('profile-cred-hint'), it
      ? (it.has_own_password
         ? ('「' + it.name + '」有专属密码文件（password.' + it.name + '.txt）')
         : ('「' + it.name + '」现在跟别的方案共用公共密码（填下面的密码 = 给它单独设一个）'))
      : '选中方案后可在这里给它单独设账号 / 密码');
    /* v2.1.6.0：没有方案（或没选中）时「应用 / 删除」置灰，避免点了只报错 */
    var hasOpt = !!(sel && sel.value && lastProfileItems.length);
    var applyBtn = $('btn-profile-apply');
    var delBtn = $('btn-profile-delete');
    if (applyBtn) applyBtn.disabled = !hasOpt;
    if (delBtn) delBtn.disabled = !hasOpt;
  }

  function loadProfiles() {
    getJson('/api/profiles').then(renderProfiles).catch(function () { renderProfiles(null); });
  }

  function profileAction(path, body, reloadAfter) {
    text($('err-profile'), '');
    postJson(path, body || {}).then(function (r) {
      if (r && r.ok) {
        toast('配置方案已更新', 'success', 3000);
        loadProfiles();
        /* 切方案会改表单里的字段 → 刷新一次页面，免得界面上还是旧值 */
        if (reloadAfter) setTimeout(function () { location.reload(); }, 700);
      } else {
        text($('err-profile'), (r && r.error) || '操作失败');
      }
    }).catch(function () { text($('err-profile'), '请求失败，请检查服务状态'); });
  }

  (function () {
    var saveBtn = $('btn-profile-save');
    var applyBtn = $('btn-profile-apply');
    var delBtn = $('btn-profile-delete');
    var autoBox = $('profile-auto-switch');
    var selEl = $('profile-select');
    var useCurSsidBtn = $('profile-use-current-ssid');
    if (useCurSsidBtn) useCurSsidBtn.addEventListener('click', function () {
      var box = $('profile-match-ssids');
      if (!box) return;
      var current = (lastWifi && lastWifi.current) ? String(lastWifi.current) : '';
      if (!current) {
        text($('err-profile'), '读不到当前 Wi-Fi 名（有线 / 没连 Wi-Fi 时是正常的）');
        return;
      }
      var parts = box.value.replace(/，/g, ',').split(',').map(function (s) { return s.trim(); })
        .filter(function (s) { return s; });
      if (parts.indexOf(current) < 0) parts.push(current);
      box.value = parts.join(',');
      text($('err-profile'), '');
      toast('已加入匹配：' + current, 'success', 2000);
    });
    if (saveBtn) saveBtn.addEventListener('click', function () {
      var nameEl = $('profile-new-name'), matchEl = $('profile-match-ssids');
      var name = nameEl ? nameEl.value : '';
      if (!name.trim()) { text($('err-profile'), '请先填一个方案名'); return; }
      profileAction('/api/profiles/save', {
        name: name, match_ssids: matchEl ? matchEl.value : ''
      });
    });
    if (applyBtn) applyBtn.addEventListener('click', function () {
      var sel = $('profile-select');
      var name = sel ? sel.value : '';
      if (!name) { text($('err-profile'), '先在列表里选一个方案'); return; }
      profileAction('/api/profiles/activate', { name: name }, true);
    });
    if (delBtn) delBtn.addEventListener('click', function () {
      var sel = $('profile-select');
      var name = sel ? sel.value : '';
      if (!name) { text($('err-profile'), '先在列表里选一个方案'); return; }
      if (!confirm('删除方案「' + name + '」？\n\n只删这个名字，当前配置值保持不变。')) return;
      profileAction('/api/profiles/delete', { name: name });
    });
    if (autoBox) autoBox.addEventListener('change', function () {
      profileAction('/api/profiles/auto', { enabled: !!autoBox.checked });
    });
    /* v2.1.3.0：选中方案 → 回填它的账号 / 后缀；保存 = 把账号 + 专属密码写进这个方案 */
    if (selEl) selEl.addEventListener('change', fillProfileCreds);
    var credBtn = $('btn-profile-cred-save');
    if (credBtn) credBtn.addEventListener('click', function () {
      var name = selEl ? selEl.value : '';
      if (!name) { text($('err-profile'), '先在列表里选一个方案'); return; }
      var account = $('profile-account') ? $('profile-account').value.trim() : '';
      var suffix = $('profile-suffix') ? $('profile-suffix').value : '';
      var p1 = $('profile-pwd') ? $('profile-pwd').value : '';
      var p2 = $('profile-pwd-confirm') ? $('profile-pwd-confirm').value : '';
      text($('err-profile'), '');
      text($('err-profile-pwd'), '');
      text($('err-profile-account'), '');
      if (account && !isIntString(account)) {
        setFieldError('profile-account', 'err-profile-account', '账号只能是数字（学号 / 工号），或留空');
        return;
      }
      if (p1 !== p2) {
        setFieldError('profile-pwd-confirm', 'err-profile-pwd', '两次输入的密码不一致');
        return;
      }
      var clear = $('profile-pwd-clear') && $('profile-pwd-clear').checked;
      var body = { scope: 'profile', name: name, account: account, suffix: suffix };
      if (p1) body.password = p1;
      if (clear) body.clear_password = true;
      credBtn.disabled = true;
      API.saveCredentials(body).then(function (r) {
        if (r && r.ok) {
          var msg = '方案「' + name + '」的账号已保存';
          if (r.password === 'set') msg += '，专属密码已写入 password.' + name + '.txt';
          else if (r.password === 'removed') msg += '，专属密码已删除（改用公共密码）';
          toast(msg, 'success', 4000);
          loadProfiles();
          /* 改的若是**当前方案**，后端已顺手重新应用 → 表单要跟着刷新，免得显示旧账号 */
          loadConfig();
        } else {
          setFieldError('profile-pwd', 'err-profile-pwd', (r && r.error) || '保存失败');
        }
      }).catch(function (err) {
        setFieldError('profile-pwd', 'err-profile-pwd', (err && err.message) || '请求失败，请检查服务状态');
      }).then(function () { credBtn.disabled = false; });
    });
    loadProfiles();
  })();

  /* ===== 连接质量（v2.0.8.0 / B4）：进页面拉一次 + 手动刷新 =====
     数据 5 分钟才变一次，不参与 3 秒轮询（免得白算一遍 1MB 日志）。 */
  function fmtMs(ms) {
    if (!isNum(ms)) return '-';
    if (ms < 1000) return ms + ' ms';
    return (ms / 1000).toFixed(ms < 10000 ? 1 : 0) + ' s';
  }

  function renderMetrics(m) {
    var d = (m && m.ok) ? m : null;
    var upt = d && isNum(d.uptime_pct) ? d.uptime_pct : null;
    text($('kpi-uptime'), upt === null ? '-' : upt + '%');
    $('kpi-uptime').className = 'stat-value' + (upt === null ? ' tone-muted'
      : (upt >= 99 ? ' tone-ok' : (upt >= 95 ? ' tone-warn' : ' tone-err')));
    text($('kpi-uptime-sub'), d ? ('有效周期 ' + d.effective_checks + ' / 共 ' + d.checks
      + (d.skip > 0 ? '（跳过 ' + d.skip + '）' : '')) : '等待统计');

    text($('kpi-relogin'), d ? String(d.relogin) : '-');
    $('kpi-relogin').className = 'stat-value' + (d && d.relogin > 0 ? '' : ' tone-muted');
    text($('kpi-relogin-sub'), d ? ('登录失败 ' + d.fail + ' · 网关不可达 ' + d.unreachable
      + (d.last_relogin_at ? ' · 最近 ' + fmtTimeOnly(d.last_relogin_at) : '')) : '近 7 天');

    text($('kpi-recover'), d ? fmtMs(d.avg_recover_ms) : '-');
    text($('kpi-recover-sub'), d && isNum(d.avg_attempts)
      ? ('平均 ' + d.avg_attempts + ' 次尝试可达' +
         (isNum(d.avg_reach_ms) ? ' · ' + fmtMs(d.avg_reach_ms) : ''))
      : '从开始检查到登录成功');

    text($('kpi-latency'), d && isNum(d.latency_ms) ? (d.latency_ms + ' ms') : '不可达');
    $('kpi-latency').className = 'stat-value' + (!d || !isNum(d.latency_ms) ? ' tone-err'
      : (d.latency_ms < 120 ? ' tone-ok' : (d.latency_ms < 400 ? ' tone-warn' : ' tone-err')));
    text($('kpi-latency-sub'), d && d.last_unreachable_at
      ? ('最近一次不可达 ' + fmtTimeOnly(d.last_unreachable_at)) : '到校园网关的 TCP 握手');
    /* v2.1.2.0 三轮：原来这里还要画「连接质量」的 7 天柱图，板块已按用户意见删掉，
       只保留上面 4 项指标的填充（它们现在直接显示在状态页上，不再藏在折叠里）。 */
  }

  function loadMetrics() {
    getJson('/api/metrics?days=7').then(renderMetrics).catch(function () { renderMetrics(null); });
  }

  (function () {
    /* 三轮：连接质量板块没了，「刷新」按钮也一并没有；4 项诊断指标仍靠这次拉取填充，
       所以启动即拉一次（指标本来就是低频变化的东西，不需要定时轮询）。 */
    loadMetrics();
  })();

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
</script>
</body>
</html>
"""

