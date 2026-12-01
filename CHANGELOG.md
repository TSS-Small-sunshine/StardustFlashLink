# 更新日志

本项目的所有重要变更都会记录在此文件。

格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，
本项目遵循 [语义化版本](https://semver.org/lang/zh-CN/) 规范。

## v3.0.0.0-preview.9 (feat) — 2026-12-01 · 代号 `Altair`（牛郎星）· **3.0 预览线**

> 主题：**界面视觉刷新（参考 FlClash 的语言）** —— 大圆角卡片 + 8px 网格 + 数值优先的数据格 + 分组设置行
> + 胶囊分段控件。信息架构、界面属性 / 回调名、业务逻辑与配置格式**都没动** ✓（R1 零新增依赖、R3 格式不变）。
> 仍是**预览版**（R6）：正式用户的自动更新收不到它；`main` 的 2.x 线完全不受影响 ✓。

### 🎨 ① theme.slint：令牌 + 两个新组件
- 间距令牌 `space-1..4`（8/12/16/24）、圆角 `20/24/28`、字号阶梯（24/19/15/13/12/11）；旧令牌名保留指向新值 ✓。
- `Card` 改大圆角 + 1px 极轻描边 + 极轻阴影；`StatStrip` 数值 16→19 且**改成等宽格**（长文本不再把邻居挤成省略号）；
  `PillButton` 主按钮 15px / 高 40；`InputField` 改浅填充底；`ToggleSwitch` 开启色统一到单一主色。
- 新增 **`SettingRow`**（左标签 / 右当前值 / 右箭头，`clickable` 才有箭头）与 **`PillTabs`**（受控胶囊分段，
  `options` + `current` + `selected(int)`，内部不改 `current` 以免打断调用方绑定）。

### 🖥 ② main.slint：主界面
- 状态词 22→24；「立即检查」高 44 并右对齐成组；右栏「认证网关」改 `SettingRow`；主题切换改两段胶囊
  （仍只走 `toggle-theme` 回调，主题状态唯一来源仍在 Rust ✓）。
- OOBE 运营商四选一改胶囊分段；引导卡高度 540（字段高都是写死的，按加总算 ✓）。

### ⚙️ ③ settings.slint：设置窗口
- 卡内距统一 16、卡内 / 卡间间距统一 12；「检查间隔」改 `PillTabs`（`interval-text` 读写语义不变，
  `interval-index` 只做高亮，由 Rust 按当前值位置算 —— 属 R7 展示映射 ✓）；「Wi-Fi 自动切换」改 `SettingRow`。
- `left-h` / `right-h` 按新内容逐卡重算（账户 312 / 方案 268·388；节奏 194 / 服务 204 / 升级 128 / 守卫 40·288），
  收起态不滚动、展开折叠才滚动 ✓。

### 🧪 验证
- `cargo test --workspace`：**344 项单元 + 1 项文档测试全绿**（与 preview.8 同数，界面断言未回归）；
- `cargo build -p drcom-ui`：GUI 重建通过（§9.2 ✓）；
- 真机截图核对：星尘风 / 深色主界面、设置窗口两态、OOBE 第一步（无裁切、深色可读、OOBE 正常）。

### 🔢 版本号
- `APP_CHANNEL_SEQ` 8 → 9（`v3.0.0.0-preview.9`）✓。

## v3.0.0.0-preview.8 (feat) — 2026-12-01 · 代号 `Altair`（牛郎星）· **3.0 预览线**

> 主题：**首次运行引导（OOBE）** —— 与 2.x v2.1.4.0 的 Web 版**同一口径**：账号 / 密码缺一就出现
> 三步引导（填账号 → 保存并真试一次登录 → 完成），配好之后自然不再出现。仍是**预览版**（R6）：
> 正式用户的自动更新收不到它；`main` 的 2.x 线完全不受影响 ✓。**零新增依赖**（R1）✓。

### 🚀 ① 首次运行引导（OOBE，本轮重点）

- 打开桌面程序时，若**账号或密码还没配齐**，主窗口上出现三步引导：
  ① 账号 / 运营商（四个胶囊按钮：校园无 / @yd / @dx / @lt）/ 两次密码
  → ② 保存并**用新凭据真跑一次登录**（12 秒内出结论）→ ③ 完成。
- **校验失败 / 验证没成功会回到第 1 步就地显示原因**（账号非数字、后缀非法、密码为空、两次不一致、
  或将失败原因原样带出），改完再点「下一步」；「稍后再说」只关掉这一次（不改配置、不写标记 ✓）。
- 判定与 2.x 的 `GET /api/oobe` **同一口径**（`!account_configured() || !password::is_set()`），
  **不落任何「已完成」标记**：配好即消失，删密码 / 清账号又会出现 ✓。
- 隐私（§9.4）：密码只在输入框里 —— 界面永不回显、不进日志 / 诊断包 ✓；保存走 2.x 同格式的
  `config.json` + `password.txt`（R3 ✓，不新增字段）。
- 实现边界（R7 ✓）：校验 / 保存 / 验证登录全在 `drcom-ui::model` 的纯函数里
  （`oobe_needed_of` / `oobe_validate` / `oobe_submit`），界面只负责填与显示；
  新增 **2 项单测**：缺账号 / 缺密码 / 都已配置 / 账号被清空；以及账号非数字、后缀非法、密码为空、
  两次不一致、`#` 开头密码照原样接受、账号两端空白与后缀空白会被规范化。

### 🔢 ② 版本号

- `APP_CHANNEL_SEQ` 7 → 8（`v3.0.0.0-preview.8`）✓。

### 🧪 验证

- `cargo test --workspace`：**344 项单元 + 1 项文档测试全绿**（基线 342 + 本版 2 项 OOBE 单测）✓；
- `cargo build -p drcom-ui`：GUI 二进制重建通过（§9.2：改过 .slint 必须重建 ✓）。

## v3.0.0.0-preview.7 (fix) — 2026-11-22 · 代号 `Altair`（牛郎星）· **3.0 预览线**

> 3.0「Altair」线 **preview.6 之后的审计收尾第四批**：收掉 `_维护报告/audit/rust-3.0.md` 的
> **P2-5（手点检查的收尾）** 与 P3-2 / P3-5，外加两条真实使用中会咬到的小项（自我替换权限提示、
> 2.x 旧日志口径），**不加新功能、不新增依赖**（R1）。仍是**预览版**（R6）：正式用户的自动更新
> 收不到它；`main` 的 2.x 稳定线完全不受影响 ✓。

### 🖱️ ① 手点「立即检查」也写业务日志（P2-5 收尾，本轮核心）

- **问题**：preview.6 让 GUI **后台检查**写业务日志了，但用户**手点「立即检查」**仍然只把结果画在窗口里 ✗
  —— 只用界面、偶尔手点一下的机器，诊断包里还是看不到这次检查、`metrics` 也统计不到。
- **修法**：`drcom-ui::model` 抽出可注入的 `run_check_with(cfg, password, http, log_dir, finished, note)`：
  一次真检查 → 用 **`drcom_core::runtime::append_business_log`** 追一行（与后台检查 / CLI 逐字同格式、
  同一套 `runtime::kind_of` 等级）→ 再把结果翻成界面文案 ✓。`run_check()` 只负责读环境（legacy 配置 /
  密码 / 日志目录）后调用它。
- **两种不写的情况**（口径写进代码注释与 README）：
  - **「测试连接」不写** ✗ —— 它拿的是设置表单里**还没保存**的值（密码 / 白名单都可能是临时试的），
    不是一次周期检查，写进去会把成功率统计搅浑；
  - 手点路径里的 early-return（没配置 / 配置有错 / 账号没填 / 密码空 / 守卫拦下）也不写 ——
    那些是「还没到检查这一步」的准备提示，与后台「只有真正检查才落一行」同口径 ✓。
- **断言**：`model::tests::a_manual_check_writes_exactly_one_business_log_line_that_metrics_can_count` ——
  临时目录注入（**故意不建 logs/**）→ 文件恰好 1 行、格式含 `Z [ok] `、`metrics::collect` 统计到
  ok=1 / 成功率 100%、日志与界面文案都不含密码 ✓。

### 🧹 ② P3 收尾（2 / 5）

- **`login` 的守卫判定只做一次**（P3-2）：`login` 原先在「dry-run 之前」与「真正检查之前」**逐字写了两遍**
  `probe::snapshot()` + `guard_allows` + 两行 println ✗ —— `probe::snapshot()` 会起外部命令
  （Windows `netsh` / `ipconfig`、Linux/macOS `nmcli` / `airport`），一次 `login` 白探两遍。
  现在**只探一次、只判一次**并复用 verdict（纯函数 `guard_skip_lines`）；跳过文案 / 顺序 / 退出码
  （0 = 跳过不算失败）**逐字不变** ✓。
  断言：`tests::login_guard_lines_are_verbatim_and_evaluated_in_one_place`（两行文案逐字 + 读不到 Wi-Fi
  如实写「读不到」+ 命中 / 关闭守卫时 None）✓。
- **3.0 只读 API 的安全边界写清**（P3-5）：`drcom-cli/src/server.rs` 文件头 + `desktop/README.md` 写明
  「只绑 `127.0.0.1`、路由全是 GET 只读、无凭据 → **不需要** 2.x Web UI 那三道写请求校验
  （Host 白名单 / Origin / `X-Requested-With`；2.x 不变量 I11 只约束 2.x 的 Web UI）」；
  **故意不加校验** ✗ —— 加了只会误伤 `curl http://127.0.0.1:8848/api/status` 这类本地脚本（审计 P3-5 的结论）；
  同时写明「以后若加写接口，这段边界失效、必须重新评估威胁模型」✓。

### 🔐 ③ 自我替换的安装目录权限提示（审计 D）

- **问题**：自我替换要往**安装目录**写（备份 + 换 exe）。装在 `Program Files` / `/usr/bin` 时，
  普通权限下只会看到「拒绝访问（os error 5）」，用户不知道下一步该干嘛 ✗。
- **修法**：`core::update_apply` 新增纯函数 **`permission_hint(os, is_permission_error)`**：
  - Windows → 「以管理员身份运行」重开 / 换到可写目录（`%LOCALAPPDATA%\StardustFlashLink`）；
  - Linux / macOS → 用 `sudo`，或装到用户可写目录（`~/.local/bin`）；
  - **只有权限错误才提示**（`ErrorKind::PermissionDenied`）：杀毒软件占用 / 磁盘满 / 文件不存在不追加 ✗。
  接进 `apply` / `rollback` 共用引擎的所有 io 错误路径（建备份目录、复制、rename 舞步）✓。
- **断言**：`update_apply::tests::permission_hint_is_actionable_and_only_for_permission_errors` ——
  三平台 × 权限/非权限 4 组、Windows 文案含「管理员 / Program Files / 可写」、Unix 含「sudo / /usr/bin」、
  `PermissionDenied` 追加提示而 `NotFound` / 磁盘满不追加 ✓。

### 📊 ④ 2.x 旧日志「仍不可达」归 fail（审计 E）

- **口径**：2.x `metrics.py` 把 `等待 Ns 后 … 仍不可达`（`EV_UNREACHABLE`）算成**不健康**
  —— 周期结局是 `unreachable`，`series.fail` 把它并进失败、uptime 的分母照算。
  preview.6 的 2.x 兼容解析把它当 `unmarked`（不进成功率）→ 真实的「网一直不通」被漏成「没样本」，
  成功率虚高 ✗。
- **修法**：`metrics::classify_v2` 对正文含「仍不可达」→ `Kind::Fail`（与 `登录失败:` 同口径）；
  过程行（`开始检查` / `网络已可达（第 N 次…）` / `等待中 (N): …`）仍是 `unmarked` ✓。
- **断言**：`metrics::tests::two_x_unreachable_counts_as_a_failure_like_two_x_metrics_does` ——
  夹具逐字取自 2.x `protocol.py:148` 的 `_log(..., level=logging.ERROR)`，断言 fail + 与一次成功混算
  成功率 50%；`a_copied_two_x_log_…` 也把这条真实行加进旧日志面板断言 ✓。

### 🧪 ⑤ 自检

- `cargo test --workspace` **342 项单元 + 1 项文档测试全绿**（preview.6 基线 338 + 1，本轮 **+4**：
  core +2 —— `permission_hint` 1 / 2.x「仍不可达」1；CLI +1 —— `login` 守卫复用；GUI +1 —— 手点检查落日志）；
  0 warning ✓；
- `cargo build -p drcom-ui` 通过（改过界面 Rust 代码必须重建 ✓）；
- 版本号 `APP_CHANNEL_SEQ` 6 → 7（`v3.0.0.0-preview.7`）✓；
- 文档同步：`desktop/README.md`（状态 / 测试数 / 诊断包节的手点口径 / 目录里 `server.rs` 边界 / 硬规则 4 /
  自我替换权限提示）、`docs/PLATFORMS.md`（M4 状态 / 当前测试数）、`AGENTS.md` §9.2 测试数、
  根 `README.md`（测试数）✓；
- 隐私：本轮测试夹具只用合成值（`2023001234`、`#Demo-Pwd-0000#`、`Campus-WiFi`），未读取 / 写入任何
  真机 `config.json` / `password.txt`，**未执行任何会动真机状态的** service / autostart / update apply 命令 ✓；
- 已知限制：`permission_hint` 的触发依赖真实的 `ErrorKind::PermissionDenied`（单测用合成 io 错误），
  Windows `Program Files` / Linux `/usr/bin` 的**真实拒绝访问**仍待真机验证；其余限制（托盘、Windows 安装器、
  ARMv7 GUI sysroot、GUI 就地升级未真机验证）**仍然成立** ✓。
## v3.0.0.0-preview.6 (fix) — 2026-11-22 · 代号 `Altair`（牛郎星）· **3.0 预览线**

> 3.0「Altair」线 **preview.5 之后的审计收尾第三批**：只修 `_维护报告/audit/rust-3.0.md` 里的
> **P2-5（核心）** 与 P3-7 / P3-8 / P3-13 / P3-15 共 5 条，**不加新功能**。仍是**预览版**（R6）：
> 正式用户的自动更新收不到它；`main` 的 2.x 稳定线完全不受影响 ✓。

### 🔧 ① GUI 后台检查也写业务日志 / 指标（P2-5，本轮核心）

- **问题**：GUI 自带的后台检查自己复制了一份「守卫 → 账号 → 密码 → `session::check_once`」✗，
  而且**从不写 `campus_login.log`** —— 只用界面的用户生成诊断包时 `logs/campus_login.log`
  永远是空的、`metrics.json` 全 0（2.x 那边每天都有业务日志 ✗）。
- **修法**：新增 `drcom-core::runtime`，一次检查只有**一个**共享入口 ✓：
  - `runtime::evaluate(cfg, probe, password, http, timeout)`：**纯逻辑**（守卫 → 账号 → 密码 →
    `session::check_once`；探机结果 / 密码 / HTTP 客户端全入参注入 → 单测 hermetic ✓）；
  - `runtime::check_once(cfg, timeout)`：环境层（真探 Wi-Fi/IP、读 `password.txt`、真 HTTP）——
    **CLI 的 `one_check` 与 GUI worker 都只调它** ✓（R7：判定 / 等级 / 文案不再有两套）；
  - `runtime::kind_of(outcome)`：ok / fail / skip 口径只有这一处 ✓；
  - `runtime::business_log(dir)` + `runtime::append_business_log(dir, time, kind, summary)`：
    业务日志落点只有一处（`<数据目录>/logs/campus_login.log`，**目录不存在会自动建** ✓），
    写出来的行与 CLI **逐字同格式**：`2026-11-22 03:12:00Z [ok] 已在线，无需登录` ✓。
- **GUI worker 行为**：每次**真正检查**后追一行业务日志 → `metrics::collect` 与诊断包直接可用 ✓；
  「`auto_check_enabled` 关掉 / 读配置失败」这类 **early-return 不写日志**（那不是一次检查，
  别每到检查点就刷一行噪音 ✗）；日志写失败只在 stderr 提示、不影响结果展示 ✓。
- **断言**：
  - `runtime::tests::one_check_writes_exactly_one_business_log_line_metrics_can_read`：注入一个
    **不存在**的 logs 临时目录，跑一次真检查（假 HTTP，不联网）→ 文件恰好 1 行、
    `metrics::collect` 统计到 ok=1 / 成功率 100%、日志里不含密码 ✓；
  - `runtime::tests::evaluate_maps_the_shared_four_outcomes_to_kinds`：已在线 / 守卫跳过 /
    账号未设置 / 密码空 / 网关不可达五条路径的等级 ✓；
  - `runtime::tests::skipped_check_is_logged_as_skip_and_not_counted_as_failure`（skip 不进成功率）✓；
  - `worker::tests::only_a_real_check_merits_a_business_log_line`（early-return 不写日志）✓。
- **文档**：`desktop/README.md`「排障：一键脱敏诊断包」写明「只用界面的用户现在也有业务日志与统计」
  （以前那句「诊断包含 logs/campus_login.log」在只开 GUI 的机器上并不成立 ✗）。

### 🧰 ② P3 收尾（7 / 8 / 13 / 15）

- **`profile ssids` 给死代码一个真出口**（P3-7）：`probe::known_ssids` / `visible_ssids` 全仓库
  无调用，注释却声称「设置界面里点一下就能填」✗ → 新增 CLI 子命令
  `stardust-flash-link profile ssids`：打印「当前 Wi-Fi / 本机保存过 / 附近可见」三个清单
  （**纯只读**：不读配置、不写盘 ✓；macOS 读不到可见列表时如实写「读不到」，不编造 ✗）。
  帮助文本 / `desktop/README.md` / 根 README 命令表 / `docs/PLATFORMS.md` 同步；
  设置界面**仍然没有**点选控件，文档也如实写「先用 `profile ssids` 查名字」（不再留虚假承诺 ✗）。
  断言：`profile_ssids_reports_three_lists_and_is_read_only`（文本逐字结构 + 退出码 0）✓。
- **便携模式文档-实现一致**（P3-8）：`platform.rs` 文档旧版写「程序目录有 `portable.marker` **或**
  配置里 `portable_mode = true`」✗ —— 实际只认 marker，那个配置键从未被读取（配置本身就在数据
  目录里，靠它决定数据目录是鸡生蛋 ✗）。现在：文档明确**只认 marker**；`Config` 里删掉从未
  使用的 `portable_mode` 字段，老配置里若还留着这个键 → 走 `extra` **原样保留**（不丢数据、
  也不生效 ✓）。断言：`config::tests::portable_mode_is_not_a_config_key_and_cannot_enable_portable_mode` ✓。
- **统计兼容 2.x 旧日志格式**（P3-13）：`metrics::parse_line` 除 3.0 的
  `2026-09-28 15:14:15Z [ok] …` 外，也认 2.x 的 `[2026-09-28 07:28:05] [INFO] …`
  （`logging.Formatter` 口径）。2.x 结局行按 2.x `metrics.py` 的常量表归类：
  `已在线，无需登录` / `登录成功:` → ok；`登录失败:` → fail（**带冒号才算一次结局**，
  紧随其后的「登录失败，进入退避：…」不会重复计数 ✓）；`网络位置不在白名单` /
  `密码未设置，跳过登录` / `账号未设置，跳过登录` → skip；其余（`开始检查 (reason=…)` /
  `… 仍不可达` 等）→ unmarked（不进成功率，宁可少算不算错 ✓）。把旧 `campus_login.log`
  拷过来不再是空面板 ✓。顺手把 3.0 解析改成 `get(..20)`：坏行里中文跨过第 20 字节时
  **不会 panic**（诊断包不许崩 ✓）。
  断言：`parses_the_real_two_x_log_format`、
  `a_copied_two_x_log_shows_real_numbers_instead_of_an_empty_panel` —— 夹具取自 2.x 仓库的真实
  日志形状（`联网_service.py` 的 Formatter、`protocol.py` 的 `_log` 文案、
  `_smoke_static.py` / `_smoke_http.py` 的样本），不是拍脑袋编的 ✓。
- **`.desktop` / deb 元数据规范**（P3-15）：
  - 删掉普通桌面项里的 `X-GNOME-Autostart-enabled=false` ✗（那是「自启项」
    `~/.config/autostart/*.desktop` 才有的字段，放这里语义相反且毫无作用）；
  - `Icon=` 从 App ID `stardust-flash-link`（打包从不产出图标文件 → 桌面显示空白图标 ✗）改成
    **标准图标名 `network-wireless`**（Adwaita / hicolor 主题本来就有，零额外文件 ✓）；
  - deb `Installed-Size` 不再只算一个 exe 的字节 ✗：改为**包内会装到磁盘的文件总字节**
    （二进制 + 生成的 `.desktop`）向上取整成 KB；CI 把 GUI + CLI 的字节和用
    `package-files --install-bytes` 传进去（交叉编译 / 多程序包不再偏小 ✓）。
  - 断言：`package::tests::deb_installed_size_counts_the_whole_package_not_just_the_exe`（纯函数
    `installed_size_kb` 的边界 + deb control 行）、`desktop_entry_has_the_fields_linux_needs`
    （Icon 是标准名、不许引用不存在的文件、不许带自启项字段）✓。

### 🧪 ③ 自检

- `cargo test --workspace` **338 项单元 + 1 项文档测试全绿**（preview.5 基线 328 + 1，本轮 **+10**：
  core +8 —— runtime 4 / config 1 / package 1 / metrics 2；CLI +1 —— `profile ssids`；
  GUI +1 —— worker 的 early-return 断言）；0 warning ✓；
- `cargo build -p drcom-ui` 通过（改过界面 Rust 代码必须重建 ✓）；
- 版本号 `APP_CHANNEL_SEQ` 5 → 6（`v3.0.0.0-preview.6`）✓；
- 文档同步：`desktop/README.md`（状态 / 测试数 / 诊断包节 / `profile ssids` / 目录里补 `runtime.rs`）、
  `docs/PLATFORMS.md`（M4 状态 / 当前测试数 / 方案与 Wi-Fi 名 / 统计兼容 2.x / 包内文件口径）、
  `AGENTS.md` §9.2 测试数 + §9.5 打包命令（`--install-bytes`）、根 `README.md`（测试数 / 命令表）✓；
- 隐私：本轮测试夹具只用合成值（`2023001234`、`#Demo-Pwd-0000#`、`Campus-WiFi`），未读取 / 写入任何
  真机 `config.json` / `password.txt`，**未执行任何会动真机状态的** service / autostart / update apply 命令 ✓；
- 已知限制：本轮修掉「GUI 用户诊断包日志恒空」（原 README 承诺在只开 GUI 的机器上不成立 ✗）；
  其余限制（托盘、Windows 安装器、ARMv7 GUI sysroot、GUI 就地升级未真机验证）**仍然成立** ✓。

## v3.0.0.0-preview.5 (fix) — 2026-11-21 · 代号 `Altair`（牛郎星）· **3.0 预览线**

> 3.0「Altair」线 **preview.4 之后的审计收尾第二批**：只修 `_维护报告/audit/rust-3.0.md` 里
> 审计出的 13 条（P2/P3）+ 1 条发布流程里现形的并发缺陷，**不加新功能**。仍是**预览版**（R6）：正式用户的自动更新收不到它；
> `main` 的 2.x 稳定线完全不受影响 ✓。

### 🩹 ① 幂等 / 可用性（真机会咬人的那几条）
- **`service uninstall` / `autostart off` 在 Windows 上真正幂等** ✓（P2-4）：先查状态（`sc query` / `reg query`，
  都只读 ✓），**没装 / 没开 → 直接成功、不跑删除命令** ✓ —— `nssm remove` / `reg delete /f` 在目标不存在时
  会非零退出，旧实现把「本来就没装/没开」误报成失败 ✗（与 README 的「幂等 ✓」承诺相反）。
  决策做成纯函数 `uninstall_plan(&ServiceState)` / `disable_plan(&AutostartState)`，断言「未装/未开 → 空命令 + Ok」✓。
- **接管 2.x 服务的提示里路径加双引号** ✓（P2-6）：`nssm set … Application "…exe"` / `AppDirectory "…"` ——
  默认安装路径含空格，不带引号复制进 CMD 会被按空格拆成多个 argv、把 2.x 服务写坏 ✗；断言里带引号 ✓。
- **`run --once` 的退出码可信了** ✓（P3-1）：成功 / 跳过 → **0**、失败 → **1**（旧实现无论结果都 `return 0` ✗）；
  退出码语义表（0 成功 / 1 失败 / 2 用法）写进 `desktop/README.md`，`run --once` 与 `login` 口径一致 ✓。
- **`serve` 读配置里的 `ui_port`** ✓（P3-6）：默认取 `config.ui_port`（默认 8848），`--port` 仍可临时覆盖 ——
  2.x 用户改过端口的机器上，3.0 的 serve 不再和 2.x 抢 8848 ✓（纯函数 `resolve_serve_port` + 单测 ✓）。
- **`archive` 支持显式 `--prefix`** ✓（P3-16）：包内顶层目录名不再随输入目录名变化（CI 原来产出 `staging/…`，
  用户解压得到一个叫 staging 的目录 ✗）；不传 `--prefix` 保持旧行为（向后兼容 ✓）；CI 同步传 `--prefix <产物基名>` ✓。

### 🔒 ② 隐私 / 口径 / 平台同源
- **删掉 `login --password`** ✓（P2-11）：密码只从 `password.txt` 读（AGENTS.md I6 / §9.4）——
  写在命令行里会进 shell 历史与进程列表；现在 `login --password x` 返回**用法错误（退出码 2）** 并提示密码文件路径，
  帮助文本不再宣传它 ✓（测试夹具只用一眼假的合成值 ✓）。
- **界面后台检查的时间改 UTC、与日志同源** ✓（P2-9）：删掉 worker 里硬编码的 `(secs + 8*3600)`（注释还写着
  「与日志口径一致」✗）；统一走 `timefmt::clock_utc`（`HH:MM:SSZ`）—— 日志是 UTC，两者不再差 8 小时，
  非中国时区的 Linux/macOS 用户也不会全错 ✓。
- **`cfg!(target_os)` 从界面 / CLI 业务代码收进 `platform::Os`** ✓（P2-10 / R2）：`open_dir_command(Os)`、
  `service_shared_name_note(Os, installed)`、`service::status_shows_shared_name_note` / `missing_manager_hint`、
  `flavor_name_for` / `manager_program_for` 都是纯函数 → 三平台在任意 runner 上参数化单测 ✓（`probe` / `proc` /
  `service` 等平台适配模块里的 `cfg!` 按 R2 的「各模块纯函数」保留 ✓）。
- **外部命令输出按字节 lossy 解码** ✓（P3-12）：中文 Windows 上 `nssm` / `sc` 的本地化报错是 GBK，
  `read_to_string().unwrap_or_default()` 会把它整段丢成空串（只剩退出码）✗ → 现在非法字节变 `�`、内容不丢 ✓。
- **`take_opt` 不把 `--` 开头的 flag 当值** ✓（P3-3）：`--host --dry-run` 按「host 缺值」处理，
  不再把 `--dry-run` 当值 ✗。
- **设置保存顺序：先配置、后密码** ✓（P3-17）：配置写失败时密码文件**一个字节都不动** ✓（密码是破坏性的，
  旧实现先改密码，一旦配置失败就留下「密码换了、配置还是旧的」的中间态 ✗）；临时目录 +「config 路径是目录」注入断言 ✓。
- **macOS Info.plist 版本规范化** ✓（P2-8）：Apple 只接受 **1–3 段点分整数**，旧值 `3.0.0.0-preview.5` 是
  4 段 + 预发布后缀 ✗ → 取前三个数字段（`3.0.0`），`CFBundleVersion` / `CFBundleShortVersionString` 都规范 ✓；
  断言解析后 ≤3 段且全 ASCII 数字 ✓。

### 🧪 ③ CI 外部互验（AGENTS.md §9.3）
- `preview-3.0.yml` 打包后新增两道**第三方工具**互验（P2-7，失败即红 ✓）：
  - **Linux runner**：`sha256sum -c SHA256SUMS` + `unzip -t` 每个 ZIP + `dpkg-deb -I` 每个 `.deb`；
  - **Windows runner**：`Get-FileHash`（SHA256）逐行对照 `SHA256SUMS` + `Expand-Archive` 解压测试；
  - 只跑在各自 runner 上、只用 runner 自带工具（不引入新依赖 ✓）—— 自研 SHA-256 / ZIP 不再「自洽地错」✓。

### 🧩 ④ 并发「下载并安装」的临时目录撞车（macOS CI 现形，preview.5 内修掉）
- **现象**：preview.5 首次预览发布 dispatch 上 `测试（macos-latest）` 红在
  `model::tests::install_update_downloads_verifies_and_replaces_offline`：
  `把下载文件改名为 …/sfl-gui-update-3634-…/…zip 失败: No such file or directory`。
- **根因**：GUI「下载并安装」的 staging 目录名只用 `pid + SystemTime 纳秒`；macOS 上同一 tick 内
  两个**并列测试线程**可能读到同一个纳秒值 → 撞同一个 staging 目录 → 先完成的 `remove_dir_all`
  把另一个的 `.part` 删掉 → `rename` ENOENT。不是网络问题、也不是 ZIP 问题 ✓。
- **修复**：名字再叠一个**进程内单调原子序号**（`static AtomicU64`，零新依赖 ✓）；
  `install_update_with` 改用 `staging_dir_name(pid, nonce, seq)` —— 并列调用一定互不干扰 ✓。
- **断言**：`staging_dirs_are_unique_even_within_the_same_tick`（8 线程 × 64 次，故意共用同一
  nonce，断言 512 个名字全唯一）＋ `concurrent_offline_installs_do_not_share_staging_dirs`
  （4 线程各自离线安装，断言 4 个都装对、互不串目录）✓。

### 🧪 ⑤ 自检
- `cargo test --workspace` **328 项单元 + 1 项文档测试全绿**（本机基线 315 + 1，本轮 **+13**：
  core +7、CLI +3、GUI +3）；0 warning ✓；
- `cargo build -p drcom-ui` 通过（改过界面 Rust 代码必须重建 ✓）；
- 版本号 `APP_CHANNEL_SEQ` 4 → 5（`v3.0.0.0-preview.5`）✓；
- 文档同步：`desktop/README.md`（测试数 / 状态 / **退出码表** / 外部互验说明）、`docs/PLATFORMS.md`
  （M4 状态 / 当前测试数 / 幂等 / `--prefix` / CI 外部互验）、`AGENTS.md` §9.2 测试数 + §9.5 打包命令 ✓；
- 隐私：本轮测试夹具只用合成值（`#Demo-Pwd-0000#`、GBK 样本字节），未读取 / 写入任何真机 `config.json` /
  `password.txt`，**未执行任何会动真机状态的** service / autostart / update apply 命令 ✓。
## v3.0.0.0-preview.4 (feature) — 2026-11-19 · 代号 `Altair`（牛郎星）· **3.0 预览线**

> 3.0「Altair」线的 **M4 收尾**：同目录多个程序一起替换 / 一起回滚 + GUI「版本回滚」入口。
> 仍是**预览版**（R6）：正式用户的自动升级收不到它；`main` 的 2.x 稳定线不受影响 ✓。

### 🔧 ① 多程序一起替换 / 一起回滚（不再一旧一新）
- 背景：CI 的 zip 里同时有 GUI（`stardust-flash-link-app`）与 CLI（`stardust-flash-link`）；
  上一块只换「正在运行的那个」→ 更新完同目录的另一半留在旧版本 ✗（版本号对不上，比没更新更难查）。
- `core::update_apply` 新增 `installed_programs` / `install_zip_into_dir` / `apply_plans` /
  `backup_versions` / `plan_rollback_all` / `rollback_programs`：安装与回滚都按**安装目录**工作，
  目录里原本有几个本项目程序就一起处理几个；**不凭空添加文件**（只解压了 GUI 就只换 GUI ✓）。
- 多文件是**全有或全无**：先全部只读校验 → 全部备份并 SHA-256 校验 → 全部复制到同目录临时名 →
  逐个 rename 换名；任一失败把**已经换掉的全部按相反顺序换回去** ✓
  （单测用「挡路目录」制造第 2 个文件失败，断言第 1 个文件也回到旧字节）。
- 回滚同样按备份目录恢复**全部**程序；备份里没有的程序保持当前版本不动，并在计划里写清原因 ✓。
- 安装包必须同时提供安装目录里**每一个**本项目程序 —— 只带一半的包整包拒绝（只换一半更糟 ✗）。

### 🔧 ② GUI「版本回滚」入口
- 主窗口「更新」卡新增「回滚」行：安装目录里有 `backup/<版本>/` 时显示，列出最新 3 个版本
  （标签带「界面 / 命令行」清单；没有备份就整行不出现 = 不留死按钮 ✓）；
- **两步确认**：点版本只进入确认态，再点「确认回滚」才动盘（并提示会立即重启）；
- 回滚在后台线程跑，成功后与安装走同一条重启路径（先放单实例端口 → 拉起回滚后的程序 → 旧进程退出 ✓）；
- 纯函数（`rollback_view_of` / `rollback_to_in`）全部有离线单测（临时目录 + 假 exe，不碰本机安装 ✓）。

### 🩹 ③ 顺带：macOS CI 偶发（focus_knock）
- `instance::tests::focus_knock_is_detected_once` 在 macOS runner 负载高时偶发失败（preview.3 / preview.4
  的流水线上各红过一次）：敲门是「连上 + 写完就返回」，客户端 `connect` 到 `write` 之间被调度器推迟时，
  服务端单次 200ms 读超时会把**已经连上的敲门**丢掉 —— 生产里就是「第二个实例偶尔拉不起窗口」。
- **修复**：服务端读改**有界重试**（总预算 1 秒，读到请求行 / 对方关闭 / 预算用完为止，绝不无界读）；
  测试窗口 1 秒 → 3 秒，语义仍是「这次敲门必须在有限时间内被识别」，只是宽松到不依赖调度运气 ✓。
- 预览发布说明里的「3.0 目前不做自我替换」也一并更新（现在 GUI / CLI 都能自我替换 + 回滚，见 ①②）✓。

### 🧪 ④ 自检
- `cargo test --workspace` **316 项单元 + 1 项文档测试全绿**（基线 307，本轮 **+9**：
  core `update_apply` +5、CLI +1、GUI model +3）；0 warning ✓；
- `cargo build -p drcom-ui` 通过（改过 `.slint` 与界面代码必须重建 ✓）；
- 版本号 `APP_CHANNEL_SEQ` 3 → 4（`v3.0.0.0-preview.4`）✓。

## v3.0.0.0-preview.3 (feature) — 2026-11-18 · 代号 `Altair`（牛郎星）· **3.0 预览线**

> 3.0「Altair」线（`desktop/`，Rust + Slint，零功能型第三方依赖）的 **M4 第二块：
> 自动更新的自我替换 / 回滚**。3.0 **只发预览版**（R6），正式用户的自动更新收不到它；
> `main` 的 2.x 稳定线完全不受影响 ✓。

### 🔧 ① 自我替换 / 回滚（单文件便携 exe 的就地升级）
- 新增 `core::zipread`（`zipwriter` 的只读对偶）：只收 **store ZIP**（method 8 → 中文报错拒绝），
  逐条校验 **CRC-32**，路径穿越 / 盘符 / 绝对路径 / 反斜杠 / `..` 段走白名单，条目数 / 单条目 / 总量都有上限，
  Zip64 与加密条目直接拒绝 ✓；**零新增 crate**（R1）。
- 新增 `core::update_apply`：`plan_apply` / `apply_replace` / `install_zip` / `rollback_replace` /
  `list_backups` / `cleanup_stale_files` / `restart_detached`，以及平台魔数校验
  （MZ / ELF / Mach-O）与「一层目录内挑唯一 exe」✓。
- **Windows rename 舞步**（运行中的 exe 不能删除 / 覆盖，但**可以改名**）：备份当前 exe →
  新 exe 复制到同目录临时名 → 旧 exe 改名 → 新 exe 放正式名 → 拉起新进程 → 旧进程退出；
  **任一步失败自动回滚**，连回滚都失败的极端情况会在错误里写清旧程序现在的文件名 ✓。
- **备份布局** `<安装目录>/backup/<当前版本>/<exe 名>`；`update rollback [--version V]` 回滚、
  `update backups` 列出；CLI 三个新子命令都有 `--dry-run` 出口（不动盘、逐行打印计划）✓。
- **GUI**：主窗口「更新」一行在有新版本时出现「**下载并安装**」（下载 → SHA256 → 解包 → 备份 → 换 exe），
  成功后自动重启（先放单实例端口 → 拉起新程序 → 旧进程退出）；失败给可读中文错误、按钮可重试 ✓；
  启动时清一次上次没删掉的 `.old-*` / `.incoming-*` ✓。
- 版本号 `APP_CHANNEL_SEQ` 2 → 3（`v3.0.0.0-preview.3`）✓。

### 🔒 ② 边界与隐私（硬约束照旧）
- **绝不碰用户数据目录**（`platform::data_dir()`）：下载走系统临时目录、备份只放安装目录 `backup/` ✓；
  不写注册表、不改服务、不动 2.x 的 `version.py` 与 `build-installer.yml` ✓。
- 所有错误文案都是中文可读（本块不涉及账号 / 密码 / 网关，也就没有需要脱敏的 URL）✓；
  测试夹具全是**一眼假**的合成值（只含 `MZ` / `ELF` 魔数 + 假标记），仓库内无任何凭据 ✓。
- 安装包只信**本项目 CI 用 `archive` 打的 store ZIP**（GitHub 资产名逐个对得上）；2.x 的 `*.exe` 不会被认 ✓。

### 🧪 ③ 自检
- `cargo test --workspace` **306 项单元 + 1 项文档测试全绿**（基线 272 + 1，本轮 **+34**：
  `zipread` 10 + `update_apply` 17 + `platform::spawn_detached` 1 + CLI 3 + GUI 3）✓；
- 构建：`cargo build -p drcom-ui` 通过（改过界面必须重建 ✓）；
- 真机冒烟（Windows，**临时目录模拟安装目录**，不联网、不碰本机已装程序）：`update apply --dry-run` 不动盘；
  真 apply 后 exe 内容 / 备份内容逐字节正确；`update rollback` 回到旧字节；假 ZIP 报错且不动程序 ✓。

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
