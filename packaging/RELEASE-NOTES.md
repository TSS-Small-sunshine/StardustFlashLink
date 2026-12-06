Windows 安装程序 **v{{VERSION}} "{{CODENAME}}"（{{CODENAME_CN}}）** · {{DATE}} · Inno Setup 自动构建（内嵌 Python，目标机无需预装）
<!-- RELEASE-TITLE: v{{VERSION}} — 装不上/被 Windows 拦？先分清是哪一种拦截；附可选代码签名（config 与接口未动） -->

> **一句话**：本版不改变功能，做两件「发出去能不能装」的事 —— ① 日志格式 v2 的**读端先兼容**（毫秒 + 线程段，
> 为写端铺路；顺序反了面板统计会静默归零）；② 安装被 **SmartScreen / 智能应用控制（SAC）/ Defender 误报 /
> 企业 WDAC** 拦截时怎么处置，以及**要不要做代码签名**（自用不用、分发给别人建议做）—— 构建脚本与 CI 已支持
> 可选签名，不配证书时行为完全不变。

## 🛠 本版更新

### ① 日志格式 v2 读端兼容（为写端铺路）
- 面板统计的解析器现在同时认两种日志行：
  - v1：`[YYYY-MM-DD HH:MM:SS] [LEVEL] 消息`
  - v2：`[YYYY-MM-DD HH:MM:SS.mmm] [LEVEL] [thread: 线程名] 消息`
- **只改读端**：写端（加毫秒与线程段）留到下一批，且顺序不能反；同一批事件两种格式的统计结果逐项相等（有断言）。

### ② 安装被 Windows 拦截的处置 + 可选代码签名
- 新增 [`docs/SIGNING.md`](https://github.com/{{REPO}}/blob/main/docs/SIGNING.md)：
  先分清 SmartScreen / 智能应用控制（SAC）/ Defender 误报 / 企业 WDAC 四种拦截，再按「本机自用」与
  「分发给别人」给不同解法，附 OV / EV / 自签名 / Azure Trusted Signing 的对比与成本。
- `packaging\build.ps1` 与 CI 支持**可选签名**（`signtool` + 时间戳 + `verify`）：
  没配证书只提示、出包行为与之前完全一致；证书与密码永不入库。
- README 常见问题新增 Q7；`.gitignore` 忽略 `*.pfx` / `*.p12` / `*.pvk`。

## ⚠️ 升级前须知

- **升级不覆盖用户数据**：`config.json`、`password.txt`（含方案专属 `password.<方案名>.txt`）与 `logs\` 都保留。
- **服务名与安装路径不变**：仍是 `DrcomAutoLogin` 与 `%ProgramFiles%\DrcomAutoLogin`。
- 接口、配置结构、升级链路均未改动；日志格式 v2 只改了「读端能认」，写端仍是 v1。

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
> 安装被拦截时请先看 [`docs/SIGNING.md`](https://github.com/{{REPO}}/blob/main/docs/SIGNING.md)（分清是哪一种拦截）。
