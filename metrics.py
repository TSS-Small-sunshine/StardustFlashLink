# -*- coding: utf-8 -*-
"""metrics.py — 连接质量统计（B4 / v2.0.8.0）。

数据源就是**已有的日志**：`logs/campus_login.log` 里每个检查周期都留下了走向
（`开始检查 (reason=…)` → `已在线，无需登录` / `登录成功: …` / `登录失败: …` /
`等待 Ns 后 … 仍不可达` / 守卫跳过）。所以这里**不再养第二份状态文件** ——
服务重启不清零、升级不丢数据、用户删了日志也只是从零开始算。

产出（`GET /api/metrics?days=7`）：

    checks / online / relogin / fail / unreachable / skip / unknown   近 N 天的周期计数
    uptime_pct        —— (online + relogin) / (有效周期)，有效周期 = checks - skip
    avg_recover_ms    —— 重登周期的「开始检查 → 登录成功」耗时均值（登录本身要多久）
    avg_attempts      —— 网络可达探测平均第几次成功（>1 说明网不稳）
    avg_reach_ms      —— 可达探测平均耗时（v2.0.8.0 起才有这个字段，老日志为 null）
    latency_ms        —— 现场 TCP 连接耗时（「当前延迟」）
    series[]          —— 按天的计数（给前端画小柱图）
    last_relogin_at / last_fail_at / last_fail_msg / last_unreachable_at

设计：解析与统计**全是纯函数**（喂字符串就行，单测不碰磁盘、不碰网络）；
磁盘与网络访问只在 `read_log_tail()` 与 `measure_latency()` 这两个薄壳里。
"""
import os
import re
import socket
import time

LOG_NAME = "campus_login.log"
MAX_TAIL_BYTES = 4 * 1024 * 1024        # 只读尾部：真机约 1.3MB/9 天，4MB 够覆盖两周
DEFAULT_DAYS = 7
MAX_DAYS = 30
LATENCY_TIMEOUT = 3.0

# 日志行格式 v1（≤ v2.1.7.0）：[YYYY-MM-DD HH:MM:SS] [LEVEL] 消息
# 日志行格式 v2（v2.1.8.0 起写端已切换；读端同时兼容 v1/v2）：[YYYY-MM-DD HH:MM:SS.mmm] [LEVEL] [thread: <线程名>] 消息
# v2.1.7.1（issue #93 ⑥ / PR-A）：**先改读端** —— 两种格式都能解析，且同一批事件在两种格式下
# 统计结果逐项相等（冒烟有等价断言）。为什么顺序不能反：先改写端再改读端，面板统计会静默归零 ✗。
_TS_RE = re.compile(
    r"^\[(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})(?:\.(\d{1,3}))?\]\s*"
    r"\[(\w+)\]\s*"
    r"(?:\[thread:\s*([^\]\r\n]{1,64})\]\s*)?"
    r"(.*)$"
)
# v2.1.6.1（issue #81 / 现象 4）：「网络已可达」行新增「共等 Xs，末次握手 Ys」，
# 同时必须继续认老格式「第 N 次尝试，耗时 Xs」（升级前写下的日志照常解析 ✓）。
_ATTEMPT_RE = re.compile(
    r"网络已可达（第 (?P<n>\d+) 次尝试"
    r"(?:，耗时 (?P<handshake>[\d.]+)s"
    r"|，共等 [\d.]+s，末次握手 (?P<handshake2>[\d.]+)s)?）"
)

CYCLE_START = "开始检查 (reason="
EV_ONLINE = "已在线，无需登录"
EV_LOGIN_OK = "登录成功:"
EV_LOGIN_FAIL = "登录失败:"
EV_UNREACHABLE = "仍不可达"
EV_REACHABLE = "网络已可达（第 "
# 「不该算进在线率分母」的跳过类事件（v2.x 维护 / 审计 C-12）：
# 以前漏了「账号未设置」—— 新装机每个周期都记一条 unknown 并计入分母，在线率恒 0%。
# v2.1.6.1（issue #81 / 现象 2）：网络位置未知（Wi-Fi 名与本机地址都读不到）时跳过，
# 也不该算进在线率分母 —— 与其它 skip 同口径。
EV_SKIP = ("网络位置不在白名单", "网络位置未知", "密码未设置，跳过登录", "账号未设置")

