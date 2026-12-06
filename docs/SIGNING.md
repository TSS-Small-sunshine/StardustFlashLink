# 安装 / 运行被 Windows 拦截怎么办（SmartScreen / 智能应用控制 / Defender）

> 适用：Windows 10 / 11。本文区分「**本机自用**」与「**分发给别人**」两种场景 —— 结论完全不同，
> 不要为了本机自用去买证书，也不要以为「关掉 SmartScreen」就能让同学不被拦。

## 0. 先分清是哪一种「拦截」

| 现象（中文 Windows） | 是谁 | 怎么确认 | 根因 |
| --- | --- | --- | --- |
| 「Windows 已保护你的电脑」/「Windows 阻止了此应用」 | **SmartScreen**（基于信誉） | 下载的 exe 右键 → 属性 → 底部有「安全：此文件来自其他计算机…」+「解除锁定」 | 文件带 MOTW 标记且发布者无声誉 |
| 「智能应用控制已阻止此应用」/ 设置里能搜到「智能应用控制」 | **Smart App Control（SAC，智能应用控制）** | 设置 → 隐私和安全性 → Windows 安全中心 → 应用和浏览器控制 → **智能应用控制**（显示「评估 / 开启 / 关闭」） | Win11 新机默认「评估」；未签名/无信誉的应用会被拦 |
| Defender 报毒 / 直接隔离 | **Microsoft Defender 防病毒** | Windows 安全中心 → 病毒和威胁防护 → 保护历史记录 | 启发式/误报 |
| 单位/学校电脑提示「由组织管理」、应用被策略拦 | **WDAC / AppLocker**（企业策略） | 设置里「你的组织已管理此设备」；`Get-CimInstance -Namespace root/Microsoft/Windows/DeviceGuard -ClassName Win32_DeviceGuard` | 管理员下发的应用控制策略，用户无法自行关闭 |

> 命令行快速看一眼 SAC 状态（0=关闭 / 1=强制 / 2=评估）：

```powershell
reg query "HKLM\SYSTEM\CurrentControlSet\Control\CI\Policy" /v VerifiedAndReputablePolicyState
```

## 1. 本机自用：不需要买证书

### 1.1 SmartScreen（Windows 已保护你的电脑）

- **一次性解除**：右键安装包 → **属性** → 勾选 **解除锁定** → 确定，再运行；或 PowerShell：`Unblock-File .\StardustFlashLink-Setup-vX.Y.Z.exe`。
- 也可以点「更多信息」→「仍要运行」；这只是放行这一个文件，不改变全局设置。

### 1.2 智能应用控制（SAC）

- 设置 → 隐私和安全性 → Windows 安全中心 → 应用和浏览器控制 → **智能应用控制** → 设为 **关闭**。
- ⚠️ SAC 一旦关闭，**没有「重新开启」按钮**（微软设计：要恢复只能重装 Windows）。关之前请想清楚 ——
  它是一层真实防护，关掉后未知来源的程序会更容易运行。
- 只想临时跑一次：在 SAC 弹窗里如果有「仍要运行」就点它；没有的话只能关 SAC。

### 1.3 Defender 误报

- Windows 安全中心 → 病毒和威胁防护 → 保护历史记录 → 找到被隔离的文件 → **还原**；
- 同时把样本提交给微软复核（通常 24–72 小时）：<https://www.microsoft.com/en-us/wdsi/filesubmission>；
- 提交后误报被修正，所有用户的拦截都会消失（这是**唯一治本**的免费路径）。

## 2. 分发给别人：建议做代码签名（回答「我要做签名吗」）

**一句话**：你自己用，不用买；**要让同学不关 SAC / 不点「仍要运行」就能装，代码签名是唯一长期方案**。
签名不能 100% 保证不被杀软误报，但它是 SmartScreen 与 SAC 信任链的入口：

