#!/usr/bin/env python3
"""Apply only the package, version-code and update-source changes to an upstream checkout.

No credentials are read or written here; the release workflow injects them afterwards.
"""
import argparse
import pathlib
import re
import subprocess


OLD = "com.exteraless.app"
NEW = "org.telegram.messenger"
UPDATER = "TMessagesProj/src/main/java/app/exteraless/updater/GitHubUpdater.java"
REMOTE = "TMessagesProj/src/main/java/tw/nekomimi/nekogram/helpers/remote/BaseRemoteHelper.java"


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def edit(root, name, transform):
    path = root / name
    require(path.is_file(), f"Required upstream file missing: {name}")
    old = path.read_text(encoding="utf-8")
    new = transform(old)
    if new != old:
        path.write_text(new, encoding="utf-8")
        print(f"Patched {name}")


def exact(text, pattern, replacement, label):
    result, count = re.subn(pattern, replacement, text, flags=re.MULTILINE)
    require(count == 1, f"Unexpected upstream {label}: {count} matches")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=pathlib.Path)
    parser.add_argument("--repo", required=True)
    args = parser.parse_args()
    root = args.source.resolve()
    require(re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", args.repo), "Invalid release repository")

    edit(root, "gradle.properties", lambda s: exact(
        s, r"^APP_PACKAGE=(?:com\.exteraless\.app|org\.telegram\.messenger)$",
        f"APP_PACKAGE={NEW}", "applicationId property"))
    props = (root / "gradle.properties").read_text(encoding="utf-8")
    require(re.search(r"^APP_VERSION_CODE=[1-9]\d*$", props, re.M), "Missing numeric upstream version code")
    require(re.search(r"^APP_VERSION_NAME=\d+\.\d+\.\d+$", props, re.M), "Unexpected upstream version name")

    # Preserve the ID of the separate upstream MediaBridge companion.
    package_pattern = re.compile(r"com\.exteraless\.app(?!\.mediabridge\b)")
    files = subprocess.run(
        ["git", "-C", str(root), "ls-files", "-z", "--", "TMessagesProj/src"],
        check=True, stdout=subprocess.PIPE,
    ).stdout.decode().split("\0")
    text_extensions = {".xml", ".java", ".kt", ".kts", ".aidl", ".json", ".properties",
                       ".txt", ".pro", ".py", ".js", ".html", ".h", ".hpp", ".c", ".cpp"}
    for name in files:
        if not name or pathlib.Path(name).suffix not in text_extensions:
            continue
        path = root / name
        if not path.is_file():
            continue
        edit(root, name, lambda s: package_pattern.sub(NEW, s))

    edit(root, "TMessagesProj/build.gradle", lambda s: exact(
        s, r"^def verCode\s*=\s*(?:\d+|APP_VERSION_CODE(?:\.toInteger\(\))?)[ \t]*$",
        "def verCode = APP_VERSION_CODE.toInteger()", "APK version code"))

    def redirect(s):
        s = exact(s, r'^(    private static final String REPO = ")[^"]+(";\s*)$',
                  lambda m: m[1] + args.repo + m[2], "GitHub updater repository")
        # A GitHub release is tagged in our controller repository. Its commit may
        # not equal the original source commit. Compare stable release versions,
        # not GitHub commit ancestry or publication time (avoids repeated prompts).
        s = exact(s, r"    private static Boolean isNewer\(Release release\) throws Exception \{\n[\s\S]*?\n    \}",
                  "    private static Boolean isNewer(Release release) throws Exception {\n"
                  "        Integer versionOrder = compareVersion(release);\n"
                  "        return versionOrder != null && versionOrder > 0;\n"
                  "    }", "GitHub updater version comparison")
        # This fork only publishes stable versions (the existing UI stays intact).
        return s

    edit(root, UPDATER, redirect)
    remote = (root / REMOTE).read_text(encoding="utf-8")
    require(re.search(r"CHANNEL_METADATA_ID\s*=\s*0L\s*;", remote)
            and re.search(r'CHANNEL_METADATA_NAME\s*=\s*""\s*;', remote),
            "An upstream Telegram-channel updater became active; review before publishing")
    print("Package, version code and GitHub update-source checks passed.")


if __name__ == "__main__":
    main()