OUTCOME_ONLINE = "online"
OUTCOME_RELOGIN = "relogin"
OUTCOME_FAIL = "fail"
OUTCOME_UNREACHABLE = "unreachable"
OUTCOME_SKIP = "skip"
OUTCOME_UNKNOWN = "unknown"


def _parse_ts(text):
    """``'2026-09-28 07:28:05'`` → epoch 秒（本地时区）；解析不了返回 None。"""
    try:
        return time.mktime(time.strptime(text, "%Y-%m-%d %H:%M:%S"))
    except (ValueError, OverflowError):
        return None


def _day_of(epoch):
    """epoch → 'YYYY-MM-DD'。**必须容错**：Windows 上 `localtime()` 遇到越界/负值时间戳
    会抛 OSError（真跑测试时抓到：喂一个 1970 年附近的 now_epoch 就整段崩），
    而面板宁可少画一根柱子，也不该把状态页打成 500。"""
    try:
        return time.strftime("%Y-%m-%d", time.localtime(epoch))
    except (OSError, OverflowError, ValueError):
        return ""


def parse_log_lines(lines):
    """日志行 → 事件列表（dict：ts / epoch / level / text）。不认识的行直接跳过。

    日志格式会随版本长大（v2.0.8.0 就给「网络已可达」加了耗时）—— 解析器必须
    同时容忍**未知行**和**缺新字段的老行**，否则一次升级就能把面板清空。
    多行堆栈（升级日志里偶尔有）会因为没有时间戳前缀被自然跳过。
    """
    events = []
    for raw in lines:
        line = raw.rstrip("\r\n")
        m = _TS_RE.match(line)
        if not m:
            continue
        epoch = _parse_ts(m.group(1))
        if epoch is None:
            continue
        _ms_raw = m.group(2)
        try:
            _ms = int(_ms_raw) if _ms_raw else None
        except ValueError:
            _ms = None
        events.append({"ts": m.group(1), "epoch": epoch,
                       "ms": _ms, "thread": (m.group(4) or None),
                       "level": m.group(3), "text": m.group(5)})
    return events

def group_cycles(events):
    """按「开始检查」把事件切成周期。返回 list[dict]。

    每个周期：``start_ts / start_epoch / end_epoch / reason / outcome / note / attempts /
    reach_sec``。``outcome`` ∈ {online, relogin, fail, unreachable, skip, unknown}。

    同一周期里的顺序是固定的（先「等待中」重试、再「已可达」、最后是登录走向），
    所以后面的行覆盖前面的判定是对的：`登录失败:` 之后紧跟的 `登录失败，进入退避：…`
    不会把 outcome 改坏（它不匹配任何分支），note 仍留第一次的可读原因。
    """
    cycles = []
    cur = None
    for ev in events:
        text = ev["text"]
        if text.startswith(CYCLE_START):
            if cur is not None:
                cycles.append(cur)
            reason = ""
            if "reason=" in text:
                reason = text.split("reason=", 1)[1].split(")", 1)[0]
            cur = {"start_ts": ev["ts"], "start_epoch": ev["epoch"], "end_epoch": ev["epoch"],
                   "reason": reason, "outcome": OUTCOME_UNKNOWN, "note": "",
                   "attempts": None, "reach_sec": None}
            continue
        if cur is None:
            continue
        cur["last_epoch"] = ev["epoch"]
        # end_epoch 只跟**判定行**走：周期与下一个周期之间还夹着别的日志
        # （升级、托盘、外部写入），拿"最后一行"当时长会算出几十分钟的假值 ✗
        if text.startswith(EV_ONLINE):
            cur["outcome"] = OUTCOME_ONLINE
            cur["end_epoch"] = ev["epoch"]
        elif text.startswith(EV_LOGIN_OK):
            cur["outcome"] = OUTCOME_RELOGIN
            cur["end_epoch"] = ev["epoch"]
            cur["note"] = text.split(":", 1)[1].strip()
        elif text.startswith(EV_LOGIN_FAIL):
            cur["outcome"] = OUTCOME_FAIL
            cur["end_epoch"] = ev["epoch"]
            cur["note"] = text.split(":", 1)[1].strip()
        elif EV_UNREACHABLE in text:
            cur["outcome"] = OUTCOME_UNREACHABLE
            cur["end_epoch"] = ev["epoch"]
            cur["note"] = text
        elif text.startswith(EV_REACHABLE):
            m = _ATTEMPT_RE.search(text)
            if m:
                try:
                    cur["attempts"] = int(m.group("n"))
                except (TypeError, ValueError):
                    pass
                # 新格式拆出「总等待」与「末次握手」，老格式只有握手耗时 —— 统一取握手耗时
                # （面板「平均 N 次尝试可达 · X ms」里的 X 一直是握手延迟，语义不变 ✓）。
                _handshake = m.group("handshake") or m.group("handshake2")
                if _handshake:
                    try:
                        cur["reach_sec"] = float(_handshake)
                    except ValueError:
                        pass
        elif any(text.startswith(p) for p in EV_SKIP):
            cur["outcome"] = OUTCOME_SKIP
            cur["end_epoch"] = ev["epoch"]
            cur["note"] = text
    if cur is not None:
        cycles.append(cur)
    return cycles


