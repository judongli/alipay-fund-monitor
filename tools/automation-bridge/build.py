"""Build the locally backed-up AutoX app with a Shizuku/UiAutomation backend.

Uses official Android SDK tools, Shizuku 13.1.5 AARs and the original matching
AutoX signing certificate. All outputs and dependencies stay under release/.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parents[2]
SOURCE = Path(__file__).resolve().parent
ANDROID = "{http://schemas.android.com/apk/res/android}"
ET.register_namespace("android", ANDROID[1:-1])


def run(*args):
    subprocess.run([str(a) for a in args], check=True, cwd=ROOT)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--sdk", type=Path, default=Path("F:/android-sdk"))
    p.add_argument("--java", type=Path, default=Path("C:/Program Files/Java/jdk-21/bin"))
    p.add_argument("--reuse-resources", action="store_true", help="Reuse previously built manifest/resources when changing only Java or JS")
    args = p.parse_args()
    output = ROOT / "release/automation-bridge"
    old = ROOT / "release/accessibility-compat"
    original = old / "original-1.0.3.apk"
    deps = output / "deps"
    build = args.sdk / "build-tools/36.0.0"
    android = args.sdk / "platforms/android-36/android.jar"
    classes = output / "all-classes"
    classes.mkdir(parents=True, exist_ok=True)
    jars = [deps / (n + ".jar") for n in ("api", "provider", "aidl", "shared")]
    run(args.java / "javac.exe", "-encoding", "UTF-8", "-source", "8", "-target", "8", "-Xlint:-options",
        "-cp", os.pathsep.join(str(x) for x in [android] + jars), "-d", classes,
        *SOURCE.glob("*.java"))
    run(args.java / "jar.exe", "cf", output / "bridge-all.jar", "-C", classes, ".")
    dex = output / "dex"
    dex.mkdir(exist_ok=True)
    run(build / "d8.bat", "--lib", android, "--min-api", "26", "--output", dex, output / "bridge-all.jar", *jars)
    decoded = output / "decoded"
    if not decoded.exists():
        run(args.java / "java.exe", "-jar", old / "apktool.jar", "d", "-s", original, "-o", decoded)
    if len(list(dex.glob("classes*.dex"))) != 1:
        raise RuntimeError("Expected one additional DEX")
    shutil.copy2(dex / "classes.dex", decoded / "classes4.dex")
    manifest = ET.parse(decoded / "AndroidManifest.xml")
    root = manifest.getroot()
    if root.get("package") != "com.goz.fundmonitor":
        raise RuntimeError("Unexpected original package")
    # Permissions actually used by the app UI, local files and authorized Shizuku.
    keep = {"android.permission.READ_EXTERNAL_STORAGE", "android.permission.WRITE_EXTERNAL_STORAGE",
            "android.permission.SYSTEM_ALERT_WINDOW", "android.permission.FOREGROUND_SERVICE",
            "android.permission.VIBRATE", "android.permission.WAKE_LOCK",
            "moe.shizuku.manager.permission.API_V23"}
    for entry in list(root):
        if entry.tag.startswith("uses-permission") and entry.get(ANDROID + "name") not in keep:
            root.remove(entry)
    if not any(x.get(ANDROID + "name") == "moe.shizuku.manager.permission.API_V23" for x in root.findall("uses-permission")):
        root.insert(0, ET.Element("uses-permission", {ANDROID + "name": "moe.shizuku.manager.permission.API_V23"}))
    app = root.find("application")
    for service in list(app.findall("service")):
        if service.get(ANDROID + "permission") in {"android.permission.BIND_ACCESSIBILITY_SERVICE", "android.permission.BIND_NOTIFICATION_LISTENER_SERVICE"}:
            app.remove(service)
    starter_name = "com.goz.fundbridge.StarterActivity"
    starter = next((x for x in app.findall("activity") if x.get(ANDROID + "name") == starter_name), None)
    if starter is None:
        starter = ET.SubElement(app, "activity", {ANDROID + "name": starter_name, ANDROID + "exported": "true",
                                  ANDROID + "theme": "@android:style/Theme.Material.Light.NoActionBar"})
        for activity in app.findall("activity"):
            if activity is starter:
                continue
            for f in list(activity.findall("intent-filter")):
                if any(c.get(ANDROID + "name") == "android.intent.category.LAUNCHER" for c in f.findall("category")):
                    activity.remove(f)
                    starter.append(f)
    if not any(x.get(ANDROID + "name") == "rikka.shizuku.ShizukuProvider" for x in app.findall("provider")):
        ET.SubElement(app, "provider", {ANDROID + "name": "rikka.shizuku.ShizukuProvider",
            ANDROID + "authorities": "com.goz.fundmonitor.shizuku", ANDROID + "multiprocess": "false",
            ANDROID + "enabled": "true", ANDROID + "exported": "true",
            ANDROID + "permission": "android.permission.INTERACT_ACROSS_USERS_FULL"})
    manifest.write(decoded / "AndroidManifest.xml", encoding="utf-8", xml_declaration=True)
    with zipfile.ZipFile(original) as z:
        config = json.loads(z.read("assets/project/project.json"))
        main_script = z.read("assets/project/main.js").decode("utf-8")
    config["versionName"] = "1.0.3-automation1"
    config["launchConfig"]["permissions"] = ["draw_overlay"]
    config["launchConfig"]["hideAccessibilityServices"] = True
    config["launchConfig"]["serviceDesc"] = "用户通过 Shizuku 启动的本地自动化服务"
    project = decoded / "assets/project"
    (project / "project.json").write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")
    if not main_script.startswith('"ui";'):
        raise RuntimeError("Unexpected main script directive")
    client = (SOURCE / "bridge-client.js").read_text(encoding="utf-8")
    packaged_script = '"ui";\n' + client + "\n" + main_script[len('"ui";'):]
    (project / "main.js").write_text(packaged_script, encoding="utf-8")
    # AutoX retains files/project until build_id changes, even after APK updates.
    config["build"]["build_id"] = "fund-auto-" + hashlib.sha256(packaged_script.encode("utf-8")).hexdigest()[:16]
    (project / "project.json").write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")
    yml = decoded / "apktool.yml"
    yml.write_text(re.sub(r"(?m)^  versionName:.*$", "  versionName: 1.0.3-automation1", yml.read_text(encoding="utf-8")), encoding="utf-8")
    unsigned = output / "automation-unsigned.apk"
    if args.reuse_resources:
        # This option is only for Java/JS iterations; the normal build compiles resources.
        replacement = output / "automation-updated.apk"
        updates = {"classes4.dex": decoded / "classes4.dex",
                   "assets/project/main.js": project / "main.js",
                   "assets/project/project.json": project / "project.json"}
        with zipfile.ZipFile(unsigned) as src, zipfile.ZipFile(replacement, "w") as dst:
            for item in src.infolist():
                dst.writestr(item, updates[item.filename].read_bytes() if item.filename in updates else src.read(item))
        os.replace(replacement, unsigned)
    else:
        run(args.java / "java.exe", "-jar", old / "apktool.jar", "b", decoded, "-o", unsigned)
    sign_input = output / "sign-input"
    sign_input.mkdir(exist_ok=True)
    with zipfile.ZipFile(unsigned) as z:
        z.extractall(sign_input)
    signing_cp = os.pathsep.join(str(x) for x in [old, old / "tiny-sign-0.9.jar", old / "commons-io.jar", old / "commons-codec.jar"])
    signed = output / "automation-signed.apk"
    run(args.java / "java.exe", "-cp", signing_cp, "SignAutoXCompat", sign_input, signed)
    run(sys.executable, ROOT / "tools/restore-apk-metadata.py", original, signed)
    final = output / "fundmonitor-1.0.3-automation1.apk"
    run(build / "zipalign.exe", "-f", "-p", "4", signed, final)
    run(build / "apksigner.bat", "verify", "--print-certs", final)
    with zipfile.ZipFile(original) as a, zipfile.ZipFile(final) as b:
        for name in ("classes.dex", "classes2.dex", "classes3.dex"):
            if a.read(name) != b.read(name):
                raise RuntimeError("Original runtime changed: " + name)
        # Windows text output normalizes line endings; compare script content.
        actual_script = b.read("assets/project/main.js").decode("utf-8").replace("\r\n", "\n")
        if actual_script != packaged_script.replace("\r\n", "\n"):
            raise RuntimeError("Packaged script does not match the adapter and original source")
        if json.loads(b.read("assets/project/project.json"))["build"]["build_id"] != config["build"]["build_id"]:
            raise RuntimeError("Script cache build ID was not packaged")
    print("Built", final)
    print("SHA256", hashlib.sha256(final.read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
