# 小米 17 无障碍服务被撤销：USB 实机诊断

后续已完成两轮重打包实测，均未解除拦截，并恢复原包。详见 [打包兼容性试验](2026-09-17-accessibility-packaging-trials.md)。

## 环境

- 系统：Android 16，OS3.0.318.0.WPCCNXM。
- 应用：支付宝基金辅助，com.goz.fundmonitor，1.0.3（versionCode 4）。
- 打包运行时：AutoX/Auto.js；targetSdk 26。
- 服务：com.goz.fundmonitor/com.stardust.autojs.core.accessibility.AccessibilityService。

## 已复现的事实

1. 从系统辅助功能 → 已下载的应用 → 支付宝基金辅助，开启服务并完成风险确认。
2. 01:58:26，服务启动，日志出现 onServiceConnected。
3. 01:58:28，小米扫描器返回 Malicious_AutoControl（规则版本 216，authority=local_apk_scanner），命中 classes2.dex 和 classes3.dex 中的特征。
4. 随后服务被解绑，enabled_accessibility_services 再次为空；dumpsys accessibility 的 Bound / Enabled / Crashed services 均为空。
5. 应用已经位于病毒扫描白名单；病毒扫描设置中的“风险应用检测”和“支付环境监测”原本已关闭。这些设置未阻止上述扫描和撤销。
6. ACCESS_RESTRICTED_SETTINGS 为 default，存在拒绝记录；但本次从系统界面能够完成开启，随后扫描撤销是已复现的直接阻塞点。

## 判断与限制

当前无法通过常规开启和已有扫描白名单恢复服务。日志命中 APK 代码特征，尚未反编译确认具体命中代码；不能断言一定来自 AutoX 运行时，也不能仅凭该扫描结果认定项目存在恶意行为。

本次未运行采集或交易，未更改项目业务代码，未卸载应用或清除数据，未修改全局安全设置。结束检查时无障碍仍未启用。

## 后续处理

- 向小米用户反馈提交误报复核，附包名、版本、系统版本、上述规则名和复现步骤。提交 APK 前应确认其中是否包含个人配置或密钥。本次未提交反馈或上传 APK。
- 开发侧审核打包模板和运行时，减少无关权限及无障碍能力，将操作范围限定于实际业务所需应用；评估维护中的运行时或专用原生实现。需要新包实机验证，不能承诺仅更新运行时即可解除拦截。
- 不应通过修改包名、混淆特征等方式掩盖被报代码；应核查并处理实际行为及误报原因。

可用于反馈的文字：

> 小米 17，Android 16 / OS3.0.318.0.WPCCNXM，个人开发应用“支付宝基金辅助”com.goz.fundmonitor 1.0.3。用户主动在系统设置授予无障碍权限后，服务约两秒内被自动撤销。日志显示 local_apk_scanner 命中 Malicious_AutoControl（规则版本 216），VirusScanJobService 扫描后服务被解绑。应用已加入病毒扫描白名单，仍可复现。应用使用 AutoX/Auto.js 实现用户主动发起的界面自动化，请协助复核分类，并说明应整改的具体行为或可用的应用级信任方式。