def _avg(values):
    vals = [v for v in values if v is not None]
    if not vals:
        return None
    return sum(vals) / float(len(vals))


def summarize(cycles, now_epoch, days=DEFAULT_DAYS):
    """周期列表 → 指标 dict（纯函数）。窗口内没有周期时各项给 0 / None，不抛异常。

    ``days`` 可能来自查询串（`?days=abc`）—— 一律回退默认值再夹到 [1, MAX_DAYS]，
    绝不让一个坏参数把状态页打成 500（真跑测试时抓到过）。
    """
    try:
        days = int(days or DEFAULT_DAYS)
    except (TypeError, ValueError):
        days = DEFAULT_DAYS
    days = max(1, min(days, MAX_DAYS))
    since = now_epoch - days * 86400
    win = [c for c in cycles if c.get("end_epoch", 0) >= since]

    counts = {OUTCOME_ONLINE: 0, OUTCOME_RELOGIN: 0, OUTCOME_FAIL: 0,
              OUTCOME_UNREACHABLE: 0, OUTCOME_SKIP: 0, OUTCOME_UNKNOWN: 0}
    for c in win:
        counts[c.get("outcome", OUTCOME_UNKNOWN)] = counts.get(c.get("outcome"), 0) + 1

    checks = len(win)
    effective = checks - counts[OUTCOME_SKIP]          # 守卫跳过的周期不算「不健康」
    healthy = counts[OUTCOME_ONLINE] + counts[OUTCOME_RELOGIN]
    uptime_pct = round(healthy * 100.0 / effective, 1) if effective > 0 else None

    relogin_cycles = [c for c in win if c.get("outcome") == OUTCOME_RELOGIN]
    recover = [(c["end_epoch"] - c["start_epoch"]) * 1000.0 for c in relogin_cycles
               if c.get("end_epoch") and c.get("start_epoch")]
    avg_recover_ms = int(_avg(recover)) if recover else None

    attempts = [c.get("attempts") for c in win]
    reach_secs = [c.get("reach_sec") for c in win]
    avg_attempts = _avg(attempts)
    avg_reach_ms = int(_avg(reach_secs) * 1000) if _avg(reach_secs) is not None else None

    last_relogin = next((c for c in reversed(win) if c.get("outcome") == OUTCOME_RELOGIN), None)
    last_fail = next((c for c in reversed(win) if c.get("outcome") == OUTCOME_FAIL), None)
    last_unreach = next((c for c in reversed(win) if c.get("outcome") == OUTCOME_UNREACHABLE),
                        None)

    # 按天（只给窗口内的天，前端拿它画小柱图）
    series = []
    for i in range(days - 1, -1, -1):
        day = _day_of(now_epoch - i * 86400)
        day_cycles = [c for c in win if _day_of(c.get("end_epoch", 0)) == day]
        series.append({
            "date": day,
            "checks": len(day_cycles),
            "relogin": sum(1 for c in day_cycles if c.get("outcome") == OUTCOME_RELOGIN),
            "fail": sum(1 for c in day_cycles
                        if c.get("outcome") in (OUTCOME_FAIL, OUTCOME_UNREACHABLE)),
        })

    return {
        "days": days,
        "checks": checks,
        "online": counts[OUTCOME_ONLINE],
        "relogin": counts[OUTCOME_RELOGIN],
        "fail": counts[OUTCOME_FAIL],
        "unreachable": counts[OUTCOME_UNREACHABLE],
        "skip": counts[OUTCOME_SKIP],
        "unknown": counts[OUTCOME_UNKNOWN],
        "effective_checks": effective,
        "uptime_pct": uptime_pct,
        "avg_recover_ms": avg_recover_ms,
        "avg_attempts": round(avg_attempts, 2) if avg_attempts is not None else None,
        "avg_reach_ms": avg_reach_ms,
        "last_relogin_at": (last_relogin or {}).get("start_ts"),
        "last_fail_at": (last_fail or {}).get("start_ts"),
        "last_fail_msg": (last_fail or {}).get("note") or None,
        "last_unreachable_at": (last_unreach.get("start_ts") if last_unreach else None),
        "series": series,
    }

