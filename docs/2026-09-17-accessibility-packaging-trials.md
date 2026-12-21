# 小米 17 打包兼容性试验

目的：验证精简权限及升级官方 AutoX 模板能否解决无障碍服务被小米撤销的问题。所有 APK、下载依赖和设备日志保存在 git 忽略的 `release/accessibility-compat/`。

## 保留数据的条件

- 从已安装应用提取 `original-1.0.3.apk` 作为回退包。
- 测试包维持 `com.goz.fundmonitor` 和 versionCode 4，以便原包能够覆盖恢复。
- 使用 AutoX 上游 `tiny-sign-0.9.jar` 默认签名器，校验签名证书与原包一致：`e1f6edb5a65a79e69f9f41a44b3b5d5bb95954b34d320a52d3f7b63e647b0a43`。
- 安装使用 `adb install -r`，没有卸载、清除数据、运行基金采集或交易。
- 业务脚本使用已安装 APK 内的 `assets/project/main.js`，未替换为工作区其他版本。

## 第一轮：1.0.3-compat1

原 AutoX 6.5.5 运行时，移除 180 项权限，保留文件读写、悬浮窗、前台服务、振动和唤醒锁共 6 项权限。

移除通知监听服务；无障碍事件包名限制为支付宝与本应用，只接收窗口变化、内容变化、滚动和窗口列表变化事件，移除按键过滤能力。

原包的三个 DEX 文件及业务脚本逐字节保持一致。重新签名后通过 apksigner 校验及覆盖安装。

**结果：失败。** 02:14:14 服务连接，日志确认 packageNames 和事件类型已收窄；02:14:15 再次命中 `Malicious_AutoControl`（规则版本 216），随后 enabled / bound 服务为空。单独精简权限和无障碍配置不足以恢复。

重打包时曾因缺少 `META-INF/services` 导致 Kotlin BuiltInsLoader 启动异常，补回原 APK 的非签名 META-INF 内容后启动恢复正常。不能把整个 META-INF 目录都丢弃。

## 第二轮：1.0.3-compat2

使用 [AutoX 官方 6.6.8 发布包](https://github.com/autox-community/AutoX/releases/tag/v6.6.8) 内的 `assets/template.apk`。完整使用该模板 DEX，保留业务脚本与签名；采用模板 targetSdk 28，继续精简权限。

**结果：失败。** 02:22:15 服务连接，02:22:15.958 小米扫描器仍命中 `Malicious_AutoControl`（规则版本 216），02:22:16 扫描结束后服务被撤销，enabled / bound / crashed 均为空。新版模板中的 DEX 与官方模板逐字节一致；业务脚本与原包逐字节一致。替换为 6.6.8 运行时仍不能解决本机拦截。

## 最终状态

两轮均完成了构建、签名校验、保留数据覆盖安装、启动和无障碍服务验证。没有测试或执行基金买卖。

已覆盖恢复原版 1.0.3，versionCode 4、targetSdk 26、appId 10363。手机已安装 APK 与本地备份 SHA-256 一致：`4ca290fc5f3594754aec79182977d34e2cceef62bdc69b339d52f36118bb0a9f`。没有卸载或清除应用数据。无障碍问题仍未解决。

结论仅覆盖以上两种实测方案，不能推断所有运行时版本都不可用。当前证据支持继续做小米误报复核，或开发权限及功能明确受限的专用实现；不应把这两个失败测试包当成修复版本分发。

## 辅助脚本

- `tools/prepare-accessibility-compat.py`：处理 apktool 解码目录中的权限、无障碍 XML 和版本标签。新版模板需要先装配原项目并设置包名。
- `tools/SignAutoXCompat.java`：调用原版 TinySign；需 tiny-sign、commons-io、commons-codec 依赖。
- `tools/restore-apk-metadata.py`：签名后、zipalign 前补回原运行时非签名 META-INF 文件，然后再次使用 apksigner 校验。

这些是本地诊断工具，测试产物不是已经验证可用的正式发行版。AutoX 原包使用公开默认测试证书；这里沿用证书仅为数据保留与回退，独立正式发行应另行规划专属签名迁移。
