#!/usr/bin/env python3
"""The app's version and its build number, both from app/package.json.

One formula for every store number: Android's versionCode (android-setup.sh) and iOS's
CFBundleVersion (ios-project.py). Both stores refuse a build number that is not higher than the last
upload, so the number grows with the semver: 0.4.14 -> 414, 1.2.3 -> 10203.

    python3 scripts/app_version.py version   # 0.4.50
    python3 scripts/app_version.py build     # 450
"""
import json
import os
import re
import sys

PKG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "package.json")


def version(pkg=PKG):
    with open(pkg, encoding="utf-8") as f:
        return json.load(f)["version"]


def build_number(ver):
    """major*10000 + minor*100 + patch. A minor or patch above 99 would collide, so refuse it. A pre-release
    (0.4.51-rc1) would share 0.4.51's number, and the stores refuse a non-numeric version, so refuse it too."""
    m = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)", ver)
    if not m:
        raise ValueError(f"app_version: {ver} is not MAJOR.MINOR.PATCH; a store build needs a plain version")
    major, minor, patch = (int(x) for x in m.groups())
    if minor > 99 or patch > 99:
        raise ValueError(f"app_version: {ver} has a minor or patch above 99, which the build number cannot hold")
    return major * 10000 + minor * 100 + patch


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "version"
    if what == "version":
        print(version())
    elif what == "build":
        print(build_number(version()))
    else:
        sys.exit(f"usage: {sys.argv[0]} version|build")