# ============================================================
# 薄壳：磁盘 / 网络（上层只通过 build_metrics / api_get_metrics 用它们）
# ============================================================
def _read_log_once(path, max_bytes):
    """读一次日志尾部；文件在读取瞬间消失时抛 FileNotFoundError（交给上层重试）。"""
    try:
        size = os.path.getsize(path)
    except FileNotFoundError:
        raise
    except OSError:
        return []
    try:
        with open(path, "rb") as f:
            if size > max_bytes:
                f.seek(size - max_bytes)
            data = f.read()
    except FileNotFoundError:
        raise
    except OSError:
        return []
    text = data.decode("utf-8-sig", errors="replace")
    lines = text.splitlines()
    if size > max_bytes and lines:
        lines = lines[1:]        # 从中间开始读 → 首行多半被切断，丢掉
    return lines


def read_log_tail(path, max_bytes=MAX_TAIL_BYTES):
    """读日志尾部，返回行列表。文件不存在 / 读不了 → ``[]``（面板留空，不报错）。

    审计 C-25：日志轮转的是「rename + 新建」两步，面板若正好在两步之间 stat/open，
    会看到"文件不存在"而丢掉**整段**归档。这里对"读取瞬间消失"重试一次（10ms），
    不重试真正的缺失文件（那本来就是没日志）。
    """
    for attempt in range(2):
        try:
            return _read_log_once(path, max_bytes)
        except FileNotFoundError:
            if attempt == 0:
                time.sleep(0.01)     # 轮转窗口极小：等写者完成 rename 再看一次
                continue
            return []
    return []


# 审计 C-24：面板每刷新一次都做 TCP 握手，最多阻塞请求线程 LATENCY_TIMEOUT=3 秒。
# 状态页自动轮询 + 多开标签页时，线程会被这些"测量"占住。加一个 30 秒 TTL 缓存：
# 同一个 (host, port) 30 秒内复用上次结果；换了目标立即重测。
LATENCY_CACHE_TTL_SEC = 30
_LATENCY_CACHE = {"key": None, "at": 0.0, "value": None}


def cached_latency(host, port, now_epoch=None, ttl_sec=None):
    """带 TTL 的当前延迟（毫秒 int / None）。纯逻辑可单测：now_epoch 可注入。"""
    if not host or not port:
        return None
    now = time.time() if now_epoch is None else now_epoch
    ttl = LATENCY_CACHE_TTL_SEC if ttl_sec is None else ttl_sec
    key = (str(host), str(port))
    cache = globals().get("_LATENCY_CACHE") or {"key": None, "at": 0.0, "value": None}
    if cache.get("key") == key and (now - cache.get("at", 0.0)) < ttl:
        return cache.get("value")
    value = measure_latency(host, port)
    cache.update({"key": key, "at": now, "value": value})
    return value


