# 小米 17 自动化兼容包

为现有 `com.goz.fundmonitor` 接入用户授权的 Shizuku UserService / Android UiAutomation。保留原 APK 的业务脚本、包名、签名和 versionCode；脚本使用的选择器、点击、滑动及返回接口改由新后台实现。

## 使用

1. 安装官方 Shizuku 并启动服务。
2. 打开基金辅助，首次允许 Shizuku 授权。连接成功后进入原主界面。
3. 使用“刷新持仓”采集。手机需要解锁，采集时保持支付宝可见。
4. 手机重启后重新启动 Shizuku，再打开基金辅助。

小米在覆盖安装后可能重置悬浮窗权限。本次设备上已恢复此权限；若之后重装出现悬浮窗提示，按应用引导授权。授权的 USB 调试环境也可执行 `adb -s debfb5ac shell appops set com.goz.fundmonitor SYSTEM_ALERT_WINDOW allow`，再退出重开应用。

当前电脑可以运行：

```powershell
powershell -ExecutionPolicy Bypass -File tools/automation-bridge/start.ps1
```

脚本根据设备实际安装路径启动 Shizuku 13.6 的官方启动程序，并打开应用。它不安装 APK，不清除数据。

## 构建

```powershell
python tools/automation-bridge/build.py
# 仅修改 Java/JS 时，可复用上次编译的 manifest/resources：
python tools/automation-bridge/build.py --reuse-resources
```

需要 Android SDK 36、Build Tools 36、JDK 21，以及本地 `release/` 中的原 APK 和依赖：

- `release/accessibility-compat/original-1.0.3.apk`
- 同目录的 Apktool 3.0.3、TinySign 0.9、commons-io、commons-codec、SignAutoXCompat.class
- `release/automation-bridge/deps/{api,provider,aidl,shared}.jar`，来自官方 Shizuku API 13.1.5 AAR 的 classes.jar

产物：`release/automation-bridge/fundmonitor-1.0.3-automation1.apk`。

```powershell
F:\android-sdk\platform-tools\adb.exe -s debfb5ac install -r --bypass-low-target-sdk-block release/automation-bridge/fundmonitor-1.0.3-automation1.apk
```

`--reuse-resources` 只适用于 manifest 和资源没有变化的后续构建。修改权限、Activity 或 provider 后应完整构建。构建保留原来的三个 DEX，并校验它们逐字节一致；新增实现位于 classes4.dex。

AutoX 根据 `build.build_id` 决定是否更新私有目录内缓存的脚本。构建以脚本内容生成新的 build_id，避免覆盖安装后继续运行旧脚本。应用配置使用原来的 storages，持仓仍存原来的 Download/alipay_funds.json。

### 在 macOS 上只重打包脚本

仅修改 `main.js` 时，无需 Android SDK，可直接在 macOS 上用 `build-mac.py` 从手机已装 APK 提取底包并重签（改 Java / manifest / 资源仍需用上面的 Windows `build.py`）：

```bash
# 仅打包并执行 4 项核对（默认不安装，产物与依赖放在被忽略的 release/mac-build/）
python3 tools/automation-bridge/build-mac.py

# 核对全部通过后保留数据覆盖安装（可按需加 --serial <serial> 或 --java-home <jdk>）
python3 tools/automation-bridge/build-mac.py --install
```

前置条件：本机已装 OpenJDK 17+ 与 `adb`，手机已通过无线/USB 调试连接且已安装 `com.goz.fundmonitor`（底包自动取自手机，首次运行会自动下载并校验 TinySign 0.9 及 Maven 依赖）。

注意事项：
- 覆盖安装要求签名证书 SHA-256 与底包一致，脚本在安装前会强制校验 4 项门槛；失败时切勿卸载或 `pm clear`。
- 手机端桥进程 `com.goz.fundmonitor:fund_automation` 会独占 UiAutomation；如需用 `adb shell uiautomator dump` 导出控件树排查页面，需先结束该进程（重新打开基金辅助会自动重建）。

## 实现与限制

- 应用通过 Binder 调用 Shizuku UserService。Android SELinux 禁止普通应用直接连接 shell 进程的本地套接字；套接字仅保留用于已授权 ADB 调试。
- UserService 检查调用 UID，执行系统操作前清除 Binder 调用身份，随后恢复。没有网络监听或任意 shell 执行接口。
- 页面读取与操作限于基金辅助和支付宝。密码控件不返回内容。节点点击检查前台包名、节点内容和有效期。
- 移除原包的普通无障碍服务声明，因此该模式不依赖无障碍开关。
- UiAutomation 是设备上的共享资源；其他 UI 自动化工具可能与它冲突。
- Shizuku 重启后，旧 daemon 可能仍存活。新后台只在核对本应用 UID 后，通过私有调试接口关闭本应用旧实例，再建立新连接。
- 原交易代码保留，真实下单和支付流程不属于兼容性验证范围。

## 2026-10-10 实机验证

设备：小米 17 / Android 16 / HyperOS 3，未 Root。安装版本 `1.0.3-automation1`，versionCode 4。

- 应用内连续完成三轮持仓采集，均为 40 只基金，金额合计与页面总额一致。
- 第二轮包含从理财页进入基金持有页的自动导航。
- 最后一轮在重启 Shizuku、强制结束应用并重新打开后完成；旧后台退出，只有一个新后台进程。
- 采集结果保存成功并返回主界面，无障碍服务列表始终为空。
- 原三个运行时 DEX 逐字节保留；业务脚本在统一换行符后保持不变，前面增加适配器。
- APK 签名验证通过。SHA-256：`0fe3a26e62f962aead78d3d40b89cd5cb9790a81b979138d1756c11c7f0bba5f`。
- 未执行真实买卖、支付，也未重启整台手机。

不含账户明细的验证摘要位于 `release/automation-bridge/verification.json`。调试截图和持仓样本只在被 Git 忽略的 `release/` 中。

## 回退

使用原 APK 覆盖安装，保留应用数据；不要卸载或清除数据：

```powershell
F:\android-sdk\platform-tools\adb.exe -s debfb5ac install -r --bypass-low-target-sdk-block release/accessibility-compat/original-1.0.3.apk
```

回退前在 Shizuku 中停止此应用的后台服务。原 APK 的无障碍限制仍可能存在。

## 参考

- [Shizuku 官方使用指南](https://shizuku.rikka.app/zh-hans/guide/setup/)
- [Shizuku API 和 UserService 文档](https://github.com/RikkaApps/Shizuku-API)
- [GKD 1.12.1 的 UiAutomation 实现](https://github.com/gkd-kit/gkd/blob/v1.12.1/app/src/main/kotlin/li/songe/gkd/shizuku/AutomationService.kt)
- [AutoX 的脚本缓存更新逻辑](https://github.com/autox-community/AutoX/blob/master/inrt/src/main/java/com/stardust/auojs/inrt/launch/AssetsProjectLauncher.kt)
