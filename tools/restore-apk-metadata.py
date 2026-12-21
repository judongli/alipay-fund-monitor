"""Restore runtime META-INF entries removed by apktool / AutoX's TinySign.

Run AFTER TinySign and BEFORE zipalign, then verify with apksigner.
The original AutoX v6 APK likewise stores these entries outside its v1 manifest.
Without META-INF/services, Kotlin reflection fails at application startup.
"""
import argparse
from zipfile import ZipFile


def restore(source, signed):
    count = 0
    with ZipFile(source) as original, ZipFile(signed, "a") as output:
        existing = set(output.namelist())
        for name in original.namelist():
            if (name.startswith("META-INF/") and not name.endswith("/")
                    and name not in existing
                    and not name.upper().endswith((".SF", ".RSA", ".DSA", ".EC", "MANIFEST.MF"))):
                output.writestr(original.getinfo(name), original.read(name))
                count += 1
    print(f"Restored {count} runtime metadata entries")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", help="Original runtime APK")
    parser.add_argument("signed", help="TinySign output APK")
    args = parser.parse_args()
    restore(args.source, args.signed)
