"""Exercise iPad package validation without requiring Xcode."""

from pathlib import Path
import plistlib
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from verify_ios15 import minimum, verify


DEVICE = """Example:
Load command 0
      cmd LC_BUILD_VERSION
  cmdsize 32
 platform 2
    minos 15.0
      sdk 18.5
   ntools 1
"""


class PackageTests(unittest.TestCase):
    """Model the host, extension and a transitive dependency."""

    def setUp(self):
        """Create a staged iPad app with binary Info.plists."""
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.app = Path(temp.name) / "TONE3000.app"
        self.extension = self.app / "PlugIns/TONE3000.appex"
        self.framework = self.extension / "Frameworks/DSP.framework"
        self.framework.mkdir(parents=True)
        for bundle in (self.app, self.extension, self.framework):
            info = {"CFBundleExecutable": bundle.stem, "MinimumOSVersion": "15.0"}
            if bundle == self.app:
                info["UIDeviceFamily"] = [2]
            if bundle == self.extension:
                info["NSExtension"] = {
                    "NSExtensionAttributes": {"AudioComponents": [{"type": "aufx"}]}
                }
            (bundle / "Info.plist").write_bytes(plistlib.dumps(info, fmt=plistlib.FMT_BINARY))

    def binary_tools(self, target, arch, commands):
        """Customize one binary's Xcode output independently of traversal order."""
        def check_output(args, *, text):
            """Emulate the requested tool for the specified executable."""
            self.assertTrue(text)
            executable = args[-1]
            if args[:3] == ["xcrun", "lipo", "-archs"]:
                return arch if executable == target else "arm64\n"
            self.assertEqual(args[:3], ["xcrun", "otool", "-l"])
            return commands if executable == target else DEVICE

        return check_output

    @patch("verify_ios15.subprocess.check_output")
    def test_device(self, output):
        """Check each executable and allow dependencies with older targets."""
        library = self.framework / "extra.dylib"
        library.touch()
        output.side_effect = self.binary_tools(
            self.framework / "DSP", "arm64", DEVICE.replace("15.0", "14.0")
        )
        verify(self.app)
        inspected = {call.args[0][-1] for call in output.call_args_list if "otool" in call.args[0]}
        self.assertEqual(inspected, {
            self.app / "TONE3000", self.extension / "TONE3000",
            self.framework / "DSP", library
        })

    @patch("verify_ios15.subprocess.check_output")
    def test_bad_binary(self, output):
        """A low plist minimum cannot conceal incompatible linked code."""
        for arch, commands in [
            ("arm64e", DEVICE),
            ("arm64", DEVICE.replace("platform 2", "platform 7")),
            ("arm64", DEVICE.replace("15.0", "15.0.1")),
            ("arm64", DEVICE + "Load command 1\n    cmd LC_CODE_SIGNATURE\n"),
            ("arm64", ""),
        ]:
            for bundle in (self.app, self.extension, self.framework):
                with self.subTest(bundle=bundle, arch=arch, commands=commands):
                    output.side_effect = self.binary_tools(bundle / bundle.stem, arch, commands)
                    with self.assertRaises(ValueError):
                        verify(self.app)

    @patch("verify_ios15.subprocess.check_output")
    def test_exact_product_floor(self, output):
        """An older target is allowed only for dependencies."""
        for bundle in (self.app, self.extension):
            with self.subTest(bundle=bundle):
                output.side_effect = self.binary_tools(
                    bundle / bundle.stem, "arm64", DEVICE.replace("15.0", "14.0")
                )
                with self.assertRaisesRegex(ValueError, "unexpected deployment target"):
                    verify(self.app)

    def test_invalid_bundle(self):
        """Reject a newer framework or an incomplete extension."""
        plist = self.framework / "Info.plist"
        plist.write_bytes(plistlib.dumps({"CFBundleExecutable": "DSP", "MinimumOSVersion": "16"}))
        with self.assertRaisesRegex(ValueError, "requires newer"):
            verify(self.app)
        (self.extension / "Info.plist").unlink()
        with self.assertRaises(FileNotFoundError):
            verify(self.app)

    def test_load_command_formats(self):
        """Accept symbolic platform names and older device library headers."""
        self.assertEqual(minimum(DEVICE.replace("platform 2", "platform IOS")), (15, 0, 0))
        legacy = "Load command 3\n cmd LC_VERSION_MIN_IPHONEOS\n version 12.1\n"
        self.assertEqual(minimum(legacy), (12, 1, 0))
