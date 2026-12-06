<p align="center">
  <img src="packaging/branding/app.ico" alt="Logo" width="80"/>
</p>

<h1 align="center">星尘闪连</h1>

<p align="center">
  <b>Stardust Flash Link</b> · Windows 校园网自动登录
</p>

<p align="center">
  <a href="https://github.com/TSS-Small-sunshine/StardustFlashLink/releases/latest"><img src="https://img.shields.io/github/v/release/TSS-Small-sunshine/StardustFlashLink?style=flat-square&label=Release&color=blue" alt="Release"/></a>
  <a href="https://github.com/TSS-Small-sunshine/StardustFlashLink/blob/main/LICENSE"><img src="https://img.shields.io/github/license/TSS-Small-sunshine/StardustFlashLink?style=flat-square" alt="License"/></a>
  <a href="https://github.com/TSS-Small-sunshine/StardustFlashLink/stargazers"><img src="https://img.shields.io/github/stars/TSS-Small-sunshine/StardustFlashLink?style=flat-square" alt="Stars"/></a>
  <a href="#快速开始"><img src="https://img.shields.io/badge/platform-Windows%2010%2F11-blue?style=flat-square" alt="Platform"/></a>
  <a href="#快速开始"><img src="https://img.shields.io/badge/Python-3.12%20embedded-blueviolet?style=flat-square&logo=python&logoColor=white" alt="Python 3.12 embedded"/></a>
</p>

<p align="center">
  Windows 校园网认证网关自动登录工具：开机自启 + 周期自检 + 智能离线识别 + Web UI 图形化配置。
</p>

<p align="center">
  🛠 <b>3.0 跨平台版（DEV 线）正在开发中</b>：Rust + Slint，Windows / Linux / macOS 同源 ·
  已完成 M0–M4（界面 / 设置窗口 / 方案页 / 单实例 / 自启 / 服务化 / 自动更新与自我替换 / 回滚），预览版 v3.0.0.0-preview.7 →
  <a href="#开发中30-跨平台版dev-线">看进展</a>
</p>

## 目录