| 方案 | SmartScreen | SAC | 成本 / 门槛 | 适合 |
| --- | --- | --- | --- | --- |
| 不签名 | 每个新用户都提示「未知发布者」，需手动「仍要运行」 | 新机「评估/开启」时可能直接拦 | 0 | 只给自己 / 小范围测试 |
| 自签名证书 | ❌ 仍提示（不在受信任根） | ❌ 不认 | 0 | 仅公司内网 + 手动装根证书，**不推荐对外** |
| OV 代码签名证书 | ✅ 有签名但**需要积累声誉**（初期仍可能提示） | ✅ 已签名应用更容易放行 | ~$200–400/年 + 硬件令牌 | 个人/小团队 |
| EV 代码签名证书 | ✅ **立即**通过（微软给 EV 即时信誉） | ✅ | ~$300–600/年 + 硬件令牌/云 HSM | 对外分发、想省用户操作 |
| Azure Trusted Signing | ✅（同证书信誉） | ✅ | 约 $9.99/月，需身份/组织资质（地区与个人资格以微软页面为准） | 有 Azure 账号、能过资质审核 |

> 2023 年起 CA/B 论坛要求代码签名私钥放在 **FIPS 140-2 硬件令牌 / 云 HSM** 里，
> 不再给「.pfx 随便拷」的普通 OV 证书；买之前先问清「是否含令牌 / 云签名」。

### 2.1 本项目已支持「可选签名」

**本地构建**（`packaging\build.ps1`）—— 没配证书时行为不变（只提示、照常出包）：

```powershell
# 方式 A：pfx 文件
$env:DRCOM_SIGN_PFX      = "D:\cert\codesign.pfx"
$env:DRCOM_SIGN_PASSWORD = "<pfx 密码>"
# 方式 B：证书已装进当前用户/计算机证书存储（推荐硬件令牌）
$env:DRCOM_SIGN_THUMBPRINT = "<证书指纹 SHA1>"
# 可选（默认 DigiCert 时间戳）
$env:DRCOM_SIGN_TIMESTAMP = "http://timestamp.digicert.com"
packaging\build.bat
```

脚本会在 ISCC 出包后自动 `signtool sign /fd sha256 /tr <时间戳> /td sha256`，并 `signtool verify /pa` 校验；
签名失败会**让构建失败**（避免「以为签了其实没签」）。

**CI 发版**（`.github/workflows/build-installer.yml`）—— 在仓库 Settings → Secrets and variables → Actions 里配两个 secret 即可，**不配就跳过**：

| Secret | 值 |
| --- | --- |
| `DRCOM_SIGN_PFX_BASE64` | `.pfx` 文件的 **base64**（PowerShell：`[Convert]::ToBase64String([IO.File]::ReadAllBytes("codesign.pfx"))`） |
| `DRCOM_SIGN_PASSWORD` | pfx 密码 |

> 云 HSM / 硬件令牌（EV 常见）**不能**导出 pfx → CI 里无法用 pfx 签名，需改用 Azure Trusted Signing 或
> 本地构建 + 手动发版。pfx 属于高敏文件：**永远不要提交到仓库**（`.gitignore` 已忽略 `*.pfx` / `*.p12`）。

### 2.2 签名后自检

```powershell
Get-AuthenticodeSignature .\packaging\output\StardustFlashLink-Setup-vX.Y.Z.exe | Format-List Status,StatusMessage,SignerCertificate
# Status 应为 Valid（离线时看 StatusMessage 是否 Timestamped）
```

## 3. 如果还是被拦

1. 确认拦截的是哪一类（见 §0）—— 企业 WDAC 只能让管理员放行，用户关不掉；
2. SmartScreen 新证书有声誉积累期（OV）：可同时向微软提交样本加速 / 等下载量上来；
3. Defender 误报按 §1.3 提交样本；
4. 校内统一部署：把「发布者证书指纹」交给学校 IT，让 WDAC/AppLocker 加一条发布者规则（签名是前提）。

## 4. 不变量

- 签名只改变安装包的外部签名，**不改**服务名 / `AppId` / 安装路径 / 配置结构 / 升级链路（I1 / I7 / I8 / I10）。
- 证书与密码**永不入库**、不进日志、不进诊断包；CI 只从 secrets 读。
- 未配置签名时构建 / 发布**行为与之前完全一致**（开源用户零影响）。
