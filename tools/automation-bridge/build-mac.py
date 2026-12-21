#!/usr/bin/env python3
"""macOS lightweight repacker for com.goz.fundmonitor (main.js-only changes).

仅适用于只修改 main.js 的场景：从手机已安装的 APK（或指定的 --base-apk）提取底包，
仅替换 assets/project/main.js 与 assets/project/project.json 的 build_id，
使用上游 AutoX 默认签名器（TinySign 0.9）重签并补回非签名 META-INF 运行时元数据。

注意：如修改了 Java 桥代码、AndroidManifest.xml 或资源文件，请使用 Windows 下的
tools/automation-bridge/build.py（需要 Android SDK 36 + d8）。
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[2]
BRIDGE_DIR = Path(__file__).resolve().parent
PKG = "com.goz.fundmonitor"

TINY_SIGN_URL = "https://raw.githubusercontent.com/autox-community/AutoX/v6.6.8/apkbuilder/libs/tiny-sign-0.9.jar"
TINY_SIGN_SHA256 = "971e9d851df61417ead51fb9b47c60ac3f1e8a590e73e428c50b7b60a603dcf2"
MAVEN_DEPS = {
    "commons-io.jar": "https://repo1.maven.org/maven2/commons-io/commons-io/2.16.1/commons-io-2.16.1.jar",
    "commons-codec.jar": "https://repo1.maven.org/maven2/commons-codec/commons-codec/1.17.1/commons-codec-1.17.1.jar",
}


def find_java_bin(java_home_arg: str | None) -> Path:
    candidates: list[Path] = []
    if java_home_arg:
        candidates.append(Path(java_home_arg) / "bin")
    env_home = os.environ.get("JAVA_HOME")
    if env_home:
        candidates.append(Path(env_home) / "bin")
    java_home_tool = Path("/usr/libexec/java_home")
    if java_home_tool.exists():
        for flags in (["-v", "17+"], []):
            res = subprocess.run([str(java_home_tool), *flags], capture_output=True, text=True)
            if res.returncode == 0 and res.stdout.strip():
                candidates.append(Path(res.stdout.strip()) / "bin")
    javac_in_path = shutil.which("javac")
    if javac_in_path:
        candidates.append(Path(javac_in_path).resolve().parent)
    brew = shutil.which("brew")
    if brew:
        for formula in ("openjdk@17", "openjdk@21", "openjdk"):
            res = subprocess.run([brew, "--prefix", formula], capture_output=True, text=True)
            if res.returncode == 0 and res.stdout.strip():
                prefix = Path(res.stdout.strip())
                candidates.append(prefix / "bin")
                candidates.append(prefix / "libexec/openjdk.jdk/Contents/Home/bin")

    for bin_dir in candidates:
        if all((bin_dir / tool).is_file() for tool in ("java", "javac", "keytool")):
            return bin_dir
    raise RuntimeError(
        "未找到可用的 JDK（需包含 java/javac/keytool）。请安装 OpenJDK 17+，或设置 JAVA_HOME / 传入 --java-home。"
    )


def find_adb() -> str:
    adb = shutil.which("adb")
    if not adb:
        raise RuntimeError("未在 PATH 中找到 adb，请先安装 Android platform-tools。")
    return adb


def pick_serial(adb: str, serial_arg: str | None) -> str:
    if serial_arg:
        return serial_arg
    res = subprocess.run([adb, "devices"], check=True, capture_output=True, text=True)
    for line in res.stdout.splitlines()[1:]:
        parts = line.strip().split()
        if len(parts) >= 2 and parts[1] == "device":
            return parts[0]
    raise RuntimeError("未检测到在线的 ADB 设备（adb devices 无 device 状态设备），请检查无线/USB 调试连接。")


def download_file(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".tmp")
    with urllib.request.urlopen(url, timeout=60) as resp, open(tmp, "wb") as out:
        shutil.copyfileobj(resp, out)
    os.replace(tmp, dest)


def ensure_deps(deps_dir: Path, java_bin: Path) -> None:
    deps_dir.mkdir(parents=True, exist_ok=True)

    tiny_jar = deps_dir / "tiny-sign-0.9.jar"
    if not tiny_jar.exists():
        print("Downloading tiny-sign-0.9.jar (AutoX v6.6.8)...")
        download_file(TINY_SIGN_URL, tiny_jar)
    got_ts = hashlib.sha256(tiny_jar.read_bytes()).hexdigest()
    if got_ts != TINY_SIGN_SHA256:
        tiny_jar.unlink(missing_ok=True)
        raise RuntimeError(f"tiny-sign-0.9.jar SHA-256 校验失败: {got_ts} != {TINY_SIGN_SHA256}")

    for name, url in MAVEN_DEPS.items():
        jar = deps_dir / name
        sha1_file = deps_dir / (name + ".sha1")
        if not jar.exists():
            print(f"Downloading {name} from Maven Central...")
            download_file(url, jar)
        if not sha1_file.exists():
            download_file(url + ".sha1", sha1_file)
        expected_sha1 = sha1_file.read_text(encoding="utf-8").strip().split()[0].lower()
        actual_sha1 = hashlib.sha1(jar.read_bytes()).hexdigest().lower()
        if actual_sha1 != expected_sha1:
            jar.unlink(missing_ok=True)
            raise RuntimeError(f"{name} SHA-1 校验失败: {actual_sha1} != {expected_sha1}")

    signer_src = ROOT / "tools/SignAutoXCompat.java"
    signer_cls = deps_dir / "SignAutoXCompat.class"
    if not signer_cls.exists() or signer_cls.stat().st_mtime < signer_src.stat().st_mtime:
        cp = os.pathsep.join(str(deps_dir / j) for j in ("tiny-sign-0.9.jar", "commons-io.jar", "commons-codec.jar"))
        subprocess.run(
            [str(java_bin / "javac"), "-encoding", "UTF-8", "-cp", cp, "-d", str(deps_dir), str(signer_src)],
            check=True,
        )


def pull_base_apk(adb: str, serial: str, dest: Path) -> None:
    res = subprocess.run([adb, "-s", serial, "shell", "pm", "path", PKG], check=True, capture_output=True, text=True)
    apk_path = ""
    for line in res.stdout.splitlines():
        line = line.strip()
        if line.startswith("package:"):
            apk_path = line[len("package:"):]
            break
    if not apk_path:
        raise RuntimeError(f"设备上未找到已安装的 {PKG}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with open(dest, "wb") as out:
        proc = subprocess.run([adb, "-s", serial, "exec-out", "cat", apk_path], stdout=out)
        if proc.returncode != 0:
            raise RuntimeError(f"拉取底包失败 (exit {proc.returncode})")


def cert_sha256(java_bin: Path, apk: Path) -> str:
    res = subprocess.run(
        [str(java_bin / "keytool"), "-printcert", "-jarfile", str(apk)],
        check=True,
        capture_output=True,
        text=True,
    )
    m = re.search(r"SHA256:\s*([0-9A-Fa-f:]+)", res.stdout)
    if not m:
        raise RuntimeError(f"无法从 {apk} 解析签名证书 SHA-256:\n{res.stdout}")
    return m.group(1).upper()


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--work-dir", type=Path, default=ROOT / "release/mac-build",
                        help="工作目录，存放下载依赖、底包与产物（默认: release/mac-build）")
    parser.add_argument("--base-apk", type=Path, default=None,
                        help="指定底包 APK；省略时自动通过 adb 从手机拉取当前已装 APK")
    parser.add_argument("--output", type=Path, default=None,
                        help="输出 APK 路径（默认: <work-dir>/fundmonitor-repacked.apk）")
    parser.add_argument("--java-home", default=None,
                        help="指定 JDK 目录（默认依次探测 JAVA_HOME、/usr/libexec/java_home、PATH、Homebrew）")
    parser.add_argument("--serial", default=None,
                        help="ADB 设备 serial（默认取 adb devices 第一个在线设备）")
    parser.add_argument("--install", action="store_true",
                        help="4 项核对全部通过后执行 adb install -r --bypass-low-target-sdk-block 覆盖安装（默认不安装）")
    args = parser.parse_args()

    work_dir: Path = args.work_dir.resolve()
    deps_dir = work_dir / "deps"
    unpacked = work_dir / "unpacked"
    out_apk: Path = (args.output or (work_dir / "fundmonitor-repacked.apk")).resolve()

    java_bin = find_java_bin(args.java_home)
    ensure_deps(deps_dir, java_bin)

    adb: str | None = None
    serial: str | None = None
    if args.base_apk is not None:
        base_apk = args.base_apk.resolve()
        if not base_apk.is_file():
            raise FileNotFoundError(f"指定的底包不存在: {base_apk}")
    else:
        adb = find_adb()
        serial = pick_serial(adb, args.serial)
        base_apk = work_dir / "base.apk"
        print(f"Pulling installed {PKG} from device {serial}...")
        pull_base_apk(adb, serial, base_apk)

    if unpacked.exists():
        shutil.rmtree(unpacked)
    unpacked.mkdir(parents=True)
    with zipfile.ZipFile(base_apk) as z:
        z.extractall(unpacked)

    meta_inf = unpacked / "META-INF"
    if meta_inf.exists():
        shutil.rmtree(meta_inf)

    main_script = (ROOT / "main.js").read_text(encoding="utf-8")
    if not main_script.startswith('"ui";'):
        raise RuntimeError('main.js 必须以 "ui"; 开头')
    client = (BRIDGE_DIR / "bridge-client.js").read_text(encoding="utf-8")
    packaged_script = '"ui";\n' + client + "\n" + main_script[len('"ui";'):]

    project_dir = unpacked / "assets/project"
    base_main = (project_dir / "main.js").read_text(encoding="utf-8")
    (project_dir / "main.js").write_text(packaged_script, encoding="utf-8")

    proj_json_path = project_dir / "project.json"
    config = json.loads(proj_json_path.read_text(encoding="utf-8"))
    old_build_id = config.get("build", {}).get("build_id")
    new_build_id = "fund-auto-" + hashlib.sha256(packaged_script.encode("utf-8")).hexdigest()[:16]
    config["build"]["build_id"] = new_build_id
    proj_json_path.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")

    out_apk.parent.mkdir(parents=True, exist_ok=True)
    if out_apk.exists():
        out_apk.unlink()

    cp = os.pathsep.join(
        str(p) for p in (deps_dir, deps_dir / "tiny-sign-0.9.jar", deps_dir / "commons-io.jar", deps_dir / "commons-codec.jar")
    )
    subprocess.run(
        [str(java_bin / "java"), "-cp", cp, "SignAutoXCompat", str(unpacked), str(out_apk)],
        check=True,
    )
    subprocess.run(
        [sys.executable, str(ROOT / "tools/restore-apk-metadata.py"), str(base_apk), str(out_apk)],
        check=True,
    )

    # --- 4 项核对门槛 ---
    print("=== CHECK 1: CERT SHA-256 ===")
    base_cert = cert_sha256(java_bin, base_apk)
    out_cert = cert_sha256(java_bin, out_apk)
    print(f"base cert: {base_cert}")
    print(f"out  cert: {out_cert}")
    if base_cert != out_cert:
        raise RuntimeError("核对失败：签名证书 SHA-256 与底包不一致，拒绝继续")

    print("=== CHECK 2: BYTE-FOR-BYTE ENTRY DIFF ===")
    allowed = {"assets/project/main.js", "assets/project/project.json"}
    diffs: list[str] = []
    unexpected: list[str] = []
    with zipfile.ZipFile(base_apk) as zb, zipfile.ZipFile(out_apk) as zo:
        b_names = {n for n in zb.namelist() if not n.endswith("/")}
        o_names = {n for n in zo.namelist() if not n.endswith("/")}
        for n in sorted(b_names | o_names):
            if n.startswith("META-INF/"):
                continue
            if n not in b_names:
                diffs.append(f"ADDED: {n}")
                unexpected.append(n)
            elif n not in o_names:
                diffs.append(f"REMOVED: {n}")
                unexpected.append(n)
            elif zb.read(n) != zo.read(n):
                diffs.append(f"MODIFIED: {n}")
                if n not in allowed:
                    unexpected.append(n)
        out_main = zo.read("assets/project/main.js").decode("utf-8")
        out_proj = json.loads(zo.read("assets/project/project.json").decode("utf-8"))

    for d in diffs:
        print(" ", d)
    print(f"Non-META-INF diff count: {len(diffs)} (unexpected: {len(unexpected)})")
    if unexpected:
        raise RuntimeError(f"核对失败：存在预期之外的条目差异: {unexpected}")

    print("=== CHECK 3: ADAPTER & SCRIPT HEADER ===")
    if not out_main.startswith('"ui";\n') or "var fundAutomation = (function ()" not in out_main:
        raise RuntimeError('核对失败：assets/project/main.js 缺少 "ui"; 开头或 fundAutomation 适配层')
    if out_main.replace("\r\n", "\n") != packaged_script.replace("\r\n", "\n"):
        raise RuntimeError("核对失败：打包后的 main.js 与预期内容不一致")
    print("OK main.js header & fundAutomation adapter verified")

    print("=== CHECK 4: build_id ===")
    actual_build_id = out_proj.get("build", {}).get("build_id")
    print(f"old build_id: {old_build_id}")
    print(f"new build_id: {actual_build_id}")
    if actual_build_id != new_build_id:
        raise RuntimeError(f"核对失败：build_id 不匹配 ({actual_build_id} != {new_build_id})")
    script_changed = base_main.replace("\r\n", "\n") != packaged_script.replace("\r\n", "\n")
    if script_changed and actual_build_id == old_build_id:
        raise RuntimeError("核对失败：脚本已变更但 build_id 未变化")
    if not script_changed:
        print("NOTE: 打包脚本与底包一致，build_id 保持不变")

    print("=== OUTPUT ===")
    print(f"base.apk: {base_apk} (sha256={hashlib.sha256(base_apk.read_bytes()).hexdigest()})")
    print(f"out.apk : {out_apk} (sha256={hashlib.sha256(out_apk.read_bytes()).hexdigest()})")
    print("ALL 4 VERIFICATION CHECKS PASSED")

    if args.install:
        adb = adb or find_adb()
        serial = pick_serial(adb, args.serial)
        print(f"Installing {out_apk} onto {serial} (data-preserving -r)...")
        proc = subprocess.run(
            [adb, "-s", serial, "install", "-r", "--bypass-low-target-sdk-block", str(out_apk)]
        )
        if proc.returncode != 0:
            raise RuntimeError(
                f"adb install 失败 (exit {proc.returncode})。请勿卸载或 pm clear，先排查签名或设备状态。"
            )


if __name__ == "__main__":
    main()
