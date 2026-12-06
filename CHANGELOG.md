# 更新日志

本项目的所有重要变更都会记录在此文件。

格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，
本项目遵循 [语义化版本](https://semver.org/lang/zh-CN/) 规范。

## v2.1.9.0 (feature) — 2026-12-07 · 代号 `Vega`（织女星）

> 主题：**issue #93 ⑦ —— 运行时日志级别开关（DEBUG）**，并强制**自动回落**。
> 面板的等级筛选一直有 DEBUG，但服务写死 INFO → 选 DEBUG 永远是空结果 ✗。现在日志页可临时切 DEBUG
> （只增 API `GET/POST /api/log_level`），**最长 10 分钟自动回落到 INFO**，不会因为忘了关把日志刷爆。
> 接口只增不改；前端仍全内联在 `web_api.py`、零第三方依赖 ✓。

### 🧾 运行时 DEBUG（必须自动回落）
- 服务端：`set_log_level()` / `get_log_level_info()`；`LOG_LEVEL_AUTO_REVERT_SEC = 600`，用 daemon
  `threading.Timer` 到点回落；时长夹在 60s~3600s；**任何级别都会武装回落**（避免调成 WARNING 后永远看不到 INFO）。
- API：`GET /api/log_level`（当前级别 + 剩余秒数 + `expires_at`）/ `POST /api/log_level {"level":"debug"}`
  （写接口走既有 Host / Origin / `X-Requested-With` 三道校验，请求体受 1MB 上限约束）。
  服务未注入时 GET 返回 `available=false`、POST 503（不 500）。
- 前端：日志页工具栏加「日志级别 INFO/DEBUG」下拉 + 剩余时间提示（每秒倒计时），到点自动刷新回 INFO；
  等级筛选新增 **DEBUG** chip（以前能筛，但服务从不产生 DEBUG 行）。
- 边界：只允许 DEBUG/INFO/WARNING/ERROR/CRITICAL；非法值 400；DEBUG 行同样进轮转（5 MB × 3），日志有上限。

### ✅ 验证
- 静态冒烟：**759 / 759**（基线 754，+5：DEBUG 生效并自动回落 / 非法级别拒绝 / API 契约与未注入降级 / 前后端接线 / 等级筛选含 DEBUG chip）。
- HTTP 冒烟：**71 / 71**（+3：GET / POST `/api/log_level` + 非法参数 400）。
- 真机：本机用真实 `svc.set_log_level("DEBUG", 0.1)`（测试临时调短最低时长）验证 Timer 到点回 INFO、
  `logger.level` 与 `get_log_level_info()` 一致；未重启已安装服务（不影响正在运行的实例）。
## v2.1.8.0 (feature) — 2026-12-07 · 代号 `Vega`（织女星）

> 主题：**issue #93 ⑥ 的 PR-B —— 日志行格式 v2 正式落地**：每行带**毫秒 + 线程名**，同一秒内多行
> 可排序、可归因到到底是哪条线程写的（`startup-trigger` / `periodic-check` / `auto-update` / Web 请求）。
> 读端（`metrics._TS_RE`）在 v2.1.7.1 的 PR-A 里已经先兼容 v1/v2 → 本版换写端**不会**让面板统计归零 ✓。
> 接口 / 配置结构 / 服务名 / 安装路径 / 升级链路全都没动 ✓。

### 🧾 日志行格式 v2（毫秒 + 线程名）
- 写端：`联网_service.py` 的 `logging.Formatter` 改为
  `[YYYY-MM-DD HH:MM:SS.mmm] [LEVEL] [thread: 线程名] 消息`（`%(asctime)s.%(msecs)03d` + `%(threadName)s`）。
- 读端：`metrics._TS_RE` 继续同时认 v1 / v2；面板日志页的等级筛选 / 关键字过滤 / 配色不受影响
  （仍按行内 `[LEVEL]` 识别，线程段不参与等级判定）。
- 旧日志：升级前写下的 v1 行照常解析、照常统计；轮转档 `.1`~`.3` 一起读，不断档。
- 验证（行为级）：真起 Formatter → 两条不同线程名的线程各写一行 + 可达 / 登录成功 → 断言
  ① 每行都匹配 v2 格式；② 线程名分别是 `startup-trigger` / `periodic-check`；③ `metrics` 端到端统计为
  2 次检查 / 1 次重登 / 2 次尝试。本机真机抽样（真实 `svc.logger` 写盘后读回）：
  `[2026-12-07 06:15:11.852] [INFO] [thread: startup-trigger] 开始检查 (reason=startup)`。
- 兼容性说明：日志是**文本契约**，但 v2 只在行首加毫秒与线程段，消息正文不变；按「消息内容」匹配的解析
  （metrics 的 `_ATTEMPT_RE` / 事件前缀 / 守卫 skip 判定）全部继续命中 ✓。

### ✅ 验证
- 静态冒烟：**754 / 754**（基线 751，+3：写端格式 / 线程归因 / 写读端到端统计）。
- HTTP 冒烟：**68 / 68**（本版未改接口）。
- 真机：本机用真实 `svc.logger` + 真实 `RotatingFileHandler` 抽样写盘，读回后 `metrics` 解析出
  `ms` 与各线程名；未重启已安装服务（避免影响正在运行的 v2.1.7.1 实例）。
## v2.1.7.1 (fix) — 2026-12-06 · 代号 `Vega`（织女星）

> 主题：两件跟「发出去能不能装」有关的事 —— **⑥ 日志格式 v2 的读端先兼容**（为写端 PR-B 铺路，
> 顺序反了面板统计会静默归零）；**安装被 Windows 拦截的处置 + 可选代码签名**（回答「要不要做签名」：
> 本机自用不用，分发给别人建议做）。

### 🧾 ① 日志格式 v2 读端兼容（issue #93 ⑥ / PR-A）
- `metrics._TS_RE` 现在同时认两种行：
  - v1（≤ v2.1.7.0）：`[YYYY-MM-DD HH:MM:SS] [LEVEL] 消息`
  - v2（PR-B 写端起）：`[YYYY-MM-DD HH:MM:SS.mmm] [LEVEL] [thread: 线程名] 消息`
- 事件新增 `ms` / `thread` 字段（只增），`text` 仍是消息正文；v1 消息以 `[` 开头的也不会被误吃成线程段。
- **本次只改读端**：写端（Formatter 加毫秒 / 线程段）留到 PR-B，顺序不能反（先写后读会让面板统计静默归零 ✗）。
- 断言：同一批事件 v1 / v2 两种写法 → `summarize` 结果逐项相等；v2 解析出 ms / thread；v1 方括号消息不受影响。

### 🧾 ② 安装被拦截的处置 + 可选代码签名（回答「我要做签名吗」）
- 新增 `docs/SIGNING.md`：先分清 **SmartScreen / 智能应用控制（SAC）/ Defender 误报 / 企业 WDAC** 四种拦截，
  再按「本机自用」与「分发给别人」给不同解法；含 OV / EV / 自签名 / Azure Trusted Signing 的对比与成本。
- `packaging/build.ps1` 支持**可选签名**：`DRCOM_SIGN_PFX` + `DRCOM_SIGN_PASSWORD` 或
  `DRCOM_SIGN_THUMBPRINT`（硬件令牌）→ `signtool sign` + `verify`；没配证书只提示、出包行为完全不变。
- CI（`build-installer.yml`）支持 **secrets 可选签名**（`DRCOM_SIGN_PFX_BASE64` / `DRCOM_SIGN_PASSWORD`），
  没配时整步跳过，开源用户 / 无证书构建零影响。
- README 常见问题新增 Q7（先判断是哪一种拦截 → 对应处理 → 签名的适用场景）；
  `.gitignore` 忽略 `*.pfx` / `*.p12` / `*.pvk`（证书与私钥永不入库）。
- 注意：签名**不改变**服务名 / AppId / 安装路径 / 配置 / 升级链路；证书与密码永不入库、不进日志、不进诊断包。

### ✅ 验证
- 静态冒烟：**751 / 751**（基线 743，+8：v2 读端 3 条 + 签名 / 文档 / 忽略 / README 5 条）。
- HTTP 冒烟：**68 / 68**（本版未改接口）。
## v2.1.7.0 (feature) — 2026-12-06 · 代号 `Vega`（织女星）

> 主题：**日志系统第一批（issue #93 的 P0 五条）** —— 目标：同样的四个现象，只看 `campus_login.log`
> 与一份诊断包就能定，不用再让用户单独导出文件、也不需要跑 `sc query`。
> **API 路径与字段只增不改**（`/api/log_tail` / `/api/log_download` 新增可选 `name`）；配置结构、服务名、
> 安装路径、自动升级链路全都没动 ✓；前端仍全内联在 `web_api.py`、零第三方依赖 ✓。

### 🧾 ① 日志页可切换文件（issue #93 ①）
- `api_get_log_tail` / `api_get_log_download` 新增可选 `name`（白名单，只认日志清单里的名字；未知 → 400）。
  **不带 `name` 仍是业务日志**（I5 向后兼容）；返回体新增 `name` 字段（只增）。
- 日志页工具栏加文件下拉 + 标题跟随 + 下载按所选文件；「日志占用」列表里的文件名点一下就能在窗口里看。
- 工具栏加「诊断包」入口（脱敏诊断包仍是外发推荐入口；日志页本身不脱敏 —— 见 AGENTS §5 的有意设计）。

### 🧾 ② 托盘日志进入采集面（issue #93 ②）
- `_log_paths()` 增加用户目录来源：`%LOCALAPPDATA%\DrcomAutoLogin\tray.log`（服务以 LocalSystem 跑，
  自己的 LOCALAPPDATA 指向 systemprofile → 新增 `auto_update.active_user_localappdata()`，用
  WTSQueryUserToken + GetUserProfileDirectoryW 查**活动控制台用户**的目录，拿不到就跳过、不抛异常）。
- 托盘日志与轮转档一并进 `/api/logs` 清单与 `/api/diagnostics` 诊断包；未注入 LOG_DIR（前端预览）仍返回空表。

### 🧾 ③ 每次检查固定打一行判据（issue #93 ③）
- `run_once` 每次检查开头固定一行：
  `检查判据：方案=<名字> ssid=<实测> 本机IP=<实测> 守卫=放行/拦截(原因)/未开启/未配置白名单 退避=<...>`。
- 以前只在**真的自动切换**时打方案名，「手动方案 / 没切换」两种情况看不到用的是哪个方案 → 用错方案登录只能
  靠门户参数行反推 ✗。新增行对 metrics 解析无影响（不认识的行会被安全跳过 ✓）。

### 🧾 ④ 轮转口径统一（issue #93 ④）
- `installer-silent.log` 加 1 MB × 1 上限（以前只 `copy2` 归档、从不轮转 → 长期无界增长 ✗）。
- 面板轮转提示改由 `_rotate_hints()` 从**真实常量**渲染（服务 `_attach` 注入 LOG_ROTATE_* 与 auto_update 的
  UPGRADE_* / INSTALLER_*），改常量文案自动跟着变，不再手抄一份会漂移的展示串。
- `install.bat` 与 `packaging/setup.iss` 的 NSSM 参数（`AppRotateFiles 1` / `AppRotateBytes 1048576`）保持两处一致，
  并与 `web_api.NSSM_LOG_MAX_BYTES` 有冒烟同步断言。

### 🧾 ⑤ upgrade.log 等级词统一成 WARNING（issue #93 ⑤）
- `_log_upgrade` 在**写端**把 `WARN` 规范成 `WARNING`：面板等级正则只认 DEBUG/INFO/WARNING/ERROR/CRITICAL，
  旧 `[WARN]` 行在「警告」筛选里一条都不出现 ✗（升级失败恰恰最需要看）。历史日志里的旧 `[WARN]` 行保持原样。

### ✅ 验证
- 静态冒烟：**743 / 743**（基线 730，+13：日志切换 / 未知名字 400 / 托盘日志采集 / 预览空表 / 轮转提示跟常量 /
  installer 超限轮转 / NSSM 两处同步 / WARN→WARNING 行为级 / 判据行与拦截原因）。
- HTTP 冒烟：**68 / 68**（+3：`/api/log_tail?name=` 200 + 正确行 / 未知名字 400 / `/api/log_download?name=` 文件名与内容对得上）。
- 本版只改日志读取来源与文案（+ 两个只增的可选参数），安装 / 服务 / NSSM 行为未变；真机侧仍需按 §4 看一遍
  `logs\campus_login.log` 与 `logs\service_stderr.log`（下一批发版时补真机截图 / 日志证据）。
## v2.1.6.2 (fix) — 2026-12-06 · 代号 `Vega`（织女星）

> 主题：**修 v2.1.6.1 发版后暴露的两个缺陷（issue #91 / #92）** ——
> ① 断网后重连回**同一个地址 / 同名 Wi-Fi** 不再触发即时检查（v2.1.6.1 修现象 3 时带进来的回归）；
> ② `main` 上「未设 `PYTHONIOENCODING`」的终端里静态冒烟会红，其中 1 条是测试编码缺陷、
> 2 条是 `find` 被 PATH 遮蔽导致的环境依赖（**生产执行器同样有风险**）。
> 顺手把 OOBE 验证超时改成跟 `network_wait_timeout_sec` 走。
> **API 路径与字段、配置结构、密码格式、服务名与安装路径、自动升级链路全都没动** ✓；零第三方依赖不变 ✓。

### 🐛 ① 断连后重连（同地址 / 同名 Wi-Fi）恢复即时检查（issue #92，v2.1.6.1 回归）
- v2.1.6.1 修「1 次瞬时空读的假网络变化」时，把「真断网后重连回**同一个**地址 / 同一 Wi-Fi 名」
  也一起判成了没变化 —— 家里路由器重启、DHCP 续租同 IP 这类主流场景，自动登录从秒级退化成
  等下一周期（默认 30 分钟）或退避。
- 修：`NetworkWatcher` 增加**连续空读计数**（`DISCONNECT_EMPTY_READS = 2`）：
  1 次空读仍按噪声处理（现象 3 不回潮 ✓）；**连续 ≥2 次**才算真断连，重连回同一地址 / 同名
  Wi-Fi 时返回「断开后恢复」→ 立刻补一次检查 ✓（地址 2 跳 ≈ 10 秒；Wi-Fi 名 2 次探测 ≈ 2 分钟）。

### 🐛 ② `main` 静态冒烟不再依赖运行环境（issue #91）
- `R7-C28` 行为级断言起子进程时没传 `env`：中文 Windows 上子进程 stdout 经管道按本地代码页（cp936）
  编码，父进程按 UTF-8 解码 → 全是 `\ufffd`，「自检跳过」断言必然假失败。
  - 修：显式传 `PYTHONIOENCODING=utf-8`，并加一条「解码后不含 `\ufffd`」的前置断言，防止同类中文
    行为断言再以这种方式静默失效。
- `R2-A2b` 两条：执行器 4b 段用裸 `find /i` 判「端口被占」—— PATH 里若有 GNU / 其它 `find` 遮蔽，
  `find` 恒失败 → 端口占用归因**静默失效**，真机上端口冲突的升级会照旧回滚（把新版覆盖回旧版）。
  - 修：端口占用归因改成**内嵌 Python 按字节 grep** `FATAL` / `bind`（不依赖外部 find、也不依赖代码页）；
    其余 `find` 一律走 `%SystemRoot%\System32\find.exe` 绝对路径。
- 复现验证：在 PATH 里塞一个必失败的 `find.exe`（模拟报告者环境）后，`_smoke_static.py` 仍 730/730。

### 🐛 ③ OOBE 验证超时跟配置走（issue #92 顺带）
- 首次引导的验证超时写死 30 秒，而 `run_once` 的 `wait_network` 最长可等 `network_wait_timeout_sec`
  （默认 60 秒）→ 一次「慢但合法」的首查会在 30 秒被误报「等了 30 秒还没拿到登录结果」。
- 修：验证时读一次配置，按「等待预算 + 15 秒」计算超时（下限 30 秒）；失败文案里的秒数跟着实际值走。

### ⚠️ v2.1.6.1 发版口径纠正
- v2.1.6.1 的 CHANGELOG 写「静态冒烟 722 / 722」是在**设了 `PYTHONIOENCODING` 的终端**里跑的结果；
  未设该变量的终端会 1 FAIL（C28 编码），若 PATH 里的 `find` 被遮蔽还会多 2 FAIL（A2b）——
  本版两处都修了，三种环境均 730/730。

### ✅ 验证
- 静态冒烟：**730 / 730**（v2.1.6.1 的 722 + 8 条新断言）。三种环境都跑过：标准终端（设
  `PYTHONIOENCODING`）/ 未设该变量 / PATH 里被坏 `find.exe` 遮蔽 —— 均 0 失败、退出码 0。
- HTTP 冒烟：**65 / 65**。
## v2.1.6.1 (fix) — 2026-12-06 · 代号 `Vega`（织女星）

> 主题：**修 issue #81 的三条真机根因** —— 用户反馈「回家面板一直加载」「启动那次用错方案的账号后缀登录」。
> 判据全部来自真机 `campus_login.log`（2026-12-04～12-06）与本机按同形状复现，不是推理。
> **API 路径与字段、配置结构、密码格式、服务名与安装路径、自动升级链路全都没动** ✓；零第三方依赖不变 ✓。

### 🐛 ① 启动那次检查不再「抢跑」（现象 1 / 2，P1）
- 真机证据：服务 19:37:16 启动 → 19:37:19 就跑 `startup` 检查（只等 3 秒），此时 SSID 与 IP **都还没读到**：
  ① 按 Wi-Fi 自动切方案被跳过 → 沿用上一个方案（「家」）的账号后缀去认证，「登录成功」但后缀是错的；
  ② 守卫 fail-open 放行 → 在家白等 `network_wait_timeout` 60 秒 → 记一次「校园网不可达」+ 进退避。
- 修：`_startup_trigger` 改成**按需有界等 Wi-Fi 名就绪**（每 2 秒探一次，上限取 `network_wait_timeout_sec`
  的子预算、封顶 20 秒；只在「开了按 Wi-Fi 切方案」或「守卫按 Wi-Fi 名白名单」时才等），拿到名字再跑首次检查。
- 修：`run_once` 在「开了按 Wi-Fi 自动切方案、但读不到名字」时也先有界等名字（`SSID_WAIT_MAX_SEC = 20`，
  `startup` 那次不再重复等 —— 启动触发线程已经等过，避免 3+20+20 ≈ 43 秒叠加），拿到再切方案；
  **等不到就跳过本轮**（记「无法确定配置方案」，不拿旧方案的账号后缀去认证、不计失败、不退避）。
  手动「立即登录」不等、也不套这条：用户明确点了就真去试一次。
- 修：Wi-Fi 名与本机地址**都读不到**（网络位置未知）且守卫配了白名单时，`run_once` 直接跳过本轮：
  不白等 60 秒、不记「校园网不可达」、不进退避；`metrics` 归到 skip，不再污染在线率。

### 🐛 ② 同一地址反复被判成「网络变化」（现象 3，P2）
- 真机证据：12-06 19:37–19:51 里 7 次「本机地址（无） → 同一个地址」的假网络变化，
  30 分钟的配置间隔被压到 35–166 秒一次。
- 修：`observe_address` 读到空串时**不覆盖记忆**（与 `observe_ssid` 的 `if not ssid: return False, ""` 同口径）；
  `watcher` 提到周期循环外、整个线程一份，播种只做一次且空串不覆盖记住的地址。
- 配套（去掉假触发后不能留空档）：**Wi-Fi 名「首次就绪」也触发一次检查** —— 启动那次若因名字没出来被跳过，
  名字一就绪就能把检查补回来，不必干等一个周期（默认 30 分钟）；每线程只发生一次。
- 配套：网络变化触发时若别的检查正持 `RUN_LOCK`，最多等 6 跳（约 30 秒）再查，不把这次触发丢掉。

### 🐛 ③ 「网络已可达」日志文案（现象 4，P3）
- 旧行只写末次握手「第 12 次尝试，耗时 0.02s」，实际已经等了 22 秒，排障时极易误读。
- 现在写成「第 12 次尝试，共等 22.1s，末次握手 0.02s」；`metrics` 的 `_ATTEMPT_RE` 同时认新老两种格式
  （升级前写下的日志照常解析 ✓，接口 / 字段只增不改 ✓）。

### ℹ️ 仍然待确认（现象 5 / 6，本版不做猜测性改动）
- **「面板打不开」**：`campus_login.log` 里没有崩溃痕迹，NSSM `AppExit=Ignore`（不变量 I7）下 Python 自己死了
  既不重启也不留痕 —— 仍需用户补 `logs\service_stderr.log` 尾部与 `tools\nssm.exe status DrcomAutoLogin` /
  `sc query DrcomAutoLogin` 才能区分「进程没了」还是「进程在但页面卡住」。
- **「家」方案继承了校园的 Wi-Fi 白名单**：属产品 / UX 取舍（在家本来就不该认证），本版不动。

### ✅ 验证
- 静态冒烟：**722 / 722**（基线 706，+16 条回归判据：空读不武装下一次 / Wi-Fi 名首次就绪触发 /
  跑两轮周期只建 1 个 watcher / 启动触发按需等名字 / 不需要名字时一次不探 / SSID 晚到先切方案再登录 /
  启动路径不再重复等 / 自动切方案但名字读不到时跳过不用旧后缀 / 位置未知跳过不记失败不退避 / 手动不等 /
  停止信号不白跑 / 有检查在跑时不丢网络变化触发 / 新文案与 metrics 新老格式）。
- HTTP 冒烟：**65 / 65**。

## v2.1.6.0 (feature) — 2026-12-04 · 代号 `Vega`（织女星）

> 主题：**面板重做** —— 用户反馈「主要是丑啊，而且配置起来不舒服」。这一版不做新功能，只解决两件事：
> ① 把视觉收敛成一套安静、克制的系统（单一强调色、16px 卡片、8px 网格、极轻阴影）；
> ② 把配置流程改成「分区 + 单列 + 末尾独立操作栏」，配置时不再被吸底条遮住、不再有改动被静默冲掉。
> **API 路径与字段、配置结构、密码格式、服务名与安装路径、自动升级链路全都没动** ✓；前端仍全部内联在 `web_api.py`
> （无 CDN / 无构建 / 无新静态文件）✓，零第三方依赖不变 ✓。

### 🎨 ① 视觉系统重做
- 单一强调色 **靛蓝 `#4C5BE6`**（hover `#3D4BD4`、soft 10%）；语义色（成功 / 警告 / 危险）只用于状态，不再拿绿色当按钮色。
- 画布 `#f6f7f9` / 暗色 `#0f1013`，卡片白 / `#17181c` + 1px 发丝边 + **16px 圆角**（控件 10 / 药丸 999）；阴影只留 `0 1px 2px rgba(16,24,40,.04)`。
- 字号阶梯 11/12/13/14/15/20/28，正文 14、提示 12.5、数值 `tabular-nums`；8px 间距网格贯穿（卡片内距 20 / 设置行 12）。
- 删掉紫色渐变按钮、24–26px 大圆角、灰底盒堆叠与卡片反复入场动画（`cardIn` / `panelFadeIn`）；动效只留 120–180ms 微过渡。
- 顶栏：logo 26 + 名称 15/600 + 版本 pill + 状态 pill + 主题按钮；页签改**文字 + 底部 2px 指示条**（不再胶囊里套白药丸）。
- 亮 / baka 的提示文字对比度从 `#8a91a1`（≈3.2:1）提到 `#6b7280`（≈4.6:1）。

### 🧭 ② 状态页：hero + 数据块，不再「六张等权卡」
- hero 一横条：状态点 + 状态词（28px）+ 当前账号 / 上次登录 + 右侧「下次检查」倒计时与「立即登录」主按钮。
- 下面 3 枚数据块（网络可达性 / 上次登录 / 下次检查）；**错误只在 `last_error` 非空时**以浅红 banner 出现（不再有「上次错误：无」占一整张卡）。
- 底行紧凑信息：当前 Wi-Fi / 网络位置守卫 / 服务运行时长 + 「近 7 天运行统计」折叠。
- 凭据编辑搬到配置页；状态页右栏只留「账号与密码」摘要（账号 / 密码状态 / 「去配置修改」→ 切页并聚焦账号框）。

### ⚙️ ③ 配置页：单列分区 + 末尾操作栏
- 单列最大宽 760，分区：① 账号与密码 ② 认证网关 ③ 自动化 ④ 网络位置守卫（进阶，默认折叠）⑤ 配置方案（进阶，默认折叠）⑥ 导入 / 导出。
- 设置行统一「左标签 14 + 一行说明 12.5 灰 / 右控件 300」；<900px 自动塌成上下两行（窄屏不再挤成两行标签）。
- **吸底保存条改成页面末尾的独立操作栏**：左「已从服务端读取 / 有未保存改动（主色圆点）/ 已保存 · 时:分:秒」，右「撤销修改 + 保存配置」——不再悬在内容上遮住输入框。
- 改动 → 页脚脏标记 + 配置页签小圆点；「撤销修改」回到上次读取 / 保存的基线；切走再切回**不会**重读服务端冲掉改动；保存中按钮 loading。
- 账号卡密码框加「显示 / 隐藏」开关（只切 `input.type`，不碰存储）；凭据卡单独保存，不触发整表重读。
- 没有方案时「应用选中方案 / 删除选中方案」直接禁用。

### 📝 ④ 日志页 / 关于页
- 日志：终端窗口保留，工具栏收成一行（过滤 + 等级胶囊 + 刷新 + 下载 + 自动滚动），终端内距 14、等宽 12.5 / 行高 1.7，顶栏元信息弱化。
- 关于：版本区改一条横向卡（logo 40 + 版本 / 代号 / 启动于 / 已运行），更新卡三列紧凑 + 结论 banner + 三个按钮；升级设置 / 回滚历史 / 升级流水都是折叠区，去掉中部大空白。

### 🐛 ⑤ 顺手修掉的 7 条真 Bug（均为 v2.1.5.0 及更早就有）
- **日志吸底抢滚动**：以前每 2 秒轮询都把视图拽回底部，上滑看历史会被打断 → 现在只有「自动滚动开着 + 用户停在底部」才吸底。
- **升级成功横幅关不掉**：每轮询都重设 7 秒隐藏计时，「知道了」/× 后 5 秒又弹回 → 只在进入 success 时计时一次，关闭后同周期不再弹。
- **保存账号 / 密码冲掉未保存的配置**：以前成功后整表 `loadConfig()`，网关 / 自动化里未保存的改动被静默覆盖 → 只刷新凭据相关显示。
- **关于页「立即升级」指向错页**（文案写「配置 → 自动化」，按钮其实在关于）；且**已是最新 / 进行中仍可点** → 文案改正 + 按状态禁用 + 防连点。
- **日志刷新失败却提示「日志已刷新」** → 刷新结果按真实成败提示。
- **toast 类型 `'ok'` 不存在**（Wi-Fi 药丸提示是蓝色 info 图标）→ 改 `success`；同时最多同时 3 条，连点不再叠一摞。
- **OOBE 验证中被关掉**后，迟到的回调 / 轮询仍可能继续跑 → 加「已关闭」标记，关闭后一律不再改界面。

### ✅ 验证
- 静态冒烟：**706 / 706**（基线 693，+13 条缺陷回归判据，逐条对应上面 7 条 Bug 与设计令牌）。
- HTTP 冒烟：**65 / 65**。
- 内联页无重复 id、JS 引用的 id 全在；两段内联脚本 `node --check` 通过；三主题 × 四页签 × 1280/1024/760 截图逐张核对（无重叠 / 裁切，页脚栏不遮输入）。
- README 两张截图（亮 / 暗）用假数据重拍，账号打码；真机升级验证见 §「发布记录」。

## v2.1.5.0 (feature) — 2026-12-01 · 代号 `Vega`（织女星）

> 主题：**界面刷新（参考 FlClash 的视觉语言）** —— 大圆角卡片 + 8px 间距节奏 + 数值优先的数据卡 +
> 分组设置列表 + 胶囊分段控件。**信息架构、API 路径 / 字段名、配置结构、服务名与安装路径都没动** ✓；
> 前端仍全部内联在 `web_api.py`（无 CDN / 无构建 / 无新静态文件）✓，零第三方依赖不变 ✓。

### 🎨 ① 设计令牌落地（本轮基础）
- `:root` 新增 **8px 间距阶梯** `--sp-1..--sp-7`、**字号阶梯**（kicker/note/body/hero/metric/version）、
  卡片圆角 `--r-card`（星尘风 26px / 亮暗 24px）；`--pad-card` / `--gap-card` / `--gap-field` / `--pad-row` 全部改走阶梯。
- 默认「星尘风」收敛为**浅灰底 `#f2f3f5` + 实心白卡 + 极轻阴影**（顶部只留极淡氛围色）；亮 / 暗令牌保持原样。
- 开关打开态改主色（绿色只留给「已登录」等状态点）；卡片去掉悬停跳动（数据面板不该随手移动）。

### 📊 ② 状态页：hero 卡 + 独立数据卡
- hero 卡 = 状态词（36px）+ 主数据「当前账号」+ 登录结果 + 右侧「立即登录」主操作（首屏唯一主按钮）。
- 日常 4 项 / 诊断 4 项从长统计条拆成**每格一张独立小卡**（2×2，数值 26px）；错误态整卡浅橙底 + 左侧色条。

### ⚙️ ③ 配置页：设置列表
- 字段分组改成**设置列表卡片**：一行一个设置项（左标签 + 说明、右当前值控件、行间发丝线）；
  ≤720px 时塌成「标签在上 / 控件在下」。进阶项（网络位置守卫 / 方案凭据 / 新建方案）继续折叠；
  导出导入与保存条仍横跨整宽、吸底。

### 📝 ④ 日志页 / 关于页
- 日志页工具栏改**胶囊工具条**，等级过滤改**胶囊分段控件**（底槽 + 选中药丸，WARN / ERROR 带语义圆点）；
  JS 行为零改动（类名仍 `.chip-level` / `.chip-active`），终端窗口保留。
- 关于页顶部改**版本大卡**（版本号 40px、代号单独小字，仅前端显示口径，`/api/about` 字段不变）；
  升级设置（自动升级 / 间隔 / 磁盘余量 / 回滚）设置列表化，文件位置改列表行。

### 🧪 验证
- `python _smoke_static.py`：**693 项检查 0 失败**（基线 688，本版 +5 净增：UI 结构 / 行为断言 23 条，其中 12 条老断言随结构更新、11 条新增）；
  `python _smoke_http.py`：**65/65 通过**（API 零改动）。
- 额外自检：内联页面标签配平、**无重复 id**、JS 里 `$('id')` 引用的 **160 个 id 全部存在**、CSS 花括号深度 0。
- README 两张截图已用假数据重拍（亮 / 暗，账号 `2023******` 脱敏）；OOBE 三步引导随新令牌正常显示（截图核对）。

## v2.1.4.0 (feature) — 2026-12-01 · 代号 `Vega`（织女星）

> 主题：**装完第一次打开面板，三步就配好**（首次运行引导 / OOBE），外加两处界面缺陷与一处卸载隐私缺口。
> 接口路径 / 字段名、配置结构、服务名与 `AppId`、安装路径**都没动** ✓；仍零第三方依赖 ✓；
> 前端仍全部内联在 `web_api.py`（无 CDN / 无构建 / 无新静态文件）✓。

### 🚀 ① 首次运行引导（OOBE，本版重点）
- 装完第一次打开 `http://127.0.0.1:8848`，如果**账号 / 密码还没配齐**，自动出现「三步开始自动登录」：
  ① 填账号 / 运营商 / 两次密码 → ② 保存并用刚填的账号**真试一次登录**（30 秒内出结论）→ ③ 完成。
- 判定来自新增的**只读**接口 `GET /api/oobe`（`needed` / `reasons` / `account_set` / `password_set` / `steps`）：
  **不落任何新状态文件** —— 配好就自动消失，删密码 / 重装又会出现，不存在「引导标记和真实配置不一致」的坑。
  「稍后再说」只隐藏当前标签页会话（`sessionStorage`），不改配置、不会天天弹。
- 第 2 步失败原地可重试；退出也能照旧在「状态 → 账户与登录密码」卡里改（老路径完全保留）。
- 引导页复用现有弹窗体系（亚克力底 + 焦点管理 + Esc 关闭），没引入第二套视觉语言。

### 🐞 ② 状态页「账户与登录密码」保存会清空账号（审计 W-1，P1 静默数据丢失）
- **根因**：`boot()` 从不 `loadConfig()`，只有切到「配置」页才把配置灌进表单；而状态页那张卡的输入框
  也在同一批表单里 → **打开页面直接点保存时，账号 / 运营商是空串**；后端按「空账号合法」落盘，
  下一轮周期检查直接走「账号未设置，跳过登录」→ 自动登录静默停摆，界面还把空值刷回去，用户很难发现。
- **修复**：首屏统一 `loadConfig()`（顺带刷新密码徽标）；凭据卡改成「**账号留空 = 不改账号**」，
  空账号不再进请求体，并补一条「没有要保存的内容」的可读提示。
- **回归断言**：`boot()` 文本必须含 `loadConfig()`；空账号 / 空后缀不许出现在凭据请求体里。

### 🐞 ③「关于 → 更新 → 保存升级设置」必然 400（审计 W-2，P2）
- **根因**：那个按钮整表 `collectConfig()` 提交 —— 没打开过配置页时 `host / port / timeout / ui_port` 都是空，
  后端校验必 400。原注释写着「新装用户先来开自动升级是常见路径」，实际这条路根本存不下去。
- **修复**：只提交升级三项（`auto_update_enabled` / `update_check_interval_hours` / `update_min_free_disk_mb`）；
  后端本来就按白名单合并，不需要整表。

### 🔒 ④ 卸载「一并删除用户数据」漏删方案专属明文密码（审计 U-2，隐私红线）
- `uninstall.bat` 的 Y 分支以前只删公共 `password.txt`，v2.1.3.0 起主推的 `password.<方案名>.txt`
  **会留在安装目录里** —— 用户勾了「一并删除用户数据」，明文校园网密码还在；安装器 `[UninstallDelete]`
  同样没有它（运行期生成的文件不在 Inno 清单里，卸载不会自动删）。
- **修复**：两处都补上 `password.*.txt`；顺带把 `config.json.bad-*`（损坏配置备份）也纳入删除；
  删除清单提示里点明这一类文件名，用户知道自己勾的是删什么。

### 📝 ⑤ 文档 / 文案口径（同批带掉）
- README 顶部新增「30 秒上手」（装 → 打开 → 填账号 → 看到登录成功），「快速开始」的路径 0 / A 不再让用户
  自己拼流程；补「模块划分」目录项与 `tools.lock.json` 说明；修正两处已失效的 `C:\Python314` 排障建议、
  「诊断包在关于页」等 v2.1.2.0 搬家后过期的入口；3.0 线状态同步到 `preview.7` / 342 项测试。
- 代码里的用户可见文案同步新入口：账号未设置的日志指向「状态 → 账户与登录密码」卡；
  回滚失败提示指向「关于 → 更新 → 升级设置 → 版本回滚」。
- `.github/PULL_REQUEST_TEMPLATE.md` 去掉被过度转义的 20 个反引号（以前模板里的 powershell 代码块渲染不出来）。

### 🧪 验证
- `python _smoke_static.py`：**688 项检查 0 失败**（基线 671，本版 +17：OOBE 10 / W-1 2 / W-2 1 / U-2 4）；
  `python _smoke_http.py`：**65/65 通过**（+2：`/api/oobe` 未配置 / 已配置两种状态）。
- `.bat` / `.iss` 仍全 CRLF 无 BOM（字节级断言）；隐私守卫 0 命中；真机升级端到端见维护报告 §23。

## v2.1.3.17 (hotfix) — 2026-11-28 · 代号 `Vega`（织女星）

> 主题：**后台自检不再 5 秒空转 + 更新检查失败说得清原因**。两条都是「只在真机上才看得出来」的
> 问题：① 退避到期后若人不在校园网（守卫不命中），调度器会每 5 秒跑一轮完整检查，日志一天从
> ~160 行涨到 4800+ 行；② GitHub 更新检查撞上 DNS 未就绪时，界面只剩「GitHub 不可达」，
> 而且按 6 小时周期挂着。接口路径 / 字段名、配置结构、服务名、安装路径**都没动** ✓；
> 仍零第三方依赖 ✓。

### 🔁 ① 周期自检 5 秒空转（真机 P1，本轮重点）
- **现象**：退避（`5 → 10 → 20 → 40 → 60` 分钟）到期后，如果这次重试走的是**不计失败**的早退
  路径（网络位置守卫不命中 / 在线状态未知 / 账号密码未设置），退避既不会重设也不会被清除 →
  `compute_periodic_wait_sec` 每圈仍判「已到期」→ 返回 `NETWATCH_TICK_SEC`(5 秒) → 又一整轮检查。
- **真机证据**（`logs\campus_login.log`，13982 次检查 / 44107 行）：
  - 2026-11-23：**1571 次检查 / 4831 行**（正常日 25–59 次 / 130–250 行），其中 1346 个 5 秒间隔；
  - 2026-11-28 14:48 登录失败进 10 分钟退避 → 14:58:04 换到手机热点（`192.168.1.117 → 10.159.98.1`）
    → 14:58:52 退避到期后守卫不命中 → 直到 15:25 仍按 5 秒节奏跑（`next_check_in_sec` 一直在 1–4 秒）。
  - 顺带确认：审计 C-08 修掉的「0 秒空转」确实没再出现（0 间隔对只在 11-08 的旧构建里）。
- **修复**：新增 `_consume_expired_backoff()` —— 重试过一次仍无新结论时，把**已过期**的退避消费掉
  （清空 `until` / 归零连续失败数），下一圈回到 `auto_check_interval_min`；**未到期**或刚被失败
  重新拉长的退避一律不动。`run_periodic` 的两条出口（`netwatch` 提前检查 / 正常 `periodic`）都接了。
- **防回归**（`_smoke_static.py`）：① 已过期退避仍先「尽快重试一次」（C-08 语义不变）；
  ② 消费后下一圈回到 1800 秒；③ 未到期的退避一个字节都不动；④ **真跑 `run_periodic` 线程**
  （把 tick 压到 50ms）—— 过期退避 + 速退时 0.6 秒内只调用 1 次（修复前是 9 次）。

### 🔍 ② 更新检查失败的原因与重试节奏（真机 P2）
- **现象**：失败时 `upgrade.log` 与界面只有「GitHub 不可达或返回异常」，真正原因只在
  `campus_login.log` 的 urllib 原文里（`<urlopen error [Errno 11001] getaddrinfo failed>` = DNS 未就绪）；
  后台线程还按 `update_check_interval_hours`(6 小时) 等下一轮 → 一次启动瞬间的 DNS 抖动让界面挂一整天。
  - 真机记录：2026-11-23 21:13:45（服务 21:13:15 刚起，**30 秒后**）与 2026-11-28 14:14:19 两次。
- **修复**：
  - `classify_github_failure()` 把失败归类成 `(kind, 中文说明)`：域名解析失败 / 连接超时 /
    HTTP 403（限流）/ 其它网络异常 / 应答内容不对；`_check_github_latest()` 在每个失败点记录，
    成功后清空；`_do_check_now()` / `_do_update_now()` 把它写进 `update_progress_message` /
    `update_last_error` 与升级日志（不再是干巴巴一句「不可达」）。
  - 暂时性失败（DNS / 超时 / 网络）→ `AUTO_UPDATE_RETRY_SEC`(600 秒) 重试，最多 `AUTO_UPDATE_RETRY_MAX`(3)
    次后回落正常周期；非暂时性失败仍按原周期等（不空转打请求）。
- **防回归**：DNS / 超时 / 403 三种归类的文案；真让 `urlopen` 抛 DNS 错 → 状态里能读到「域名解析失败」
  且 `retryable=True`、`update_available` 不被臆造成 True；`urlopen` 返回合法 payload → 清空失败原因；
  后台线程等待序列 `[30, 600, 600, 600, 21600]`（暂时性）与 `[30, 21600]`（非暂时性）。

### 🧪 ③ 版本同步与自检
- 版本字面量同步：`version.py` / `packaging/setup.iss`（3 处）/ `联网_service.py` 文件头 / `install.bat`（3 处）/
  `uninstall.bat`（3 处）/ `README`（版本表 + 构建产物 + 版本记录）/ `packaging/README.md`（2 处）/
  `_smoke_static.py` 版本断言 / `CHANGELOG` / `packaging/RELEASE-NOTES.md` 模板。
- 静态 `_smoke_static.py` **671 项**（基线 660，+11）；HTTP `_smoke_http.py` **63 项** ✓；
  渲染器 / PR 机器人自测、发布说明 dry-run 见本轮验证记录。
- 复现脚本 `_maintenance-run\repro_r14_p1.py`（仓库外）：修复前 0.6 秒 9 次 → 修复后 1 次。
## v2.1.3.16 (hotfix) — 2026-11-22 · 代号 `Vega`（织女星）

> 主题：**卸载脚本的只读预览 + 编码注释与事实对齐** —— 以前想确认「卸载会删什么」只能真跑一遍，
> 现在 `uninstall.bat --check` 只读打印清单（服务 / NSSM / 注册表自启项 / 快捷方式 / 用户数据），
> 不要求管理员、不弹 UAC、不改任何东西；同时把三个文件里写错的「UTF-8 BOM」注释改成事实
> （三个文件实际都是 UTF-8 无 BOM；给 .bat 加 BOM 反而会让首行 `@echo off` 变成乱码命令）。
> 接口路径 / 字段名、配置结构、服务名、安装路径**都没动** ✓；仍零第三方依赖 ✓。

### 🔍 ① `uninstall.bat --check`：只读预览（本轮重点）
- **问题**：卸载脚本只有「真卸」一条路 —— 想确认服务状态 / 会删哪些文件 / 注册表有没有残留，
  只能真跑一遍（不可逆），或者自己去翻源码、敲一堆 `sc query` / `reg query`。
- **修复**：新增 `--check`（兼容 `/check`）分支，**在「自提升管理员」之前**识别参数：
  - 先打印「如果现在卸载，会做 / 会删什么」清单（停服务、清自启项与偏好键、删快捷方式、
    删 `启动UI.bat`、询问是否删用户数据、提示手动删目录）；
  - 再只读查询：`sc query DrcomAutoLogin` 当前状态、`tools\nssm.exe` 是否存在与大小、
    托盘 Run 值 / 托盘偏好键（`reg query`）、桌面 / 开始菜单快捷方式（PowerShell `Test-Path`）、
    `启动UI.bat` / `config.json` / `password.txt` / `logs\` / `backup\` 是否存在与大小 /
    文件数与占用；
  - 结尾明确「只读预览结束：没有修改任何东西」，并提示真卸载要跑不带参数的本脚本；
  - 不要求管理员、不弹 UAC；分支内不执行任何停止 / 删除 / 注册表写入命令；
    **不带参数时的行为与文案逐字不变**（只改版本号）。
- **防回归**：`_smoke_static.py` +20 条 —— 从 `uninstall.bat` 切出 `--check` 分支文本，
  断言分支在 elevation 之前、含 `sc query` / `reg query` / `Test-Path` / 只读提示，
  且**不含**任何破坏性命令（`sc stop/delete`、`nssm stop/remove`、`reg add/delete`、
  `del` / `rd` / `Remove-Item`）。

### 🧾 ② 编码注释与事实对齐（只改注释，不动字节）
- `install.bat` / `uninstall.bat` 头注释原写「修复: UTF-8 BOM + chcp 65001」，实际文件**无 BOM**；
- `packaging/setup.iss` 头注释原写「编码: UTF-8 + BOM（ISCC 推荐 UTF-8 BOM）」，实际**无 BOM**，
  ISCC 6.7.1 实测能正确读取（安装后注册表 `DisplayName` 中文正常）。
- 现在都按事实写：`.bat` 用「UTF-8（无 BOM）+ 首行 `chcp 65001`」才正确，**加 BOM 会让首行
  `@echo off` 变成乱码命令，不要加**；`.iss` 若将来要加 BOM，必须先确认 ISCC 行为与 CRLF 规则。
- 字节未动：`.bat` / `.iss` 仍全部 **CRLF、无 BOM**（本次新增字节级断言，见 ③）。

### 🧪 ③ 版本同步与自检
- 版本字面量同步：`version.py` / `setup.iss`（3 处）/ `联网_service.py` 文件头 / `install.bat` /
  `uninstall.bat` / `README`（版本表 + 构建产物 + 版本记录）/ `packaging/README.md` /
  `_smoke_static.py` 版本断言 / `CHANGELOG` / `packaging/RELEASE-NOTES.md` 模板头部。
- 静态 `_smoke_static.py` **660 项**（基线 640，+20）；HTTP `_smoke_http.py` **63 项** ✓；
- 渲染器 `--self-test`、PR 机器人自测、发布说明 dry-run（预演 2.1.3.16，无残留占位符）全绿 ✓；
- `cmd /c uninstall.bat --check` 实测：退出码 0、服务前后均 `RUNNING`、`git status` 只有预期改动
  （只读预览真的没动手）✓。

## v2.1.3.15 (hotfix) — 2026-11-22 · 代号 `Vega`（织女星）

> 主题：**卸载 / 安装器卫生** —— 修掉「一并删除用户数据」漏删升级备份里的 `config.json` 副本、
> 安装脚本可能把 Microsoft Store 的 `python.exe` 假别名当解释器、安装器里一条没人创建的
> `AppMutex` 死配置、以及卸载后残留的 `启动UI.bat`；同时把「日志接口返回未脱敏原始日志是
> 有意设计」写进 README / AGENTS.md。
> 接口路径 / 字段名、配置结构、服务名、安装路径**都没动** ✓；仍零第三方依赖 ✓。

### 🧹 ① 卸载「一并删除用户数据」补上 backup\（审计 J2，隐私）
- **问题**：自动升级每次都会把旧代码备份到 `{app}\backup\` 下按版本号分的子目录，里面**固定放一份
  `config.json` 副本**（供人工比对 / 回滚用）。`uninstall.bat` 的 Y 分支只删根目录
  `config.json` / `password.txt` / `logs\`，备份目录整个留着 → 用户以为「数据已删除」，
  配置副本还躺在 `backup\` 里 ✗。
- **修复**：Y 分支加 `rd /s /q "!SCRIPT_DIR!\backup"`；「保留数据」分支明确提示
  「备份目录里也有 config.json 副本」，要彻底清需手动删。
- **说明**：安装包卸载（Inno `[UninstallDelete]`）本来就会清 `{app}\backup`，缺口只在源码方式的
  `uninstall.bat`。
- **防回归**：`_smoke_static.py` +2 条结构断言（Y 分支含备份删除 / 保留分支含提示）。

### 🐍 ② install.bat 跳过 Microsoft Store 的 python.exe 假别名（审计 J3）
- **问题**：`where python` 可能第一个命中 `%LOCALAPPDATA%\Microsoft\WindowsApps\python.exe` ——
  那是 Microsoft Store 的 **App Execution Alias** 存根，运行只会弹商店，不是解释器；
  装服务时却会被当成 Python 路径，服务反复启动失败 ✗。
- **修复**：候选路径凡含 `\WindowsApps\` 一律跳过（`where python` 的循环与 `py -3` 返回的
  `sys.executable` 两条都按同一策略过滤）；全部落空时给可读中文提示（说明跳过了商店别名、
  怎么安装 Python / 用 `py` / 改用自带内嵌运行时的安装包）。
- **防回归**：`_smoke_static.py` +2 条结构断言（两处过滤都在 / 落空提示可读）。

### 🧯 ③ setup.iss 删掉死 AppMutex（审计 J4）
- `AppMutex=DrcomAutoLogin-mutex-v2` 是**死配置**：全仓库没有任何进程创建这个互斥体
  （服务单实例用的是 `Local\DrcomAutoLoginService`），Inno 的「安装器已在运行」检查永远查不到它。
  删除并就地注释说明（避免后人以为还有第二道单实例保护）。
- **防回归**：`_smoke_static.py` +2 条断言（无活动 `AppMutex` 配置行 / 注释写清原因）。

### 🗑 ④ 卸载不再残留 {app}\启动UI.bat（审计 J5）
- `启动UI.bat` 是安装器 `[Code]` 在安装时生成的，不在 `[Files]` 清单里 → Inno 卸载默认不删；
  源码方式 `uninstall.bat` 也不管它。卸载后安装目录里留下一个指向「已删文件」的死启动器 ✗。
- 修复：`setup.iss` 的 `[UninstallDelete]` 显式登记 `{app}\启动UI.bat`；`uninstall.bat` 也删它。
- **防回归**：`_smoke_static.py` +2 条断言（Inno 段含该文件 / bat 含删除）。

### 📝 ⑤ 文档边界：日志接口不脱敏是有意设计（审计 web §四）
- `/api/log_tail` 与 `/api/log_download` 返回**未脱敏原始日志**：只监听 `127.0.0.1`、
  `/api/*` 过 Host / Origin / `X-Requested-With` 三道校验、能读到的就是本机日志所有者本人；
  诊断包（`/api/diagnostics`）才脱敏。README「安全说明」与 AGENTS.md §5 写清，
  免得后人当缺口去「修」（反而破坏排障能力）。
- **防回归**：`_smoke_static.py` +2 条断言（README / AGENTS 都写明）。

### 🧪 自检
- 静态 `_smoke_static.py` **640 项**（基线 629，+11）；HTTP `_smoke_http.py` **63 项** ✓；
- 渲染器 `--self-test`、PR 机器人自测、发布说明 dry-run（预演 2.1.3.15，无残留占位符）全绿 ✓；
- 顺带修掉 HTTP 冒烟一处**零点抖动**（本轮真踩到）：`/api/metrics` 夹具用「now − 100/200/300 秒」
  造日志，零点后约 5 分钟内会落到「昨天」→ `series[-1]`（今天）计数为 0 必红；改成以「今天 12:00:00」
  为基准则与运行时刻无关（CI 在 UTC 任何时间都稳）✓。

## v2.1.3.14 (hotfix) — 2026-11-21 · 代号 `Vega`（织女星）

> 主题：**补上 v2.1.3.13 没盖住的那半个「客户端断开」** —— 请求读取阶段的连接重置
> （`handle_one_request` 读请求行时抛 `ConnectionResetError`）仍会让 socketserver 把 traceback
> 打进 `service_stderr.log`。本版用同一个断开判据把它也收掉。
> 接口路径 / 字段名、配置结构、服务名、安装路径**都没动** ✓；仍零第三方依赖 ✓。

### 🔇 ① 请求读取阶段的断开也不打 traceback（真机证据）
- **v2.1.3.13 装好后真机复验**：连续制造 12 次「发完请求立刻 RST」后，`logs\campus_login.log`
  正确出现 `[INFO] 响应 200 时客户端提前断开（不是服务错误，已静默收尾）` ✓，
  但 `logs\service_stderr.log` 又多出几段
  `Exception occurred during processing of request from ('127.0.0.1', …)` →
  `http\server.py line 404, in handle_one_request` → `ConnectionResetError: [WinError 10054]` ✗。
- **根因**：`do_GET` / `do_POST` 的兜底只在「路由之后」生效；`BaseHTTPRequestHandler` 在
  **读请求行 / 请求头** 阶段就会抛 `ConnectionResetError`，异常一路冒到
  `socketserver.process_request_thread` 的 `handle_error`（直接把 traceback 写进 stderr）✗。
- **修复**：`_Handler` 覆盖 `handle_one_request()`，调用父类实现并捕 `ConnectionError` / `OSError`；
  命中同一个 `_is_client_disconnect()` → 记一行 INFO「请求读取阶段客户端提前断开」+
  `close_connection = True` 静默收尾；**非断开异常照旧抛出去**（不吞真正的 bug）✓。
- **防回归**：`_smoke_static.py` +3 条 —— 覆盖存在性；假 `rfile` 抛 `ConnectionResetError`
  时被静默收尾（`close_connection=True`、不抛）；假 `rfile` 抛 `ValueError` 时仍冒出来 ✓。

### 🧪 自检
- 静态 `_smoke_static.py` **629 项**（基线 626，+3）；HTTP `_smoke_http.py` **63 项** ✓；
- 渲染器 `--self-test`、PR 机器人自测、发布说明 dry-run 全绿 ✓；
- 真机复验（发布后）：同样的 RST 探针不再让 `service_stderr.log` 出现新 traceback。

## v2.1.3.13 (fix) — 2026-11-21 · 代号 `Vega`（织女星）

> 主题：**真机日志降噪 + Web 面板剩余 P3 收尾** —— 客户端提前断开（切页面 / 关标签）不再被当成
> 服务错误刷 `[ERROR]`；顺手清掉 SyntaxWarning、绝对路径上屏、innerHTML 裸拼、日志轮询、
> 重复请求、未用形参、死代码与配置「读-改-写」锁窗口。
> 接口路径 / 字段名、配置结构、服务名、安装路径**都没动** ✓；仍零第三方依赖 / 零新增静态文件 ✓。

### 🔊 ① 客户端提前断开不再当服务错误（真机证据）
- **真机现象**：2026-11-21 `logs\campus_login.log` 出现 **3 次**
  `[ERROR] GET /api/metrics 异常: [WinError 10053] 你的主机中的软件中止了一个已建立的连接。`
  —— 面板本来每 2 秒轮询 /api/metrics，用户切走页面 / 关标签 / 浏览器提前释放连接时，
  服务端写响应会遇到 `WinError 10053`（WSAECONNABORTED）。旧实现把它当服务错误：先记 `ERROR`，
  再**尝试写第二次 500**；第二次写同样失败（`ConnectionAbortedError`）时 traceback 直接打到
  `service_stderr.log` ✗（旧版真机日志里见过）。
- **判据**：新增 `_is_client_disconnect(exc)`：`ConnectionAbortedError` / `ConnectionResetError` /
  `BrokenPipeError`，以及 `winerror` 为 10053 / 10054 / 10058 / 10061 或 `errno` 为
  `ECONNRESET` / `EPIPE` / `ESHUTDOWN` / `ECONNABORTED` 的 `OSError`。`TimeoutError` 与普通
  `OSError` **不算**断开（仍按服务错误处理）✓。
- **兜底分支**：`do_GET` / `do_POST` 的 except 先判断开 → 记一行 INFO
  「客户端提前断开（不是服务错误）」并直接收尾，**不再写 500**；非断开异常仍是 `ERROR` + 500，
  且 500 写失败（连接已断）时静默，不让二次异常冒到 stderr ✓。
- **成功响应路径**：`_send_json` / `_send_bytes` 写到一半被断开时同样只记 INFO、静默收尾
  （正常响应行为与字节一个没变）✓；`do_POST` 读请求体时被重置（旧实现会一路冒到
  `BaseHTTPRequestHandler` 打 traceback）也走同一判据 ✓。
- **防回归**：`_smoke_static.py` 新增 10 条（判据三类异常 / 四个 WinError / 非断开反例 /
  6 个行为级分支：成功响应途中断开、GET 兜底断开、GET 兜底非断开仍 ERROR+500、POST 兜底断开、
  POST 读体断开、500 写失败的二次异常静默），用假 handler **离线**跑真实 do_GET / do_POST ✓。

### 🧹 ② SyntaxWarning 清零（非法转义）
- `web_api.py` 的 `_restart_script_dir_candidates()` docstring 里 `C:\Windows\Temp` /
  `D:\Program Files` 的 `\W` / `\P` 是非法转义；`auto_update.py` 的
  `Local\DrcomAutoLoginTray` 的 `\D` 同理 —— 都改成 **raw docstring**（内容不变）✓。
- 新增冒烟断言：**全仓 .py 编译零 SyntaxWarning**（排除 `tools/` / `python/` / `__pycache__` /
  `packaging/output` / `logs/`，本机扫描 13 个 .py；有非法转义或新语法错误直接红）✓。

### 🖥 ③ Web 面板剩余 P3（P3-3 / P3-7 / P3-13 / P3-14 / P3-10）
- **P3-3 绝对路径上屏**：新增前端 `shortPath()`（只留最后两级、前面用 `…` 折叠，如
  `…\logs\campus_login.log`）与统一展示口 `showPath()`（折叠路径进内容、完整路径进 `title`）。
  「关于」页的 `config_file` / `data_dir` / `log_file`、`/api/log_file_path` 的日志路径、
  `/api/update/history` 的 `path` 全部改走它；**后端 JSON 字段名一个没改**（I5）✓。
- **P3-7 innerHTML 裸拼**：日志文件列表的 `it.name` / `it.size_h` / `it.rotate_hint` 不再拼字符串
  HTML，改 `createElement` + `textContent`（显示结果一字不差，不再解释 HTML）✓。
- **P3-13 日志轮询**：boot 不再无条件 `startLogPolling()`；改为 `activateTab` 里按当前页启停
  （进「日志」页开 + 首拉，离开就 `clearInterval`），前台恢复时也只有日志页才补拉 ——
  面板不可见时不再每 2 秒拉一次日志 ✓。
- **P3-14 切配置页发两次 /api/config**：升级设置字段合进 `loadConfig` 的同一次响应，删掉
  二次拉取的 wrapper —— 切一次配置页只发 **1 次** `/api/config` ✓（保存路径不变）。
- **P3-10**：`api_post_restart(handler)` 的未使用形参删掉（调用点同步）；升级历史里的 `path`
  按 P3-3 折叠显示（后端字段保留）✓。

### 🧱 ④ 配置「读-改-写」锁窗口（P3-11）与死代码（P3-1）
- **P3-11**：`POST /api/profiles/auto` 是 web_api 里唯一没套锁的读-改-写 → 纳入服务层注入的
  `CONFIG_LOCK`（RLock，与配置页保存 / 方案保存 / 凭据保存同一把）；`profiles.auto_switch()`
  的「读配置判总开关 → 挑方案 → 切方案」也整段持同一把锁（`activate()` 用的是可重入 RLock，
  不会死锁）。以前「用户刚关掉自动切换」与「正在跑的一次检查」可能用旧配置切方案 ✓。
- **P3-1**：`web_api.py` 的 `_read_json_body()` 确认**零调用**后删除（`_read_json_body_safe` 保留，
  do_POST 行为不变）✓。

### 🧪 自检
- 静态 `_smoke_static.py` **626 项**（基线 601 → +25：A 的判据 3 条 + 行为级 6 条 + `_send_json` /
  `_send_bytes` 判据 1 条 + B 全仓 SyntaxWarning 扫描 2 条 + C 5 条 + D 1 条 + E 3 条 + F 1 条 +
  G 1 条 + H 1 条 + I 1 条；另把 M-3b 的装饰器数从 4 更新为 5）；
- HTTP `_smoke_http.py` **63 项** ✓（路由 / 拦截 / 更新 / 重启分支全绿；客户端断开分支不便用真实
  socket 稳定复现，改在静态冒烟里用假 handler 做行为级断言）；
- 渲染器 `--self-test`、PR 机器人 `--self-test`、`build-installer.yml` YAML 解析、发布说明
  `--dry-run`（预演本版、无残留占位符）全绿 ✓；
- 真机复验（发布后）：观察 `logs\campus_login.log` 不再出现 `WinError 10053` 的 `[ERROR]`。

## v2.1.3.12 (fix) — 2026-11-20 · 代号 `Vega`（织女星）

> 主题：**把「自动分析门户 AC」做扎实、做可见**，并修掉用户反馈的 **README 链接失效**。
> 接口路径 / 字段名、配置结构（只新增两个可选键）、服务名、安装路径**都没动** ✓。

### 🔍 ① 门户 AC 自动识别增强（学校里有多个版本的 AC）
- **背景**：v2.1.3.11 起，未认证时程序会读门户跳转里的 `wlanacip` / `wlanacname` 再登录；
  但不同版本 AC 的「门户吐参数方式」不一样，出问题时日志里只有一句 `AC认证失败`，很难分清是
  「没发现参数」还是「参数不对」。
- **探测地址扩到 5 个**：`msftconnecttest` / `connectivitycheck.gstatic.com` / `captive.apple.com` /
  `detectportal.firefox.com` / `9.9.9.9` —— 有的门户只拦其中某个域名，多试几个才稳 ✓。
- **两种形态都解析**：302 的 `Location` query，以及「200 页面里把参数写进 JS 变量」的形态
  （`var wlanacip='…'` / `"wlanacname":"…"`）；抓到的值仍过 IP / 名称 / MAC 形状白名单 ✓。
- **日志可诊断**：发现时写一行
  `门户参数发现（来源=location/body）：wlanacip=… wlanacname=… wlanuserip=… mac=… ssid=…`；
  找不到时写一行 `门户参数未发现（5 个探测地址都没拿到…）` 并提示手动兜底 —— 下次再有人报
  「AC认证失败」，看日志就知道卡在哪一步 ✓。
- **手动兜底**：`config.json` 新增两个**可选**键 `wlan_ac_ip` / `wlan_ac_name`（默认空 = 自动发现）。
  某个版本 AC 的门户探测被拦时，按门户跳转 URL 填上即可自救；Web UI 保存配置不会清掉这两个键 ✓。

### 📚 ② README 内部链接修复（用户反馈「链接有点怪异」）
- **5 个目录锚点点了没反应**：GitHub 生成标题锚点时会去掉 emoji 但保留空格，`## 📸 截图` 的锚点是
  `#-截图`（多一个前导减号），而目录里写的是 `#截图` ✗。现已去掉标题行首的装饰 emoji（10 个标题），
  锚点回到干净的 `#截图` / `#项目状态` / `#许可证` / `#适用范围声明请先读这里` / `#开发中30-跨平台版dev-线` ✓。
- **版本记录表格被撑破**：v2.1.3.5 描述里行内代码 `% ! ^ & | < >` 的裸 `|` 会把表格撑多一列，
  已转义为 `\|` ✓。
- `[Run]` 单独出现像坏掉的链接 → 改成行内代码 `[Run]` ✓；顺带更新顶部 3.0 横幅的过期状态
  （M3 收尾中 → M4 收尾完成 / preview.4）✓。
- **防回归**：`_smoke_static.py` 新增 2 条文档自检 —— README 所有内部锚点必须落到某个标题、表格每行列数必须一致；
  以后谁再往标题里加 emoji / 在表格行内代码写裸 `|`，冒烟直接红 ✓。

### 🧪 自检
- 静态 `_smoke_static.py` **601 项**（基线 583 → 594 → 601：门户 JS 形态解析 / 5 个探针 / 发现与未发现日志 /
  config 手动兜底 / DEFAULT_CONFIG 新键校验 / README 锚点全解析 / 表格列数一致）；
- HTTP `_smoke_http.py` 63 项 ✓；渲染器 dry-run、PR 机器人自测全绿；
- 真机（发布后）：受控掉线 → 日志出现 `门户参数发现（来源=…）` → 自动登录成功（见维护报告 §18.7）。

## v2.1.3.11 (fix) — 2026-11-20 · 代号 `Vega`（织女星）

> 主题：**真机两条问题** —— ① 换到新 AC（`Ruijie_Ac_cc73fa`）后自动登录一直「AC认证失败」；
> ② 点「重启服务」后**托盘又不见了**（v2.1.3.10 的重启修复把服务重启好了，但重启会连带结束托盘）。
> 接口路径 / 字段名、配置结构、服务名、安装路径、密码文件格式**都没动** ✓。

### 🔐 ① 登录：新 AC 必须带 `wlanacip` / `wlanacname`（真机根因）
- **现象**：2026-11-20 本机在新网络（SSID `FJNY`，AC `Ruijie_Ac_cc73fa`）上，自动登录连续三次
  `登录失败: AC认证失败`；同一账号密码在门户网页**手动登录可以成功**。
- **根因（实测对比）**：登录请求里 `wlan_ac_ip` / `wlan_ac_name` 一直是空串 —— 老 AC（`SR8806-X-S`）
  留空能过，新 Ruijie AC 留空会被直接判 **AC认证失败**。用门户跳转 URL 里的
  `wlanacip=172.16.200.252` / `wlanacname=Ruijie_Ac_cc73fa` 补上重发 → 门户立刻正常受理
  （回「IP: … 已经在线！」）。这是两组对照实测，不是猜。
- **修复**：未认证时先探一次门户跳转（请求 externet 探测 URL，读 302 的 `Location`），从
  `wlanacip` / `wlanacname` / `wlanuserip` / `mac` / `ssid` 里取参数（形状白名单校验：IP 过
  `ipaddress`、AC 名走字符白名单、MAC 12 位十六进制），登录时带上；探不到就退回老行为（留空），
  **绝不因为探不到门户而让本次登录失败** ✗。
- **顺带修**：门户对「已经在线」回的是 `result=0` + 「已在线」文案 —— 旧代码当失败处理，
  会反复重试、退避越拉越长、界面一直显示「未登录」✗。现在识别为成功 ✓。

### 🖥 ② 托盘：用户点「重启服务」后也要拉回来
- **现象**：2026-11-20 重启服务后 `tray.log` 停在 11:00:32，托盘进程消失 ——
  因为托盘是 C-16 修复里**由服务跨会话拉起**的子进程，服务重启时被 NSSM 的进程树一起结束；
  而旧逻辑只在「本次启动确认刚升级成功」（`just_upgraded`）时才拉托盘，重启这条路漏了 ✗。
- **修复**：Web UI 点重启时写一个标记 `logs\.tray_relaunch_requested`；新进程启动钩子**消费标记**
  并把托盘拉回当前登录会话（与升级后拉起同一套 `CreateProcessAsUserW` 路径）。标记只在
  **用户主动点重启**时写，所以**用户从菜单主动退出托盘仍然不会被复活** ✓（C-16 的产品红线不变）。
- 拉之前先用单实例互斥体 `Local\DrcomAutoLoginTray` 判断托盘是否已在跑 —— 避免重复拉起、
  也避免日志误报「已拉起 pid=…」✗。

### 🧪 自检
- 静态 `_smoke_static.py` **594 项**（基线 583，+11：门户 302 参数解析（用真机 URL 做夹具）/ 脏参数
  形状拒绝 / 登录请求真的带 AC 参数 / 「已经在线」按成功 / 重启标记写入-消费-只消费一次 /
  「没升级但点过重启」也拉托盘 / 启动钩子守卫从 `just_upgraded` 扩为 `just_upgraded or restart_requested`）；
- HTTP `_smoke_http.py` 63 项 ✓；渲染器 dry-run、PR 机器人自测全绿；
- 真机对照：同一账号密码「不带 AC 参数 → AC认证失败」「带 AC 参数 → 门户受理」两组实测；
  重启后托盘回归的端到端验证见维护报告 §18。

## v2.1.3.10 (fix) — 2026-11-20 · 代号 `Vega`（织女星）

> 主题：**继续修「重启服务」** —— v2.1.3.9 的做法在真机上「任务创建成功、/run 成功、脚本却根本没执行」，
> 服务被留在「NSSM wrapper RUNNING、里面的 Python 没了」的假运行状态。本版三个修法一起上，并在真机端到端复验。
> 接口路径 / 字段名、配置结构、服务名、安装路径、密码文件格式**都没动** ✓。

### 🛠 ① 为什么 v2.1.3.9 还是没修好（真机 A/B 证据）
- v2.1.3.9 把重启执行器写在 `安装目录\logs\restart_service.cmd`（**路径含空格**）交给任务计划程序：
  `schtasks /create` 成功、`schtasks /run` 成功，**但脚本从未被执行**（等 6 秒没有任何输出）；
  同一份脚本放 `C:\Windows\Temp`（无空格）→ **1 秒内跑完**。
- 原因：任务计划程序执行 .cmd 时会用 `cmd /c <路径>` 之类包装，**含空格的 /tr 路径被拆开** → 找不到文件，
  却**不返回错误** ✗。于是 v2.1.3.9 点重启后：本进程 `os._exit(0)` 退出，`AppExit=Ignore` 下 NSSM wrapper
  保持 RUNNING（假运行）、里面的 Python 已经没了 → `/api/health` 连不上（SCM 还说 RUNNING）。
- 真机验证：该状态下 `sc stop` 能停掉 wrapper、`sc start` 能恢复（本机已手工恢复 RUNNING）。

### ✅ ② 三个修法（本版）
- **执行器改放不含空格的临时目录**：优先 `%SystemRoot%\Temp`（服务跑在 SYSTEM 下可写），其次无空格的 `%TEMP%`；
  路径含空格 / `& | < > ^ % !` 的候选一律跳过（`_restart_script_dir_candidates` 是纯函数 + 冒烟断言）。
- **本进程不再主动退出**：由执行器里的 `sc stop` 停它（SIGINT → 正常收尾并退出）。即使任务没执行，
  服务也**保持原样**（fail-safe），不会再出现「点一下服务就没了」✗；若 25 秒后本进程仍活着，只记一行警告
  （明说「任务可能没执行，服务未受影响」），**绝不杀自己**。
- **执行器更稳**：`sc stop` 后**等真的 STOPPED**（最多 ~30 秒；STOP_PENDING 时不急着 start）→ `sc start`
  有界重试 6 次 → 还不行就按 `sc queryex` 的 PID **只杀本服务的 nssm** 再起一次；全过程写
  `logs\restart_service.log`（`start / stop-timeout / kill-fallback / OK / FATAL-not-running`），排障有据可查。
- **启动兜底清理**：执行器在「任务还在运行」时调 `schtasks /delete` 可能被拒；服务每次启动时顺手删掉
  遗留任务（`/sc once` 的「下次运行时间」是 N/A，本就不会自己再跑，只是别让用户看到来路不明的任务）。
- 版本回滚复用同一条重启路径：调度失败把 warning 带进响应，不吞掉 ✓。

### 🧪 自检
- 静态 `_smoke_static.py` **583 项**（基线 579，+9/−5：执行器顺序 / stop 等待 / start 重试 + PID 兜底 + 日志 /
  动作行不含 nssm / 目录候选不含空格 / 日志路径注入 / 启动清理 / 四种决策 + 看门狗）；
  HTTP `_smoke_http.py` **63 项** ✓；
- **SYSTEM 预演**（发布前，真机）：用源码生成的真实执行器 + 假服务名 `SflNoSuchService` 建
  `/ru SYSTEM` 一次性任务并 /run → 日志依次出现 `start → stop-timeout → kill-fallback → FATAL-not-running`，
  脚本自删 ✓（证明「任务真的执行了、脚本走到收尾」）；
- 发布后真机端到端：见维护报告 §17（点「重启服务」→ health 短暂不可用 → 自动恢复
  `{"ok": true, "version": "2.1.3.10"}`，`restart_service.log` 落 `restart=OK`）。

## v2.1.3.9 (fix) — 2026-11-20 · 代号 `Vega`（织女星）

> 主题：**「重启服务」不再让服务自己停自己** —— 2026-11-20 10:29 真机实测触发的 P0 级缺陷。
> 接口路径 / 字段名、配置结构、服务名、安装路径、密码文件格式**都没动** ✓；仍零第三方依赖 ✓。
>
> ⚠️ **本版的重启修复不完整**：执行器放在安装目录（路径含空格），任务计划程序的 `/tr` 会「创建成功、
> /run 成功、脚本根本不执行」→ 服务被留在「wrapper RUNNING、Python 没了」的假运行态。
> 已在 **v2.1.3.10** 修复（执行器改放无空格临时目录 + 本进程不再主动退出 + stop/start 更稳）；
> **请直接升级到 v2.1.3.10，不要停留在本版**。

### 🛠 ① 重启服务（真机事故 → 根因修复）
- **真机现象**：Web UI「关于 → 重启服务」点下后页面消失，服务再也没回来（`sc query DrcomAutoLogin` = STOPPED）。
- **真机日志**（`D:\Program Files\DrcomAutoLogin\logs\campus_login.log`）：
  `[2026-11-20 10:29:45] [WARNING] nssm restart 返回码 3221225786，退回 os._exit(0)`，随后进程收到 SIGINT 退出；
  3221225786 = 0xC000013A = **STATUS_CONTROL_C_EXIT**。
- **根因**：旧实现让服务**同步**跑 `nssm restart DrcomAutoLogin` —— nssm restart 的 stop 半程会让 NSSM
  结束当前的 Python 进程（以及这个进程拉起的 nssm.exe 子进程），`start` 半程永远跑不到；
  NSSM 的 `AppExit` 策略是 Ignore，进程退出后不会再被拉起 → 服务永久 STOPPED ✗。
- **修复**：把「等旧进程退出 → `sc stop` → `sc start`（有界重试）」交给**任务计划程序的一次性任务**
  （`DrcomAutoLogin-Restart`，SYSTEM 身份）—— 它不在 NSSM 的 Job Object 里，不会被「服务停自己」连带杀死；
  本进程只负责调度 + 正常退出。与自动升级执行器是**同一套已被真机验证**的机制 ✓。
- **不再静默失败**：查不到服务状态 / 服务不是 RUNNING / 任务提不起来时，接口返回 **409 + 可读中文原因**，
  并且**不退出进程**（不再「按钮一按页面没了、也不知道为什么」）；成功时明说「约 16 秒内重启、
  页面会短暂不可用，之后自动恢复」。
- 版本回滚（`/api/rollback`）复用同一条重启路径：调度失败会把 warning 带进响应，绝不吞掉 ✓。
- 前端确认文案改为「服务会先停止再自动启动，本页面约 10~15 秒不可用，之后会自动恢复」——
  不再承诺「NSSM 将自动重新拉起」（那正是这次失效的假设 ✗）。

### 🧪 自检
- 静态 `_smoke_static.py` **579 项**（基线 571，+8：执行器顺序 / `sc start` 有界重试 / 动作行不含 nssm /
  「查不到状态、非 RUNNING、调度失败、成功」四种决策 + 执行器落盘 + 退出回调 + 前端确认文案）；
- HTTP `_smoke_http.py` **63 项**（基线 61，+2：`POST /api/restart` 成功 200 与失败 409 两条分支；
  调度逻辑本身在静态侧离线断言，冒烟里**绝不真建计划任务** ✓）；
- 真机恢复：2026-11-20 10:35 用 `sc start DrcomAutoLogin` 把本机服务拉回 RUNNING
  （`/api/health` 200，version 2.1.3.8），随后自动升级到本版 ✓。

## v2.1.3.8 (fix) — 2026-11-19 · 代号 `Vega`（织女星）

> 主题：**Web 面板体验与健壮性** —— 清掉 web 审计（`_维护报告/audit/web.md` §四）里的 8 条 P3。
> 接口路径 / 字段名、配置结构、服务名、安装路径、密码文件格式**都没动** ✓；仍零第三方依赖 ✓；
> 页面仍全部内联在 `web_api.py`（无 CDN / 无构建步骤 / 无新增静态文件 ✓）。

### 📜 ① 日志面板（用户可感知）
- **单次读取加上限（P3-2）**：`/api/log_tail` 以前从 offset 一路 `read()` 到文件末尾 ——
  实测 20 MB 日志会被整份读进内存再 split 成行。现在单次最多读 **4 MB**，截断点**回退到最后一个换行**
  （下一轮从整行边界继续，前端不会拼出半截行），`next_offset` 按真正消费到的字节推进。
- **轮转后 offset 复位（P3-2）**：旧文件被轮转 / 截断后，旧 offset 比文件还大 → 旧实现仍把
  `next_offset` 指向旧文件末尾，**新文件开头的内容会被永久跳过**，用户得手动点「刷新」。现在
  `offset > total` 视为轮转 → `next_offset = 0`，下一轮 2 秒轮询自动补出新文件开头。
- **轮询不再重复拼行（P3-5）**：`fetchLog` 每 2 秒发一次，请求没回来时 offset 未推进 → 两个在途请求
  用同一 offset，响应各自 concat → 同一段日志被追加两遍。现在每次请求先领**递增序号**，
  只有最新序号的响应允许改 `logLines` / `logOffset` / 渲染（成功与失败两条路径都有判据）。

### 🧭 ② 前端错误处理与竞态
- **API 客户端统一判状态码（P3-4）**：`getJson` / `postJson` / `getUpdateJson` / `postUpdateJson`
  以前只 `r.json()` —— 非 2xx 的 JSON（`{"ok": false, "error": ...}`）被当成成功；漏看 `body.ok` 的调用点
  （如 `fetchLog` 对 400）就把错误静默吞掉。现在统一走 `_readJsonResponse`：非 2xx **抛错并带服务端
  可读原因**（`body.error` → 中文；没有就带 HTTP 状态）。配套把 7 处关键 `catch` 改成消费
  `err.message`（保留「任务进行中（下载中 42%）」这类具体原因，不退化成一句「请求失败」）。
- **登录结果判定竞态（P3-6）**：点「立即登录」时原先 `API.status()` 与 `API.login()` **并行**发，
  status 没回来时 `baseCheckAt` 仍是 null，首个状态轮询就判 `null !== last_check_at` →
  登录刚触发就误报「登录流程已完成」。现在改成 then 链：**先取基线再触发**；基线取不到时
  `null` 不参与比较，交给「见过 in_progress / 120 秒超时」收尾。
- **连点登录只触发一次（P3-9）**：`login_in_progress` 是 `protocol.run_once` **抢到 RUN_LOCK 之后**
  才置位的，两个 HTTP 请求同时到达会一起读到 False → 两个都回 `triggered:true`（第二个线程其实空转，
  前端却要干等 120 秒）。现在在 `STATE_LOCK` 下先占位：并发时第二个请求立刻拿到
  `{triggered:false, reason:"already_in_progress"}`；`run_once` 返回（含抢不到锁空转）或线程起不来时
  `finally` 释放占位 —— 后一次点击仍能正常触发。只增字段、不改字段名（I5）。

### 🧰 ③ 健壮性与无障碍
- **脏配置不再把接口打成 500（P3-8）**：`/api/update/status` 里三处裸 `int()` 换成 `_int_or(value, default)` ——
  手改过 / 从旧版沿用的 `config.json` 里数值字段是字符串（如 `"abc"`）时，旧实现 ValueError → 500、
  界面升级块整块空白 ✗。现在脏值回落默认（进度 0 / 间隔 6 / 磁盘余量 200），数字字符串（`"12"`）
  照常转换（容错不等于丢掉合法值 ✓）。
- **导入错误文案中文化（P3-15）**：第 1 轮已把「加密 / 损坏 zip」「请求体过大」改成中文；本轮补上
  此前漏掉的英文分支 —— 空 body ×2、缺 `manifest.json`、`schema_version` 不受支持、缺 `config.json`，
  以及日志里的 `config import failed`；用户只看到一句能懂的中文，技术细节进日志（不回显异常原文 ✓）。
- **弹窗焦点管理（P3-12）**：升级历史 / CHANGELOG 两个弹窗以前只切 `hidden` —— 打开后焦点仍留在背景
  按钮（Tab 继续走到背景控件），关闭后也回不到触发元素，键盘 / 读屏用户基本没法用。现在统一
  `openModal(el, focusEl)` / `closeModal(el, opener)`：打开时记住 `document.activeElement` 并把焦点
  送到「关闭」按钮，关闭时归还焦点；ESC / 点遮罩 / 两个关闭按钮全部走同一对 helper。

### 🧪 自检
- 静态 `_smoke_static.py` **571 项**（基线 558，+13：统一 `r.ok` 判据与四个 helper 不裸 `r.json` /
  `fetchLog` 序号先领号且过期响应不落地 / 登录 then 链与 null 基线不比 / 弹窗 helper 与两个弹窗不再裸切
  `hidden` / `catch` 消费 `err.message`）；
- HTTP `_smoke_http.py` **61 项**（基线 51，+10，全部真起服务的行为断言：20 MB 日志单次响应有界 /
  轮转后 `next_offset` 复位 / 复位后下一轮补出新内容 / 字符串脏配置回落默认 / 数字字符串照常转换 /
  并发两次 `POST /api/login` 恰好一次 `triggered` 且闸门自动释放 / 空 body 与坏 zip 的中文 400 /
  413 中文「请求体过大」）；
- `pr_review.py --self-test`、`render_release_notes.py --self-test` 全绿；隐私守卫照旧
  （日志 / API 响应零明文凭据，测试夹具全是一眼假的合成值）。

## v2.1.3.7 (fix) — 2026-11-18 · 代号 `Vega`（织女星）

> 主题：**静默升级后托盘跨会话自愈 + 托盘健壮性三连 + ISCC 钉版** —— 第七轮审计/维护的剩余项
> （审计 C-16 / C-28 / C-29 / C-30 与改进项 I-8、构建链 P2-4 剩余项）。
> 接口、配置结构、服务名、安装路径、密码文件格式**都没动** ✓；仍零第三方依赖 ✓。

### 🖥 ① 静默升级后托盘跨会话自愈（审计 C-16 / 改进项 I-8，用户可感知）
- **问题**：升级前安装器 `PrepareToInstall` 一定 `KillTray()`，而 `setup.iss` 的 `[Run]` 起托盘那条带
  `skipifsilent` —— 自动升级（`schtasks /ru SYSTEM` 静默安装）结束后**没有任何人把托盘拉回来**。
  真机证据：本机 `%LOCALAPPDATA%\DrcomAutoLogin\tray.log` 在 **2026-11-17 15:54:29** 之后停止写入，
  直到 **2026-11-18 13:25:47** 下一次登录才重新启动 —— 中间约 **21.5 小时**没有托盘：断线气泡、状态图标、
  睡眠唤醒 / 换网即时重连全部静默失效（界面还说「已在线」，掉线却收不到任何提示）。
- **修复**：启动钩子 `_post_upgrade_startup()` 新增 **F2 段** —— **只在本次启动确认「刚完成过一次自动升级」时**
  （C 段版本比对成功分支带出的 `just_upgraded` 标志），由服务（LocalSystem）跨会话把托盘拉回当前登录会话：
  `WTSGetActiveConsoleSessionId` → `WTSQueryUserToken` → `DuplicateTokenEx` → `CreateProcessAsUserW`
  （`lpDesktop = winsta0\default`、工作目录 = 安装目录、无控制台窗口、携带**用户自己的**环境块）；
  调用前用 `AdjustTokenPrivileges` 启用 `SeTcbPrivilege`，拿不到特权 / 没有活动会话 / 任一步失败都
  **只记一行中文原因，绝不抛异常**。所有句柄（用户令牌 / 主令牌 / 进程 / 线程 / 环境块）都在 `finally` 里关掉。
- **产品行为红线**：只有 `just_upgraded` 为真才拉，**绝不放进每次服务启动的路径**（也不在 `_auto_update_loop` 里）——
  用户从托盘菜单主动退出是正常操作，服务不能把托盘「复活」，否则用户关不掉。
- 成功 / 失败都写 `logs\upgrade.log`：成功「托盘已在当前登录会话重新拉起（pid=…）」；
  失败「托盘未能在当前会话自动拉起（原因），下次登录会由自启项启动」。
- 附带两个纯函数（可单测）：`tray_relaunch_command()` 逐字生成与 `[Run]` 同形的命令行；
  `tray_relaunch_decision()` 按「平台 / 用户开关 / pythonw / tray.py」四前提给结论；`dry_run=True` 只算不拉。

### 🧰 ② 托盘健壮性三连（审计 C-28 / C-29 / C-30）
- **C-28 自检不再「假通过」**：托盘已在运行时执行 `tray.py --self-test`，以前打印「托盘已经在运行了」却
  **return 0** —— 脚本 / 用户以为自检通过，实际一次 `NIM_ADD` 都没跑。现在返回独立退出码 **7（SKIP）**
  并输出「托盘已在运行，自检跳过（避免与运行中的托盘抢图标）」，`--help` / `--check` / `--test-event` 分支不变。
- **C-29 单实例互斥体细节**：`CreateMutexW` 失败（句柄为 0）时记中文警告并返回 `(None, True)` ——
  宁可这次不启动，也**不能双实例**（两个托盘抢同一个通知区图标）；`already` 分支与正常退出都 `CloseHandle`
  （原有单实例语义不变）。
- **C-30 托盘日志与指纹**：`tray.log` 轮转失败（被占用 / 杀软锁定）时以前静默 `pass` → 无界增长；
  现在兜底「截断重写」并记一行「日志轮转失败，已截断重写」，连续失败 ≥3 次后本次进程放弃轮转（仍截断）；
  `code_signature()` 从 `(mtime, size)` 升级为 `(mtime, size, sha256[:16])`（只读前 4096 字节）——
  **同长度、同一秒内**完成的脚本替换不再漏判（以前升级后托盘可能一直跑内存里的旧代码）。

### 🧷 ③ 构建：ISCC 版本钉死（build-P2-4 剩余项）
- CI 主路径 `choco install innosetup` 改为 `--version=6.7.1`；装完新增一步读注册表
  `Inno Setup 6_is1`（含 `WOW6432Node`）的 `DisplayVersion` 并与 6.7.1 比对，不一致直接 `throw`
  （主路径版本必须可控，否则构建不可复现）。
- 官方静默安装器兜底路径（choco 失败）**行为不变**，但打 `::warning::` 明确「兜底路径 ISCC 版本未钉死」。
- `tools.lock.json` 的 `not_locked` 两条 reason 更新：版本已钉死 6.7.1，内容哈希仍不校验
  （choco / nupkg 不提供稳定内容哈希）；`docs/RELEASING.md`「工具锁维护」补 §8.3「升级 ISCC」步骤
  （改 version + 核对注册表 DisplayVersion + 本地实测一次构建）。

### 🧪 自检
- 静态 `_smoke_static.py` **558 项** ✓（新增 34 项：relaunch 决策五分支 / 命令行逐字 / dry-run 行为级 /
  「没升级过绝不拉、刚升级才拉一次」的触发门**行为级** + 失败文案 / 触发点结构与「不在每次启动路径」/
  ctypes 关键调用齐全 / 指纹同长度同秒回归 / 日志轮转失败兜底与放弃重试 /
  `--self-test` 互斥体退出码 7（**真子进程**）/ 互斥体失败不双开 / ISCC 钉版与文档）；
- HTTP `_smoke_http.py` **51 项** ✓；`pr_review.py --self-test`、`render_release_notes.py --self-test` 全绿；
  workflow YAML 解析通过。

## v2.1.3.6 (fix) — 2026-11-17 · 代号 `Vega`（织女星）

> 主题：**供应链可复现性收尾 + 发版手册补全** —— 第六轮审计/维护的剩余项。
> 接口、配置结构、服务名、安装路径、密码文件格式**都没动** ✓；仍零第三方依赖 ✓。

### 🛡 ① 供应链收尾（审计 P2-4 / P3-4 / P3-15）
- **安装器中文语言文件固定到 commit**：`ChineseSimplified.isl` 从 issrc `main` 浮动改为 pinned commit
  （`e0d5aa7731d2…`），URL + SHA256 + 字节数写进 `tools.lock.json`；CI 与本地 `build.ps1` 都从 lock 读
  条目下载并校验（哈希不符构建红；上游删除 commit 时 warning 回退英文 `Default.isl`，不阻断构建）。
- `not_locked` 只剩两条真正浮动项（Inno 官方安装器 / choco 包），并写明未锁定原因与风险边界；
  工作流里不再出现 issrc 的浮动 URL 或哈希字面量。

### 📖 ② 发版手册补全（`docs/RELEASING.md`）
- **CI-only 修复怎么发版**：`build-installer.yml` 的 `paths-ignore` 含 `.github/**`，只改工作流的合并
  不会自动构建 → 需手动 `workflow_dispatch`（写明命令与「非 main 只出 artifact」的边界）。
- **上游下载失败处置**：nssm.cc 偶发 503、有界重试、Re-run、手动放 nssm.exe 时的校验提醒。
- **工具锁维护**：上游发新版 / 重传文件时「实际下载 → Get-FileHash → 更新 lock」的完整命令，禁止绕过校验。

### 🧪 自检
- 静态 `_smoke_static.py` **524 项** ✓（新增 6 项：isl 锁定/CI 与 build 读 lock/BOM+CRLF/not_locked/手册关键词）；
- HTTP `_smoke_http.py` **51 项** ✓；PowerShell 5.1 解析 `build.ps1` 0 错误。
## v2.1.3.5 (fix) — 2026-11-17 · 代号 `Vega`（织女星）

> 主题：**升级链防御细化 + 构建版本单一来源** —— 第五轮审计/维护的收尾项。
> 接口、配置结构、服务名、安装路径、密码文件格式**都没动** ✓；仍零第三方依赖 ✓。

### 🛡 ① 升级链防御
- **下载尺寸核对**（审计 C2）：镜像声明了期望字节数时，下载完成后核对实际大小；不符就丢弃该镜像产物、
  记中文 WARN 并换下一个镜像（以前只看「文件存在且不太小」）。没有期望值时行为不变。
- **TEMP 旧安装包清理**（审计 J8）：除当前版本安装包立即删除外，超过 24 小时的**旧版本**
  `StardustFlashLink-Setup-v*.exe` 也会被清理（只清 TEMP 根、不递归；坏文件名 / 更高版本 / 正在使用的不动）。
- **安装路径含 cmd 特殊字符时拒绝自动升级**（审计 E5）：`% ! ^ & | < >` 或换行出现在安装目录 / 解释器 /
  安装包路径时，不再生成升级执行器与回滚脚本（避免 cmd 插值，即使当前实现已做引号处理也不赌），
  本次升级按失败处理并给中文提示「请手动运行安装包」；手动升级 / 手动回滚不受影响。

### 🔧 ② 构建 / 文档
- **上游下载有界重试**：发版 CI 与本地 `build.ps1` 下载 NSSM / 内嵌 Python 时增加重试（3–4 次、递增等待），
  一次临时 503 不再让整个构建红（v2.1.3.5 首次发版构建就被 nssm.cc 503 打红，这是实测补的）。
- **build.ps1 版本号改为从 `version.py` 读取**（审计 J6）：消除第 6 份手改副本；读取失败会中文 `Stop-Build`
  并提示检查 `version.py`。版本发布流程从此少一处同步点（`AGENTS.md` I2 / `docs/VERSIONING.md` 已同步口径）。

### 🧪 自检
- 静态 `_smoke_static.py` **517 项** ✓（新增 12 项：尺寸核对 3 / 旧安装包清理 2 / 路径安全 5 / 构建版本来源 2）；
- HTTP `_smoke_http.py` **51 项** ✓；PowerShell 5.1 解析 `build.ps1` 0 错误。
## v2.1.3.4 (fix) — 2026-11-16 · 代号 `Vega`（织女星）

> 主题：**供应链收口 + 方案凭据清理** —— 第四轮审计/维护的两项收尾。
> 接口、配置结构、服务名、安装路径、密码文件格式**都没动** ✓；仍零第三方依赖 ✓。

### 🛡 ① 上游二进制固定 SHA-256（供应链）
- 新增 `tools.lock.json`：把构建/安装链路真正下载的**固定版本**上游文件（NSSM 2.24、
  内嵌 Python 3.12.10 / 3.12.9 / 3.11.9）的 URL / SHA256 / 字节数锁定在一个地方。
- CI（`build-installer.yml`）下载后立即校验：NSSM 哈希不符 / 缺条目 → **构建直接红**；
  Python 候选哈希不符也红（不会被「换下一个候选」吞掉），只有上游撤版本造成缺条目时才 warning 回退。
- 本地构建（`packaging/build.ps1`）与源码安装（`install.bat`）同样读 lock 校验：
  源码安装时 NSSM 哈希不符会**中止安装**并给出手动处置办法；lock 缺失/损坏只警告放行（不把安装卡死）。
- 浮动内容（Inno Setup 官方安装器、issrc main 分支的中文语言文件、choco 包）明确写进 `not_locked`，
  CI 日志会打 `::warning::` 说明「未锁定及原因」，而不是假装已校验。

### 🧹 ② 删除配置方案时清理它的专属密码
- 删方案时一并删除 `password.<方案名>.txt`，返回体只增字段 `password_removed`。
  以前删完再建同名方案会**静默继承旧密码**（用户看不到这条凭据还留着）✗。
  删的若是当前方案，会重读一次密码文件回落到公共 `password.txt`。

### 🧪 自检
- 静态 `_smoke_static.py` **505 项** ✓（新增 5 项：lock 覆盖/格式、CI 构建安装三处消费、哈希不重复写死、not_locked 说明、删方案清密码）；
- HTTP `_smoke_http.py` **51 项** ✓（新增 2 项：删方案返回 password_removed / 无专属密码时 False）。
## v2.1.3.3 (fix) — 2026-11-16 · 代号 `Vega`（织女星）

> 主题：**升级链收尾 + 配置/连接健壮性 + CI 注入面** —— 第三轮审计（升级 / 核心 / 协议 / CI）P2 收口。
> 接口、配置结构、服务名、安装路径、密码文件格式**都没动** ✓；仍零第三方依赖 ✓。

### 🛡 ① 自动升级收尾
- **半成品备份会被清理**：备份清单改为原子写（`.tmp` + replace）；「有目录、无合法 manifest 且超过 1 天」的
  半成品备份目录会被清理（正在写的新目录绝不误删），`{app}\backup` 不再越积越多 ✓。
- **生成的升级脚本先过语法校验**：回滚脚本 / 健康探针用随包内嵌 Python 跑 `py_compile`，语法坏就**中止升级**
  （以前要等第一次真回滚才发现模板写坏）✓。
- **取锁失败不再静默**：并发请求抢不到升级锁时写中文 `last_error`（「另一项升级任务正在进行…」）与升级日志，
  而不是只留一个 `ok:false` ✓。
- **熔断可重置**：`/api/update/install` 支持只增字段 `reset_attempt: true` —— 清除「同一版本失败 3 次」的
  自动重试熔断（以前只能手工删 `logs/update_attempt.json`）✓。
- 顺带：`_prune_backups` 的 keep 判断不再是死代码（至少留最新 2 份）；回滚脚本用随包内嵌解释器优先。

### 🔌 ② 配置 / 连接 / 面板
- **方案不再「能存不能切」**：保存时就按切换口径校验 —— 检查间隔必须在 5/15/30/60/120 里、账号只能留空或纯数字、
  后缀在白名单、host 只能是 IP / 域名（以前能存出永远切不过去的方案，自动切换每周期失败刷日志）✓。
- **host / 网关参数结构性防御**：配置校验拒绝带空格 / 斜杠的 host；网关返回的 `v4ip` / `olmac` 先过形状白名单
  （坏值不会拼进登录 URL）✓。
- **等待网络可被打断**：`wait_network` 收到停止信号立即返回（不再让服务停机等满最长 300 秒），等待日志也降噪 ✓。
- **状态面板延迟测量加 30 秒缓存**：不再每次刷新都做 TCP 握手（最多阻塞请求线程 3 秒）✓。
- **日志轮转竞态**：统计读日志时若正好撞上轮转的 rename 瞬间，会重试一次，不再丢整段归档 ✓。

### 🔧 ③ CI / 安装脚本
- **GitHub 表达式注入面**：`build-installer.yml` 与 `pr-bot.yml` 的 workflow 输入 / 分支名改为经 `env:` 注入
  （不再把 `${{ … }}` 直接拼进 PowerShell / shell），标题里带引号 / `$()` 也不会被当成命令执行 ✓。
- **PR 机器人支持中文文件名**：git 调用加 `-c core.quotePath=false` 并还原 C 风格转义（本仓库主服务脚本就是
  中文名，以前隔离 / 版本规则会匹配错位）；双线隔离白名单补上 `联网_service.py` ✓。
- **批处理延迟展开**：`install.bat` / `uninstall.bat` 括号块内的 `%ERRORLEVEL%` / `%VAR%` 改为 `!VAR!`
  （以前会拿到块开始前的旧值）；卸载脚本不再硬编码桌面 / 开始菜单路径，OneDrive 重定向也能删干净 ✓。

### 🧪 自检
- 静态 `_smoke_static.py` **500 项** ✓（新增 36 项：备份清理 / 脚本语法校验 / 熔断重置 / 方案口径 / host 白名单 /
  延迟缓存 / 轮转重试 / 注入面 / 批处理展开…）；
- HTTP `_smoke_http.py` **49 项** ✓（新增 `reset_attempt` 契约 1 项）；
- `pr_review.py --self-test` 39 项、渲染器自测全绿。
## v2.1.3.2 (fix) — 2026-11-16 · 代号 `Vega`（织女星）

> 主题：**升级链可靠性 + 连接判定修正** —— 2026-11 第二轮代码审计（升级链 / 核心 / 托盘 / 协议 / CI）
> 的一批 P1/P2 收口。接口、配置结构、服务名、安装路径、密码文件格式**都没动** ✓；仍零第三方依赖 ✓。

### 🛡 ① 自动升级：不再「升完判失败 / 回滚白回滚」
- **升级前健康基线**：开始装之前先探一次本机 `/api/health`，当前服务就不健康时**中止升级**并提示先修服务
  —— 旧代码同样绑不上端口，装完再回滚只会把已装好的文件换回旧版 ✗。
- **回滚归因**：执行器先看 `logs\service_stderr.log` 里有没有 `FATAL`/`bind`（端口被占）→ 落 `health=PORT_BUSY`
  并**跳过回滚**；回滚后再探一次，若 `rollback=OK` 但服务仍不健康 → 追加 `rollback=USELESS`，
  UI 报「回滚后仍不健康，可能需要人工处理」，**绝不宣称回滚成功** ✓。
- **升级结论延迟复核**：启动钩子以前只读一次执行器结果（`health=` / `rollback=` 通常还没写），结论实际是死代码；
  现在 75 秒后再复核一次并上报（daemon 线程，不阻塞启动）✓。
- **启动钩子不再拖慢端口**：从「HTTP 绑定前同步等待」挪到绑定之后的后台线程 —— 慢机器上不再因首轮健康探测超时被误判、
  进而触发误回滚 ✓。
- **计划任务清理**：`schtasks /run` 失败退回直启前先删掉一次性任务（否则次日 00:00 会再装一遍）✓。
- `AppExit` 自愈改为同时校验 `Default` 与 `0` 两个子值都是 `Ignore`（以前只认空值，被改成 `Restart` 不纠偏）✓。
- 版本比较：`-rc` / `-beta` / `-pre` 等预发布后缀不再被当成「比正式版新」；远端版本解析不出来时明确报错，
  不再静默显示「已是最新」✓。
- 下载：每个镜像下载完**立即**校验 SHA-256，坏镜像（返回错误页 / 被限流）自动换下一个，不再一次失败整趟白跑 ✓。
- 其它：默认关闭自动升级时不再每 30 秒刷一条日志（只在开关变化时记一次）；执行器不再生成 `\r\r\n`；
  暂存安装包名与产物名一致（`StardustFlashLink-Setup-v*.exe`，旧名残留仍会被清理）✓。

### 🔌 ② 连接判定与托盘
- **在线状态「未知」不再当「掉线」**：网关响应异常（超时 / 非 JSONP）时旧实现会照发一次登录请求（可能踢掉已在线会话）、
  还计入退避；现在只记「在线状态未知」、不登录、不进退避 ✓。
- **JSONP 解析加固**：贪婪匹配 + 锚定末尾 —— 服务端 `msg` 里带 `}` / `)` 时不再被截断 ✓。
- **托盘 WndProc 不再同步发 HTTP**：网络变化的重连丢后台线程，消息循环不再冻 5 秒（右键菜单 / 气泡不卡）✓。
- **explorer 重启后图标自动回来**：注册 TaskbarCreated，任务栏重建时重新加入通知区图标（以前图标永久消失）✓。
- 周期线程退避到期改用 1 个 tick 的最小等待：不再在 RUN_LOCK 被占时 0 秒空转刷日志 ✓。

### 📦 ③ 安装 / 卸载 / 发布
- 静默安装路径的两处 `MsgBox` 补 `WizardSilent` 守卫（无人在场时弹窗会让升级**永久挂起**）✓。
- 卸载显式清理托盘自启 Run 值与 `HKLM\SOFTWARE\DrcomAutoLogin` 偏好键（静默升级写的值以前不受 Inno 卸载记录管理，
  卸载后每次登录都报错）✓。
- 发布链路：同一 ref 的构建改为**串行**（不再并发删/建同名 release）；**只有 main 分支能发布 release**，
  `workflow_dispatch` 从其它分支跑只产出安装包 artifact ✓。

### 🧪 自检
- 静态 `_smoke_static.py` **464 项** ✓（新增 50 项：升级健康基线 / 回滚四态 / 延迟复核 / schtasks 清理 /
  AppExit 双子值 / 版本比较 / 镜像逐个校验 / 在线状态未知 / JSONP / 托盘任务栏 / 发布闸门 / 卸载清理…）；
- HTTP `_smoke_http.py` **48 项** ✓（新增 3 项：`/api/update/status` 契约 / 忙时 409 / 坏版本号 400）。
## v2.1.3.1 (fix) — 2026-11-16 · 代号 `Vega`（织女星）

> 主题：**可靠性 / 数据安全修复版** —— 2026-11 代码审计发现的一批「不报错、但会悄悄丢东西」的问题。
> 接口、配置结构、服务名 `AppId`、安装路径、密码文件格式**都没动** ✓ —— 老配置与升级路径不受影响 ✓。
> 只改内部实现与错误处理；仍是**零第三方依赖** ✓。

### 🛡 ① 配置与密码：不会再静默丢 / 被覆盖
- **并发写盘安全**：`config.json` / `password.txt` 的原子写改为「同目录唯一 tmp（`mkstemp`）→ `fsync` → `replace`」，
  并新增 `CONFIG_LOCK` 保护「读 → 改 → 写」整段。以前 tmp 名只带 pid，同一进程的两个请求线程会交错写，
  实测能落盘半截 JSON；再接上「损坏即重置」就等于整份配置消失 ✗。
- **UTF-8 BOM 不再触发重置**：`config.json` 改按 `utf-8-sig` 读 —— 记事本存成「UTF-8 带 BOM」不会再清空账号 / 方案。
- **损坏先备份**：真损坏时先把原文件改名成 `config.json.bad-<时间戳>`，再写默认值（事后可人工抢救）。
- **配置页保存不再清空方案**：保存改为「只合并表单可编辑键」，`profiles` / `active_profile` /
  `profiles_auto_switch` 保持原值；空请求体直接 400（以前会把配置重置成默认值 ✗）。
- **密码读取失败不再清空**：文件被占用 / 暂时读不到时继续用内存里已生效的密码（只有文件不存在才算「未设置」）。

### 🔧 ② 稳定性与错误处理
- 配置导入：加密 / 不支持的压缩方式 / 截断流（`RuntimeError` / `NotImplementedError` / `EOFError` / `zlib.error`）
  统一回 **400 + 中文可读原因**（以前 500 + 英文异常原文）；导入超限先排空再关连接，客户端能真正收到 413；
  先写密码、最后写配置，不会出现「报导入失败但配置已生效」的半应用。
- `do_GET` 异常兜底改用模块自带 logger（未注入时不再 `NameError` 把真异常盖住）。
- 登录失败文案与服务端 `msg` 一律过密码擦除（URL → `<url>`、`password=` → `***`）；
  `login` / `is_online` 补收 `http.client.HTTPException`（BadStatusLine / IncompleteRead 不再被当成「内部异常」）。
- 后台自动升级线程：一次未捕获异常不再让它静默死掉（NSSM `AppExit=Ignore` 不会拉起它）。
- 升级执行器 `.cmd` 按系统 ANSI 落盘：非 ASCII 安装目录下自动回滚 / 日志归档不再静默失效。

### 🖥 ③ 界面与托盘
- 托盘「服务未响应」通知可用了：以前判定被提前 `return` 吃掉，永远不弹；现在连续 3 次拿不到服务时弹一次。
- 托盘读 `config.json` 也支持 BOM（用户改过 `ui_port` 时不再一直连默认 8848）。
- 「账号未设置」不再计入连接质量分母（新装机不会显示「在线率恒 0%」）。

### 🤖 ④ 发布与 CI（不改变用户使用方式）
- 发布说明改为「模板 + 渲染器」：机器事实（版本 / 大小 / SHA256 / 对比链接 / 上海时区日期）由 CI 注入，
  残留占位符或命中隐私规则会让构建直接失败；新增固定下载通道的独立短模板。
- 同名 `v{版本}` release 已存在时默认跳过正式版发布（版本号必须先递增），避免 tag 漂移导致补丁到不了用户。
- PR 机器人补 `logs/`、`tools/`、`python/`、`packaging/output/` 与 `password.<方案名>.txt` 的隐私漏报；
  PR Gate 增加机器人规则与发布说明渲染器的自测。
- main 分支保护恢复「必须走 PR」（配置与文档对齐）。

### 🧪 自检
- 静态 `_smoke_static.py` **414 项** ✓（新增 25 项：并发写 / BOM / 备份 / 部分更新 / 导入异常与 413 /
  托盘事件 / 账号未设置 / 登录文案擦除 / 发布闸门）；
- HTTP `_smoke_http.py` **45 项** ✓；
- 发布说明渲染器自测 **22 项**、PR 机器人自测全绿（两处已接进 PR Gate）。
## v2.1.3.0 (feature) — 2026-09-29 · 代号 `Vega`（织女星）

> 主题：**多网络多账号** —— 这台电脑换到另一个网络（宿舍 ↔ 教学楼），账号和密码能不能跟着换。
> 顺带修掉一个一直没被发现的毛病：状态页那张凭据卡**存不了账号**。
> 接口、配置结构、服务名、`AppId`、安装路径**都没动** ✓ —— 老配置与升级路径不受影响。

### 👤 ① 每个方案可以有自己的账号与密码（多网络多账号）
- 以前方案能记住**账号与后缀**，但**密码只有一份**（公共 `password.txt`）——
  「宿舍用移动账号、教学楼用校园账号 + 无尾缀」这类玩法，切完方案密码还是上一个 ✗。
  现在方案可以带**自己的密码**：`password.<方案名>.txt`（一行密码）✓；
- **配置页新增「选中方案的账号与密码」**：选好方案 → 填账号 / 运营商 / 该方案的密码 →
  点「保存到选中方案」✓；想改回共用公共密码，勾上「删除该方案的专属密码」再保存 ✓；
- **切方案连密码一起换**：切完立刻重载密码文件 —— 这是以前最要命的缺口：
  密码只在**服务启动时**读过一次，就算方案带了专属密码，切完方案服务还在用旧密码，
  登录一路失败却「配置看着都对」✗。现在 `activate()` 之后会重载密码 ✓
  （重载失败只记一条日志、**不算**切换失败 —— 配置已经切好了，不该因为读不出密码再回滚 ✓）；
- 界面会明说：方案下拉里带「专属密码」标记，编辑区上面写「『宿舍』有专属密码文件
  （`password.宿舍.txt`）」✓；
- **老用户零迁移** ✓：没设过专属密码的方案照旧用公共 `password.txt`；密码仍然
  **永不写进 `config.json`** ✓、不进诊断包 ✓、界面不回显 ✓。

### 💾 ② 状态页那张凭据卡现在能存账号了（修复）
- v2.1.2.0 把「账户与登录密码」从配置页搬到了状态页，但按钮沿用的还是老实现 ——
  **只 POST 密码**：账号和运营商在界面上能改，点「保存」却什么都没发生（看着像存上了 ✗）。
  现在按钮叫「**保存账号与密码**」，一次存三样 ✓；
- 存的姿势也修了：账号 / 运营商走**部分更新**（只改这两个键），
  不会再把网关 / 端口 / 间隔 / 守卫设置一起重置回默认值 ✗；改某个方案同理走**合并**改 ✓；
- 卡上写明保存范围：账号与运营商进本机配置，**密码永不写进配置文件** ✓（只进密码文件）。

### 🔧 ③ 其它修复
- `do_POST` 兜底异常处理里的 `logger.exception` 换成模块自带日志：以前若 logger 没被注入，
  这里会先 `NameError`，把真正的异常盖住 —— 客户端只看到「连接被重置」，服务端一条线索都没有 ✗；
- 改的若正是**当前方案**，保存凭据后会自动重新应用一次 → 状态页立刻显示新账号 ✓。

### 🧪 自检
- 静态 `_smoke_static.py` **389 项** ✓（新增 18 项：合并语义 / 深拷贝 / 方案不存在报错 /
  专属密码真文件往返 / 第一次建专属密码立即生效 / 切方案重载 / 重载异常不阻断切换 / 页面结构）；
- HTTP `_smoke_http.py` **45 项** ✓（新增 18 项：current 部分更新不重置其它键、
  profile 合并不抹网关 / 间隔、密码只进密码文件、给别的方案存密码不动当前、
  方案不存在 → 400、坏输入全 400）。

## v2.1.2.0 (feature) — 2026-09-29 · 代号 `Vega`（织女星）

> 主题：**把界面重做一遍** —— 不是换配色，是重新回答「每一页给谁看、先看什么」。
> 状态 / 配置 / 日志 / 关于四页的信息架构全部重排，「星尘风」成为默认主题，全站字体统一。
> 接口、配置结构、服务名、`AppId`、安装路径**都没动** ✓ —— 老配置与升级路径不受影响。

### 🎨 ① 四页各自只回答一个问题
- **状态页**：首屏从「一堆卡片」收敛成**两栏** —— 左栏「状态 + 立即登录（同一张卡 ✓）」
  →「日常统计条（5 格：网络可达性 / 当前账号 / 上次登录 / 上次错误 / 下次检查）」
  →「诊断指标条（4 格）」；右栏是「账户与登录密码」。诊断指标**不再折叠**
  （用户：「直接显示出来」）✓；
- **配置页**：左栏「配置方案 + 网络与服务端口」、右栏「自动化」——
  升级相关整块（自动升级 / 检查间隔 / 磁盘余量 / 立即检查 / 立即升级 / 版本回滚）
  **整体搬到「关于 → 更新」** ✓，配置页只留「本机怎么上网」的事；
- **日志页**：改成**终端窗口**形态（红黄绿灯 + 行数 / 偏移 / 体积徽标 + 过滤 + 自动滚动），
  下面是「日志占用与诊断包」；
- **关于页**：版本 / 运行时长 → **更新**（结论条 + 触发按钮 + 升级流水升流窗 +
  折叠的「升级设置（进阶）」）→ 数据与文件位置 → 服务与维护。

### 🌟 ② 新增默认主题「星尘风」，全站字体统一
- 右上角一键**三态循环**：星尘（`baka`，v2.1.2 起的默认）→ 亮色 → 暗色 ✓；
  老主题（light / dark）完全不受影响 ✓；
- 字体统一到 **MiSans**（本机装了就用，没装退回系统栈 —— 不内嵌字体文件，
  守住「前端全内联 / 无 CDN / 无新增静态文件」的不变量 ✓），数字对齐改用 `tabular-nums`。

### 🧹 ③ 界面瘦身：把「实现说明」从界面上撤下来
- 删掉顶栏那条「本服务仅监听 127.0.0.1…」+「查看源码 →」—— 那是给开发者 / 维护者看的，
  不该占用户首屏一行（其中的隐私事实仍写在 README 与「关于 → 数据与文件位置」里）✓；
- 删掉状态页「诊断指标（近 7 天）· 数字取自 `logs/campus_login.log`…」脚注、
  「账户与登录密码」的凭据说明段 ✓；
- 「关于」页那句「判据：程序目录里带着 `.git` / `packaging/setup.iss`…」不再上屏，
  改挂在**安装方式徽标的悬停提示**上（信息没丢，判定逻辑与断言照旧 ✓）；
- 删掉「连接质量」板块（7 天柱图，用户：「没啥用」）—— 4 项诊断指标常显在状态页，
  后端 `/api/metrics` 与统计模块保留 ✓。

### 🔧 ④ 排版修复（都是截图验收时真看出来的）
- **长路径不再断出半截文件名**：「关于 → 数据与文件位置」的路径以前是小药丸，长路径会在
  中间劈成「半个圆角框」✗；现在每段（含末尾分隔符）是 `inline-block`，只在 `\` 或 `/`
  之后换行，复制出来仍是干净路径 ✓；
- **统计条日期不再折三行**：`2026-09-27 19:48:12` 以前被 `-` 断成
  `2026-` / `09-27` / `19:48:12` ✗；现在日期与时间两段各自 nowrap，最多两行 ✓；
- 卡片间距收口成三个令牌（`--pad-card` / `--gap-card` / `--gap-field`）✓ ——
  卡片内距、卡片之间、字段之间不再各处随手写 14/16/18/20/24 ✓；
- 「服务与维护」四个次要操作改用小尺寸按钮 ✓，窄栏里不再占两行 ✓。

### 🧪 ⑤ 验证
- `_smoke_static.py` **371 项检查 / 0 失败** ✓、`_smoke_http.py` **27/27** ✓；
- README 的亮 / 暗两张截图按新界面重拍（假数据渲染、账号打码）✓；
  截图工具顺手修了三处：可指定要预览的检出目录（本仓库是多 worktree 开发）、
  主题按主题名打补丁（默认主题改名后旧写法会静默失配）、补 `/api/metrics` 假数据 ✓；
- 发版同步时揪出**版本字面量漂移**：`install.bat` 的 banner 与 NSSM 服务描述还停在
  `v2.0.14.0`、`uninstall.bat` 的 banner 同样、`setup.iss` 的服务描述停在 `v2.1.0.0`
  （用户 `sc qc DrcomAutoLogin` 看到的描述一直是旧版本 ✗）—— 已全部对齐，
  `setup.iss` 改引用 `{#MyAppVersion}` 从根上不再漂，并补 3 条断言拦回归 ✓。

## v2.1.1.0 (feature) — 2026-09-29 · 代号 `Vega`（织女星）

> 主题：**跟上网络与场景的变化** —— 以前「网络刚连上」要干等到下一个检查周期才登录 ✗，
> 换 Wi-Fi、换账号也得等一轮；这一版把这些都变成**立刻响应** ✓。

### ⚡ ① 网络一变就立刻检查（治「刚连上 Wi-Fi 不马上登」）
- 旧行为：`run_periodic` 里一次 `STOP_EVENT.wait(wait_sec)` 把整个间隔睡完（最长 60 分钟）✗ ——
  开机 / 睡醒 / 换 Wi-Fi 之后，哪怕网络早就通了也要等下一个周期，用户感知就是「连上了它不登」✗；
- 现在：长等待**拆成 5 秒一小步** ✓ —— 每步做一次**不起进程**的探测
  （`protocol.primary_local_ip()`：UDP connect 只让内核选路由，微秒级 ✓；绝不在这跑 `ipconfig` ✗），
  每 12 步（约 1 分钟）才做一次要起进程的 Wi-Fi 名探测 ✓；**地址或 Wi-Fi 名一变 → 立刻检查** ✓；
- 顺带治好**场景切换** ✓：Wi-Fi 名一变就触发检查，而「按 SSID 自动切方案」本来就在检查链路最前面 ✓
  → 走进教学楼 / 回到宿舍，方案**当场**切 ✓；
- 退避与周期语义**没动** ✓（`next_check_at` 仍是调度者单写 ✓，P7-4 的断言照旧过 ✓）；
- 状态里留了 `last_net_change_at` / `last_net_change_why` ✓ —— 用户看到「突然登了一次」时能自己回答为什么 ✓。

### 📶 ② Web 侧能读 Wi-Fi 的 SSID，并能**点选**
- 新端点 `GET /api/wifi` → `{current, known, visible}`（当前 / 本机保存过的 / 附近可见的 ✓）；
  读不到就回空列表，**绝不 500** ✗；
- 配置页「允许的 Wi-Fi 名称」下面直接显示**当前 Wi-Fi**，候选名字做成**可点的药丸** ✓ ——
  点一下自动填进去 ✓（去重、中英文逗号都认 ✓）。以前只能手打，差一个字母就永远不命中，
  而用户完全不知道为什么守卫不生效 ✗；「配置方案」的自动匹配名也有「用当前 Wi-Fi」✓；
- `netsh` 输出按 **UTF-8 → GBK** 兜底解码 ✓（中文 Windows 是 GBK ✓），只取 `标签 : 名字` 的右半边 ✓
  （中英文系统都认 ✓）。

### 👥 ③ 多网络多账号：账号与后缀进方案
- 旧行为：方案只装 host / port / 间隔 / 守卫 ✗ —— **账号不进方案**，所以「宿舍用移动账号、
  教学楼用校园账号」根本切不了 ✗。这是 v2.0.9.0 的**有意设计**（当时求简），
  现在按实际使用需求**有意放开** ✓；
- 现在：`PROFILE_KEYS` 增加 `account` 与 `suffix` ✓ → 走到哪，账号与尾缀一起切 ✓；
- **向后兼容** ✓：老方案里没有这两个键 → 切换时**不会**动它们 ✓
  （`apply_to_config` 只覆盖方案里有的键 ✓），已有用户的方案行为一字不变 ✓；
- 密码仍**绝不进配置** ✗（v2.0.9.0 的隐私口径没有放松 ✓）：改由**可选的** `password.<方案名>.txt`
  承载 ✓ —— 存在就优先用 ✓，保存密码时写进「当前实际生效的那个文件」✓。

### 🔒 ④ 安全冗余（新功能不许把既有防护漏掉）
- **多账号一起脱敏** ✓：诊断包的脱敏原本只替换**顶层**账号 ✗ —— 方案里存的别的账号会
  **原样进包** ✗✗；现在把「顶层 + 每个方案的账号」都收集起来一起打码 ✓，并**长的先替** ✓
  （否则短账号会把长账号截一半 ✗）；
- **诊断包改深拷贝** ✓：原来 `dict(cfg)` 是浅拷贝，改字段会**污染内存里的实时配置** ✗；
- **`password.*.txt` 纳入 `.gitignore`** ✓：不然用户一用上分方案密码，就可能被提交入库 ✗✗；
- 断言全部落在**行为**上 ✓：注入两个不同账号 + 假密码 → 打开生成的诊断包，断言
  「条目里没有任何 password 文件 ✓、两个账号都成了 `2023******` ✓、密码原文不在字节流里 ✓、
  且原配置对象没被改动 ✓」。

### 🧪 验证
- `_smoke_static.py` **324 项检查 / 0 失败** ✓、`_smoke_http.py` **27/27** ✓；
- 真机验证 `/api/wifi`：读出当前 Wi-Fi、保存过的、附近可见的名字（含带特殊字符的 SSID ✓）。

## v2.1.0.0 (feature) — 2026-09-28 · 代号 `Vega`（织女星）· **开 2.1 线**

> **2.0 线（`Sirius` 天狼星）在 v2.0.14.0 收束** —— 这一版起进入 **2.1 线，代号 `Vega`** ✓
> （规则见 docs/VERSIONING.md：代号跟着 `MAJOR.MINOR` 走）。
> 内容上把 P7 组里 Windows 侧的技术债清了一轮，其中一条是**隐私**：
> 登录失败时密码有机会被写进日志 ✗ —— 这条优先修。

### 🔒 ① P7-2（隐私）：登录异常不再泄漏密码
- 登录是 **GET**，`user_password` 就在 URL 的 query 里；旧实现直接
  `_log("登录请求异常: %s", exc)` ✗ —— `HTTPError` / `URLError` 的包装、底层 socket 错误
  都可能把**整条 URL** 带进 `logs\campus_login.log`，进而进诊断包 ✗；
- 现在过 `_safe_error_text()`：优先 `HTTPError.code`、否则「异常类型 + 原因」，
  最后统一由 `_scrub_url()` 把 `http(s)://…` 换成 `<url>`、`password=…` 换成 `***` ✓；
- **行为级断言用最坏情况**：桩掉 `urlopen` 让它抛一个**消息里带完整 URL（含密码）**的 `OSError`
  → 断言「日志与返回文案里既没有密码、也没有 `http://`，但仍然保留 `OSError` 这个有用信息」✓
  （实测输出：`请求失败: OSError: connection failed for <url>` ✓）。

### 🔧 ② P7-4：`next_check_at` 改单写者（界面倒计时不再跳）
- `run_periodic` 睡前写一次、`run_once` 结束又无条件写一次 ✗ → 两个值（interval / 退避）
  在界面上来回跳；
- 现在分工明确：**平时由调度者写**，`run_once` **只在本次触发了退避时**改写
  （那种情况下只有它知道）✓ —— 行为级断言：无退避时 `run_once` 不得改动已有的值 ✓。

### 🔧 ③ P7-1：`os._exit(0)` 的语义写明白
- 升级触发后用 `os._exit(0)` 立刻把进程让给安装器是**故意**的（不走 atexit/finally，
  免得 nssm 的 stop 卡在我们身上 ✗），但顺序要交代清楚：
  **先落盘 → 再显式放升级锁 → 才 `_exit`** ✓（断言：真正的调用前 400 字符里必须有放锁 ✓）。

### 🔧 ④ P7-3：批处理细节
- `install.bat` **不再硬编码 `C:\Python314`** ✗（小版本一升就漂移）→ 先问官方启动器
  `py -3 -c "import sys;print(sys.executable)"`，再退到 `%LOCALAPPDATA%\Programs\Python\Python3*` ✓；
- `uninstall.bat` 的 `choice` 补 `/D N /T 30` ✓：无人值守时不会把卸载挂死，
  默认永远是「保留用户数据」这个安全选项；
- 两个脚本头部写明**已知限制**：它们用了 `EnableDelayedExpansion`，**安装路径不能含 `!`**
  （会被当成变量展开吃掉）—— 本次只记录不重构（全量改写风险大）✓。

### 📝 迁移说明（2.0 → 2.1）
- **不变量全都没动** ✓：NSSM 服务名 / `AppId` / 安装路径 / API 路径与字段 / 配置结构 /
  `config.json` 与 `password.txt` 的格式；
- 代号只在展示层（启动横幅 / Web UI / 安装器标题 / Release 标题）✓，
  **不进文件名、服务名、注册表、API** ✓（VERSIONING §3 第 4 条）；
- 从 2.0 线任意版本升级到 2.1.0.0：配置、密码、方案、`backup\` 目录全部保持 ✓。

### 🧪 自检
- `_smoke_static.py` **298/298** ✓：新增 **10 条**（P7-2 三条含最坏情况行为级 ✓、P7-4 行为级 ✓、
  P7-1 顺序 ✓、P7-3 两条 ✓、代号跟随版本线 ✓）；
  顺带修掉一个**测试自身的坑**：回滚脚本子进程的 stdout 走管道时按控制台代码页（GBK）编码 ✗，
  断言端按 utf-8 解码必然乱码 → 现在给子进程设 `PYTHONIOENCODING=utf-8` ✓
  （**生产无影响**：执行器把探针/回滚脚本的 stdout 重定向到 `nul` ✓）；
- `_smoke_http.py` **27/27** ✓（请求拦截层未动）。

## v2.0.14.0 (feature) — 2026-09-28 · 代号 `Sirius`（天狼星）

> 把 P1 / P3 两条线上最后几个「只在特定场景才咬人」的口子补上 ——
> 三件都不是新功能，而是**已有行为在边界上不对**。

### 🔒 ① 配置导入：连「解压后」的体积一起管（P1-6）
- 旧实现只看上传的 zip 大小（4 MB）✗ —— 一个几十 KB 的 zip 可以解出几十 GB（zip 炸弹）；
  现在**在任何 `read()` 之前**先扫 `zf.infolist()`：单成员 ≤ 4 MB、合计 ≤ 8 MB ✓；
- `manifest.json` 里的 `schema_version` 以前直接 `int()` ✗ —— 传 `"abc"` / `[]` 会抛
  `TypeError/ValueError` → **500**（本该是 400 的「参数不合法」）→ 现在显式判 400 并回中文原因 ✓；
- 导入的异常类型补齐 `ValueError / TypeError / KeyError` ✓ —— zip 里塞怪东西不再 500 ✓。

### 🔧 ② 空账号不再挡住整份配置保存（P1-7）
- 旧校验要求 `account.isdigit()` ✗ —— **新装机账号还没填时，连「自动升级」开关都存不下去**
  （默认配置本身就过不了校验）✗；
- 现在允许留空（非空时仍必须纯数字）✓；协议层配合：账号为空 → **跳过登录**、
  状态页提示「账号未设置」、**不计退避**（属于「还没配置好」，不是网络问题）✓
  —— 行为级断言证明「未发起认证请求」✓。

### 🔧 ③ 周期自检线程遇到异常不再静默死掉（P3-2）
- 旧实现循环体没有兜底 ✗ —— `_load_config()` 抛异常、或 `run_once()` 冒出未捕获异常，
  都会**杀掉这个线程**：此后用户再也不会被自动登录，界面上也没有任何提示（日志里只有一行
  traceback）✗；
- 现在整圈包 `try/except`：记一条带 traceback 的 ERROR + 冷却
  `PERIODIC_ERROR_BACKOFF_SEC`（60 秒）后继续 ✓ —— 线程必须活着 ✓；
- 顺带把 `cfg["auto_check_interval_min"]` 的直接取键换成 `.get(..., 30)` ✓（缺字段不再 KeyError）。

### 🧪 自检
- `_smoke_static.py` **289/289** ✓：新增 **8 条**，其中 **5 条行为级** ——
  - 真发三个坏 zip 给 `/api/config/import`：**zip 炸弹**（3×3 MB，合计 9 MB）→ 413 +
    「解压后总体积过大」✓；单成员 5 MB → 413 +「单个成员解压后过大」✓；
    `schema_version: "abc"` → **400 而不是 500** ✓；
  - 真调 `protocol.run_once()`（空账号 + stub 掉网络层）→ `last_error == "账号未设置"`
    且 **`login` 一次都没被调用** ✓；
  - 真起 `run_periodic` 线程并让它第一圈抛异常 → 线程**继续跑第二圈**、ERROR 里带原因 ✓；
  - `_validate_config` 三态：默认配置（空账号）✓ 过、显式空账号 ✓ 过、`"12ab"` ✗ 拦 ✓。
- `_smoke_http.py` **27/27** ✓（请求拦截层未动）。

### 📝 核对结论（写在案，免得重复劳动）
- 任务总表 **P3-3（配置 / 密码并发写）在 v2.0.6.2 就已解决** ✓：pid 唯一 tmp 名 + 原子
  `os.replace`，并发只会「最后写入者胜」，不会落盘半截 JSON —— 本次核对后确认无需再改 ✓；
- 至此 **P1 组（7 项）与 P3 组（7 项）全部关闭** ✓。

## v2.0.13.0 (feature) — 2026-09-28 · 代号 `Sirius`（天狼星）

> 补三处 Web 层加固（P3-6 / P3-7）。都不是「出过事才修」，而是**迟早会被人试**的三件事：
> 页面能被别处嵌框吗？请求体能不能把内存灌满？服务能不能被跑第二份？

### 🔒 ① 安全响应头（P3-6）
Web UI 是**全内联**页面（无 CDN / 无外部字体 / 无第三方脚本），所以 CSP 可以收得很紧 ✓：
- `Content-Security-Policy`：`default-src 'none'` + `script-src/style-src 'unsafe-inline'`
  （唯一的放宽点，因为页面就是内联的）+ `img-src 'self' data:` + `connect-src 'self'` +
  `base-uri 'none'` + `form-action 'none'` + `frame-ancestors 'none'` ✓；
- `X-Frame-Options: DENY`、`X-Content-Type-Options: nosniff`、`Referrer-Policy: no-referrer`、
  `Permissions-Policy: geolocation=(), camera=(), microphone=()` ✓；
- **HTML 与 JSON / zip 响应统一带**（不搞两套）✓ —— 行为级断言直接起服务读响应头 ✓。

### 🔒 ② 请求体上限（P3-6）
- JSON 端点 1 MB（`MAX_JSON_BODY_BYTES`），超限直接 **413**，不再 `rfile.read(length)` 无条件读进来 ✗；
- **实测踩出来的一个坑**：光回 413 还不够 —— Windows 上**带着未读数据关连接会发 RST**，
  那个 RST 会把刚写出去的 413 响应本身冲掉 ✗（表现成「客户端报连接被重置」）。
  现在拒收前**有界排空**（最多 4 MB）再显式 `Connection: close` ✓，
  响应稳稳送达，连接也是干净关的（有断言：拒收后服务照常可用 ✓）；
- zip 配置导入的 4 MB 上限沿用原有 `CONFIG_IMPORT_MAX_BYTES` ✓。

### 🔒 ③ 运行时单实例锁（P3-7）
- `AppMutex` 只管安装器 GUI，服务自己一直没有锁 ✗ —— 手工再跑一份 `联网_service.py` 时，
  线程与周期自检**会先跑起来**，直到绑 8848 失败才退出（那时可能已经开始检查网络、
  甚至发起登录了）✗；
- 新增命名互斥体 `Local\DrcomAutoLoginService`：拿不到就**什么都不做**、打印一行 ERROR 后
  `return 0`（退出码 0 = nssm 视为成功，不会反复重启 ✓）；
- **对升级 / 重启路径宽容**：安装器刚 `nssm stop`、旧进程正在退出时，最多等
  `SINGLETON_WAIT_SEC = 20` 秒再判定 ✓；拿不到互斥体本身（极罕见）按 fail-open 处理
  —— 宁可多跑一份，也不能让服务起不来 ✓。

### 🧪 自检
- `_smoke_static.py` **281/281** ✓：新增 **12 条**，其中 **9 条行为级** ——
  - 真起一个 `_Handler` 服务读响应头：`/` 的 CSP（`default-src 'none'` /
    `frame-ancestors 'none'` / `base-uri 'none'`）、nosniff / DENY / no-referrer /
    Permissions-Policy、CSP 的放宽项恰好只有内联脚本与样式 ✓；
  - `/api/health` 的 JSON 响应同样带安全头 ✓；
  - **真发一个 1 MB + 100 的请求体**：413 + 中文原因 + `Connection: close` ✓，
    且**拒收之后服务照常可用** ✓（这条正是上面那个 RST 坑的现场）；
  - 单实例锁：名字/常量 ✓、宽容等待 ✓、**同进程第二次调用必须被识破**（True → False）✓、
    以及「排在载配置 / 起线程之前」的顺序断言 ✓。
- `_smoke_http.py` **27/27** ✓（Host / Origin / 自定义头三道校验未动，只是多了响应头与体积上限）。

## v2.0.12.0 (feature) — 2026-09-28 · 代号 `Sirius`（天狼星）

> 前两版都在修「升级」这条链（先能**发现**坏、再能**回去**）。这一版补日常运维的两件小事：
> 日志不再无限长大 ✓；出问题时能一键导出**脱敏**诊断包，不用再截图 + 口述 ✓。

### ✨ 新增：日志自动轮转
- 业务日志 `logs\campus_login.log`：`logging.FileHandler`（无限追加）→
  `RotatingFileHandler`（**5 MB × 3 份**，合计 ≤ 20 MB）✓ ——
  README 里那句「持续追加**不自动轮转**，可随时手动清理」终于可以删掉了 ✓；
- 升级日志 `logs\upgrade.log`：新增轮转（**2 MB × 2 份**）✓ ——
  「查看升级历史」只读尾部，攒到 MB 级毫无意义 ✗；
- **统计不因轮转断档** ✓：`metrics.py` 的 `collect_lines()` 改成按
  「`.3 → .1 → 当前`」由老到新拼接 ✓（以前只认 `.1`）—— 否则轮转一发生，
  「近 7 天在线率 / 掉线次数」就会凭空少一截 ✗（有行为级断言钉住顺序 ✓）。

### ✨ 新增：一键诊断包（脱敏）
- 新增 `GET /api/logs`（逐个体积 + 合计 + 轮转提示）与
  `GET /api/diagnostics`（内存里生成 zip，直接下载）✓；
- 「关于」面板新增「日志与诊断」卡片：占用一目了然、「刷新占用」、
  **「下载诊断包（已脱敏）」** ✓；
- 包内：`README.txt`（写明包里有什么、脱敏了什么）、`summary.json`（版本 / 运行环境 /
  服务状态 / 配置摘要）、`config.json`（账号已打码）、`logs/*`（各日志尾部，每个 ≤ 512 KB）✓；
- **脱敏**（都有断言）：账号 → 「前 4 位 + ******」✓（配置与日志里都替换）；
  MAC → 前 4 位 + `********` ✓；密码 → `***`（正常情况下日志里不该有，这是兜底）✓；
  **`password.txt` 永不入包** ✓；内网 IP 与 Wi-Fi 名保留（排障必需）并在 `README.txt` 里写明 ✓。

### 🧪 自检
- `_smoke_static.py` **269/269** ✓：新增 **13 条**，其中 **7 条行为级** ——
  - 真写 30 行把 upgrade.log 顶过（临时调小的）上限 → `.1` / `.2` 如期出现、
    当前文件重新变小、**`.3` 不存在**（只留 2 份）✓；
  - 造 `x.log` / `.1` / `.3` 三个文件 → `collect_lines()` 顺序必须是 `['L3','L1','L0']` ✓；
  - 真跑一次 `_build_diagnostics_zip()`：断言 zip 组成 ✓、**账号打码**（配置与日志都替换）✓、
    MAC 打码 ✓、**密码明文不在包里且被替换成 `***`** ✓、`has_password` 为真 ✓、
    内网 IP 保留 ✓、README 写清脱敏范围 ✓；
  - `GET /api/logs` 形状（逐个体积 + 合计 + 轮转提示）✓；前端接线（卡片 / 下载链接 / 两个路由）✓；
- 又用**真实 HTTP 链**跑了一遍（临时起一个带 `_Handler` 的小服务，手工挂上生产里 `_attach`
  注入的那几个名字）：`GET /api/logs` 200 ✓、`GET /api/diagnostics` 200 +
  `Content-Type: application/zip` + `Content-Disposition: attachment; filename="drcom-diagnostics-vX-….zip"` ✓，
  解开 zip 后日志里 `账号 → 2023********` / `MAC → E25B********` / `密码 → ***`、
  内网 IP `172.16.80.3` 保留、**密码与真实账号都不在包里**（脚本自检输出 `密码泄漏: False`）✓；
- `_smoke_http.py` **27/27** ✓（请求拦截层未动；两个新端点都是 GET，写保护规则不变）。

## v2.0.11.0 (feature) — 2026-09-28 · 代号 `Sirius`（天狼星）

> v2.0.10.0 的看门狗解决了「**发现**」：升级把服务弄挂了，收尾会探 `/api/health` 并报出来 ✓。
> 这一版补上「**回得去**」：探测两轮都不通过时，执行器**自动**还原升级前的代码；
> Web UI 里也能手动一键回滚 ✓。

### ✨ 新增：整目录备份 + 自动/手动回滚（P6-6 / 路线图 #16）
- **备份从「一个文件」变成「整目录」**：旧实现只复制 `联网_service.py`（v2.0.2 拆成 9 个模块后
  另外 8 个回不去 ✗），而且落在 `%TEMP%`（会被磁盘清理删掉 ✗）。现在升级前把
  `ROLLBACK_MODULES`（= 随包分发的 9 个 `.py`，断言与 `setup.iss` 清单**双向一致** ✓）
  备份到 `{app}\backup\<旧版本>\`，并写 `manifest.json`（清单 + 逐个 sha256 + 时间）✓。
  **备份失败就不升级** —— 宁可这次不升，也不能在「回不去」的状态下换代码 ✓。
- **自动回滚**：执行器在「首次探测 + 重启重试」都不健康之后，再做一轮
  「停服务 → 校验并还原备份 → 起服务 → 再探」✓，结论落进 rc（`rollback=OK|FAIL|SKIP`）
  与 `upgrade.log`（中文，写清还原了哪一版、几个文件）✓。
  回滚后那次探测的 `health=` 会作为**最后一条**覆盖前面的结果 —— 一眼看得出「回滚之后活了没」✓。
- **手动回滚**：新增 `GET /api/rollback`（可用版本列表）与 `POST /api/rollback`
  （`{version?}`，默认最新）✓；Web UI「配置 → 自动升级 → 版本回滚」有下拉 + 一键回滚（带确认框）✓。
  接口与自动回滚**跑的是同一份回滚脚本** ✓ —— 手测到的就是自动会跑的那条路径 ✓。
  成功后服务自动重启（内存里还是新代码，不重启不生效）✓，并清掉「升级尝试记录」，
  免得旧代码的启动钩子误报「上次升级未生效」✓。

### 🔒 回滚的三条铁律（都有断言）
1. **只还原代码**：`config.json` / 密码 / 方案一律不动 ✓
   （备份里那份 `config.json` 只作人工比对，不进回滚清单 ✓）；
2. **fail-closed + all-or-nothing**：清单缺失 / 备份被改坏（sha256 不符）/ `--expect` 版本不符 /
   清单里出现带路径分隔符的文件名 → **全部拒绝**，且**一个文件都不写** ✓；
   校验通过后逐个复制，并再验一遍目标文件 sha256 ✓；
3. **保留策略**：7 天过期清理，但**最新 2 份永远保留** ✓；卸载时 `[UninstallDelete]` 一起清掉 ✓。

### 🔴 顺带修掉：启动钩子会被「换备份方案」整段卡死
旧启动钩子开头是「`%TEMP%` 里没有 `drcom_backup_*.py` 就直接 `return`」——
备份挪到 `{app}\backup\` 之后 `%TEMP%` 里再也不会出现那种文件 ✗，于是
**尝试确认 / 执行器结果 / AppExit 自愈 / 托盘自启会被整段静默跳过** ✗。
现在旧式备份只剩「提示脚本变过」一个用途，其余步骤一律执行 ✓（行为级断言钉住 ✓）。

### 🧪 自检
- `_smoke_static.py` **256/256** ✓：新增 **30 条**，其中 **20 条行为级** ——
  - 把生成的回滚脚本**真跑起来**：正常路径（文件内容逐一相等 + `rollback=OK` + 中文日志）、
    备份被改坏（拒绝 + app 原样未动）、`--expect` 不符、清单缺失、非法文件名
    （并检查 app 目录**外面**没有被写出文件）✓；
  - 接口层：`GET /api/rollback` 形状（不把本机绝对路径抛给前端）、忙时 409、版本串非法 400、
    找不到 404、目标=当前版本 400、默认取最新并**真的还原** ✓；
  - 整目录备份：落盘位置 / 清单 sha256 可校验 / `config.json` 不进回滚清单 / 可选模块缺失不算失败 ✓；
  - 执行器：回滚调用顺序（`retry` → `auto` → `after-rollback`）、缺件落 `rollback=SKIP`、
    收尾删回滚脚本、不外泄凭据 ✓；
  - 启动钩子：**没有旧式备份也照常跑完**（回滚清单 / AppExit / 托盘自启都写进日志）✓；
- 本地另做了**执行器全链路演练**（桩 installer / 桩 sc / 桩 schtasks + 真探针 + 真回滚脚本 +
  一个"服务探测不到"的死端口）：rc 依次落下
  `installer_rc=0 / health=FAIL / health=FAIL / rollback=OK / rollback_version=1.2.3 / health=FAIL / service=RUNNING` ✓，
  `upgrade.log` 留下「版本回滚（auto）：已还原 v1.2.3 的 7 个代码文件到 …（配置与密码未改动）」✓，
  代码**真的换回了旧版** ✓，执行器 / 探针 / 回滚脚本**三个都自删** ✓；
- `_smoke_http.py` **27/27** ✓（请求拦截层未动，本版只**新增**两个端点）。

## v2.0.10.0 (feature) — 2026-09-28 · 代号 `Sirius`（天狼星）

> 上一版最后自己写下的待办：**「升级执行器的看门狗改成探 HTTP 端口」** ✓。这一版做完了 ——
> 判据从「nssm 的 wrapper 活着」换成「`/api/health` 真的答话」✓，
> 并把「服务没起来」从**静默变砖**变成**自动重启重试 + 写明原因的告警** ✓。

### 🔴 修复：升级执行器的 `installer_rc=` 从来没落盘（cmd 的 `0>` 句柄陷阱）
写这一版的行为级验证时顺手挖出来的老坑 ✗ —— 从 v2.0.4.2 起这条一直是坏的：
`echo installer_rc=%ERRORLEVEL%>"%RC%"` 里的**数字紧贴 `>`**，cmd 会把 `0>` 当成
**句柄 0 重定向** ✗ → rc 文件被写成**空文件**、`installer_rc=` 的文本反而跑进了 stdout ✗，
于是启动钩子里那条「installer 非 0 退出码 → WARN」**一直是死代码** ✗
（真机 `upgrade.log` 里也只可能出现 `service=...`，不会出现 `installer_rc=...`）。
改成把重定向写到命令**前面**（`>>"%RC%" echo installer_rc=%ERRORLEVEL%`）✓ ——
行尾不再有数字，这类陷阱从语法上就不存在了 ✓；并补了断言（含一条**真跑 `cmd`** 的行为级断言）✓。

### ✨ 新增：升级收尾改探 HTTP 健康端点（看门狗 B）
- 执行器跑完 installer 后，用**随包分发的内嵌 Python** 探
  `http://127.0.0.1:<ui_port>/api/health` ✓（端口取自 `config.json` 的 `ui_port`，
  非法值/缺项退回 8848 ✓）：
  - 拿到 `{"ok": true}` → 落 `health=OK` ✓ —— **这才是「服务真的活了」的证据** ✓
    （`sc query` 说的只是 wrapper：nssm 配的是 `AppExit=Ignore`，
    里面的 Python 崩了它既不重启也不报错 ✗）；
  - 探不到 → **`sc stop` + `sc start` 重启一次**，再给一个窗口重探 ✓
    （真机上服务崩了没人管，这一步得由执行器来做 ✓）。
- 结论**写两处** ✓：
  - `%TEMP%\drcom_apply_update.rc` 追加 `health=OK|FAIL`（机器读；**多行时以最后一条为准** ——
    「先 FAIL 后 OK」= 重启之后自己活过来了 ✓）；
  - `logs\upgrade.log` 追加一行带时间戳的中文结论（人读）✓ ——
    **服务真起不来时 Web UI 也打不开，那行日志就是唯一的告警面** ✓
    （托盘右键「打开日志目录」即可看到 ✓）。
- 启动钩子把这行结论带回升级收尾记录 ✓：日志里现在一眼能看出
  `升级执行器结果：installer_rc=0 / service=RUNNING / health=OK` ✓。

### 🔒 边界（都写进断言了）
- 探针脚本**自包含**：只用标准库、**不 import 任何项目模块** ✓ ——
  被升级搞坏的正是那些模块，探针必须比被探的服务更「耐活」✓
  （行为级冒烟直接把它跑起来验证 ✓）；
- 探针**禁用系统代理**（`ProxyHandler({})`）✓：否则 IE / 环境变量里配的代理会让
  「连得上代理、连不上 127.0.0.1」被误判成服务没起来 ✗；
- **绝不在启动钩子里等 `health=` 那一行** ✓：探针探的正是本进程正在启动的 HTTP 服务，
  在这里等它就会**互相等成死锁** ✗ —— 所以「人读」那半由探针自己写 ✓（代码里留了注释防回归 ✓）；
- 内嵌 Python / 探针脚本缺失（安装目录被破坏等）→ 执行器落 `health=SKIP` 并
  **退回旧判据**（只看服务状态）✓，不误报失败 ✓；探针脚本由执行器收尾时自删 ✓，
  启动钩子也会清陈旧残留 ✓。

### 🧪 自检
- `_smoke_static.py` **226/226** ✓：新增 **23 条**，其中 **11 条是行为级** ——
  把生成的探针**真的跑起来**：对着一个在跑的假 `/api/health` 服务断言
  「退出码 0 + rc 落 `health=OK` + upgrade.log 有中文结论」✓；
  对着空端口断言「退出码 1 + `health=FAIL` + 中文告警 + 遵守 `--wait` 窗口不无限等」✓；
  再用合成 rc 跑一遍启动钩子的收尾读取（`FAIL` / `先 FAIL 后 OK` / `SKIP` / 没有 health 行）✓；
- 其余断言钉住执行器接线：「带端口调探针」「失败先停+起再探」「缺件落 SKIP」
  「收尾删探针」「重定向前置」「`service=` 格式不变」✓，以及 `ui_port` 归一（含 `bool` / 越界 / 非数字）✓；
- 另在本地做过**执行器全链路演练**（桩 installer / 桩 sc / 桩 schtasks + 真探针 + 一个真在跑的
  `/api/health` 服务）：rc 最终落 `installer_rc=0 / health=OK / service=RUNNING` ✓、
  安装日志归档回 `{app}\logs` ✓、执行器与探针双双自删 ✓（上面那条「重定向前置」的现场依据 ✓）；
- `_smoke_http.py` **27/27** ✓（本版没动请求拦截层与任何 API）。

### 🧪 真机验证（补记：2026-09-28，v2.0.9.1 → v2.0.10.0 实机升级）
本机（装的正是 v2.0.9.1）从 Web UI 点「立即检查更新 → 立即升级」跑了一次真实升级，
`logs\upgrade.log` 关键行（逐字）：

```
[10:31:13] [INFO] 检查完成：发现新版本 2.0.10.0
[10:31:20] [INFO] 检测到新版本 2.0.10.0（当前 2.0.9.1），开始下载
[10:31:23] [INFO] 下载完成：11898227 字节
[10:31:23] [INFO] SHA256 校验通过
[10:31:23] [INFO] 备份到 C:\Windows\TEMP\drcom_backup_20260928_103123.py
[10:31:23] [INFO] 升级透明：AppExit 保持原值 Ignore（不修改注册表）
[10:31:23] [INFO] installer 已启动（方式=schtasks，PID=None，第 1 次尝试）
[10:31:28] [INFO] 升级成功确认：已运行 v2.0.10.0（目标 2.0.10.0，尝试 1 次）
[10:31:30] [INFO] 清理已安装的安装包：DrcomAutoLogin-Setup-v2.0.10.0.exe
[10:32:01] [INFO] 检查完成：已是最新 2.0.10.0
```

- `logs\campus_login.log`：`[10:31:28] Dr.COM 自动登录服务启动（Web UI 配置版 v2.0.10.0 "Sirius"）` ✓
  （启动后 5 秒内即「已在线，无需登录」→ 登录链路照常 ✓）
- `logs\installer-silent.log`：`Installation process succeeded.` + `Need to restart Windows? No` ✓
- `Get-Service DrcomAutoLogin` → **Running / Automatic** ✓；安装目录 `version.py` → `2.0.10.0` ✓
- `logs\service_stderr.log` 本次启动**没有**新 traceback ✓（末尾只剩 schtasks
  `/create /sc once /st 00:00` 的两行 `警告: 因为 /ST 早于当前的时间…` —— 这是**设计如此**：
  该任务只靠 `/run` 立即执行、绝不自行触发；同批的 `成功: 成功创建计划任务 …` 落在
  `service_stdout.log` ✓）

**新看门狗在真机上的证据**（升级完成后，用装好的 2.0.10.0 代码现场生成探针，对**真在跑的服务**探一次）：

```
probe generated: 133 lines
health=OK http=200 ok=true version=2.0.10.0
```

> ⏱ **时序提醒**：这一次升级用的执行器**仍是 v2.0.9.1 那版**（执行器总是由「升级前那份代码」生成），
> 所以本次 `upgrade.log` 里**不会**出现 `health=`（新判据）与 `installer_rc=`（本版修的坑）——
> 二者会在**下一次**升级（2.0.10.0 → 更高版本）自动出现。
> 想在真机上立刻验到**执行器**这一层：用 `_ui_redesign\verify-executor-v2.0.10.0.ps1 -Run`
> （需管理员；走生产同一路径静默重装同版本，期望 rc = `installer_rc=0 / health=OK / service=RUNNING`）。

## v2.0.9.1 (hotfix) — 2026-09-28 · 代号 `Sirius`（天狼星）

> **v2.0.9.0 的用户如果 Web UI 打不开、托盘说「服务未响应」**：重新运行 v2.0.9.1 安装包即可恢复
> （配置、密码、方案都不动）。v2.0.9.1 之后的版本不会再犯这个错（已加静态守卫 ✓）。

### 🔴 紧急修复：函数内 import 遮蔽模块级名 → 服务启动即崩
v2.0.9.0 的真机升级把服务弄挂了 ✗，`logs/campus_login.log` 里一目了然：

```
[09:48:00] Dr.COM 自动登录服务启动（Web UI 配置版 v2.0.9.0 "Sirius"）
[09:48:00] [ERROR] main 未捕获异常: cannot access local variable '_protocol_mod'
  File "...\联网_service.py", line 651, in main
    _protocol_mod._attach(
UnboundLocalError: cannot access local variable '_protocol_mod'
```

**根因**：为了让协议层拿到「按 SSID 自动切方案」的回调 ✓，我在 `main()` 里写了一句
`import protocol as _protocol_mod` ✗ —— 而 **Python 里函数内任何 `import` 都会让该名字在
整个函数作用域内变成局部变量** ✗，于是同一函数里**更早**的那行
`_protocol_mod._attach(...)`（v2.0.2 起就有的老代码 ✓）变成"未赋值先使用" ✗。

**修法**：删掉那句 import ✓（`_protocol_mod` 在模块顶部已经导入过 ✓，直接用即可 ✓）。
另外在代码里留了 ⚠️ 注释，防止下次又有人"顺手补一句 import" ✗。

### 🛡 新增守卫（这类错静态检查能拦，就该拦）
`_smoke_static.py` 新增两条：
- **服务里不允许出现「函数内 import 模块别名」**（`^\s+import \w+ as _\w+`）✗ ——
  这条规则**正好命中本次事故** ✓；
- 自动切换回调必须挂在**模块级** `_protocol_mod` 上（不重复 import）✓。

### 🪞 顺带承认一个检测盲区（下一步要补）
两次事故（v2.0.8.0 回滚、v2.0.9.0 启动崩）之所以"升完才发现"，是因为自动升级的**收尾判定太弱** ✗：
它只看 `sc query` 的 **服务状态**（那是 nssm 的 wrapper ✓），而 wrapper 活着 ≠ 里面的 Python 进程活着 ✗
（nssm 配的是 `AppExit=Ignore`，app 死了它也不重启也不报错 ✗）。
**下一步（v2.0.10.x）**：升级执行器的看门狗改成**探 HTTP 端口**（`http://127.0.0.1:<ui_port>/api/health` ✓）——
那才是"服务真的活了"的证据 ✓，也才能让这类事故变成"自动重试 / 明确告警"而不是"静默变砖" ✗。

### 🧪 自检
`compileall` ✓ · `_smoke_static.py` **203/203** ✓ · `_smoke_http.py` **27/27** ✓ ·
ISCC `packaging/setup.iss` **Verification successful** ✓。

## v2.0.9.0 (feature) — 2026-09-28 · 代号 `Sirius`（天狼星）

> 笔记本的日常：教室、宿舍、家里三处跑，而**只有校园网里才该尝试登录** ——
> 可"现在在哪"这件事以前得手动去改守卫配置 ✗（或者干脆关掉守卫、让它到处空跑 ✗）。

### ✨ 新增（B5）：配置方案（一键切换 + 可按 Wi-Fi 名自动切）
- **方案 = 位置相关字段的快照**：认证网关 / 检查间隔 / 网络位置守卫（开关 + Wi-Fi 白名单 +
  网段白名单）。**账号、密码、升级设置不进方案** ✓（密码永远只在 `password.txt` ✓）。
- 配置页新增「配置方案」卡片：选中 → **应用** / **删除**；填名字 → **用当前配置保存**
  （最自然的用法：把当前调好的配置存成「教室」✓）；还能填「自动匹配的 Wi-Fi 名」✓。
- **自动方案**：给方案填了 Wi-Fi 名、并打开「按 Wi-Fi 名自动切换」开关 ✓ →
  每次检查发现当前 Wi-Fi 命中某个自动方案就自动切过去 ✓（日志留痕 ✓）。
  总开关**默认关** ✓ —— 免得"我手动选的方案被系统改掉" ✗。
- 接口：`GET /api/profiles`、`POST /api/profiles/save|activate|delete|auto` ✓
  （**新增**端点，老接口与老配置都不动 ✓）。

### 🔒 安全与边界（都写成断言了）
- 方案只允许 `PROFILE_KEYS` 这几个键 ✓ —— 想塞 `account` / 密码之类的直接报错 ✗；
- 切换是**先全量校验、再原子写盘** ✓：拿合并结果跑一遍 `_validate_config` ✓，
  不通过就整体拒绝、原配置一动不动 ✓；
- 方案名 ≤24 字符且不含 `\/:*?"<>|` ✓，最多 12 个方案 ✓，匹配名自动去重限量 ✓。

### 🧪 自检
- `_smoke_http.py` **27/27**：新增 9 条**端到端**（临时 config 真跑 save → 列表 → activate →
  auto → delete，断言"账号不动""删当前方案只清标记""坏名字 400"…✓）；
- `_smoke_static.py` **201/201**：新增 14 条（5 条接线 + 9 条纯逻辑：快照只含位置字段 /
  未知字段被拒 / 应用不改原对象 / 校验不过整体拒绝 / 按 SSID 挑方案大小写不敏感…✓）；
- 其中一条专门钉**顺序**：自动切换必须排在**守卫判定之前** ✓
  （否则本次检查仍按旧方案的白名单走 ✗）。

### 其它
- `protocol.py` 只认一个回调（`_set_auto_profile`）✓，不 import `profiles` ✓ —— 分层不变 ✓；
- 配置方案随 `config.json` 一起被导出 / 导入 ✓。

## v2.0.8.1 (hotfix) — 2026-09-28 · 代号 `Sirius`（天狼星）

> **如果你是 v2.0.8.0 的用户且 Web UI（`http://127.0.0.1:8848`）打不开、托盘提示「服务未响应」**：
> 直接**重新运行 v2.0.8.1 安装包**即可恢复 —— 它会停服务、补齐文件、再启动服务，配置与密码都不动。

### 🔴 紧急修复：安装器中途回滚 → 安装变「一半新一半旧」
v2.0.8.0 装到一半就中止并回滚了 ✗，`logs/installer-silent.log` 原文：

```
09:25:48.922  DeleteFile: The existing file appears to be in use (5). Retrying.
09:25:52.969  D:\...\python\libcrypto-3.dll  拒绝访问 → User canceled the installation process.
09:25:52.969  Rolling back changes.
09:25:52.971  Deleting file: D:\...\metrics.py        ← 本次新加的模块被回滚删掉
```

`logs/service_stderr.log`：`ModuleNotFoundError: No module named 'metrics'` → 服务主进程秒退，
而 nssm 配的是 `AppExit=Ignore`（不自动重启 ✗）→ **Web UI 端口整个消失** ✗。

**根因链**：
1. 托盘进程由 `{app}\python\pythonw.exe` 启动，它 `import urllib.request → ssl`，
   因此**锁住**了 `{app}\python\libcrypto-3.dll`；
2. 安装器要替换这个 DLL ✗ → 被占用 → 重试 5 秒仍然失败；
3. 静默安装（`/VERYSILENT`）遇到这种冲突默认 **Abort** ✗ → **回滚**；
4. 回滚只删「本次新装的文件」→ 新增的 `metrics.py` 被删 ✗，
   而 `联网_service.py` / `version.py` 已经换成新版 ✗ → 半新半旧 ✗；
5. 新服务在 **import 期**就崩 ✗ → 端口消失 ✗。

**两条腿修掉**：

- **装前请走托盘** ✓：新增 `packaging/stop-tray.ps1`，由 `PrepareToInstall` 在
  **写任何文件之前**调用（`ExtractTemporaryFile` 取脚本 → PowerShell 执行 ✓）。
  脚本只杀「命令行里同时含 `tray.py` 与 `{app}`」的 `pythonw.exe` ✓，**绝不按进程名一刀切** ✓
  （升级期间托盘图标会消失十几秒，随后由安装器重新拉起 ✓）。
- **服务侧可选模块降级** ✓：`import metrics` 包进 `try/except ImportError` ✓ ——
  缺文件时只记一行 WARNING、面板显示空白，**登录与 Web UI 照常工作** ✓✓。

### 🛡 新增守卫（这一类问题以后靠 CI 拦）
- **打包完整性** ✓：`_smoke_static.py` 把 `联网_service.py` 里 `import` 的本地模块与
  `setup.iss` 的 `Source: "..\X.py"` 清单**逐一比对**，漏一个就判失败 ✓
  （本次的 bug 恰好就是这个 ✓）；
- 装前请走托盘的接线（`dontcopy` + `ExtractTemporaryFile` + `PrepareToInstall` + 脚本过滤条件）✓。

### 🧪 自检
`compileall` ✓ · `_smoke_static.py` **187/187** ✓ · `_smoke_http.py` **18/18** ✓ ·
`ISCC packaging/setup.iss` **Verification successful** ✓（新增 Pascal 代码编译通过 ✓）。

## v2.0.8.0 (feature) — 2026-09-28 · 代号 `Sirius`（天狼星）

> 「最近网络到底稳不稳？」以前只能自己翻日志。这一版把它做成一块面板 ——
> 而且**不新增任何状态文件**：数据全部从已有的 `logs/campus_login.log` 现算。

### ✨ 新增（B4）：连接质量面板
状态页新增 4 个指标 + 一张近 7 天柱状图（纯 CSS，不引入图表库）：

| 指标 | 口径 |
| --- | --- |
| **在线率** | `(已在线 + 重登成功) / 有效周期`；**守卫跳过的周期不计入分母**（不在校园网不算不健康） |
| **掉线重登** | 近 7 天「登录成功」的次数 —— 每次成功都意味着此前掉过线 |
| **平均恢复耗时** | 重登周期「开始检查 → 登录成功」的均值（即**登录本身**要多久） |
| **当前延迟** | 现在到校园网关 `host:80` 的 **TCP 握手**耗时（不用 ICMP —— 校园网常禁 ping） |

数据来源与口径：

- 每个检查周期在日志里都有固定走向：`开始检查 (reason=…)` → `已在线，无需登录` /
  `登录成功: …` / `登录失败: …` / `等待 Ns 后 … 仍不可达` / 守卫跳过 → 解析成周期再统计；
- `GET /api/metrics?days=7`（1–30，默认 7）；只读日志**尾部**（≤4MB），
  日志涨到几百 MB 也不会把接口拖住；
- 新增 `metrics.py`：解析与统计**全是纯函数**，磁盘 / 网络只在两个薄壳里
  （读日志、量延迟），由 `联网_service.py` 注入；
- **优雅降级**：模块没注入 / 日志被删 / 统计抛异常 → 只回一份空指标 + 原因，
  绝不把状态页打成 500；
- `protocol.py` 的「网络已可达」补上耗时（`耗时 0.42s`），面板才能算「平均可达耗时」；
  **老日志没有这个字段也照常解析**（字段留 `null`，界面显示「可达耗时从本版起记录」）。

### 🧪 自检
- `_smoke_http.py` **18/18**：新增 9 条**端到端**断言 —— 合成一份最小日志后，
  直接断言接口算出来的数字：`checks/online/relogin/fail = 3/1/1/1`、
  `uptime_pct = 66.7`、`avg_recover_ms = 2000`、`avg_reach_ms = 250`、7 天序列、
  坏参数回退、日志缺失、模块未注入（全程离线 ✓）。
- `_smoke_static.py` **183/183**：新增 10 条（5 条接线 + 5 条行为级：三种走向、
  窗口过滤、老格式容忍、空输入）。
- 真机（本机 9 天日志）实算：**806 次检查 / 795 次已在线 / 10 次掉线重登 /
  1 次不可达 / 在线率 99.9% / 平均恢复 1.9s / 平均重试 1.01 次 / 当前延迟 27ms**。

### 🐞 顺手修掉两个「坏输入就崩」（都是真跑测试时才暴露的）
1. `metrics._day_of()`：Windows 上 `time.localtime()` 遇到越界时间戳会抛 `OSError`
   → 现在容错返回空串（少画一根柱子，好过整页 500）；
2. `metrics.summarize(days=…)`：`?days=abc` 直接 `int()` 抛 `ValueError`
   → 现在回退默认值并夹到 `[1, 30]`。

## v2.0.7.1 (fix) — 2026-09-28 · 代号 `Sirius`（天狼星）

> v2.0.7.0 的真机验证里抓到的：**升级完之后，托盘还在跑内存里的旧代码** ✗。
> 也就是说「唤醒 / 换网重连」这类新功能要等到用户下次注销 / 重启才生效 ——
> 明明安装器又拉了一次托盘，为什么没用？

### 🔧 修复：升级后托盘自己换上新代码
根因是**单实例互斥体**：安装器升级时确实会再拉一次托盘 ✓，但老实例还握着
`Local\DrcomAutoLoginTray` ✗ → 新实例起来发现"已经有一个在跑"，立刻自己退了 ✗。
于是「文件已换、代码没换」，而且**完全静默**（图标在、通知在、就是旧版本）。

修法：让托盘盯住自己的脚本 —— 每 10 秒轮询时顺手比一次 `tray.py` 的
**(mtime, size) 指纹**（纯函数 `code_signature()`，读不到就返回 `None`），一变就：

1. 先记下新指纹 —— 万一这次没起来，也不会每 10 秒刷一遍日志；
2. **先 `CloseHandle` 放手单实例互斥体**（不放手新实例必然秒退 ✗ —— 这正是问题的根）；
3. `subprocess.Popen(..., creationflags=DETACHED_PROCESS, stdin/out/err=DEVNULL)`
   起一个新实例；
4. 自己 `DestroyWindow` 退出（撤图标 → 消息循环结束）。

失败即退化：起不来就记一行日志、把互斥体拿回来、继续用旧代码跑（下次升级再试）✓。

### 🧪 自检
`_smoke_static.py` 新增 7 条：3 条 `code_signature()` 行为级（读得到 mtime+size ✓ /
文件不在返回 `None` 不误判 ✓ / mtime 一变指纹就变 ✓）+ 4 条接线（轮询里检查并重启 ✓ /
重启前放手互斥体 ✓ / 独立进程且不继承控制台 ✓ / 失败把互斥体拿回来 ✓）。

本地端到端实测（临时目录跑真进程，改 mtime 模拟升级替换文件）：

```
测试托盘 PID(旧) = 46880
（改 tray.py 的 mtime，等一个轮询周期）
测试托盘 PID(新) = 54540            ← 换成新进程了
[09:07:23] 检测到 tray.py 已被升级 → 换上新代码重启托盘
[09:07:23] 托盘已启动（每 10s 轮询 http://127.0.0.1:8848）
```

## v2.0.7.0 (feature) — 2026-09-28 · 代号 `Sirius`（天狼星）

> 以前的「回到网络」体验：合盖睡一觉、插上网线、从教室 Wi-Fi 切回宿舍 ——
> 服务下一次检查可能要等**一整个检查周期**（默认 30 分钟）才把登录补上 ✗。
> 而托盘一直醒着（它是用户会话里的 GUI 程序）✓。

### ✨ 新增（B3）：唤醒 / 换网 → 立刻重连
事件源放在 **`tray.py`**（服务跑在 session 0，既没有窗口，也不该为这种事加线程）：

| 事件 | 来源 | 触发时机 |
| --- | --- | --- |
| 睡眠唤醒 | `WM_POWERBROADCAST`（`APMRESUMESUSPEND` / `AUTOMATIC` / `CRITICAL`） | **延后 4 秒**（`WAKE_SETTLE_SEC`）—— 刚醒时网卡 / 无线还没连上 |
| 网络变化 | `NotifyAddrChange`（iphlpapi，后台线程异步等） | 立刻（插网线 / 换 Wi-Fi / DHCP 换地址 / 唤醒后重新拿到地址） |

事件一到就 `POST /api/login` —— 服务侧自己判断「该不该登、能不能登」（网络位置守卫照样生效）。

- **去抖**：`RECONNECT_MIN_GAP_SEC = 5`（纯函数 `should_reconnect()`）。唤醒时「电源广播 +
  无线重连 + DHCP 续租」会连着来，不去抖会连打三四个登录请求。
- **不占消息循环**：`NotifyAddrChange` 在**后台线程**里等，到了才 `PostMessage` 叫醒主循环
  （`WM_NETCHANGE`）；唤醒走一次性定时器（`TIMER_WAKE`）延后 —— 绝不在 `WndProc` 里发请求。
- **失败即退化**：事件句柄创建失败 / API 返回异常码 / 线程抛异常 → 只记一行日志并结束线程，
  行为退回 `v2.0.6.x` 的 10 秒轮询，托盘主体不受影响。
- **可实测**：`tray.py --test-event wake|net` 真投递那条消息、走真实处理路径
  （该入口**故意**绕开单实例互斥体 —— 真实托盘通常正在跑）。

### 🧪 自检
`_smoke_static.py` 新增 9 条（3 条纯函数行为级 + 6 条接线）。其中一条正是本次**真跑才抓到的坑**：
`ctypes.wintypes` **没有** `OVERLAPPED` —— 直接用会 `AttributeError`，而它发生在
`_declare_win32()` 里 → **托盘启动即崩** ✗。现在自带 `class OVERLAPPED(ctypes.Structure)`，
并加断言禁止 `wintypes.OVERLAPPED` 写法。

真机实跑（`--test-event`，日志到秒）：

```
[08:58:44] 事件：网络地址变化 → 立即重连：已触发一次登录检查
[08:59:00] 事件：从睡眠唤醒 → 4 秒后触发重连
[08:59:04] 事件：从睡眠唤醒 → 立即重连：已触发一次登录检查
```

### 其它
- 定时器改成具名 id（`TIMER_POLL` / `TIMER_WAKE`），不再是裸 `1`。
- 接口、配置结构、服务名、`AppId` 全未动（PATCH +1），老配置与升级路径不受影响。

## v2.0.6.3 (fix) — 2026-09-28 · 代号 `Sirius`（天狼星）

> 上一版做真机验证时自己踩到的坑：先点「立即检查更新」、紧接着点「立即升级」→
> 界面照常弹出「升级已启动」，但 `upgrade.log` 里只有一行
> 「检查完成：发现新版本 2.0.6.2」，**升级根本没开始**。

### 🔧 修复：升级 / 检查接口不再「假成功」
根因是**接口先回车、后判断**：`POST /api/update/check|install` 都是
「无条件开一个后台线程 + 立刻回 `{"ok": true, "已提交…"}`」。而后台线程里
`_do_update_now()` / `_do_check_now()` 的第一步是抢升级锁（`_acquire_update_lock`），
抢不到就直接 `return {"ok": False, "error": "升级正在进行中"}` ——
**这个返回值没有任何人看**，因为 HTTP 响应早就发出去了。于是锁被占时：
接口报「已提交」、UI 弹「升级已启动」，实际什么都没发生。

修法：两个入口**先探锁，再回车**。

- `auto_update.py` 新增 `is_update_busy()` / `update_busy_message()`：只读、不阻塞、不改状态；
  **只认升级锁本身**（任务全程持有它），不认 `update_state` —— 状态可能是上一轮异常留下的
  残值（锁早已由 `finally` 释放），拿状态判「忙」会把接口永久锁死。
- `web_api.py` 两个入口拿到「忙」就回 **409** + 真实原因（复用当前进度文案，例如
  「任务进行中（检查 GitHub 最新版本...），请稍候再试」），并且**不再白启后台线程**；
  空闲时才维持原来的「200 + 已提交…」异步路径。
- 前端无需改动：`postUpdateJson` 本来就会解析 409 的响应体，`data.ok === false` 时
  走已有的错误分支，把真正的原因弹出来。

### 🧪 自检
`_smoke_static.py` 新增 11 条断言（6 条 `auto_update` 行为级 + 5 条 `web_api` 行为级，
用替身模块驱动，全程不联网）：空闲 / 忙 / 状态残值三种判定、忙时两个入口都回 409
且不动后台线程、空闲时仍回 200 并真的开跑。

## v2.0.6.2 (fix) — 2026-09-27 · 代号 `Sirius`（天狼星）

> 真机升级验证时抓到：从 **2.0.4.4 自动升级到 2.0.6.1** 后，托盘文件装上了，但
> `HKLM\...\Run` 里的启动项**没有落地** —— 也就是说：手动装的人有托盘，**自动升级上来的人没有**。

### 🔧 修复：托盘自启项改由服务启动时对齐
根因是「**新任务没法靠旧版本传**」：自动升级的执行器是**上一个版本自己的** `auto_update.py`
（v2.0.4.4 只会传 `/TASKS=desktopicon,startservice`），Inno 于是把 v2.0.6.0 新加的 `trayicon`
当成「未选中」→ `Tasks: trayicon` 的注册表项被直接跳过 ✗。（和 v2.0.4.2 时 `desktopicon`
被摘掉是同一个坑，只是方向反了。）

修法两条腿 ——
1. **安装器**在 `ssPostInstall` 把「是否随开机启动托盘」写进
   `HKLM\SOFTWARE\DrcomAutoLogin\TrayAutostart`（按 `WizardIsTaskSelected('trayicon')`，
   静默安装一样有效；卸载时整键清掉）；
2. **服务**每次启动读这个开关，把 `HKLM\...\Run\DrcomAutoLoginTray` 对齐：
   缺了建、路径不对修、开关关闭删、托盘文件不存在清 —— 于是**任何升级路径都能自愈**
   （包括从很老的版本升上来、以及这台机器上已经出现的那种状态）。

判定逻辑抽成纯函数 `tray_autostart_action(want, script_exists, run_value, expected)`，
create / keep / delete 三条走向都有单测；`_ensure_tray_autostart_sane(dry_run=True)`
可以只看结论不碰注册表（排障用）。

### 🧪 测试
- 冒烟新增 9 条（6 条纯函数行为 + dry-run + 安装器开关 + 启动钩子接线），合计 **150/150**。
- 真机：`_ensure_tray_autostart_sane(dry_run=True)`（BASE_DIR = 安装目录）判 `action=create`、
  `want=True`、`current=None` —— 与实测的「启动项确实没落地」完全一致。

## v2.0.6.1 (fix) — 2026-09-27 · 代号 `Sirius`（天狼星）

> 修 v2.0.6.0 里一个**只有真机升级才会暴露**的漏洞：托盘装上了，但真实用户登录时不会自启。

### 🔧 修复
- `fix(installer)`: **托盘的登录启动项从 `HKCU` 改挂 `HKLM`**。
  原因：自动升级的执行器是 `schtasks /create /ru SYSTEM`（v2.0.4.2 为了绕开 nssm 的 Job Object
  连坐才这么设计的），安装器那时以 SYSTEM 身份运行 —— **`HKCU` 指的是 SYSTEM 的配置单元
  （`systemprofile`）**，写进去等于石沉大海，真实用户登录时托盘根本不会启动 ✗。
  改挂 `HKLM` 后对每个登录用户都生效，谁装的、以什么身份装的都不影响；
  多用户同时登录也不会起两个 —— `tray.py` 用 `Local\DrcomAutoLoginTray` 互斥体
  （`Local\` = 每个登录会话各一个）保证一个会话只有一个托盘。
- `fix(tray)`: **卸载后不再留孤儿图标** —— 每轮轮询检查安装目录里自己的 `tray.py` 还在不在，
  连续两次（≈20 秒）都找不到就撤掉图标自行退出。之所以要「连续两次」：升级时安装器会替换这个
  文件，撞上被删的那一瞬间就退出反而糟糕。

### 🧪 测试
- 冒烟新增 2 条：`[Registry]` 段必须是 `Root: HKLM`（且段内不得出现 `Root: HKCU`）、
  托盘自救逻辑在位。合计 **141/141**。

## v2.0.6.0 (feat) — 2026-09-27 · 代号 `Sirius`（天狼星）

> B2：**托盘小程序 + 断线通知**。新组件，向后兼容（`PATCH` +1）。

### ✨ 新增
- `feat(tray)`: 新增 `tray.py` —— **登录会话里的托盘小程序**（安装器默认勾选「开机自动启动托盘」）。
  为什么不能由服务直接弹通知：服务是 LocalSystem、跑在 **session 0**，与用户桌面会话隔离，
  `Shell_NotifyIcon` / 气泡从服务里调出去等于扔进黑洞。所以必须由一个随登录启动的**用户进程**来做。
- 行为：每 10 秒轮询本机 `http://127.0.0.1:<ui_port>/api/status`（端口从 `config.json` 读，
  改过端口也能连上），状态迁移时弹气泡：
  | 迁移 | 通知 |
  | --- | --- |
  | 首次轮询 | **不弹**（开机时服务可能还在启动，别吓人）|
  | 在线 → 掉线 | ⚠️「已掉线，服务正在尝试重新登录…」|
  | 掉线 → 在线 | ✅「已恢复登录」|
  | 连续 3 次（≈30s）拿不到服务 | ⚠️「服务未响应」（偶发抖动不弹）|
- 右键菜单：**打开配置页** / **立即登录**（`POST /api/login`，带 `X-Requested-With: DrcomUI`）/
  **打开日志目录** / **退出托盘**；双击图标 = 打开配置页；鼠标悬停显示当前状态（含 Wi-Fi 名）。
- 单实例：`CreateMutexW`（`Local\DrcomAutoLoginTray`）—— 句柄随进程退出由内核释放，
  被任务管理器强杀也不会留残留锁。
- 日志：`%LOCALAPPDATA%\DrcomAutoLogin\tray.log`（托盘是非管理员进程，写不了 Program Files）。
  超过 1 MB 自动轮转一份 `.1`。

### 🔧 实现（只用标准库，无第三方依赖）
- `ctypes` 直调 Win32：`RegisterClassExW` + 隐藏窗口 + `Shell_NotifyIconW(NIM_ADD/MODIFY/DELETE)` +
  `TrackPopupMenu(TPM_RETURNCMD)` + `SetTimer` 轮询。**所有句柄（HWND/HICON/HMENU/HMODULE）都显式
  声明 `argtypes`/`restype`** —— 64 位下不声明就会按 C int 传，句柄被截断后托盘静默消失
  （`--self-test` 第一版就撞上 `OverflowError`，已修）。
- 可测性：`classify()` / `status_text()` / `decide_events()` 都是**纯函数**，通知规则全部单测覆盖；
  另有 `--check`（单次判定，CI / 排障）与 `--self-test`（真加一次图标 + 弹一次气泡，退出码即结论）。
- `setup.iss`：新增 `[Tasks] trayicon`、`[Files] tray.py`、`[Registry]`（HKCU 的 Run 项，
  `uninsdeletevalue` + `Tasks: trayicon`）、`[Run]`（装完勾选即可立刻起，`skipifsilent` 保证
  静默升级不会在这里起进程）。
- `auto_update.py`：两处 `/TASKS=` 都补上 `trayicon` —— 否则升级会把登录启动项当成「未选中」摘掉
  （和 v2.0.4.2 补 `desktopicon` 同一个坑）。

### ⚠️ 已知取舍
- 自动升级后，**已经在跑的旧托盘**会继续用旧代码跑到下次注销/重启（它轮询的是同一个 HTTP 接口，
  功能不受影响）；新版本的文件已经就位，下次登录自动用新的。之所以不做「检测到升级就自重启」，
  是因为重启与互斥体释放之间有竞态，做不好会变成**托盘静默消失**，比多跑一会儿旧代码糟得多。

### 🧪 测试
- 冒烟新增 17 条：8 条接线 / 依赖检查 + 9 条**行为级**通知规则（首轮不弹、掉线、恢复、抖动抑制、去重、四态归类）。
- 真机：`python tray.py --check` 连上本机服务 → 判定 `ok（已登录 ✓）`；
  `python tray.py --self-test` → 退出码 0（`NIM_ADD`/`NIM_DELETE` 均被通知区接受）。

## v2.0.5.0 (feat) — 2026-09-27 · 代号 `Sirius`（天狼星）

> B1：**网络位置守卫** —— 只在校园网里才干活。接口向后兼容（`PATCH` +1，配置**新增**字段）。

### ✨ 新增
- `feat(guard)`: **Wi-Fi 名（SSID）+ 网段（CIDR）白名单**。开启后（`network_guard_enabled: true`），
  只有「当前 Wi-Fi 名命中 `guard_allowed_ssids`」**或**「本机 IP 落在 `guard_allowed_subnets`」时才
  执行登录检查；其余情况直接跳过并写一行日志，**且不计入失败、不触发退避**。
  典型收益：笔记本带回家 / 连手机热点 / 挂 VPN 时不再空跑认证，日志不再刷「校园网不可达」。
- 配置页（「自动化」卡片）新增开关 + 两个输入框（`cfg-guard-enabled` / `cfg-guard-ssids` /
  `cfg-guard-subnets`）；状态页「网络可达性」副标题会显示当前 Wi-Fi 名，被守卫拦下时补一句
  「不在校园网」。
- 状态 API 增加 `current_ssid` / `guard_allowed` 两个字段（老客户端忽略即可，向后兼容）。

### 🛡️ 判定原则（写在代码注释里，也是测试用例）
1. **默认关闭** —— 不开启则行为与 v2.0.4.x 完全一致；
2. **fail-open** —— 两个白名单都留空、或压根读不到 Wi-Fi 名与 IP（有线 / 无 WLAN 网卡）→ **放行**；
   对一个"自动登录"工具来说，宁可多试一次，也不能因为读不到 Wi-Fi 名就静默不干活；
3. 无线走 `netsh wlan show interfaces`（中文 Windows 的 GBK 输出也能解析，并排除 `BSSID` 行）；
   网段匹配用标准库 `ipaddress`，校验期就会拦下非法 CIDR。

### 🔧 实现
- `protocol.py`：新增 `get_current_ssid()` / `get_local_ips()` / `guard_allows()`（**纯函数**，便于单测）+ `run_once` 里第 1.5 步的守卫 hook。
- `联网_service.py`：`DEFAULT_CONFIG` 增 3 个字段；`_validate_config` 增类型 / 长度 / CIDR 合法性校验；`STATE` 增 `current_ssid` / `guard_allowed`。
- `web_api.py`：配置页表单 + 回填 / 收集 + 状态副标题（`api_get_config` 按 `DEFAULT_CONFIG` 整体返回，新字段自动生效）。

### 🧪 测试
- 冒烟新增 15 条：8 条**行为级**守卫判定（命中 / 不命中 / 空配置 / fail-open / 中文逗号 / 有线）+ 3 条配置校验 + 4 条接线检查。

## v2.0.4.5 (fix) — 2026-09-27 · 代号 `Sirius`（天狼星）

> 技术债收口（C 组）：三处"不致命但迟早咬人"的小问题，外加把 PR 自动检查闸门装上。
> 接口、配置结构、服务名未动（`SERIAL` +1）。

### 🔧 修复
- `fix(protocol)`: **`run_once` 的"忙判定"是死逻辑** —— 原代码是 `with _RUN_LOCK:` 之后才判
  `_STATE["login_in_progress"]`，而 `_RUN_LOCK` 本身已经把并发串行化了，那个判断**永远为假**；
  于是连点「立即登录」会排队执行 N 次完整检查（每次都是等网络 + 查在线 + 登录）。
  现在改成**非阻塞抢锁**（`_RUN_LOCK.acquire(blocking=False)`）：抢不到就立即返回并记一行日志，
  真正的"忙"以锁为准；手工抢到的锁用 `try/finally` 保证任何分支（含中途 return）都会释放。
- `fix(联网_service)`: **`config.json` / `password.txt` 的原子写改用唯一 tmp 名** —— 原先固定
  `config.json.tmp` / `password.txt.tmp`，两个写者（服务 + 手动跑的实例，或两个并发 POST）会往
  同一个文件里交错写，极端情况下会落盘半截 JSON。现在 tmp 名带上 pid，并发只会"最后写入者胜"。
  （`web_api` 配置导入里写 `password.txt` 的那处同样处理。）
- `fix(installer)`: `IsTaskSelected` → `WizardIsTaskSelected`（ISCC 编译时一直提示的弃用项，Inno 6 新名字）。

### 🧪 测试 / 交付
- 冒烟新增 8 条：6 条静态 + 2 条**行为级**（同一线程里非阻塞抢锁：第一次 True、第二次立即 False
  —— "连点不再排队"靠的就是这条语义）。
- **新增 PR 检查闸门**（PR #12）：`.github/workflows/pr-checks.yml` 在 PR 上跑 `compileall` +
  静态冒烟 + HTTP 冒烟，**不发布任何东西**（发布链路仍只由 `push → main` 的
  `build-installer.yml` 负责）；顺带修掉 CI 上 cp1252 控制台让中文断言名崩掉的问题
  （job 级 `PYTHONIOENCODING=utf-8` + 两个脚本的 `reconfigure(errors="backslashreplace")` 兜底）。

## v2.0.4.4 (fix) — 2026-09-27 · 代号 `Sirius`（天狼星）

> 安装向导外观收口：把 `_ui_redesign/flashlink-mock.iss` 上真机逐页验证过的多尺寸品牌图接进真包。
> 只动 `setup.iss` 的向导段与打包资源，接口 / 配置 / 服务名未动（`SERIAL` +1）。

### ✨ 安装向导
- `fix(installer)`: **向导图改成多尺寸 PNG** —— `WizardImageFile` 列 5 档左侧大图
  （202×386 → 430×824），并新增 `WizardSmallImageFile` 列 5 档右上角小图（58×58 → 124×124），
  Inno 6 会按当前 DPI 自动挑最合适的一张。此前只有一张 `wizard.bmp`，高 DPI 下是放大插值的，
  而且那张图里还印着过期的 `v2.0.0`。
- `fix(installer)`: **暗色向导 + 放大的整体尺寸** —— `WizardStyle=modern dark includetitlebar hidebevels`、
  `WizardSizePercent=110`（与 mock 上验证过的参数一致）。
- `fix(installer)`: **补回欢迎页** —— `DisableWelcomePage=no`（Inno 6 默认 `yes`，平时看不到那一页），
  并把 `[Messages]` 的欢迎 / 完成文案与 mock 对齐。
- `chore(installer)`: 删掉已被取代的单张 `branding\wizard.bmp`（154 KB）。
- `test`: 冒烟新增 4 条断言（大图 / 小图多尺寸列表、暗色 + 欢迎页、旧 bmp 不再被引用且已从仓库移除）。

### 🧪 编译校验
本机 ISCC 6 直接编译真包：`Successful compile (1.328 sec)` →
`StardustFlashLink-Setup-v2.0.4.4.exe`（2.76 MB，含内嵌占位的校验构建）。

## v2.0.4.3 (fix) — 2026-09-27 · 代号 `Sirius`（天狼星）

> 承接 v2.0.4.2：升级链路已经真能装上了（真机 v2.0.4.1 → 2.0.4.2 一次成功），本版收掉它剩下的
> 两处尾巴 —— `AppExit` 自愈的**长期误报**，和升级执行器的**结果归档时序**。

### 🔴 修复
- `fix(auto_update)`: **`AppExit` 自愈从 v2.0.4.0 起一直在误报** —— `winreg.OpenKey` 的键路径
  **不能带 `HKLM\` 前缀**（HKLM 由 `HKEY_LOCAL_MACHINE` 常量给出），而代码一直传
  `HKLM\SYSTEM\...\Parameters\AppExit` → `FileNotFoundError` 被 `except OSError: return None`
  吞掉 → 每次开机都记一行「AppExit 自愈失败（仍是空值）」。真机对照：那个子键里
  `(默认)=Ignore`、`0=Ignore`，**策略一直是对的**。现在统一经 `_hklm_subpath()` 去前缀
  （幂等、大小写不敏感）。
- `fix(auto_update)`: **升级执行器的结果不再被误删** —— 服务是安装器在 `ssPostInstall` 就拉起来的，
  那一刻 `.cmd` 执行器**还在跑**（它等 installer 进程退出后才归档日志、写 rc），而启动钩子上来就把
  执行器删掉 → 它后面的步骤全部没执行（真机实测：`drcom_apply_update.rc` 与
  `logs\installer-silent.log` 都没出现）。现在只清**陈旧**残留（`UPDATE_LEFTOVER_STALE_SEC`，
  默认 5 分钟），计划任务也只在执行器已自删后才兜底删。
- `fix(auto_update)`: **执行器结果读取带 8 秒宽限**（`_report_update_runner_result(wait_sec=8)`），
  并在启动钩子里把 System TEMP 的安装日志**归档回 `{app}\logs\installer-silent.log`**，
  保证 Web UI / 用户随时找得到。
- `test`: 冒烟再加 6 条（4 条静态 + 2 条行为级：`_hklm_subpath` 去前缀、幂等、路径可用于 winreg）。

### 🧪 真机验证（v2.0.4.1 → v2.0.4.2，走修复后的升级链路）
```
[22:59:03] 检查完成：发现新版本 2.0.4.2
[22:59:06] 下载完成：11316847 字节 · SHA256 校验通过
[22:59:07] installer 已启动（方式=schtasks，第 1 次尝试）      ← v2.0.4.2 新路径
[22:59:11] 升级成功确认：已运行 v2.0.4.2（目标 2.0.4.2，尝试 1 次）   ← 4 秒装完
```
`version.py` → 2.0.4.2、服务 `Running`、`/api/config` 200、`update_attempt.json` 被清除。

## v2.0.4.2 (fix) — 2026-09-27 · 代号 `Sirius`（天狼星）

> 本版只修**自动升级链路**。真机实测 v2.0.4.1 发布后：`发现新版本 → 下载 → SHA256 通过 →
> installer 已启动` 一路"成功"，**结果什么都没装上**，而且服务停在 `StopPending`、自动登录直接停摆。
> 接口、配置结构、服务名、`AppId` 一律未动（`SERIAL` +1）。

### 🔴 修复（自动升级：installer 被 nssm 的 Job 连坐杀掉）
- `fix(auto_update)`: **改用「任务计划程序」拉起 installer**。根因：`setup.iss` 的
  `CurStepChanged(ssInstall)` 会 `nssm stop DrcomAutoLogin`，而 nssm 关闭自己的 Job Object 时会把
  **同 Job 的子进程一起杀掉** —— 直启（`DETACHED_PROCESS|CREATE_BREAKAWAY_FROM_JOB`）的 installer
  在复制文件前就消失。真机证据：`installer-silent.log` 压根没生成、`version.py` 不变、服务停在
  `StopPending`；而**同一条命令行由不在该 Job 里的进程拉起 → 7.1 秒装完**。现在改为写一个 `.cmd`
  执行器（落在 `%TEMP%`）→ `schtasks /create /ru SYSTEM /rl HIGHEST` → `/run`；任务计划程序不可用
  时才退回旧的直启路径。
- `fix(auto_update)`: **升级执行器带看门狗** —— installer 跑完先查服务是否 `RUNNING`，没起来就
  `sc start`。升级失败时这是唯一兜底（此前服务就那样一直停着，直到人工发现）。
- `fix(auto_update)`: **installer 退出码不再丢失** —— 执行器把它写进
  `%TEMP%\drcom_apply_update.rc`，启动钩子读出来写进 `upgrade.log`（此前失败只有一句
  "installer 被拦截/挂起？"，无从查起）。
- `fix(auto_update)`: **静默安装补上 `desktopicon` 任务** —— `/TASKS=startservice` 等于告诉 Inno
  「公共桌面快捷方式那个任务未选中」，升级后桌面图标永远是旧的。
- `fix(auto_update)`: **`AppExit` 读写在 nssm 的真实结构上** —— nssm 存的是
  `Parameters\AppExit` 子键的 `(默认)` / `0` 子值，而代码读的是 `Parameters` 下的同名值（根本不存在）
  → 每次开机误报「AppExit 自愈失败」；`nssm set … AppExit "Default Ignore"` 还把子参数与值拼成了
  单个 argv（静默写错）。现在读子键、`set` 拆成 `subparam` + `value` 两个参数。
- `fix(auto_update)`: **不再用「备份 hash 不同」宣告升级成功** —— 那条会把任何脚本改动（含手动热补丁）
  误判成升级成功，真机上出现过"绿 banner 说已升级、实际还是旧版本"。成功一律以
  「尝试记录的目标版本 == 当前 `VERSION`」为准（此时才点亮成功 banner）。
- `chore(auto_update)`: 升级收尾清理 —— 删计划任务、执行器、结果文件，以及**已经装上的安装包**
  （顺带清掉历史上堆在 `%TEMP%` 的旧包）。
- `test`: 冒烟新增 11 条断言，其中 4 条是**行为级**：直接生成执行器脚本，断言「安装 + 落退出码 +
  看门狗 + 自删」四要素齐全、CRLF 行尾、且不含任何凭据。

## v2.0.4.1 (fix) — 2026-09-27 · 代号 `Sirius`（天狼星）

> 本版两件事：**① 修一个会把 Web UI 配置页和自动登录一起卡死的死锁**；
> **② 打包 / 外观收口** —— 桌面、开始菜单与「应用和功能」里的图标换成品牌图。
> 接口、配置结构、服务名、`AppId` 一律未动（`SERIAL` +1）。

### 🔴 修复（PWD_LOCK 自锁死锁：配置页打不开 + 自动登录停摆）
- `fix(web_api)`: **`api_get_config()` 对不可重入锁 `PWD_LOCK` 拿了两次** —— `with PWD_LOCK:` 里
  又调了自带 `with PWD_LOCK` 的 `_get_password()`（归档的 v1.x 版本是直接读 `_PWD_VALUE`，
  模块化拆分时成了回归）。后果：`GET /api/config` **永久挂起** → 配置页字段全空、徽标显示
  「状态未知」、**保存请求也一起卡死**（`_save_password_to_disk` 抢同一把锁），刷新后看着像
  "编辑完又没了"；更严重的是周期性自检线程同样卡在 `_get_password()` 上 → **自动登录实际已停摆**
  （`last_check_at` 不再推进）。现在只调 `_get_password()`（加锁责任在它内部），并把这条约定写进注释；
  冒烟测试新增 3 条静态断言 + 真实调用 `api_get_config()` 的 3 秒超时回归（死锁即 FAIL）。

### ✨ 改进（安装器外观）
- `fix(installer)`: **桌面快捷方式不再是通用图标** —— `setup.iss` 的 `[Icons]` 原本把图标写成
  `{sys}\shell32.dll,13`（Windows 通用图标），现在改为品牌 `{app}\branding\app.ico`；
  `app.ico`（7 个尺寸，256 → 16 px）随包分发到 `{app}\branding`。
- `fix(installer)`: **开始菜单 `.url` 带上图标** —— `CreateURLFile` 生成的 `InternetShortcut`
  现在写 `IconFile={app}\branding\app.ico` + `IconIndex=0`，不再显示浏览器默认图标。
- `fix(installer)`: **「应用和功能」卸载项图标** —— `UninstallDisplayIcon` 从 `联网_service.py`
  （py 图标）改为 `{app}\branding\app.ico`。

### 🔧 开发工具（不在安装包里）
- `_ui_redesign/shot-wizard.ps1`：向导逐页截图（`PrintWindow` 渲染 + `BM_CLICK` 翻页，
  不抢前台焦点）；修掉「按 PID 找不到向导窗口」（Inno 是 loader + 向导子进程）、
  「误点说明文字而非按钮」、150% 缩放下截图被裁右下角、向导提前关闭后句柄失效等坑。
- `_ui_redesign/fix-desktop-icon.ps1`：给**已装机器**补品牌图标（公共桌面只有管理员能改，需提权一次）。

## v2.0.4.0 (fix) — 2026-09-27 · 代号 `Sirius`（天狼星）

> 本版的主题是「**自动升级到底装上了没有**」：真机上出现「每 30–60 秒一轮：发现新版本 →
> 下载 → 启动 installer → 服务退出」，几十轮下来版本号纹丝不动。本轮把这条链上的 5 个断点
> 全部修掉，并顺带修「`#` 开头的密码被当成注释整行吃掉」与「查看更新日志报缺文件」。
> 同时启用**版本线代号**机制（本版起 `2.0` 线 = `Sirius`）。

### 🔴 修复（升级链路）
- `fix(update)`: **启动钩子从未生效** —— `_post_upgrade_startup()` 写在
  `_auto_update_mod._attach()` **之前**，执行时 `LOG_DIR` 仍是 `None` → 每次开机
  `NameError` 被吞掉。连带后果：`AppExit` 自愈不跑、升级结果没人确认。已归位到 `_attach` 之后。
- `fix(update)`: **升级熔断** —— 新增 `logs\update_attempt.json`：落盘「目标版本 / 第几次尝试 /
  是否生效」；启动时确认目标版本是否真的成了（成了 → 记「升级成功确认」并清记录；没成 → 记 WARN +
  标 `failed`）。同版本连续 3 次未生效即**停止自动重试**并提示手动下载，失败后 **6 小时冷却**。
- `fix(installer)`: **静默安装不再弹窗** —— 服务未在 30 秒内停止时原本弹 `MsgBox`，而自动升级跑在
  服务会话里（无人在场）→ 安装**永久挂起** → 客户端以为没装上 → 再试 → 死循环。
  现在 `if WizardSilent then Log(...) else MsgBox(...)`。
- `fix(installer)`: 安装参数由 `/SILENT` 改为 **`/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /NOCANCEL`**，
  并加 `/LOG=%BASE%\logs\installer-silent.log`（"装不上"终于有据可查）。
- `fix(nssm)`: **`AppExit` 空字符串**不再被当成「已设置」—— 真机上注册表值为空时，
  自愈函数判定"无需修复"而空转，同时 `nssm` 在 `service_stderr.log` 里刷
  `Parameter "AppExit" requires a subparameter!`。现在空值视为无效，优先用 `nssm.exe`
  重写 `Default Ignore`。

### 🔴 修复（其它）
- `fix(password)`: **`#` 开头的密码被整行吃掉** —— 旧实现把任何 `#` 开头的行都当注释跳过；
  真机密码形如 `#xxxxxxxx#` 时整行被丢弃 → 服务认为「密码未设置」→ 登录失败 + Web UI 显示
  「未设置」，看起来就像「升级把配置弄丢了」。现在只跳过安装包自带的模板提示行
  （`_PASSWORD_HINT_MARKERS` / `_is_password_hint`），其余内容一律按密码原文处理；
  读取改用 `utf-8-sig`，容忍手工编辑留下的 BOM。
- `fix(changelog)`: **「关于 → 查看更新日志」报缺文件** —— 安装包从未打包 `CHANGELOG.md`，
  真机必然弹 `read changelog failed: [Errno 2] No such file or directory`。现在
  `setup.iss` 随包分发该文件，`eula.py` 按「安装目录 → `docs\` → 上一级」候选查找，
  缺失时只给中文提示 + 仓库链接（不再把裸路径异常抛到界面）。

### 🧹 文案 / 一致性
- `feat(version)`: 启用**版本线代号** —— `version.py` 新增 `CODENAME` / `CODENAME_CN` /
  `VERSION_FULL`（`2.0` 线 = `Sirius` / 天狼星）；Web UI 版本徽章与「关于」页显示 `v2.0.4.0 Sirius`；
  安装器 `AppVerName` = `星尘闪连 (Stardust Flash Link) 2.0.4.0 "Sirius"`。规则与候选星名表见
  `docs/VERSIONING.md`。
- `docs`: 新增 `AGENTS.md`（AI / 协作者编辑规范：不变量、隐私红线、验证纪律、截图规范、发布 checklist）。
- `docs`: README 版本记录改为**版本线摘要**（逐版本明细只留在 `CHANGELOG.md`）；运行期文件表补
  `update_attempt.json` / `installer-silent.log`；修正两处过时产物名。
- `fix(ui)`: 配置页账号提示由「例如 2023123456」改为「仅支持数字（学号 / 工号），不含运营商后缀」。
- `docs`: README 截图重拍（亮 / 暗），徽章同步到 v2.0.4.0，且**账号一律打码**（`2023******@yd`）。

### 🔒 隐私与安全
- `test`: 新增**隐私守卫**断言 —— 读取本机 `password.txt` / `config.json` 的凭据，与**所有入库文件**
  做精确比对，命中即测试失败；`DRCOM_DATA_DIR` 可指向安装目录（如
  `$env:DRCOM_DATA_DIR='D:\Program Files\DrcomAutoLogin'`）一并核查。CI 上没有这些文件会自动 SKIP。
- `chore`: `.gitignore` 补 `*.log` / `update_attempt.json` / `installer-silent.log` / `config-export-*.zip`。
- `test`: 密码相关测试夹具全部改为**合成值**，源码与注释中不再出现真机凭据片段。

### 其它
- 安装包产物名 `StardustFlashLink-Setup-v2.0.4.0.exe`（不变量 I9）。
- 冒烟结果：`_smoke_static.py` **68 项断言 0 失败**（新增 5 项 CHANGELOG 回归 + 9 项隐私守卫）、
  `_smoke_http.py` **9/9 通过**。

### ⚠️ 已知限制
- `AppExit` 若已被写成空值，**自愈需要管理员权限**；权限不足时只写日志、不影响登录。
  手动修复：`nssm set DrcomAutoLogin AppExit Default Ignore`（管理员 CMD）。
- 自动升级仍**默认关闭**（`auto_update_enabled: false`），需在 Web UI「配置 → 自动化」手动开启。

## v2.0.3.0 (feature) — 2026-09-27

> 本版把 Web UI 从「AI 味渐变卡片」换成 Apple 风格的亚克力玻璃界面，并修掉顶栏
> logo / favicon 一直 404 的破图问题。**前端仍然全部内联在 `web_api.py`（零新增静态文件依赖）**。

### ✨ 界面（重做）
- `feat(ui)`: 设计令牌化 —— 亮/暗两套语义变量（画布 / 亚克力材质 / 系统灰填充 /
  发丝描边 / 单一强调色 / 三级文字灰），层级改用「字号 + 字重 + 灰度」表达，
  不再靠高饱和渐变堆砌。
- `feat(ui)`: 亚克力材质统一为 `backdrop-filter: saturate(180%) blur(30px)` +
  1px 发丝描边 + 内侧高光；顶栏、卡片、说明条、保存条、弹窗、Toast 同一套语言。
- `feat(ui)`: 字体栈改为系统字体优先（`-apple-system` / `SF Pro Text` / `PingFang SC` /
  `Microsoft YaHei UI`），数字与日志用等宽字体 + `tabular-nums`（倒计时不再抖动）。
- `feat(ui)`: 顶栏品牌区改两行锁排（`星尘闪连` + 副标题），分段控件（Segmented Control）
  取代旧页签，图标由 emoji 换成 1.7 描边线性 SVG（各系统渲染一致）。
- `feat(ui)`: 按钮改为胶囊形（主操作 Apple 蓝、次操作系统灰填充、危险操作红字），
  开关改为 iOS 样式（48×29，绿色 on），输入框加聚焦光圈，弹窗/Toast 加升降动效。
- `feat(ui)`: 新增 ≤720px / ≤480px 两档响应式（窄屏单列 + 全宽主按钮 + 保存条竖排），
  并遵循 `prefers-reduced-motion`。

### 🔴 修复
- `fix(web_api)`: **顶栏 logo 与 favicon 404** —— 页面引用 `branding/*.png` 但服务端只有
  `/` 与 `/api/*` 路由，且这些 png 压根没进安装包。新增 `/branding/<name>` 静态路由：
  文件名白名单 `^[A-Za-z0-9][A-Za-z0-9._-]{0,63}\.(png|ico|svg|jpe?g|webp|gif)$`（结构性
  阻断路径穿越）+ 目录按「安装目录 → `packaging/branding`」顺序查找 + `nosniff` + 1h 缓存。
- `fix(packaging)`: `setup.iss` 新增 `branding\web-logo-*.png → {app}\branding`，
  卸载时一并清理；装完即能显示 logo / 站点图标。
- `fix(ui)`: logo 兜底 —— 图片加载失败时用内联星芒标记替换，杜绝破图图标。
- `fix(ui)`: `pollUpdate` 里 `banner.hidden` 的 `ReferenceError`（P3-4，被 catch 吞掉），
  升级成功横幅的 7 秒自动隐藏此前一直失效。
- `fix(ui)`: `ensureChangelogShortcut` 引用了不存在的 `--primary` 变量，快捷链接颜色改 `--accent`。

### 其它
- 版本字面量统一：`version.py` / `setup.iss MyAppVersion` / NSSM 描述 / `install.bat` /
  `uninstall.bat` / `packaging/build.ps1` / 模块 docstring。
- 安装包产物名 `StardustFlashLink-Setup-v2.0.3.0.exe`（不变量 I9）。
- 新增冒烟断言：品牌图片路由（200 / 404 / 路径穿越 / 非图片扩展名）、页面无 emoji、
  亚克力令牌在位、旧网格底纹已移除。

## v2.0.2.4 (fix/security) — 2026-09-27

> 本版把「4 个升级相关按钮点了就崩」和几处安全口子一起修掉，并改掉发布策略。

### 🔴 修复（P0）
- `fix(web_api)`: 修 6 个未定义裸名 —— 补 `import time` + 5 处跨模块调用加 `_auto_update_mod.` 前缀。
  修前「立即检查更新 / 立即升级 / 升级开关 / 升级历史」4 个功能**运行时必然 NameError**。（P0-1）
- `fix(auto_update)`: SHA256 校验改 **fail-closed** —— `digest` 缺失即拒绝安装并删除已下载安装器。（P0-2）
- `fix(password)`: `_load_password_from_disk` 跳过空行与 `#` 注释行；`password.txt.template` 内容清空。
  新装机不再把模板提示当成真实密码去登录。（P0-3）
- `fix(restart)`: 「重启服务」改为优先 `nssm restart DrcomAutoLogin`。AppExit=Ignore 时 `os._exit(0)`
  之后 NSSM 不会拉起，旧行为 = 点一次永久停机；找不到 nssm 才退回旧路径。（P0-7）
- `fix(installer)`: `install.bat` 的 `AppExit` 由 `Restart` 改为 `Ignore`，与 `setup.iss` 统一；
  `_post_upgrade_startup` **不再每次启动写回 `Restart`**（旧行为把 v2.0.2.3 的 `a77ea46`
  「端口占用不死循环重启」修复原样撤销）。（P0-7）

### 🟠 安全（P1）
- `security(web_api)`: Host 白名单（挡 DNS rebinding）+ 写接口强制 `X-Requested-With: DrcomUI`
  + `Origin` 同源校验；页面内 `fetch` 由注入脚本自动带头。**（P1-1 部分完成：token 鉴权仍待做）**
- `security(auto_update)`: `digest` **只信主源 `api.github.com`**，删除 API 镜像 fallback
  —— 镜像曾可同时伪造 releases JSON / asset URL / digest，等于校验同源。（P1-2）
- `security(auto_update)`: 静默升级**默认关闭**（`auto_update_enabled: false`）+ 远端版本串白名单
  （防 `..\` 穿越拼进 `%TEMP%` 文件名）。（P1-3）
- `security(web_api)`: `/api/config/export` 不再打包明文 `password.txt`，
  改为在 `manifest.json` 记录 `password_status`（`set` / `missing`）。（P1-4）

### 🚀 发布（P1-5）
- `ci(installer)`: 安装包发布改**版本化非 prerelease release**（tag `v{版本}`）——
  `/releases/latest` 只返回非 prerelease，此前自动升级拿不到版本；rolling `installer` prerelease
  仍保留作固定下载链接。
- 版本字面量统一：`version.py` / `setup.iss MyAppVersion` / NSSM 服务描述 / `install.bat` / 模块 docstring。

### 说明
- 自动升级默认关闭 ≠ 不可用：Web UI 里仍可手动「立即升级」；等真机验证过升级链路后再评估默认开启。
- 安装包产物名保持 `StardustFlashLink-Setup-v2.0.2.4.exe`（不变量 I9）。

## v2.0.2.3 (hotfix) — 2026-09-21

- chore: 删除 `_debug/` 6 个临时诊断脚本 + 加 `.gitignore` (`f632fc3`)
- fix(password): 移除 `pwd_value=` 注入, 改用 `get_password()` 函数; 同步清理 `web_api.py` line 166 死代码 + `protocol.py` `_attach` 签名 (`3021ad5`)
- fix(installer): `AppExit Default Restart` → `Default Ignore`, 端口冲突时 NSSM 不死循环重启 (`a77ea46`)
- fix(ci): `version.py` 缺 VERSION 时 `::error` + `exit 1`, 不再静默 fallback 2.0.1 (`b908e6c`)
- 版本号字面量 bump: `2.0.2.2` → `2.0.2.3` (4 处: `version.py`, `setup.iss` MyAppVersion, `setup.iss` NSSM Description, `联网_service.py` docstring)

4 个 P0 commit 已在 `hotfix/v2.0.2.2` 上, 此 commit 仅 bump 字面量 + CHANGELOG。

## v2.0.2.2 (hotfix) — 2026-09-21
- fix(web_api): `_schedule_success_clear` 裸名调用在解耦后 NameError，改为 `_auto_update_mod._schedule_success_clear()`
- web_api.py `_attach()` docstring 注释"占位"改为正确的"跨模块调用走 _auto_update_mod"约定
- packaging/version.py/setup.iss/联网_service.py docstring: 2.0.2.1 → 2.0.2.2

## v2.0.2.1 (hotfix — 装包 + 启动修) — 2026-09-21

- `fix(installer)`: v2.0.2 装包缺 5 个解耦模块 (`version.py` / `protocol.py` / `eula.py` / `web_api.py` / `auto_update.py`), 启动崩 `ModuleNotFoundError: No module named 'version'`。在 `packaging/setup.iss` [Files] 段加 5 行 `Source: "..\xxx.py"`, `version.py` VERSION 2.0.1 → 2.0.2.1。
- `fix(ci)`: `.github/workflows/build-installer.yml` 之前硬编码 `APP_VERSION="2.0.1"`, 改为从 `version.py` 读取 (`-c "import version; print(version.VERSION)"`)。
- `fix(startup)`: embeddable Python 默认 `sys.path[0]` 是 stdlib zip (`python312.zip`) 而不是脚本目录, 联网_service.py 头部加 `sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))` 3 行兜底, 跨部署环境都生效。
- 自启动不触发登录的退避算法 bug: `run_periodic` 计算 `wait_sec = max(interval_sec, delta)` 是反模式 (interval 永远 > backoff), 改为 `wait_sec = min(interval_sec, delta)`。`_startup_trigger` 强制退避 0, 开机早期网络未稳时**不**该有退避历史。
- 释出: 装包资产覆盖到 v2.0.2 release (exe 文件名 `StardustFlashLink-Setup-v2.0.2.1.exe`), git tag 仍 v2.0.2。
- 4 commits 领先 main (cf235a2 + 301e37e + 3b29087 + de0d0d7)。

## v2.0.2 (字面量升级) — 2026-09-21

- `version.py`: VERSION "2.0.1" → "2.0.2"
- `packaging/setup.iss`: MyAppVersion "2.0.1" → "2.0.2" + 注释 / 输出文件名 / NSSM Description
- `install.bat` / `uninstall.bat` / `packaging/build.ps1`: 注释 / echo / `$AppVersionText`
- `.github/workflows/build-installer.yml`: fallback `$v` "2.0.1" → "2.0.2"
- `README.md` / `packaging/README.md`: 当前版本 + 安装包文件名引用 (4 处)
- `联网_service.py`: 文件头 docstring v2.0.1 → v2.0.2
- `CHANGELOG.md`: 加 v2.0.2 段 (解耦 + 退避 max→min bug fix)
- 18 处字面量升级, 0 临时文件 / 0 `git add .` 误带

注: v2.0.2 release 资产后续被替换为 v2.0.2.1.exe (hotfix/v2.0.2.1 commit), git tag v2.0.2 保留指向 e0354df。

---

## [v2.0.0] - 2026-09-20

进入 2.0 时代。

### ✨ 新增
- **安装器视觉改版**：从用户自制 logo 改用纯生成的蔚蓝档案（Blue Archive）经典蓝渐变背景（`#A0D8EF` → `#3D7DC9` → `#1B3A6B`），164×314 24-bit BMP 嵌入安装器左侧品牌横幅
- **EULA 用户协议**（`packaging/branding/EULA.rtf`，ISCC `LicenseFile` 原生支持）：9 节完整条款 —— 服务范围 / 许可 / 用户责任 / 免责声明 / 隐私政策 / 第三方组件 / 协议修改 / 终止 / 适用法律
- **Web UI「关于」面板**新增 "📜 查看更新日志" 按钮 → 弹窗显示本文件内容
- **升级成功横幅**新增 "📋 查看更新日志" 快捷链接

### 🔧 变更
- 项目重命名为「星尘闪连 (Stardust Flash Link)」：setup.iss `MyAppName` 改；安装包文件名前缀仍为 `DrcomAutoLogin-Setup-v*`（保留历史 release URL 兼容）
- 内部版本号语义：从 1.x 公开版本线进入 2.x 公开版本线
- Web UI 顶部 `<title>` 与品牌标识改为 "星尘闪连"
- README 增加 logo + 5 徽章带 + 18 项 TOC

### 🐛 修复
- 无（2.0 主要是视觉 / 法务姿态升级，技术栈不变）

---

## [v1.4.0] - 2026-09-20

### ✨ 新增
- **项目重命名为「星尘闪连 (Stardust Flash Link)」**
- 安装包新增 `branding\app.ico`（应用图标，256/128/64/48/32/24/16 多尺寸 ICO）
- 安装包新增 `branding\wizard.bmp`（164×314 24-bit 安装器左侧品牌横幅）
- README 美化（顶部 logo + 5 徽章 + 18 项 TOC）
- 联网_service.py 嵌入 HTML `<title>` 与品牌标识改为 "星尘闪连"

### 🔧 变更
- `MyAppName` 改 "星尘闪连 (Stardust Flash Link)"
- `MyAppPublisher` 改 "星尘闪连"

### 🐛 修复
- EULA 文档新增（详见 v2.0.0）

---

## [v2.0.1] - 2026-09-20

Hotfix：安装包文件名 + Web UI 品牌图标升级。

### ✨ 新增
- **Web UI 品牌图标替换**：从「星」字占位换成 logo 图（`branding/web-logo-{16,32,64,128,256}.png`），由 `app.ico` 提取；同时 `<head>` 加 favicon (`web-logo-32.png`)
- **安装包文件名升级**：`OutputBaseFilename` 从 `DrcomAutoLogin-Setup-*` 改为 **`StardustFlashLink-Setup-*`**，与新仓库名 `StardustFlashLink` 一致

### 🔧 变更
- 全部版本字面量 2.0.0 → 2.0.1
- README 清理：去掉冗余「用户」措辞（CHANGELOG 历史记录保留）
- `OutputBaseFilename` 改 `StardustFlashLink-Setup-v{#MyAppVersion}`

### 保留（兼容性必需）
- NSSM 服务名 `DrcomAutoLogin`（已发布安装都依赖这个名字）
- 安装路径 `C:\Program Files\DrcomAutoLogin\`
- `AppId = {{A8F2E3D1-7C4B-4F89-9D5E-1A2B3C4D5E6F}}`（Windows 卸载注册表项）

---

## [v1.3.5] - 2026-09-20

### ✨ 新增
- **GitHub 国内镜像加速**：`_check_github_latest` 和 `_download_installer` 按 `GITHUB_API_MIRRORS` 列表（`None` 主源 + `https://gh-proxy.com` / `ghfast.top` / `mirror.ghproxy.com` 三个镜像）串行 fallback；主源超时/失败时自动尝试镜像，解决国内 `api.github.com` 不可达问题
- **手动触发更新按钮**：Web UI「配置」面板「自动化」card 末尾新增 "🔍 立即检查更新" 和 "⬆️ 立即升级" 按钮，调用 v1.3 已有的 `/api/update/check` 和 `/api/update/install` 端点（零新增 API）

---

## [v1.3.4] - 2026-09-20

### ✨ 新增
- **日志分级筛选**：Web UI「日志」面板顶部新增等级筛选 chip（全部 / INFO / WARN / ERROR）
- 后端 `GET /api/log_tail` 新增可选 `level` query 参数（`info` / `warning` / `error` / `debug` / `critical`），按等级过滤返回行
- 响应体新增 `level_filter` 字段（向后兼容：旧客户端忽略未知字段）

---

## [v1.3.3] - 2026-09-20

### ✨ 新增
- **配置导入/导出**：Web UI「配置」面板新增 "📤 导出配置" 和 "📥 导入配置" 按钮
- 导出：把 `config.json` + `password.txt`（如有）+ `manifest.json` 打包成 `config-export-<时间戳>.zip` 下载
- 导入：上传 zip 后做合法性校验（manifest schema_version、config 字段校验、password 非空），通过后原子写入磁盘并返回 `{need_restart: true}`

### 🔧 变更
- 纯标准库 `zipfile` + `io` 实现，不引入新依赖

---

## [v1.3.2] - 2026-09-20

### 🐛 修复
- **自动升级流程两个关键 bug**：
  1. `_launch_installer` 启动 installer 时未用 `DETACHED_PROCESS` flag —— installer 进程继承父 Python 的 console handle + process group，Python 被 NSSM 杀掉时 installer 被连带杀掉，升级半途而废。修复：用 `DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP | CREATE_BREAKAWAY_FROM_JOB` 让 installer 完全脱离父进程生命周期
  2. 升级期间 `_set_nssm_appexit("Disabled")` 写了一个 NSSM 非法值（AppExit 合法值只有 `Default | Exit | Success | Failure | Codes`），导致升级后服务无法启动。修复：升级透明策略 —— 不再写 AppExit，保留用户原值

---

## [v1.3.1] - 2026-09-20

### 🐛 修复
- **v1.3 前后端字段没收口**：`_save_config` 在校验前 merge 默认值（兜底），老 config.json 缺 `update_min_free_disk_mb` 等 v1.3 字段时不再报错
- **版本比较 bug**：`_parse_version` 不识别 `-fix` / `-rc1` 等非数字后缀，`_parse_version("1.3-fix")` 与 `1.3` 比较时错误地返回 0（"已是最新"），导致 v1.3 服务无法识别并升级到 `v1.3-fix` / `v1.3.1`；重写解析逻辑，遇非数字后缀追加 sentinel `999`，使 hotfix 版本严格大于同主版本号

---

## [v1.3] - 2026-09-20

### ✨ 新增
- **静默自动升级**：服务后台定期检查 GitHub `/releases/latest` —— 本机版本落后则自动下载安装器、校验 SHA256、备份当前脚本、调 Inno Setup 静默安装、服务自动重启
- Web UI 状态面板顶部新增升级状态横幅（warn / success / error 三态）
- Web UI「配置」面板「自动化」card 新增「启用自动升级」开关与「检查间隔」下拉（6 / 12 / 24 小时）
- Web UI 关于面板新增「查看升级历史」按钮（弹窗显示 `logs/upgrade.log`）
- 后端 `GET /api/update/status` / `POST /api/update/check` / `POST /api/update/install` / `POST /api/update/toggle` / `GET /api/update/history` 5 个端点
- 后台线程 `_auto_update_loop` 周期检查 + 静默触发升级

### 🔧 变更
- 配置面板布局调整：「账户与登录密码」card（账号 + 运营商 + 密码）整体上移到顶部

---

## [v1.2] - 2026-09-20

### ✨ 新增
- **Web UI 重设计为 DeepSeek 风格**：极简、淡蓝/淡紫渐变背景、细腻网格底纹、大圆角、柔和阴影、大字号 KPI、pill 按钮、状态点呼吸动效、顶部细提示条
- **安装器在升级时自动先停服务再覆盖文件**——避免旧 Python 进程持有 `联网_service.py` 句柄导致新版本装不上

### 🐛 修复
- 修复 v1.1 的配置字段前后端没收口问题
- 修复安装器 NSSM AppParameters 引号问题（含空格路径下服务无法启动）

---

## [v1.1] - 2026-09-20

### ✨ 新增
- **安装包内嵌 Python 3.12 运行时**：终端用户无需预装 Python
- **GitHub Actions 自动构建流水线**：push 后自动产出 `.exe` 并发布到 `installer` Release
- **Web UI 现代化重设计**：亮 / 暗主题、KPI 卡片、分段控件、终端日志、Toast

### 🐛 修复
- 修复 `.panel.active` 白屏（动画未推进时永久停在 `opacity:0`，补静态兜底）

---

## [v1.0] - 2026-09-20

### 🎉 首个公开发布版本

- **Windows 校园网自动登录**：NSSM 服务托管、Web UI 配置、周期自检与指数退避、一键安装 / 卸载、可选 Inno Setup 打包
- 适配福建农业职业技术学院校园网认证网关
- MIT 许可证开源