- [⚠️ 适用范围声明](#适用范围声明请先读这里)
- [✨ 功能特性](#功能特性)
- [📸 截图](#截图)
- [🏷 项目状态](#项目状态)
- [🛠 开发中：3.0 跨平台版（DEV 线）](#开发中30-跨平台版dev-线)
- [🧩 模块划分](#模块划分)
- [🛠 技术栈](#技术栈)
- [🧩 架构说明](#架构说明)
- [🔐 认证协议](#认证协议)
- [📂 目录结构](#目录结构)
- [🚀 快速开始](#快速开始)
- [🤖 自动构建（GitHub Actions）](#自动构建github-actions)
- [🖥 Web UI 说明](#web-ui-说明)
- [⚙️ 配置文件说明](#配置文件说明)
- [❓ 常见问题](#常见问题)
- [🔒 安全说明](#安全说明)
- [⚖️ 免责声明](#免责声明)
- [📜 许可证](#许可证)
- [📚 文档索引](#文档索引)
- [📝 版本记录](#版本记录)

---

## 适用范围声明（请先读这里）

> **❗ 本项目全部实测验证均在「福建农业职业技术学院」校园网环境下完成。**
>
> 下面这些默认值都是**在该校环境实测**得出的，不是通用值：
>
> - 默认认证网关 `172.16.80.3`
> - 认证端口：`80`（在线状态探测） / `801`（登录提交）
> - 运营商账号后缀规则：不带后缀（校园网）/ `@yd`（移动）/ `@dx`（电信）/ `@lt`（联通）
> - 登录接口路径 `/eportal/portal/login`、在线查询接口路径 `/drcom/chkstatus`
>
> **其它学校的网关地址、端口、接口路径、参数规则大概率不一样。**
> 换学校请自行抓包 / 查认证页面源码确认后修改 `config.json`，**本项目不保证可用**。
> 若接口路径不同，还需要修改 `联网_service.py` 中的接口地址。

---

## 功能特性

- **开机自动登录**：以 Windows 系统服务（NSSM）托管，系统启动时自动触发一次认证
- **Web UI 配置界面**：浏览器打开 `http://127.0.0.1:8848`，不用改源码、不用记配置项就能改账号 / 密码 / 间隔
- **首次运行引导（v2.1.4.0）**：装完第一次打开面板，账号 / 密码还没配齐就自动出现三步引导（填账号 → 验证登录 → 完成）；配好即不再打扰
- **周期自检 + 智能离线识别**：定时检测在线状态；网关不可达或登录失败按指数退避 `5 → 10 → 20 → 40 → 60` 分钟封顶（守卫不命中 / 账号密码未设置不进退避，见「状态与退避」）
- **网络位置守卫**（v2.0.5.0，默认关闭）：配好 Wi-Fi 名 / 网段白名单后，只在校园网里才执行检查 —— 带回家、连热点、挂 VPN 不再白跑
- **托盘图标 + 断线通知**（v2.0.6.0）：通知区小图标，掉线 / 恢复 / 服务未响应时弹气泡；右键可「打开配置页 / 立即登录 / 打开日志 / 退出」
- **密码与代码分离**：密码只存在文本文件里（`password.txt`，或方案专属的 `password.<方案名>.txt`），源码内**零硬编码凭据**
- **零第三方 Python 依赖**：全部使用 Python 标准库，受限网络环境也能跑
- **一键安装 / 一键卸载**：`install.bat` / `uninstall.bat` 全程自动
- **可选打包安装程序**：用 Inno Setup 6 打成 `.exe` 安装向导（`packaging\build.bat`）

---

## 截图

**Web UI 主界面（亮色）** — `http://127.0.0.1:8848`

<p align="center">
  <img src="docs/screenshot-webui.png" alt="Web UI 亮色主题" width="760"/>
</p>

**Web UI 主界面（暗色）** — 右上角一键三态循环：星尘主题（v2.1.2.0 起的默认）→ 亮色 → 暗色

<p align="center">
  <img src="docs/screenshot-webui-dark.png" alt="Web UI 暗色主题" width="760"/>
</p>

> **截图里的账号已脱敏**（渲染为 `2023******@yd`）：这两张图是用假数据渲染的界面预览，不含任何真实账号 / 密码。
> 重拍方式见 [`AGENTS.md`](AGENTS.md)「截图规范」——**禁止**用真机页面直接截图。

<!-- 待补：
<p align="center">
  <img src="docs/screenshot-install.png" alt="安装向导" width="600"/>
</p>
-->

---

## 项目状态

| 版本线 | 版本 | 状态 | 说明 |
| --- | --- | --- | --- |
| **2.x（稳定线）** | `v2.1.9.0 "Vega"`（织女星，2026-12-07） | 🟢 积极维护 | **你现在用的这条**：Windows 10/11 —— [Release](https://github.com/TSS-Small-sunshine/StardustFlashLink/releases/latest) 与自动升级通道都以它为准 ✓ |
| **3.0（DEV 线）** | `3.0.0.0-preview.9` | 🚧 开发中（**仅预览**，M4 收尾完成） | **跨平台重写：Rust 核心 + Slint 原生界面**，Windows / Linux / macOS 同源 ✓。已完成 M0–M2（完整命令行 + 主窗口 / 设置窗口 / **配置方案页** / 单实例 / 开机自启 / 门户检测）+ M3 的**服务化**与**打包**（ZIP + `SHA256SUMS`，CI 六行全绿 ✓）+ M4 的**通道感知检查 / 下载 / SHA256 校验**与**自我替换 / 回滚**（GUI「下载并安装」+「版本回滚」、Windows rename 舞步 + `backup/<版本>` 回滚、**同目录 GUI+CLI 一起换 / 一起回滚**）✓；**342 项测试** ✓（preview.7 收尾：手点检查落日志 / GUI 后台检查写业务日志与指标；preview.5–.6 的审计 P2 一并收口）。只发预览版 —— **正式用户的自动升级收不到它** ✓ → [看进展](#开发中30-跨平台版dev-线) |

> 版本线（`MAJOR.MINOR`）都有代号，规则与候选表见 [`docs/VERSIONING.md`](docs/VERSIONING.md)。

[最新 Release](https://github.com/TSS-Small-sunshine/StardustFlashLink/releases/latest) ·
[更新日志](CHANGELOG.md) ·
[问题反馈](https://github.com/TSS-Small-sunshine/StardustFlashLink/issues)

---

## 开发中：3.0 跨平台版（DEV 线）

除了你现在用的 2.1.x（Windows 稳定线），仓库里还有一条**正在开发中的 3.0 跨平台线**：

| 项目 | 说明 |
| --- | --- |
| 分支 | [`dev/3.0-altair`](https://github.com/TSS-Small-sunshine/StardustFlashLink/tree/dev/3.0-altair)（默认分支仍是 `main`，**想用就用 main** ✓） |
| 代号 | Altair（牛郎星）—— 与 2.x 的「织女星」相对 |
| 目标平台 | Windows 10/11 · Linux（x86_64 / aarch64 / **armv7**，含树莓派）· macOS（Intel / Apple Silicon） |
| 技术选型 | **Rust 核心 + Slint 原生界面**：零 WebView、零运行时解释器、单文件可执行 |
| 兼容性 | `config.json` / `password.txt` 格式与 API 路径**与 2.x 保持一致** ✓（老用户零迁移 ✓） |
| 已经能干什么 | 命令行：`version` / `status` / `selfcheck` / `login` / `run` / `profile` / `diagnostics` / `serve` / `portal`（门户检测）/ `autostart`（开机自启）/ `service`（常驻服务）/ `checksum`（SHA-256）/ `package-files`（打包）；桌面界面：主窗口 + **设置窗口** + **配置方案页**（按 Wi-Fi 自动切）+ 单实例 |
| 状态 | 🚧 **开发中，只发预览版** —— 通道是 `prerelease`，**正式用户的自动升级收不到它** ✓；暂时别当日常主力 ✗ |
| 看进展 | 分支上的 [`docs/PLATFORMS.md`](https://github.com/TSS-Small-sunshine/StardustFlashLink/blob/dev/3.0-altair/docs/PLATFORMS.md)（路线图 / 平台矩阵 / 实测情报）、[`desktop/README.md`](https://github.com/TSS-Small-sunshine/StardustFlashLink/blob/dev/3.0-altair/desktop/README.md)（怎么跑起来） |

> **两条线互不干扰** ✓：`main` 上的 2.1.x 继续正常维护（bugfix / 安全 / 自动升级通道不变 ✓），
> 3.0 的改动不会合进 `main`，**也不会改动你机器上的配置与密码文件** ✓。
> 3.0 准备就绪前，Release 页面只会出现 2.1.x 的正式版 ✓。

---

## 模块划分

v2.0.2 起由单文件拆成 6 个纯标准库模块，之后又加了 3 个 —— `tray.py`（v2.0.6.0，**用户会话**里的托盘小程序）、`metrics.py`（v2.0.8.0）、`profiles.py`（v2.0.9.0）；
现在随包分发 **9 个** .py（**内嵌 Python 运行时下同样是这 9 个文件**）：

| 文件 | 职责 | 关键符号 |
| --- | --- | --- |
| `联网_service.py` | 入口 / 生命周期：路径与常量、配置读写与校验、密码读写、日志、状态与退避、NSSM 重启、`main()` | `DEFAULT_CONFIG`、`_load_config`、`_validate_config`、`_save_config`、`_load_password_from_disk`、`_get_password`、`_save_password_to_disk`、`STATE`、`BACKOFF`、`_startup_trigger`、`run_periodic`、`main` |
| `protocol.py` | 认证协议层：等网络 → 查在线 → 登录；网络发现 | `run_once`、`wait_network`、`is_online`、`login`、`discover_network` |
| `web_api.py` | HTTP 路由层：`/`（内联单页）、`/branding/*`、全部 `/api/*`、Host / Origin / 自定义头校验 | `_Handler`、`api_get_status`、`api_post_config`、`api_post_password`、`api_post_login`、`api_post_restart`、`api_get_log_tail`、`_HTML_PAGE` |
| `auto_update.py` | 自动升级：GitHub 探测、下载与 SHA256 校验、静默安装、升级熔断、启动钩子、**升级看门狗**（v2.0.10.0 起探 `/api/health`）、**整目录备份与回滚**（v2.0.11.0） | `_check_github_latest`、`_download_installer`、`_do_update_now`、`_auto_update_loop`、`_post_upgrade_startup`、`_ensure_nssm_appexit_sane`、`_build_update_wrapper`、`_build_health_probe_script`、`_backup_modules`、`_build_rollback_script`、`api_get_rollback`、`api_post_rollback` |
| `eula.py` | EULA 与 CHANGELOG 读取 | `api_get_changelog` |
| `metrics.py` | **连接质量统计**（v2.0.8.0）：从 `campus_login.log` 现算近 N 天在线率 / 掉线重登 / 失败 / 延迟（**不落第二份状态文件**，重启与升级都不丢） | `build_metrics`、`api_get_metrics`、`collect_lines`、`measure_latency` |
| `profiles.py` | **配置方案**（v2.0.9.0）：位置相关字段的快照 / 切换 / 按 SSID 自动切；纯逻辑，读写配置由注入的 `_load_config` / `_save_config` 完成 | `PROFILE_KEYS`、`MAX_PROFILES`、`snapshot`、`apply_to_config`、`auto_switch` |
| `version.py` | **版本号 + 代号唯一来源** | `VERSION`、`CODENAME`、`CODENAME_CN`、`VERSION_FULL` |
| `tray.py` | **托盘小程序**（v2.0.6.0）：随登录启动，轮询本机 `/api/status` 弹断线通知；`ctypes` 直调 Win32（`Shell_NotifyIcon`），无第三方依赖 | `classify`、`decide_events`、`status_text`、`TrayApp`、`--check`、`--self-test` |

> 依赖方向：`联网_service.py` → `protocol` / `web_api` / `auto_update` / `eula` / `metrics` / `profiles`（后两个是**可选模块**，缺文件只丢对应面板，不会拖垮服务）+ `version`；
> `web_api.py` → `eula` + `version`（对 `metrics` / `profiles` / `protocol` 只在函数内兜底导入）；`auto_update.py` / `eula.py` 只 import `version`。
> 除这些边之外，模块之间**不互相 import**，共享对象由 `_attach()` 注入。
> `tray.py` 更独立：**不 import 任何业务模块**，只通过本机 HTTP 接口跟服务说话 ——
> 所以它跑在用户会话（非管理员）里也完全没问题。

---

## 技术栈

| 分类 | 技术 / 版本 | 说明 |
| --- | --- | --- |
| 运行环境 | Windows 10 / 11 x64（**安装包已内嵌 Python，无需预装**） | 安装包自带 CPython embeddable 运行时到 `python\`，目标机**不需要**任何 Python |
| 从源码运行 | **Python 3**（实测 3.14） | 仅「源码方式」（`install.bat` / 直接跑脚本）才需要自备 Python：`install.bat` 依次找 内嵌 `python\python.exe` → PATH 里的 `python`（自动跳过 `WindowsApps` 商店别名）→ `py -3` → `%LOCALAPPDATA%\Programs\Python\Python3*` |
| 依赖 | **Python 标准库，零第三方包** | `urllib` / `json` / `socket` / `http.server` / `threading` / `logging` |
| Web UI | `http.server`（stdlib）+ 内联 HTML / CSS / JS | 单文件内嵌页面，**无 CDN、无外部资源**，离线可用 |
| 服务托管 | **NSSM 2.24** | 由 `install.bat` 自动下载到 `tools\nssm.exe`，**不入库** |
| 打包（可选） | **Inno Setup 6** | `packaging\build.bat` 一键构建，产物在 `packaging\output\` |

> **不依赖**：Node.js、pip 包、外部数据库、任何在线 CDN。

---

## 架构说明

### 线程模型

```
Windows 服务（NSSM）启动
        │
        ├── 线程 A：startup-trigger  ── 等 3 秒 +（按需）等 Wi-Fi 名就绪 ──► run_once("startup")
        ├── 线程 B：periodic-check   ── 按自检间隔 ─► run_once("periodic")
        ├── 线程 C：auto-update      ── 启动 30 秒后首查，之后按 update_check_interval_hours ─►
        │                               检查更新 / 发现新版即静默升级（检查与升级全程持 UPDATE_LOCK）
        └── 主线程：HTTP Server 监听 127.0.0.1:8848
                        ▲
                        └── 浏览器 Web UI / 手动「立即登录」 ──► run_once("manual")
```

> 升级任务是**串行**的：检查 / 下载 / 安装全程持 `UPDATE_LOCK`，同一时刻只跑一个；忙时点「立即检查更新 / 立即升级」会回 409 + 当前进度。

### 一次检查的执行流程

```
run_once(原因)
   │
   ├─ 1. 读取 config.json（每次实时读，改配置无需重启）
   ├─ 1.2 开了「按 Wi-Fi 自动切方案」且读不到 Wi-Fi 名（周期 / 网络变化路径）：
   │         有界等名字最多 20 秒；还读不到 → 记「无法确定配置方案」→ 跳过本次
   │         （宁可这轮不查，也不要用错方案的账号后缀登录；不计失败、不进退避）
   ├─ 1.5 网络位置守卫（开启时）：Wi-Fi 名 / 本机网段不在白名单 → 静默跳过本次，不计失败、不进退避
   │         注：Wi-Fi 名与本机地址**都**读不到 → 记「网络位置未知」→ 同样跳过（不白等 60 秒、不进退避）
   ├─ 2. wait_network：每 2 秒探测 网关:端口，最长 network_wait_timeout_sec 秒
   │         └─ 超时不可达 → 记 last_error=校园网不可达 → 进入退避（计一次失败）
   ├─ 3. is_online：GET /drcom/chkstatus 查在线状态
   │         ├─ 已在线   → 重置退避，结束
   │         └─ 未在线   → 继续
   ├─ 4. 账号 / 密码未设置 → 记 last_error，静默跳过（不计失败、不进退避）
   └─ 5. login：POST 账号+密码 到 /eportal/portal/login
             ├─ 成功 → 记录 last_login_at，重置退避
             └─ 失败 → 记录 ERROR，进入指数退避
```

> v2.1.6.1（issue #81）：启动那次检查前，`startup-trigger` 会按需**有界等 Wi-Fi 名**（最多 20 秒）
> —— 避免在 WLAN 就绪前「按 Wi-Fi 切方案」被判成没有名字、拿上一个方案的账号后缀去认证；
> 之后如果名字才就绪，周期线程会把它当作「网络变化」**立刻补一次检查**（每线程一次）。
> 手动点「立即登录」不等名字、也不套「位置未知跳过」——用户明确点了就真去试一次。

### 状态与退避

| 项 | 说明 |
| --- | --- |
| 退避档位 | `5 → 10 → 20 → 40 → 60` 分钟（`BACKOFF_LEVELS`），60 分钟封顶 |
| 触发条件 | 登录失败、连续检测异常（`run_once` 抛异常）、**网关不可达**（记 `last_error=校园网不可达`，同样计入退避） |
| 重置条件 | 检测到已在线 / 登录成功 |
| 实际等待 | 周期线程取 **`min(自检间隔, 剩余退避时间)`**：退避已到期 → 立即重试；退避小于间隔 → 按退避等待；退避大于间隔 → 仍按自检间隔（不会被退避无限推迟）。v2.0.2 之前误用 `max`，表现为开机后 30 分钟没有任何登录尝试 |
| 守卫不命中 | 网络位置守卫白名单不命中 → 静默跳过本次检查，**不计入退避**（不算失败） |
| 密码 / 账号未设置 | 记 `last_error=密码未设置` / `账号未设置`，**不计入退避**（属于用户操作问题，不是网络问题） |

### 数据与持久化

| 内容 | 位置 | 说明 |
| --- | --- | --- |
| 配置 | `<脚本目录>\config.json` | 缺失时自动生成默认值；**升级 / 重装不会覆盖**（安装器 `onlyifdoesntexist`） |
| 密码 | `<脚本目录>\password.txt` | UTF-8 单行纯文本；除空行与安装包自带的模板提示行外，**整行都是密码原文（可以包含 `#`）** |
| 方案专属密码 | `<脚本目录>\password.<方案名>.txt` | v2.1.3.0：某个配置方案带自己的密码时用这个文件（格式同 `password.txt`，一行密码）；该方案没设专属密码时回落到公共 `password.txt` |
| 业务日志 | `<脚本目录>\logs\campus_login.log` | 认证过程日志；**超过 5 MB 自动轮转**（`campus_login.log.1`~`.3`，合计 ≤ 20 MB），不需要手动清理；面板统计会把归档一起读，轮转不断档。**v2.1.8.0 起日志行格式 v2：`[时间.毫秒] [级别] [thread: 线程名] 消息`**（同一秒内可排序、可归因到触发源；旧日志仍可解析） |
| 诊断包 | 内存中生成，不落盘 | 「日志 → 日志占用与诊断包 → 下载诊断包」= 版本 / 环境 / 服务状态 + 脱敏配置 + 各日志尾部（每个 ≤ 512 KB）。账号与 MAC 已打码、**不含密码**；内网 IP 与 Wi-Fi 名保留（排障必需） |
| 升级日志 | `<脚本目录>\logs\upgrade.log` | 每次检查 / 下载 / 安装 / 熔断的流水；Web UI「查看升级历史」看的就是它。**超过 2 MB 自动轮转**（`.1` / `.2`） |
| 升级尝试记录 | `<脚本目录>\logs\update_attempt.json` | 记录"正在升到哪个版本 / 第几次尝试 / 是否生效"，失效的自动重试靠它熔断 |
| 静默安装日志 | `<脚本目录>\logs\installer-silent.log` | 自动升级时安装器的 `/LOG` 输出，排查"升级没装上"看这里。**v2.1.7.0 起超过 1 MB 自动轮转**（`.1`） |
| 托盘日志 | `%LOCALAPPDATA%\DrcomAutoLogin\tray.log` | 托盘小程序自己的日志（用户目录，服务读不到分区的那个）；**v2.1.7.0 起面板日志页可直接查看**，诊断包也会采集（超过 1 MB 轮转） |
| 升级前备份 | `<脚本目录>\backup\<旧版本>\` | 每次自动升级前把**代码文件整目录**备份 + `manifest.json`（逐个 sha256）；**回滚用**，保留 7 天（至少留最新 2 份）。只含代码与一份供人工比对的 `config.json`，**不含密码** |
| 服务输出 | `<脚本目录>\logs\service_stdout.log` / `service_stderr.log` | NSSM 捕获的标准输出 / 错误，**1 MB 轮转**（`install.bat` 与 `setup.iss` 两处参数一致，冒烟有同步断言） |
| 品牌图片 | `<脚本目录>\branding\web-logo-*.png` | Web UI 顶栏 logo 与站点图标，由 `/branding/*` 只读路由提供 |

---

## 认证协议

> 以下接口为**福建农业职业技术学院**实测结果，其它学校请自行确认。

### ① 查询在线状态

```
GET http://{HOST}/drcom/chkstatus?callback=cb&jsVersion=4.X     （端口 80）
```

- 响应为 **JSONP**：`cb({"result":1,"uid":"...","AC":"...","oltime":N,...})`
- `result == 1` → **已在线**；`result == 0` → 未在线

### ② 提交登录

```
GET http://{HOST}:801/eportal/portal/login?callback=dr{随机数}&login_method=1
    &user_account={账号}{后缀}&user_password={密码}
    &wlan_user_ip=..&wlan_user_ipv6=&wlan_user_mac=..
    &wlan_ac_ip=..&wlan_ac_name=..
    &jsVersion=4.1.3&lang=zh-cn&v={随机数}
```

- 响应为 **JSONP**：`dr{随机数}({"result":1,"msg":"...","ret_code":0})`
- `result == 1` → **登录成功**；否则 `msg` 字段为失败原因

### ③ 参数取值优先级（踩过坑的地方）

登录表单里的 `wlan_user_ip` / `wlan_user_mac` / `wlan_ac_ip` / `wlan_ac_name` **不能乱填**，该校门户脚本 `a41.js` 使用如下降级链（依次尝试，取第一个可用值）：

| 参数 | 取值优先级 |
| --- | --- |
| `wlan_user_ip` | 认证页重定向 URL 的 `wlanuserip` → `chkstatus` 响应的 `v46ip` → `ss5` → `v4ip` → `hex16ToString(ss3)` → 本机网卡 IP |
| `wlan_user_mac` | 认证页重定向 URL 的 `mac` → `chkstatus` 响应的 `ss4` → `olmac` → 占位常量 `000000000000` |
| `wlan_ac_ip` / `wlan_ac_name` | 认证页重定向 URL 的 `wlanacip` / `wlancname` |

> **本 Windows 版当前实现的简化版**（`discover_network()`）：
> 从 `chkstatus` 响应取 `v4ip` 作 `wlan_user_ip`，取 `olmac` 作 `wlan_user_mac`（做去 `:` / `-` 并转大写），
> `v4ip` 缺失时回退到 UDP `connect` 探测出的本机网卡 IP；
> `wlan_ac_ip` / `wlan_ac_name` 目前**发送空字符串**（`""`），该校网关对此接受。
> 若你在其它学校环境遇到登录被拒，优先按上表补齐这些参数。

### ④ 关于「重定向」

未认证时，网关通常会**把普通 HTTP 请求 302 重定向到认证页**（认证页 URL 上会带 `wlanuserip` / `mac` / `wlanacip` 等查询参数）。
浏览器里看到的就是那个页面；本项目的做法是**直接按上面的接口规则发请求**，不解析重定向 HTML，因此更稳定、更快。

---

## 目录结构

```
StardustFlashLink/             # 远端仓库名（默认 clone 目录名）
├── 联网_service.py            # 入口：配置 / 密码 / 状态 / 退避 / 线程调度 / main()
├── protocol.py                # 认证协议：等网络 → 查在线 → 登录、网络发现
├── web_api.py                 # HTTP 路由 + 内联单页 Web UI（HTML/CSS/JS 全在 _HTML_PAGE）
├── auto_update.py             # 自动升级：探测 / 下载 / 校验 / 静默安装 / 熔断 / 启动钩子
├── eula.py                    # EULA 与 CHANGELOG 读取
├── version.py                 # 版本号 + 版本代号（唯一来源）
├── tools.lock.json            # 上游工具 SHA256 锁（NSSM / 内嵌 Python / 中文语言文件）
├── metrics.py                 # 连接质量统计：从业务日志现算（v2.0.8.0）
├── profiles.py                # 配置方案：位置相关字段快照 + 按 SSID 自动切（v2.0.9.0）
├── tray.py                    # 用户会话里的托盘小程序：断线通知 / 立即重连（v2.0.6.0）
├── install.bat                # 一键安装：注册并启动 Windows 服务
├── uninstall.bat              # 一键卸载：停止并移除服务
├── README.md                  # 本文件
├── CHANGELOG.md               # 逐版本变更（README 只留摘要）
├── LICENSE                    # MIT 许可证
├── AGENTS.md                  # AI / 协作者编辑规范（改代码前请读）
├── _smoke_static.py           # 静态冒烟测试（python _smoke_static.py）
├── _smoke_http.py             # HTTP 层冒烟测试（python _smoke_http.py）
├── docs/
│   ├── VERSIONING.md          # 版本号规则 / 版本线代号表
│   ├── PR-WORKFLOW.md         # PR 与合并策略（机器人审核 / 必需检查 / 分支保护）
│   ├── RELEASING.md           # 两条 Release 通道 / 发布说明「模板 + 渲染器」
│   ├── STORAGE.md             # 配置 / 密码 / 历史存储选型（暂不实施 SQLite）
│   ├── screenshot-webui.png       # Web UI 截图（亮色）
│   └── screenshot-webui-dark.png  # Web UI 截图（暗色）
├── .github/
│   ├── scripts/
│   │   ├── pr_review.py       # PR 机器人审核规则（纯标准库）
│   │   └── render_release_notes.py  # 发布说明渲染器（纯标准库）
│   └── workflows/
│       ├── build-installer.yml    # 构建安装包并发布两条 Release
│       ├── pr-bot.yml             # PR Bot：跑 pr_review.py 并贴评论
│       └── pr-checks.yml          # PR Gate：语法检查 + 两个冒烟
└── packaging/                 # 【可选】打包成安装程序
    ├── build.bat              # 构建入口（双击运行）
    ├── build.ps1              # 构建逻辑（自动准备 NSSM / Inno Setup）
    ├── setup.iss              # Inno Setup 6 脚本
    ├── stop-tray.ps1          # 升级前请走托盘（按「tray.py + 安装目录」精确匹配，v2.0.8.1）
    ├── RELEASE-NOTES.md       # 正式版 Release 说明模板（CI 渲染占位符）
    ├── RELEASE-NOTES-installer.md  # 固定下载通道（tag installer）的短模板
    ├── LICENSE.txt            # 安装包内附的许可证
    ├── config.json.template   # 默认配置模板（安装时复制为 config.json，已存在则不覆盖）
    ├── password.txt.template  # 密码文件占位模板（内容为空）
    ├── branding/              # app.ico / EULA.rtf / web-logo-*.png / wizard-left-*.png / wizard-small-*.png
    └── README.md              # 打包与安装包使用说明
```

> 运行时才会生成、**不在仓库中**：`config.json`、`password.txt`、`password.<方案名>.txt`、`logs\`、`tools\`（NSSM）、`python\`（CI 构建时下载的内嵌 Python 运行时，打进安装包）、`packaging\output\`。

---

## 快速开始

### 30 秒上手（装完 → 打开面板 → 看到第一个结果）

> 只想先跑起来看这四步；细节在后面「路径 0 / A / B」。

1. **装**：下载[固定下载通道](https://github.com/TSS-Small-sunshine/StardustFlashLink/releases/tag/installer)里的 `StardustFlashLink-Setup-v*.exe` 双击安装（安装包已内嵌 Python，无需另装）；源码方式则是**管理员**运行 `install.bat`。
2. **打开**：浏览器访问 <http://127.0.0.1:8848>。首次打开且账号 / 密码还没配时，会自动出现「三步开始自动登录」引导（填账号 → 验证登录 → 完成），跟着填就行。
3. **填账号**：账号（纯数字学号 / 工号）→ 运营商后缀 → 两次密码 → 点「保存账号与密码」。
4. **验证**：点「立即登录」，状态页显示「已登录 / 登录结果：成功」即完成；之后开机会自动登录，默认每 30 分钟自检一次。

> 没成功：先看「状态」页的「上次错误」，再翻 `logs\campus_login.log`，或对照[常见问题](#常见问题)。

### 路径 0：直接下载安装程序（最省事，推荐）

打开 <https://github.com/TSS-Small-sunshine/StardustFlashLink/releases/tag/installer> → 下载 `StardustFlashLink-Setup-v*.exe` → 双击安装；装完接着看上面「30 秒上手」第 2–4 步。

> 安装包**已内嵌 Python 运行时**，目标机无需预先安装 Python。

### 路径 A：一键安装（源码方式）

> 此方式需要本机已安装 Python 3（安装包方式不需要）。

1. **确认已安装 Python 3**（实测 3.14），命令行执行 `python --version` 能看到版本号
2. **以管理员身份**双击 `install.bat`（脚本会自动请求提权）
3. 脚本会自动完成：
   - 下载 NSSM 2.24 到 `tools\nssm.exe`（已存在则跳过）
   - 注册并启动 Windows 服务 `DrcomAutoLogin`
   - 在桌面和开始菜单创建「Dr.COM 配置」快捷方式
4. 接着按上面「30 秒上手」第 2–4 步：打开 `http://127.0.0.1:8848` → 填账号 / 运营商 / 密码 → 点「立即登录」验证；其余配置项在「配置」页改完点「保存配置」

### 路径 B：打包成安装程序（可选）

1. 安装 **Inno Setup 6**（`build.bat` 会检测，缺失时可自动下载安装）
2. 双击运行 `packaging\build.bat`（会自动准备 NSSM 并调用 `ISCC.exe` 编译）
3. 构建产物：`packaging\output\StardustFlashLink-Setup-v2.1.9.0.exe`
4. 把该 `.exe` 分发出去，双击即按向导安装（可勾选「创建桌面快捷方式」「安装后立即启动服务」）

---

## 自动构建（GitHub Actions）

推送代码到 `main` 后，GitHub Actions 会自动在 Windows runner 上用 Inno Setup 构建安装程序：

1. 打开 <https://github.com/TSS-Small-sunshine/StardustFlashLink/actions>
2. 构建完成后，产物在 `Actions → 对应 run → Artifacts → DrcomAutoLogin-Setup`

也可以直接从 Releases 下载（**每次「有产物变化」的代码推送会覆盖更新，链接固定**；纯文档 / `.github/**` / `docs/**` 改动不触发构建，见下方约定）：

<https://github.com/TSS-Small-sunshine/StardustFlashLink/releases/tag/installer>

> CI 流程：安装 Inno Setup 6 → 准备中文语言文件 → 下载 NSSM 到 `tools\` → 下载并解压内嵌 Python 到 `python\` → 用 ISCC 编译 `packaging\setup.iss` → 校验产物 → 上传 artifact → 发布到 tag `installer` 的 Release。

### 分支与发布约定

| 约定 | 说明 |
| --- | --- |
| 分支命名 | `<type>/<简短描述>`，type ∈ `feat` / `fix` / `hotfix` / `docs` / `chore` / `refactor` / `test` / `ci` / `build` / `perf` / `style` / `revert`（完整规则见 [`docs/PR-WORKFLOW.md`](docs/PR-WORKFLOW.md)）。历史版本分支把版本号写进描述：`feat/v{版本}`（功能版，如 `feat/v2.1.3.0`）、`fix/v{版本}`（修复版，如 `fix/v2.0.7.1`）、`hotfix/v{版本}`（紧急修复，如 `hotfix/v2.0.9.1`） |
| 合入与发版 | 任何改动 → 开分支 → PR（机器人审核 + `PR Gate`）→ squash 合 `main`；**合并到 main 的 push 自动触发** `build-installer.yml` 发版（纯文档 / `.github/**` / `docs/**` 改动不触发，见 workflow 的 `paths-ignore`） |
| 版本号单一来源 | `version.py` 的 `VERSION`；`packaging/setup.iss` 的 `MyAppVersion`、NSSM 服务描述、`install.bat` 描述、模块 docstring 必须同步 |
| 手动重跑 / 演练 | 需要重跑或只验证发布说明时用 `workflow_dispatch`（`dry_run=true` 只渲染、不发 release）：<br>`gh workflow run "Build Windows Installer" -R TSS-Small-sunshine/StardustFlashLink --ref main` |
| 一次构建出两条发布 | ① tag `installer`（**prerelease**，固定下载链接）；② tag `v{版本}`（**非 prerelease** —— `/releases/latest` 只认它，是自动升级通道） |
| 产物名固定 | `StardustFlashLink-Setup-v{版本}.exe`（不变量 I9，存量下载链接依赖它） |

> 自动升级客户端读 `/releases/latest` → 取 `tag_name` 与 asset 的 `digest`（sha256）→ **fail-closed** 校验通过才执行安装器。
> 因此每次发版都必须有非 prerelease 的 `v{版本}` release，否则升级链路拿不到版本号与校验值。

---

## Web UI 说明

浏览器打开 `http://127.0.0.1:8848`，共 4 个标签页：

| 标签 | 用途 |
| --- | --- |
| 📊 **状态** | 查看「网关是否可达 / 是否在线 / 上次登录时间与结果 / 下次检查倒计时」；提供「🔄 立即登录」手动触发一次认证 |
| ⚙️ **配置** | 修改认证网关与端口、自检开关与间隔、网络等待超时、UI 端口、网络位置守卫与配置方案（含选中方案的账号 / 专属密码）；点「💾 保存配置」立即生效（UI 端口需重启服务）。顶层的账号 / 运营商 / 密码在「状态」页的「账户与登录密码」卡里改；**升级设置不在这里**，在「关于 → 更新」 |
| 📝 **日志** | 实时查看并**切换**业务 / 升级 / 服务输出 / 安装 / 托盘日志（含轮转档），支持关键字过滤、等级筛选、自动滚动、按所选文件下载；顶上可临时切 **DEBUG**（仅排障用，**最长 10 分钟自动回落到 INFO**）；下方「日志占用与诊断包」卡可看各日志占用并下载**脱敏诊断包**（账号 / MAC 打码、不含密码） |
| ℹ️ **关于** | 显示程序版本、服务启动时间与运行时长、配置 / 密码 / 日志文件位置；提供「🔁 重启服务」与「🗑 卸载服务」提示；另有整块「**更新**」：立即检查更新 / 立即升级 / 查看升级历史 / 升级设置（自动检查间隔、磁盘余量、**版本回滚**）与查看更新日志 |

---

## 配置文件说明

`config.json`（与 `联网_service.py` 同目录；缺失或损坏时自动生成默认值）：

| 字段 | 类型 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `host` | 字符串 | `"172.16.80.3"` | 认证网关地址（**换学校必须改**） |
| `port` | 整数 | `80` | 在线状态探测端口，取值范围 `1-65535` |
| `account` | 字符串 | `""` | 校园网账号（**纯数字**，不含运营商后缀）；**可以留空** —— 未填时跳过登录并在状态页提示「账号未设置」 |
| `suffix` | 字符串 | `""` | 运营商后缀，只能是 `""` / `"@yd"` / `"@dx"` / `"@lt"` |
| `auto_check_enabled` | 布尔 | `true` | 是否启用周期自检 |
| `auto_check_interval_min` | 整数 | `30` | 自检间隔（分钟），只能是 `5` / `15` / `30` / `60` / `120` |
| `network_wait_timeout_sec` | 整数 | `60` | 每次检查前等待网关可达的最长秒数，取值范围 `10-300` |
| `ui_port` | 整数 | `8848` | Web UI 监听端口，取值范围 `1024-65535`（**修改后需重启服务**） |

> 以上字段在保存时都会经过校验，非法值会被拒绝并给出提示。

---

## 常见问题

**Q1：服务起不来 / 装了但没反应？**
看 `logs\service_stderr.log`。**使用安装包版本时不会出现该问题**（安装包已内嵌 Python 运行时，目标机无需预装 Python）。若用源码方式：最常见原因是 Python 不在 PATH —— 命令行执行 `python --version` 验证，或改用 `py -3` 启动器 / 把 Python 装到 `%LOCALAPPDATA%\Programs\Python\Python3*`（`install.bat` 会自动找这几处，**不再认 `C:\Python314`** 这种写死路径）。装完可用管理员运行 `tools\nssm.exe restart DrcomAutoLogin`。

**Q2：日志一直显示「网关不可达」？**
说明当前不在校园网内，或被分到了别的网段。确认已连上校园网 Wi-Fi / 网线，并核对 `config.json` 的 `host` 是否为所在学校的网关地址（本项目默认值是**福建农业职业技术学院**的 `172.16.80.3`）。

**Q3：提示登录失败？**
依次检查：账号是否为纯数字（后缀单独在 `suffix` 里选）；密码是否正确；运营商后缀是否选对（移动 `@yd` / 电信 `@dx` / 联通 `@lt`，校内网选空）；最后看 `logs\campus_login.log` 里的 `ERROR` 行，失败原因会写在接口返回的 `msg` 里。

**Q3.5：换了个 Wi-Fi / 网络后提示「AC认证失败」？**（不同版本 AC 的门户参数不一样）
从 v2.1.3.11 起，程序会在登录前**自动分析门户**：未认证时请求几个外部探测地址，读门户跳转（302 的 `Location`，或 200 页面里的 JS 变量）里的 `wlanacip` / `wlanacname` / `wlanuserip` / `mac` / `ssid`，登录时自动带上 —— 老 AC（如 `SR8806-X-S`）和新 Ruijie AC（如 `Ruijie_Ac_cc73fa`）都不用配置。判断方法看 `logs\campus_login.log`：

- 有 `门户参数发现（来源=location/body）：wlanacip=… wlanacname=…` → 自动识别成功；
- 有 `门户参数未发现（5 个探测地址都没拿到…）` 且随后 `AC认证失败` → 说明这个网络的门户探测被拦/版本特殊。此时可以**手动兜底**：在 `config.json` 里加两个键（值照抄浏览器里门户跳转 URL 里的 `wlanacip=` 和 `wlanacname=`，Web UI 保存配置不会清掉它们）：

```json
{
  "wlan_ac_ip": "172.16.200.252",
  "wlan_ac_name": "Ruijie_Ac_cc73fa"
}
```

改完重启服务生效（或点 Web UI「重启服务」）。

**Q4：Web UI 打不开（`http://127.0.0.1:8848`）？**
先确认服务在运行（`tools\nssm.exe status DrcomAutoLogin`）。若 `8848` 被别的程序占用，改 `config.json` 的 `ui_port` 或卸载重装后改端口，然后**重启服务**。注意 Web UI 只监听本机，手机等其它设备访问不了。

**Q5：怎么改密码？**
Web UI →「状态」页 →「账户与登录密码」卡 → 在「账户登录密码」与「再次输入密码」里各填一次新密码 → 点「保存账号与密码」（同一张卡也顺手保存账号 / 运营商；密码留空 = 不改密码）。密码写到当前生效的密码文件（当前方案有自己的密码就是 `password.<方案名>.txt`，否则公共 `password.txt`）。也可直接编辑 `password.txt`（UTF-8 单行，前后不要空格）后重启服务。

**Q6：怎么卸载？**
- **脚本方式**：管理员运行 `uninstall.bat`。它会停止并移除 Windows 服务、删除桌面与开始菜单快捷方式；随后**询问**是否一并删除 `config.json`、`password.txt` 与 `logs\`（**默认保留**，直接回车即保留）。注意 `tools\`（NSSM）不会被自动删除，需要彻底清理可手动删掉整个目录。
- **安装包方式**：走「控制面板 → 程序和功能」卸载，或开始菜单里的卸载入口。它会停止并移除服务，并清理 `logs\` 与 `tools\`，但**保留** `config.json` 与 `password.txt`。

**Q7：安装 / 运行被 Windows 拦截（「Windows 已保护你的电脑」/「智能应用控制」/ Defender 误报）？**
先分清是哪一类，处置完全不同：

- **SmartScreen**：右键安装包 → 属性 → 勾选 **解除锁定**，或点「更多信息 → 仍要运行」；
- **智能应用控制（SAC）**：设置 → 隐私和安全性 → Windows 安全中心 → 应用和浏览器控制 → **智能应用控制** → 关闭（⚠️ 关闭后只能重装 Windows 才能恢复，请自行权衡）；
- **Defender 误报**：保护历史记录里还原，并把样本提交给微软复核（<https://www.microsoft.com/en-us/wdsi/filesubmission>）；
- **要发给别人 / 不想让同学关 SAC**：做代码签名（OV/EV 或 Azure Trusted Signing）—— 本项目 `packaging\build.ps1` 与 CI 都支持**可选签名**，不配证书时行为完全不变。

完整判断方法、签名方案对比（含成本）与本项目配置步骤见 [`docs/SIGNING.md`](docs/SIGNING.md)。

---

## 安全说明

- **密码只在文本文件里**：公共密码在 `password.txt`、方案专属密码在 `password.<方案名>.txt`（均为 UTF-8 编码的单行纯文本文件，与其它配置分离）；源码中**没有任何硬编码凭据**
- **凭据不入库**：`password.txt` / `password.*.txt` 与 `config.json` 均已写入 `.gitignore`，不会被提交到仓库
- **需自行创建 `password.txt`**：本仓库不含该文件，请在使用前于脚本目录下自行创建并写入密码
- **Web UI 只监听 `127.0.0.1`**：不对局域网 / 外网开放，其它设备无法访问
- **接口不返回密码**：状态接口只返回 `password_status`（`set` / `missing`），永不返回密码原文
- **三道请求校验**：Host 白名单（挡 DNS rebinding）+ `Origin` 同源 + 写请求必须带 `X-Requested-With: DrcomUI`（跨站页面发不出该头）—— 纯 CSRF 因此被阻断
- **安全响应头（v2.0.13.0）**：CSP `default-src 'none'`（页面全内联，只放宽 `script-src/style-src 'unsafe-inline'`）+ `frame-ancestors 'none'`、`X-Frame-Options: DENY`、`X-Content-Type-Options: nosniff`、`Referrer-Policy: no-referrer`、`Permissions-Policy: geolocation=(), camera=(), microphone=()`
- **请求体上限（v2.0.13.0 / v2.0.14.0）**：JSON 端点 1 MB（超限回 413，且**先把已到达的字节有界排空再干净关连接** —— 否则未读数据会让 Windows 发 RST，把 413 本身冲掉）；zip 配置导入 4 MB，且**解压后**还会再查一遍（全部成员合计 ≤ 8 MB、单成员 ≤ 4 MB，挡 zip 炸弹）
- **运行时单实例锁（v2.0.13.0）**：命名互斥体 `Local\DrcomAutoLoginService`；第二个实例**什么都不做**直接退出（以前会先把线程/周期自检跑起来，直到绑端口失败才退）。升级/重启时对旧进程宽容：最多等 20 秒
- **日志脱敏**：密码不写入任何日志文件；`config.json` 也不保存密码
- **日志接口不脱敏（有意设计，不是漏了）**：`GET /api/log_tail`（面板「日志」页轮询）与 `GET /api/log_download`（下载日志文件）返回的是**日志原文**（v2.1.7.0 起两者都支持 `?name=` 选文件，不带 `name` 仍是业务日志；未知名字回 400）—— 日志里可能有账号、网关、Wi-Fi 名，这些正是排障需要的信息；能读到它的只有**本机日志所有者本人**：Web UI 只监听 `127.0.0.1`（不变量 I11），且所有 `/api/*` 都过 Host 白名单 / `Origin` 同源 / `X-Requested-With: DrcomUI` 三道校验。**要把日志发给别人时请走「下载诊断包」**（`GET /api/diagnostics`，账号 / MAC 打码、`password.txt` 永不入包）—— 自己看原文、外发看脱敏包，这条边界是刻意的。
- **权限建议**：密码文件所在目录建议只授予本机账户访问权限（服务以系统账户运行，注意共享机器的风险）
- **提交前的自动隐私守卫**：`python _smoke_static.py` 会把本机 `password.txt` / `config.json` 里的账号拿去和**所有入库文件**比对，命中即测试失败。想连安装目录一起查，先设 `$env:DRCOM_DATA_DIR = 'D:\Program Files\DrcomAutoLogin'`（CI 上没有这些文件，该项自动跳过）；`logs\*`、`update_attempt.json`、`installer-silent.log`、`config-export-*.zip` 等运行期产物全部在 `.gitignore` 内
- **截图必须脱敏**：README 截图由**仓库外**的本地渲染工具（`_ui_redesign\preview.py`，不入库、按需自备）用假数据渲染（账号打码成 `2023******`），**禁止**提交真机界面截图 —— 工具与重拍步骤见 [`AGENTS.md`](AGENTS.md)「截图规范」

---

## 免责声明

本项目**仅供个人学习研究，以及为本人自有账号提供正常上网认证便利**。使用时请遵守所在学校的网络管理规定与相关法律法规；请勿用于批量爆破、代他人认证、绕过计费或任何破坏校园网秩序的行为。因使用本项目产生的一切后果由使用者自行承担。

---

## 许可证

本项目以 **MIT 许可证**开源 — 详见 [LICENSE](LICENSE) 文件。

附加：安装包内置了 [用户协议 (EULA)](packaging/branding/EULA.rtf)，安装时会要求勾选同意。

---

## 文档索引

| 文档 | 内容 |
| --- | --- |
| 本 `README.md` | 功能、架构、协议、快速开始、常见问题 |
| [`packaging/README.md`](packaging/README.md) | 开发者构建安装包的步骤、安装 / 卸载流程、安装包目录结构、已知限制 |
| [`docs/PR-WORKFLOW.md`](docs/PR-WORKFLOW.md) | PR 与合并策略：分支模型、机器人审核规则、必需检查、分支保护与应急通道 |
| [`docs/VERSIONING.md`](docs/VERSIONING.md) | 版本号与代号规则、改版本要同步哪些字面量、发版 checklist |
| [`docs/RELEASING.md`](docs/RELEASING.md) | 两条 Release 通道、发布说明「模板 + 渲染器」规则、dry_run 验证与隐私检查 |
| [`docs/STORAGE.md`](docs/STORAGE.md) | 「配置 / 密码与历史该不该上 SQLite」的选型分析与结论（暂不实施） |

---

## 版本记录

> 这里只留**主要版本**的摘要（不是逐版本齐全），逐版本、逐条目的完整变更见 [`CHANGELOG.md`](CHANGELOG.md)。
> 版本线代号的命名规则与候选表见 [`docs/VERSIONING.md`](docs/VERSIONING.md)。

| 版本线 | 代号 | 摘要 |
| --- | --- | --- |
| **v1.0 – v1.4.0** | — | 功能成型期：NSSM 服务托管、Web UI 配置、周期自检与指数退避、一键安装 / 卸载、可选 Inno Setup 打包、内嵌 Python 运行时、GitHub Actions 自动构建、静默自动升级、配置导入导出、日志分级，并重命名为「星尘闪连」。 |
| **v2.0.0 – v2.0.3.0** | — | 2.0 时代：品牌视觉（Blue Archive 渐变 + `app.ico` / `wizard.bmp`）与 EULA；随后是稳定性与安全加固（4 个 `NameError` 升级按钮、SHA256 校验 fail-closed、Host / Origin / 自定义头校验、`password.txt` 模板行）；v2.0.3.0 把 Web UI 整体重做为 Apple 风格亚克力玻璃界面，并修掉 logo / favicon 404。 |
| **v2.1.4.0** | `Vega` 织女星 | **首次运行引导（OOBE）**：装完第一次打开面板时，如果账号 / 密码还没配齐，自动出现「三步开始自动登录」引导（填账号密码 → 保存并验证登录 → 完成），跟着点就配好了；判定走只读接口 `GET /api/oobe`，**不落新状态文件** —— 配好就自动消失，删密码 / 重装又会出现，「稍后再说」只隐藏本次会话。顺带修掉两处审计发现的界面缺陷：① 状态页「账户与登录密码」卡在没打开过「配置」页时会**把已保存的账号 / 运营商清空**（P1 静默数据丢失）→ 现在首屏先灌配置、且账号留空 = 不改账号；② 「关于 → 更新 → 保存升级设置」以前整表提交、必 400 失败 → 现在只提交升级三项。隐私侧：卸载「一并删除用户数据」现在会连 `password.<方案名>.txt`（方案专属明文密码）与 `config.json.bad-*` 一起删。接口路径 / 字段名、配置结构、服务名、安装路径**都没动** ✓。 |
| **v2.1.6.0** | `Vega` 织女星 | **面板重做（用户：「主要是丑啊，而且配置起来不舒服」）**：视觉收敛为单一靛蓝强调色 + 16px 卡片 + 8px 网格 + 极轻阴影，删掉紫渐变 / 大圆角 / 灰底盒 / 反复入场动画；页签改文字 + 底部指示条。**配置页改单列分区**（账号与密码 / 认证网关 / 自动化 / 两个进阶折叠）+ **末尾独立操作栏**（有未保存改动 / 撤销 / 保存，不再吸底遮输入），切页签不再冲掉改动；**状态页**改 hero + 3 枚数据块 + 有错才出现的错误条，凭据编辑搬到配置页；**关于页**收紧。顺手修 7 条老 Bug：日志吸底抢滚动、升级成功横幅关不掉、保存凭据冲掉未保存配置、升级按钮指向错页 / 已是最新仍可点、日志刷新失败报成功、toast 类型错、OOBE 关闭后回调还在跑。API / 配置结构 / 服务名 / 安装路径**都没动** ✓。 |
| **v2.1.5.0** | `Vega` 织女星 | **界面刷新（FlClash 风格）**：设计令牌（8px 间距阶梯 / 字号阶梯 / 卡片圆角 24–26px）落地，默认「星尘风」收敛为浅灰底 + 实心白卡 + 极轻阴影；状态页 hero 卡聚焦「状态 + 当前账号 + 立即登录」，日常 / 诊断统计从长条改成**每格一张独立数据卡**（数值字号提一档、错误态整卡浅橙底）；配置页改成**分组设置列表**（一行一项、左标签右控件、发丝线分隔）；日志页工具栏与等级过滤改**胶囊分段控件**；关于页改**版本大卡** + 更新设置列表。信息架构、API 路径 / 字段名、配置结构、服务名、安装路径**都没动** ✓；前端仍全部内联在 `web_api.py`（无 CDN / 无构建 / 无新静态文件）✓。 |
| **v2.1.0.0 – v2.1.9.0（当前）** | `Vega` 织女星 | **开 2.1 线（代号 `Sirius` → `Vega`）** + P7 技术债清算：**① 登录异常不再泄漏密码**（P7-2）—— 登录是 GET、密码就在 URL 里，旧实现直接 `_log("…: %s", exc)`，某些异常会把整条 URL 带进日志 ✗ → 现在过 `_safe_error_text()`（只留类型 / HTTP 状态码，并擦除 URL 与 `password=`）✓；**② `next_check_at` 改单写者**（P7-4）—— 消除 `run_periodic` / `run_once` 双写竞争（界面倒计时不再跳），只有退避生效时才由 `run_once` 改写；**③ `os._exit(0)` 语义写明白**（P7-1）：**先落盘 → 再显式放锁 → 才退出**；**④ 批处理细节**（P7-3）：`install.bat` 不再硬编码 `C:\Python314`（改用 `py -3` + 常见安装位置）、`uninstall.bat` 的 `choice` 补 `/D N /T 30`（无人值守不挂死、默认保留数据）、两个脚本都写明「安装路径不能含 `!`」的限制。随后：**v2.1.1.0** 把「刚连上 Wi-Fi 要干等到下个周期」治掉了（长等待拆成 5 秒一小步、地址或 Wi-Fi 名一变就检查；配置页能点选 Wi-Fi 名；账号与后缀进方案 = 多网络多账号）；**v2.1.2.0** 是**界面重做版** —— 状态 / 配置 / 日志 / 关于四页的信息架构全部重排（状态页状态与动作合卡 + 两条统计条 + 右栏凭据；配置页只留「本机怎么上网」，升级整块搬到「关于 → 更新」；日志页改终端窗口），新增「星尘风」主题并作为默认主题，全站字体统一到 MiSans，顺手把长路径折行、统计条日期折行、间距不统一这些排版问题一并修掉；**v2.1.3.0** 把**多网络多账号**真正落到界面 —— 方案可以带**自己的账号与密码**（配置页新增「选中方案的账号与密码」，切方案时连密码一起换 ✓；以前密码只在服务启动时读过一次，方案带了专属密码也不生效 ✗），并修掉 v2.1.2.0 搬家时留下的毛病：**状态页那张凭据卡的按钮只存密码**，账号 / 运营商改了没有任何按钮能保存 ✗ → 现在一次存三样 ✓。**v2.1.3.1** 是**可靠性 / 数据安全修复版**（2026-11 代码审计）：并发写盘不再落半截配置、UTF-8 带 BOM 的 config.json 不再被重置（且损坏先备份成 `.bad-<时间戳>`）、配置页保存不再清空配置方案、密码文件读失败不再清空内存密码、配置导入的加密/未知压缩包与超限上传改为 400/413 且给中文原因、托盘「服务未响应」通知恢复、登录错误文案彻底擦除凭据、自动升级线程不再被一次异常打死、发布说明改「模板 + 渲染器」并由 CI 做残留占位符/隐私闸门。接口、配置结构、服务名、安装路径都没动 ✓。**v2.1.3.2** 是**升级链可靠性版**：升级前先做健康基线（当前服务不健康就中止升级）、执行器给回滚做归因（端口被占 → 跳过回滚；回滚后仍不健康 → 报「回滚没奏效」而不是成功）、启动钩子延迟复核升级结论并挪到端口绑定之后、清理失败的一次性计划任务、AppExit 双子值自愈、预发布版本号不再被判成更新、每个下载镜像单独校验 SHA-256；连接侧修正「在线状态未知」被当成掉线、JSONP 解析加固、托盘消息循环不再被同步 HTTP 冻住、explorer 重启后图标自动恢复；安装/发布侧补静默安装禁弹窗、卸载清理托盘注册表、发布串行化且只允许 main 发 release。**v2.1.3.3** 给升级链收尾：清理半成品备份、生成的升级脚本先过 py_compile（坏模板直接中止升级）、抢锁失败写中文原因、熔断可用 `reset_attempt` 重置；配置侧统一方案保存与切换口径（不再「能存不能切」）、host 与网关返回的 v4ip/olmac 做形状白名单、等待网络可被停止信号打断、面板延迟测量加 30 秒缓存、日志轮转竞态重试；CI/脚本侧把 workflow 输入改为 env 注入（消除表达式注入面）、PR 机器人支持中文文件名、批处理括号块改用延迟展开并去掉硬编码快捷方式路径。**v2.1.3.4** 做供应链收口：新增 `tools.lock.json` 锁定 NSSM / 内嵌 Python 的 SHA256，CI、本地构建脚本与源码安装脚本统一校验（NSSM 不符即中止/构建红，浮动项在 not_locked 里写明原因）；同时修掉「删配置方案后同名重建会继承旧密码」——删方案会一并清理 `password.<方案名>.txt`。**v2.1.3.5** 继续细化升级链：下载按镜像声明的期望字节数核对（不符换镜像）、清理 TEMP 里超过 24 小时的旧版本安装包、安装路径含 `% ! ^ & \| < >` 等 cmd 特殊字符时拒绝自动升级并提示手动安装；`packaging/build.ps1` 的版本号改为构建时从 `version.py` 读取（少一处手改同步点）；发版 CI 与本地构建的上游下载（NSSM / 内嵌 Python）加入有界重试，一次临时 503 不再让构建直接红。**v2.1.3.6** 收尾供应链可复现性：安装器中文语言文件固定到 issrc 的 commit 并锁进 `tools.lock.json`（CI 与本地构建都从 lock 读并校验，哈希不符即红；上游删 commit 时回退英文语言文件不阻断构建）；`docs/RELEASING.md` 补全「CI-only 修复需手动 dispatch 发版」「上游下载失败处置」「工具锁维护」三节。 **v2.1.3.7** 修「静默升级后托盘不见了」（审计 C-16）：升级前安装器一定杀托盘、而 `[Run]` 带 skipifsilent，静默升级结束后没人把托盘拉回来（真机 tray.log 停了约 21.5 小时）；现在启动钩子**只在本次启动确认刚升级成功时**由服务跨会话把托盘拉回当前登录会话 —— `WTSGetActiveConsoleSessionId` → `WTSQueryUserToken` → `DuplicateTokenEx` → `CreateProcessAsUserW`（`lpDesktop=winsta0\default`、无控制台窗口、用户环境块），拿不到 `SeTcbPrivilege` 就只记一行中文原因；用户主动从菜单退出托盘不会被复活。同版收掉托盘三个 P3：`--self-test` 撞单实例互斥体返回 **7（SKIP）** 而不再假通过、`CreateMutexW` 失败宁可不起也不双开、`tray.log` 轮转失败截断兜底 + 脚本指纹补头部 SHA-256（同长度同秒的替换也能认出来）；构建侧把 CI 主路径的 ISCC 钉死 **6.7.1** 并核对注册表 `DisplayVersion`。 **v2.1.3.8** 清掉 web 审计 §四 的 8 条 P3（日志读取 4MB 上限 + 轮转后 offset 复位、前端 API 统一判 `r.ok`、日志 / 登录两处轮询竞态、脏配置不再把状态接口打成 500、连点登录只触发一次、弹窗焦点管理、导入错误文案中文化）；接口、配置结构、服务名与安装路径都没动 ✓。 **v2.1.3.9** 修真机 P0「重启服务把服务自己停死」：旧实现同步跑 `nssm restart`，stop 半程会结束当前 Python 进程与它拉起的 nssm 子进程（真机返回码 3221225786 = STATUS_CONTROL_C_EXIT），start 半程永远跑不到、AppExit=Ignore 又不会再拉起 → 服务永久 STOPPED；现在把「等旧进程退出 → sc stop → sc start（有界重试）」交给任务计划程序的一次性任务（SYSTEM、不在 NSSM Job 里），失败返回 409 + 可读原因且不退出进程，回滚路径复用同一条 ✓。 **v2.1.3.10** 给「重启服务」补上最后一层：v2.1.3.9 把执行器放在安装目录（路径含空格），任务计划程序对含空格的 `/tr` 会「创建成功、/run 成功、脚本根本不执行」→ 服务留在「wrapper RUNNING、Python 没了」的假运行态；本版把执行器改放**无空格临时目录**（`%SystemRoot%\Temp` 优先）、**本进程不再主动退出**（fail-safe，任务没执行服务也保持原样）、`sc stop` 等真的 STOPPED 后再有界重试 `sc start`、失败按 PID 只杀本服务 nssm 再起一次，全过程写 `logs\restart_service.log`，启动时还清理遗留任务 ✓。 **v2.1.3.11** 修真机两条：① 新 AC（`Ruijie_Ac_cc73fa`）登录必须带 `wlanacip`/`wlanacname`（老 AC 留空能过、新 AC 留空直接「AC认证失败」，真机对照实测）→ 未认证时先探门户 302 取这些参数（形状白名单），探不到退回老行为；门户回「已经在线」按成功处理，不再反复重试。② 点「重启服务」后托盘回归：服务重启会连带结束托盘（C-16 拉起的托盘在服务进程树里），旧逻辑只在「刚升级」时拉 → 现在点重启写标记、新进程启动钩子消费并拉回本会话，用户主动退出托盘仍不会被复活 ✓。 **v2.1.3.12** 把门户 AC 自动识别做扎实：探测地址 5 个、302 与页面 JS 两种形态都解析、发现/未发现都写日志（可区分「没发现参数」和「参数不对」）、config.json 支持手动兜底 `wlan_ac_ip`/`wlan_ac_name`。同版修 README：5 个目录锚点因「emoji 标题 → `#-xxx` 锚点」失效已修复、版本记录表格被行内代码里的裸竖线撑破已转义，并加文档自检断言防回归。 **v2.1.3.13** 给面板收尾：客户端提前断开（WinError 10053 等）不再被当成服务错误记 ERROR、也不再二次写 500；`web_api.py` / `auto_update.py` 的非法转义清零（全仓 `.py` 编译零 SyntaxWarning）；Web UI 只显示折叠路径、日志文件列表改 textContent、日志轮询只在「日志」页启停、切配置页只发一次 `/api/config`；配置「读-改-写」全部纳入同一把 `CONFIG_LOCK`。 **v2.1.3.14** 补上请求读取阶段的断开：读请求行时被 RST 不再让 socketserver 把 traceback 打进 `service_stderr.log`（复用同一断开判据静默收尾，非网络异常照旧抛出）。 **v2.1.3.15** 做**卸载 / 安装器卫生**：源码方式的「一并删除用户数据」补删升级备份目录 `backup\` 里的 `config.json` 副本（J2）；`install.bat` 跳过 Microsoft Store 的 `WindowsApps\python.exe` 假别名（J3）；删掉安装器里没人创建的 `AppMutex` 死配置（J4）；卸载时清掉 `{app}\启动UI.bat`（J5）；并把「日志接口返回未脱敏原始日志是有意设计」写进 README / AGENTS。 **v2.1.3.16** 给卸载脚本加了**只读预览**（`uninstall.bat --check` / `/check`）：在自提升管理员之前识别参数，只读查询服务状态 / NSSM / 注册表自启项 / 快捷方式 / 用户数据，打印「如果现在卸载会做什么」后退出 —— 不要求管理员、不弹 UAC、不执行任何破坏性操作；顺手把 `install.bat` / `uninstall.bat` / `setup.iss` 里写错的「UTF-8 BOM」编码注释改成事实（三个文件实际都是 UTF-8 无 BOM，给 bat 加 BOM 反而会让首行 `@echo off` 成为乱码命令）。 |
| **v2.1.9.0** | `Vega` 织女星 | **运行时 DEBUG 开关（issue #93 ⑦）**：日志页可临时切 DEBUG（**最长 10 分钟自动回落到 INFO**，避免忘关把日志刷爆），等级筛选补 DEBUG chip，工具栏显示剩余时间；API 只增 `GET/POST /api/log_level`（未注入时 GET `available=false` / POST 503）。 |
| **v2.1.8.0** | `Vega` 织女星 | **日志行格式 v2（issue #93 ⑥ PR-B）**：`[时间.毫秒] [级别] [thread: 线程名] 消息` —— 同一秒内多行可排序、可归因到 `startup-trigger` / `periodic-check` / `auto-update` / Web 线程；读端同时兼容 v1/v2（旧日志照常解析，面板统计不断档）。接口 / 配置 / 服务名 / 安装路径未动 ✓。 |
| **v2.1.7.1** | `Vega` 织女星 | **日志格式 v2 的读端先兼容**（毫秒 + 线程段；写端 PR-B 再做，顺序不能反）＋ **安装被拦截的处置与可选代码签名**：新增 `docs/SIGNING.md`（分清 SmartScreen / 智能应用控制 / Defender / 企业 WDAC，含 OV / EV / 自签 / Azure Trusted Signing 对比），`packaging/build.ps1` 与 CI 支持可选签名（不配证书零影响，证书永不入库）。 |
| **v2.1.7.0** | `Vega` 织女星 | **日志系统第一批（issue #93 的 P0 五条）**：**① 日志页可切换文件** —— 业务 / 升级 / 服务输出 / 安装 / 托盘日志及轮转档都能在面板里选着看、按所选文件下载（`/api/log_tail`、`/api/log_download` 新增可选 `name`，**不带 `name` 仍是业务日志**，I5 兼容），诊断包入口提到工具栏；**② 托盘日志进采集面** —— `%LOCALAPPDATA%\DrcomAutoLogin\tray.log`（用户目录，不在安装目录）进入日志清单与诊断包；**③ 每次检查固定打一行判据** —— `方案=… ssid=… 本机IP=… 守卫=放行/拦截(原因) 退避=…`，排障不用再从门户参数反推用的是哪个方案；**④ 轮转口径收口** —— `installer-silent.log` 加上限（1 MB × 1，不再无界增长），面板轮转提示改为**从真实常量渲染**（业务 5 MB × 3 / 升级 2 MB × 2 / NSSM 1 MB / 托盘 1 MB，改常量文案跟着变），`install.bat` 与 `packaging/setup.iss` 两处 NSSM 参数一致并有冒烟同步断言；**⑤ 等级词对齐** —— `upgrade.log` 统一写 `[WARNING]`（以前写 `[WARN]`，面板按「警告」筛选**一条升级失败都看不到**）。接口只增不改、前端仍全内联、零第三方依赖 ✓。 |
| v2.0.14.0 | `Sirius` 天狼星 | 把 P1 / P3 两条线上最后几个「边界上不对」的口子补齐（都不是新功能）：**① 配置导入连「解压后」体积一起管**（P1-6）—— 旧实现只看上传的 4 MB，几十 KB 的 zip 能解出几十 GB ✗，现在**在任何 `read()` 之前**先扫 `infolist()`（单成员 ≤4 MB / 合计 ≤8 MB），且 `schema_version` 传 `"abc"` 这类怪类型由 **500 改 400**（异常类型补齐 ValueError/TypeError/KeyError）；**② 空账号不再挡住整份配置保存**（P1-7）—— 旧校验要求 `account.isdigit()`，新装机连「自动升级」开关都存不下去 ✗，现在允许留空、协议层跳过登录并提示「账号未设置」（不计退避）；**③ 周期自检线程遇到异常不再静默死掉**（P3-2）—— 整圈包 try/except + 60 秒冷却，线程必须活着，顺带把 `cfg["auto_check_interval_min"]` 换成 `.get(..., 30)`。 |
| v2.0.13.0 | `Sirius` 天狼星 | Web 层加固三件（P3-6 / P3-7）：**① 安全响应头** —— CSP `default-src 'none'`（页面全内联，只放宽 `script-src/style-src 'unsafe-inline'`）+ `frame-ancestors 'none'` / `X-Frame-Options: DENY` / `X-Content-Type-Options: nosniff` / `Referrer-Policy: no-referrer` / `Permissions-Policy`，HTML 与 JSON / zip 响应**统一带**；**② 请求体上限** —— JSON 端点 1 MB，超限回 413 且**先把已到达的字节有界排空（≤4 MB）再干净关连接**（不排空的话 Windows 会因未读数据发 RST，把 413 本身冲掉 ✗，这条是实测踩出来的）；**③ 运行时单实例锁** —— 命名互斥体 `Local\DrcomAutoLoginService`，第二个实例**什么都不做**直接退出（旧行为会先把线程/周期自检跑起来，直到绑端口失败才退 ✗），对升级 / 重启路径宽容（最多等旧进程 20 秒）。 |
| v2.0.12.0 | `Sirius` 天狼星 | 补日常运维两件小事：**① 日志自动轮转** —— 业务日志 `campus_login.log` 改 5 MB × 3 份、升级日志 `upgrade.log` 改 2 MB × 2 份（统计从 `.3 → .1 → 当前` 拼接入账，轮转不断档）；**② 一键脱敏诊断包** —— 新增 `GET /api/logs`（占用明细）与 `GET /api/diagnostics`（内存生成 zip），包内账号 / MAC 打码、`password.txt` **永不入包**。 |
| v2.0.11.0 | `Sirius` 天狼星 | 给「升坏了」补退路：**整目录备份 + 自动/手动回滚**（P6-6 / 路线图 #16）。升级前把**随包分发的 9 个代码文件**备份到 `{app}\backup\<旧版本>\` 并写 `manifest.json`（逐个 sha256）；执行器在两轮健康探测都不通过时**自动**「停服务 → 校验并还原这些文件 → 起服务 → 再探」，Web UI「配置 → 自动升级 → 版本回滚」也能手动一键回退（跑的是**同一份**回滚脚本，手测到的就是自动会跑的）。回滚三铁律：① **只还原代码**，`config.json` / 密码 / 方案一律不动；② **fail-closed**（清单缺失、备份被改坏、拿错版本、文件名带路径分隔符 → 全部拒绝，且 all-or-nothing）；③ 备份保留 7 天但**至少留最新 2 份**。顺带修掉一个「换备份方案才会暴露」的陷阱：启动钩子原先「%TEMP% 里没有旧式备份就 return」，会把尝试确认 / 执行器结果 / AppExit 自愈 / 托盘自启**整段静默跳过** ✗。 |
| v2.0.10.0 | `Sirius` 天狼星 | 把 v2.0.9.1 里自己写下的待办做完：升级**收尾判定改探 HTTP**。执行器跑完安装器后用随包内嵌的 Python 探 `http://127.0.0.1:<ui_port>/api/health` —— 拿到 `{"ok":true}` 才算「服务真的活了」（此前只看 `sc query`，而那是 nssm 的 wrapper：`AppExit=Ignore` 下里面的 Python 崩了它照样 RUNNING ✗，v2.0.8.0 / v2.0.9.0 两次事故就是这么「升完才发现」的）。探不到先**自动「停 + 起」重启一次**再探一次；结论写进 `%TEMP%\drcom_apply_update.rc`（`health=OK\|FAIL`）与 `logs\upgrade.log`（中文告警 —— 服务真起不来时 Web UI 也打不开，那行日志就是唯一告警面，托盘右键「打开日志目录」即可看到）。探针自包含、只用标准库、**不 import 项目模块**、禁用系统代理，缺件时退回旧判据（`health=SKIP`）。顺手修掉一个从 v2.0.4.2 起就在的老坑：执行器的 `installer_rc=` 因为 `echo …=0>"…"` 被 cmd 当成「句柄 0 重定向」而**从来没落盘**（rc 文件是空文件）→「安装器非 0 退出码就告警」一直是死代码 ✗，现改为把重定向写在前面的写法 ✓。 |
| v2.0.9.1 | `Sirius` 天狼星 | 🔴 **紧急修复**：v2.0.9.0 在 `main()` 里多写了一句 `import protocol as _protocol_mod` ✗ —— **函数内的 import 会让该名字在整个函数里变成局部变量**，于是同一函数里更早的 `_protocol_mod._attach(...)` 直接 `UnboundLocalError` → 服务启动即退、Web UI 端口消失 ✗。已删掉该行（模块顶部本来就导入过 ✓），并加**静态守卫**：服务里出现「函数内 import 模块别名」一律判失败 ✗。 |
| v2.0.9.0 | `Sirius` 天狼星 | 新增**配置方案**（B5）：教室 / 宿舍 / 家里各存一套「位置相关设置」（网关 / 检查间隔 / 守卫白名单），一键切换；填了 Wi-Fi 名的方案可在打开总开关后**按 SSID 自动切**（默认关，免得手动选择被系统改掉）。方案**只装位置相关字段**（账号密码与升级设置不进方案），切换是**先全量校验再原子写盘**，坏方案永远上不了线。新增 `profiles.py` + 5 个 `/api/profiles*` 端点 + 配置页卡片。 |
| v2.0.8.1 | `Sirius` 天狼星 | 🔴 **紧急修复**：升级时安装器可能**中途回滚**，把安装弄成「一半新一半旧」（真机实测 2.0.7.1→2.0.8.0：托盘进程锁着 `python\libcrypto-3.dll` → Inno 静默模式 Abort → 回滚删掉了新模块，服务 `import` 崩、Web UI 端口消失 ✗）。修法：**装前先请走托盘**（`stop-tray.ps1`，按「tray.py + 安装目录」精确匹配 ✓）+ **服务侧可选模块降级**（`import metrics` 失败只丢面板、服务照常 ✓）。另加**打包完整性守卫**：服务 import 的本地模块与 `setup.iss` 清单逐一比对，漏一个 CI 就红 ✓。 |
| v2.0.8.0 | `Sirius` 天狼星 | 新增**连接质量面板**（B4）：状态页给出近 7 天的在线率 / 掉线重登次数 / 平均恢复耗时 / 当前延迟 + 一张纯 CSS 柱状图。数据**全部从已有的 `logs/campus_login.log` 现算**（不落第二份状态文件 → 重启不清零、升级不丢），新增 `metrics.py` 与 `GET /api/metrics?days=N`，接口优雅降级（模块未注入 / 日志被删都只回空指标，绝不 500）。 |
| v2.0.7.1 | `Sirius` 天狼星 | 修**升级后托盘还在跑旧代码**：安装器确实又拉了一次托盘，但老实例握着单实例互斥体 → 新实例启动即秒退，于是「文件已换、代码没换」且完全静默（v2.0.7.0 的唤醒/换网重连就这样白装了 ✗）。现在托盘每 10 秒顺手比一次自己脚本的 `(mtime, size)` 指纹，一变就**先放手互斥体 → 起新进程 → 自己退出**；起不来则把互斥体拿回来继续跑（只记一行日志）。 |
| v2.0.7.0 | `Sirius` 天狼星 | 新增**事件驱动立即重连**（B3）：换网 / 睡醒后以前最多要等一个检查周期（默认 30 分钟）才补上登录 ✗。现在托盘当事件源 —— 监听 `WM_POWERBROADCAST`（睡醒后延 4 秒，等网卡连上）与 `NotifyAddrChange`（插网线 / 换 Wi-Fi / DHCP 换地址，立刻），一到就 `POST /api/login`；5 秒去抖防连打，监听线程出问题只退化成原来的 10 秒轮询。 |
| v2.0.6.3 | `Sirius` 天狼星 | 修**升级接口「假成功」**：先点「立即检查更新」、紧接着点「立即升级」时，第二个请求会被升级锁挡掉，但接口一律先回「已提交」✗ —— 用户以为点了没反应。现在两个入口**先探锁再回车**：忙就回 409 + 当前进度（「任务进行中（检查 GitHub 最新版本...），请稍候再试」）且不白启后台线程，空闲才回「已提交」并真的开跑。 |
| v2.0.6.2 | `Sirius` 天狼星 | 修**自动升级上来的用户托盘不自启**：从 2.0.4.4 升到 2.0.6.1 后 `HKLM\...\Run` 的启动项没落地 —— 根因是"新任务没法靠旧版本传"（旧版执行器只会传 `/TASKS=desktopicon,startservice`，Inno 就把新加的 `trayicon` 当成未选中 ✗）。改由**服务启动时对齐**：安装器把「是否自启」写进 `HKLM\SOFTWARE\DrcomAutoLogin\TrayAutostart`，服务每次启动据此建/修/删 `Run` 项 —— 任何升级路径都能自愈。 |
| v2.0.6.1 | `Sirius` 天狼星 | 修 B2 的自启漏洞：托盘启动项原挂 `HKCU`，而自动升级以 SYSTEM 身份运行安装器 → 会写进 SYSTEM 的配置单元 ✗。改挂 `HKLM`；另加「安装目录里 `tray.py` 连续两次不在 → 托盘自行退出」，避免卸载后留孤儿图标。 |
| v2.0.6.0 | `Sirius` 天狼星 | 新增**托盘小程序 + 断线通知**（B2）：服务跑在 session 0 弹不出通知，所以加了个随登录启动的用户会话小程序 `tray.py`（纯标准库 ctypes 直调 `Shell_NotifyIcon`，无第三方依赖），每 10 秒轮询本机 `/api/status`，掉线 / 恢复 / 服务未响应时弹气泡，右键菜单可「打开配置页 / 立即登录 / 打开日志 / 退出」。安装向导新增「开机自动启动托盘」任务；**真机自检通过**（`tray.py --self-test` 的 `NIM_ADD` 被通知区接受）。 |
| v2.0.5.0 | `Sirius` 天狼星 | 新增**网络位置守卫**：可配置 Wi-Fi 名（SSID）白名单与网段（CIDR）白名单，只有命中时才执行登录检查 —— 笔记本带回家 / 连热点不再白跑认证请求；默认关闭（`network_guard_enabled`），读不到 Wi-Fi 名时 fail-open 放行。配置页新增开关 + 两个输入框，状态页副标题显示当前 Wi-Fi。接口向后兼容（`PATCH` +1）。 |
| v2.0.4.5 | `Sirius` 天狼星 | 技术债收口：`protocol.run_once` 改**非阻塞抢锁**（原先"先持锁再判忙"是死逻辑 → 连点「立即登录」会排队跑 N 次）；`config.json` / `password.txt` 写盘改用**带 pid 的唯一 tmp 名**；安装器弃用的 `IsTaskSelected` → `WizardIsTaskSelected`；新增 **PR 检查闸门**（语法 + 两个冒烟，不发布）。 |
| v2.0.4.4 | `Sirius` 天狼星 | 安装向导收口：向导图改**多尺寸 PNG**（大图 5 档 202×386 → 430×824、小图 5 档 58×58 → 124×124，Inno 6 按 DPI 自动挑）、暗色向导 + `WizardSizePercent=110`、补回欢迎页；删掉过期的单张 `wizard.bmp`。 |
| v2.0.4.3 | `Sirius` 天狼星 | 收掉自动升级的两处尾巴：`winreg` 键路径误带 `HKLM\` 前缀（`AppExit` 自愈一直误报、策略其实正确）；升级执行器的结果归档时序（服务被安装器提前拉起时别删还在跑的执行器，并把安装日志归档回 `{app}\logs`）。 |
| v2.0.4.2 | `Sirius` 天狼星 | 修**自动升级装不上**：installer 改由「任务计划程序」拉起（直启会被 nssm 的 Job Object 连坐杀掉，真机实测装不上且服务停在 `StopPending`）；升级执行器带**看门狗**（失败也把服务拉回来）、落盘 installer 退出码与日志；`AppExit` 改按 nssm 真实结构读写；升级成功只认版本号。 |
| v2.0.4.1 | `Sirius` 天狼星 | 修 `PWD_LOCK` 自锁死锁（`GET /api/config` 永久挂起 → 配置页打不开、保存卡死、自动登录停摆）；安装器外观收口：桌面 / 开始菜单 / 「应用和功能」卸载项图标改用品牌 `app.ico`，`app.ico` 随包分发到 `{app}\branding`。 |
| v2.0.4.0 | `Sirius` 天狼星 | 修「自动升级反复重装却始终装不上」的整套死循环：启动钩子终于生效、`AppExit` 空值自愈、失败熔断（3 次 / 6 小时冷却）、静默安装不再弹窗挂起、`/VERYSILENT` + `/LOG`；修「`#` 开头的密码被当成注释整行吃掉」；「查看更新日志」随包分发，缺失时给中文提示与仓库链接。 |
| 后续版本线 | 见候选表 | 代号按 `MAJOR.MINOR` 走，候选星名表见 [`docs/VERSIONING.md`](docs/VERSIONING.md)。 |

> **版本号唯一来源**： [`version.py`](version.py) 的 `VERSION` / `CODENAME` / `CODENAME_CN`。
> 安装包 `MyAppVersion`、NSSM 服务描述、`install.bat` / `uninstall.bat` 标题、`packaging/build.ps1` banner
> 全部与它保持一致，`_smoke_static.py` 会把这些不一致直接判为失败。
