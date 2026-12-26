"""Check deployment information in a staged, unsigned iPad application."""

import logging
from pathlib import Path
import plistlib
import re
import subprocess
import sys


def version(text):
    """Compare Apple versions numerically, treating missing components as zero."""
    if not re.fullmatch(r"\d+(?:\.\d+){0,2}", text):
        raise ValueError(f"Invalid OS version: {text!r}")
    parts = [int(n) for n in text.split(".")]
    return tuple(parts + [0] * (3 - len(parts)))


def minimum(commands):
    """Read the device OS floor, rejecting simulator and non-iOS load commands."""
    if re.search(r"^\s*cmd LC_CODE_SIGNATURE$", commands, re.M):
        raise ValueError("Unexpected code signature")
    for block in re.split(r"^Load command \d+$", commands, flags=re.M):
        fields = dict(re.findall(r"^\s*(\w+)\s+(\S+)", block, re.M))
        if fields.get("cmd") == "LC_BUILD_VERSION":
            if fields["platform"].upper() not in ("IOS", "2"):
                raise ValueError(f"Not an iOS device: {fields['platform']}")
            return version(fields["minos"])
        if fields.get("cmd") == "LC_VERSION_MIN_IPHONEOS":
            return version(fields["version"])
    raise ValueError("Missing iOS deployment load command")


def check_binary(path, exact):
    """Check linked code independently of the bundle's installation metadata."""
    arch = subprocess.check_output(["xcrun", "lipo", "-archs", path], text=True)
    if arch.strip() != "arm64":
        raise ValueError(f"{path}: expected arm64, got {arch.strip()}")
    commands = subprocess.check_output(["xcrun", "otool", "-l", path], text=True)
    floor = minimum(commands)
    logging.info("binary=%s arch=arm64 minimum=%s", path, floor)
    if floor > (15, 0, 0) or (exact and floor != (15, 0, 0)):
        raise ValueError(f"{path}: unexpected deployment target {floor}")


def verify(app):
    """Require the iPad host, registered AUv3 and compatible embedded code."""
    extension = app / "PlugIns/TONE3000.appex"
    bundles = {app, extension}
    binaries = set()
    for path in app.rglob("*"):
        if path.name in ("_CodeSignature", "embedded.mobileprovision"):
            raise ValueError(f"Unexpected signing material: {path}")
        if path.suffix in (".framework", ".appex", ".app"):
            bundles.add(path)
        if path.suffix == ".dylib":
            binaries.add(path)

    required = set()
    for bundle in sorted(bundles):
        logging.info("bundle=%s", bundle)
        with (bundle / "Info.plist").open("rb") as stream:
            info = plistlib.load(stream)
        if bundle == app and 2 not in info["UIDeviceFamily"]:
            raise ValueError("Missing iPad support")
        if bundle == extension:
            attrs = info["NSExtension"]["NSExtensionAttributes"]
            if not any(item.get("type") for item in attrs["AudioComponents"]):
                raise ValueError("Missing AUv3 registration")
        binary = bundle / info["CFBundleExecutable"]
        binaries.add(binary)
        if bundle in (app, extension):
            required.add(binary)
            if version(info["MinimumOSVersion"]) != (15, 0, 0):
                raise ValueError(f"{bundle}: expected MinimumOSVersion 15.0")
        elif "MinimumOSVersion" in info and version(info["MinimumOSVersion"]) > (15, 0, 0):
            raise ValueError(f"{bundle}: requires newer than iOS 15.0")

    for binary in sorted(binaries):
        logging.info("checking=%s", binary)
        check_binary(binary, binary in required)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    try:
        verify(Path(sys.argv[1]))
    except Exception:
        logging.exception("event=ios15_verification_failed")
        raise SystemExit(1)
