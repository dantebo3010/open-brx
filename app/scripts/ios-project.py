#!/usr/bin/env python3
"""Store settings for the generated Xcode project (ios/ is git-ignored, so they live here).

Called by ios-setup.sh after `cap add`/`cap sync`. Safe to re-run.

1. The version: MARKETING_VERSION (CFBundleShortVersionString) = package.json's version, and
   CURRENT_PROJECT_VERSION (CFBundleVersion) = its build number, the same number as Android's
   versionCode (app_version.py). App Store Connect refuses a build number it already has.
2. The privacy manifest: copy scripts/ios/PrivacyInfo.xcprivacy into ios/App/App/ and add it to the App
   target's resources. App Store Connect rejects an upload whose app has no manifest of its own.

    python3 scripts/ios-project.py <ios dir>
"""
import os
import re
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from app_version import build_number, version  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
MANIFEST_SRC = os.path.join(HERE, "ios", "PrivacyInfo.xcprivacy")
NAME = "PrivacyInfo.xcprivacy"
# Fixed object ids (24 hex digits, as Xcode writes them) so a re-run finds its own entries.
FILE_REF = "B0B0C0DE0000000000000001"
BUILD_FILE = "B0B0C0DE0000000000000002"


def stamp_version(s, ver, build):
    s, n1 = re.subn(r"MARKETING_VERSION = [^;]+;", f"MARKETING_VERSION = {ver};", s)
    s, n2 = re.subn(r"CURRENT_PROJECT_VERSION = [^;]+;", f"CURRENT_PROJECT_VERSION = {build};", s)
    if n1 == 0 or n2 == 0:
        raise SystemExit("ios-project: MARKETING_VERSION or CURRENT_PROJECT_VERSION not found in project.pbxproj")
    return s


def _insert_after(s, anchor_re, text, what):
    m = re.search(anchor_re, s, re.M)
    if not m:
        raise SystemExit(f"ios-project: {what} not found in project.pbxproj; add {NAME} to the App target by hand")
    return s[:m.end()] + text + s[m.end():]


def add_privacy_manifest(s):
    if FILE_REF in s:
        return s
    s = _insert_after(s, r"^/\* Begin PBXBuildFile section \*/\n",
                      f"\t\t{BUILD_FILE} /* {NAME} in Resources */ = {{isa = PBXBuildFile; fileRef = {FILE_REF} /* {NAME} */; }};\n",
                      "the PBXBuildFile section")
    s = _insert_after(s, r"^/\* Begin PBXFileReference section \*/\n",
                      f"\t\t{FILE_REF} /* {NAME} */ = {{isa = PBXFileReference; lastKnownFileType = text.xml; path = {NAME}; sourceTree = \"<group>\"; }};\n",
                      "the PBXFileReference section")
    # the App group: the one whose children list Info.plist
    s = _insert_after(s, r"/\* App \*/ = \{\n\t+isa = PBXGroup;\n\t+children = \(\n(?=(?:\t+[^\n]*\n)*?\t+\w+ /\* Info\.plist \*/)",
                      f"\t\t\t\t{FILE_REF} /* {NAME} */,\n", "the App group")
    s = _insert_after(s, r"/\* Resources \*/ = \{\n\t+isa = PBXResourcesBuildPhase;\n\t+buildActionMask = \d+;\n\t+files = \(\n",
                      f"\t\t\t\t{BUILD_FILE} /* {NAME} in Resources */,\n", "the App target's Resources build phase")
    return s


def main(ios_dir):
    pbx = os.path.join(ios_dir, "App", "App.xcodeproj", "project.pbxproj")
    with open(pbx, encoding="utf-8") as f:
        s = f.read()
    ver = version()
    build = build_number(ver)
    s = stamp_version(s, ver, build)
    s = add_privacy_manifest(s)
    with open(pbx, "w", encoding="utf-8") as f:
        f.write(s)
    shutil.copyfile(MANIFEST_SRC, os.path.join(ios_dir, "App", "App", NAME))
    print(f"   version {ver} ({build}), {NAME} in the App target")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(f"usage: {sys.argv[0]} <ios dir>")
    main(sys.argv[1])
