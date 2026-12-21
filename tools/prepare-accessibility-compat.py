"""Narrow an apktool-decoded AutoX package for a local compatibility trial.

Preserves package identity, versionCode, DEX files and bundled business scripts.
The original APK and signing certificate must be retained before installation.
This is a permissions experiment, not a guaranteed fix for scanner classification.
"""
import argparse
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

ANDROID = "http://schemas.android.com/apk/res/android"
A = "{" + ANDROID + "}"
ET.register_namespace("android", ANDROID)
KEEP_PERMISSIONS = {
    "android.permission.READ_EXTERNAL_STORAGE",
    "android.permission.WRITE_EXTERNAL_STORAGE",
    "android.permission.SYSTEM_ALERT_WINDOW",
    "android.permission.FOREGROUND_SERVICE",
    "android.permission.POST_NOTIFICATIONS",
    "android.permission.WAKE_LOCK",
    "android.permission.VIBRATE",
}


def prepare(root: Path, version_name: str):
    manifest_path = root / "AndroidManifest.xml"
    tree = ET.parse(manifest_path)
    manifest = tree.getroot()
    if manifest.get("package") != "com.goz.fundmonitor":
        raise ValueError("Unexpected input package")
    removed = []
    for node in list(manifest):
        if node.tag.startswith("uses-permission"):
            name = node.get(A + "name")
            if name not in KEEP_PERMISSIONS:
                removed.append(name)
                manifest.remove(node)
    app = manifest.find("application")
    app.set(A + "usesCleartextTraffic", "false")
    for service in list(app.findall("service")):
        if service.get(A + "name") == "com.stardust.notification.NotificationListenerService":
            app.remove(service)
    tree.write(manifest_path, encoding="utf-8", xml_declaration=True)

    configs = list((root / "res").glob("xml*/accessibility_service_config.xml"))
    if not configs:
        raise ValueError("Accessibility service configuration missing")
    for path in configs:
        tree = ET.parse(path)
        config = tree.getroot()
        config.set(A + "packageNames", "com.eg.android.AlipayGphone,com.goz.fundmonitor")
        config.set(A + "accessibilityEventTypes",
                   "typeWindowStateChanged|typeWindowContentChanged|typeViewScrolled|typeWindowsChanged")
        config.set(A + "accessibilityFeedbackType", "feedbackGeneric")
        config.set(A + "notificationTimeout", "100")
        config.set(A + "accessibilityFlags",
                   "flagIncludeNotImportantViews|flagReportViewIds|flagRetrieveInteractiveWindows")
        config.set(A + "canRequestFilterKeyEvents", "false")
        config.set(A + "canRequestEnhancedWebAccessibility", "false")
        tree.write(path, encoding="utf-8", xml_declaration=True)

    metadata_path = root / "apktool.yml"
    metadata = metadata_path.read_text(encoding="utf-8")
    metadata = re.sub(r"(?m)^  versionName:.*$", "  versionName: " + version_name, metadata)
    metadata_path.write_text(metadata, encoding="utf-8")
    project_path = root / "assets/project/project.json"
    project = json.loads(project_path.read_text(encoding="utf-8"))
    project["versionName"] = version_name
    project["launchConfig"]["serviceDesc"] = (
        "用于用户主动发起的支付宝基金页面采集与操作；接收支付宝和本应用的界面事件，"
        "不申请短信、通讯录、定位、录音或通知读取权限。"
    )
    project_path.write_text(json.dumps(project, ensure_ascii=False, indent=2), encoding="utf-8")
    report = {
        "versionName": version_name,
        "removedPermissions": removed,
        "retainedPermissions": [n.get(A + "name") for n in manifest if n.tag.startswith("uses-permission")],
        "serviceConfigs": [str(p.relative_to(root)) for p in configs],
        "removedNotificationListener": True,
        "businessScriptAndDexUnchanged": True,
    }
    (root.parent / (root.name + "-changes.json")).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Removed {len(removed)} permissions; retained {len(report['retainedPermissions'])}; narrowed {len(configs)} service configs.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("decoded", type=Path)
    parser.add_argument("--version-name", default="1.0.3-compat1")
    args = parser.parse_args()
    prepare(args.decoded, args.version_name)