def measure_latency(host, port, timeout=LATENCY_TIMEOUT):
    """到 ``host:port`` 的 TCP 连接耗时（毫秒 int）；失败返回 None。

    「当前延迟」量的是 TCP 握手，不是 ICMP ping：校园网 / Windows 防火墙常禁 ping，
    而 gateway:80 是服务本来就要连的地址 —— 量它才有意义，也才稳定。
    """
    if not host or not port:
        return None
    try:
        port = int(port)
    except (TypeError, ValueError):
        return None
    t0 = time.time()
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return int((time.time() - t0) * 1000)
    except OSError:
        return None


def _archive_of(path):
    """`x.log` → `x.log.1`（保留这个函数名：老调用点/断言还在用）。"""
    return path + ".1"


# v2.0.12.0：业务日志开始自动轮转（联网_service 用 RotatingFileHandler，`LOG_ROTATE_BACKUPS=3`），
# 所以统计要把 `.3 → .1 → 当前` 按**由老到新**的顺序拼起来读 —— 否则轮转一发生，
# 「近 7 天」的在线率 / 掉线次数就会凭空少一截 ✗。
ARCHIVE_PROBE = 3


def collect_lines(log_path, max_bytes=MAX_TAIL_BYTES):
    """日志行 = 各份归档（更老在前）+ 当前文件；缺哪个都不会炸。"""
    if not log_path:
        return []
    lines = []
    for i in range(ARCHIVE_PROBE, 0, -1):        # .3 .2 .1
        lines += read_log_tail("{}.{}".format(log_path, i), max_bytes)
    return lines + read_log_tail(log_path, max_bytes)


def build_metrics(days=DEFAULT_DAYS, now_epoch=None, log_path=None, latency=None,
                  latency_host=None, latency_port=None):
    """读日志 → 解析 → 统计 → 组装响应。外部依赖全可覆盖（方便单测与排障）。"""
    now_epoch = now_epoch or time.time()
    data = summarize(group_cycles(parse_log_lines(collect_lines(log_path or ""))),
                     now_epoch, days)
    if latency is None:
        latency = measure_latency(latency_host, latency_port)
    data["latency_ms"] = latency
    data["log_file"] = log_path or ""
    data["generated_at"] = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now_epoch))
    return data


# ============================================================
# 运行时引用注入（由 联网_service.py 在 import 后调用）
# ============================================================
def _attach(*, log_dir="", base_dir="", load_config=None, logger=None):
    """注入共享对象，与 web_api / auto_update / eula 的 `_attach` 策略一致。"""
    g = globals()
    g["LOG_DIR"] = log_dir or base_dir or ""
    g["BASE_DIR"] = base_dir or ""
    if load_config is not None:
        g["_load_config"] = load_config
    if logger is not None:
        g["logger"] = logger
    return g


def api_get_metrics(days=DEFAULT_DAYS):
    """给 Web 层的一行入口：按当前配置定位日志 → 出指标。

    刻意**不抛异常**：面板是「锦上添花」的东西，配置读不到、日志被删了都只应该显示空白，
    而不是把状态页打成 500。
    """
    cfg = {}
    loader = globals().get("_load_config")
    if loader is not None:
        try:
            cfg = loader() or {}
        except Exception:        # noqa: BLE001 —— 配置读失败不该让面板整个 500
            cfg = {}
    log_dir = globals().get("LOG_DIR") or ""
    path = os.path.join(log_dir, LOG_NAME) if log_dir else ""
    # 审计 C-24：走 TTL 缓存，避免每次面板刷新都把请求线程卡在 TCP 握手上（最多 3s）
    latency = cached_latency(cfg.get("host"), cfg.get("port"))
    return build_metrics(days=days, log_path=path, latency=latency)


