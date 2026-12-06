Windows 安装程序 **v{{VERSION}} "{{CODENAME}}"（{{CODENAME_CN}}）** · {{DATE}} · Inno Setup 自动构建（内嵌 Python，目标机无需预装）
<!-- RELEASE-TITLE: v{{VERSION}} — 日志页可临时切 DEBUG：最长 10 分钟自动回落到 INFO -->

> **一句话**：排障时可以在日志页把运行时级别临时切到 **DEBUG**（以前筛 DEBUG 永远是空的），
> **最长 10 分钟自动回落到 INFO**，不用怕忘了关把日志刷爆；工具栏会显示剩余时间，到点自动刷新回 INFO。
> 接口只增不改，配置结构 / 服务名 / 安装路径都没动 ✓。

## 🛠 本版更新

### ① 运行时日志级别开关（DEBUG，自动回落）
- 服务端提供 `set_log_level()`：只接受 DEBUG / INFO / WARNING / ERROR / CRITICAL；
  默认 10 分钟（`LOG_LEVEL_AUTO_REVERT_SEC = 600`）到点由计时器自动回 INFO，时长夹在 1 分钟~1 小时。
- 新增只增接口：`GET /api/log_level`（当前级别 / 剩余秒数 / 到期时间）、
  `POST /api/log_level {"level": "debug"}`（沿用既有三道请求校验与 1MB 请求体上限）。
- 日志页工具栏加「日志级别 INFO / DEBUG」下拉 + 剩余时间倒计时；等级筛选新增 **DEBUG** chip。
- 服务未就绪时 GET 返回 `available: false`、POST 返回 503 —— 不会把日志页打成 500。

### ② 没有其他行为变化
- 默认级别仍是 INFO；DEBUG 行同样进轮转（5 MB × 3），日志不会无限增长。
- 接口 / 配置 / 服务名 / 安装路径 / 升级链路均未改动。

## ⚠️ 升级前须知

- **升级不覆盖用户数据**：`config.json`、`password.txt`（含方案专属 `password.<方案名>.txt`）与 `logs\` 都保留。
- **服务名与安装路径不变**：仍是 `DrcomAutoLogin` 与 `%ProgramFiles%\DrcomAutoLogin`。
- 升级后默认 INFO；需要 DEBUG 时在「日志」页临时切换即可（会自动回落）。

## 📦 安装包

| 项 | 值 |
| --- | --- |
| 文件名 | `{{ASSET}}` |
| 大小 | {{SIZE}} 字节（约 {{SIZE_MB}} MB） |
| SHA-256 | `{{SHA256}}` |
| 构建提交 | `{{SHA}}` · [构建运行]({{RELEASE_URL}}) |

## 🔍 与上一版对比

- 完整对比：[{{PREV_VERSION}}…{{VERSION}}]({{COMPARE_URL}})
- 逐条变更：[CHANGELOG]({{CHANGELOG_URL}})

> 本发布说明由 CI 从仓库模板渲染（版本 / 大小 / SHA-256 / 日期均自动注入）；
> 安装被 Windows 拦截时请看 [`docs/SIGNING.md`](https://github.com/{{REPO}}/blob/main/docs/SIGNING.md)。
