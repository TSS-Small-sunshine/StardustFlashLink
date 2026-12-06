Windows 安装程序 **v{{VERSION}} "{{CODENAME}}"（{{CODENAME_CN}}）** · {{DATE}} · Inno Setup 自动构建（内嵌 Python，目标机无需预装）
<!-- RELEASE-TITLE: v{{VERSION}} — 日志行加毫秒与线程名：同一秒内也能看清是谁写的 -->

> **一句话**：日志行格式升级到 v2 —— 每行带**毫秒 + 线程名**（`[时间.毫秒] [级别] [thread: 线程名] 消息`），
> 同一秒内多行可排序、排障时一眼看出发起检查 / 登录的到底是 `startup-trigger`、`periodic-check` 还是 Web 请求。
> 读取侧在上一版已经先兼容两种格式（旧日志照常解析、面板统计不断档）；接口 / 配置 / 服务名 / 安装路径都没动 ✓。

## 🛠 本版更新

### ① 日志行格式 v2：毫秒 + 线程名
- 业务日志 `campus_login.log` 每行变成：
  `[2026-12-07 06:15:11.852] [INFO] [thread: startup-trigger] 开始检查 (reason=startup)`
- 解决什么问题：四条线程写同一条流，旧格式只有秒、没有线程 -> 同一秒内的多行无法排序、无法归因。
- 兼容性：
  - 升级前写下的旧格式（v1）行照常解析、照常统计；
  - 面板的等级筛选 / 关键字过滤 / 配色不受影响；
  - 连接质量统计（`avg_attempts` / 在线率 / 掉线重登次数）端到端验证**不变**（本版有写读端联合断言）。

### ② 无其他行为变化
- 日志内容（消息正文）不变；只是行首多了毫秒与线程段。
- 接口、配置结构、密码文件、服务名与安装路径、自动升级链路均未改动。

## ⚠️ 升级前须知

- **升级不覆盖用户数据**：`config.json`、`password.txt`（含方案专属 `password.<方案名>.txt`）与 `logs\` 都保留。
- **服务名与安装路径不变**：仍是 `DrcomAutoLogin` 与 `%ProgramFiles%\DrcomAutoLogin`。
- 旧日志不会迁移：升级后的新行是 v2，历史行保持 v1；两种都能解析，面板统计照常。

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
