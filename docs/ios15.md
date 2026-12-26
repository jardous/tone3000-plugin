# Experimental iPadOS 15 build

`ios15.yml` runs on pushes and from **Actions > iPadOS 15 unsigned IPA >
Run workflow** once present on the default branch. Download the artifact
and extract `TONE3000-ios15-arm64-unsigned.ipa` from the artifact ZIP.
The job uses the public OAuth client from `.env.example`. No Apple or
TONE3000 credentials are required to build.

The official [iOS build](ios.md) stays at 16.0. This job uses Xcode 16.4
and the iPhoneOS SDK on `macos-15-intel`, overriding the device preset at
configure and build time. It targets baseline arm64 for the A8X, with
the existing iPad-only landscape UI. It does not edit deployment metadata.

JUCE 9.0.7 lists iOS 12 as its minimum and already guards newer APIs
such as iOS 16 window geometry. The app uses `AVAudioSession` for microphone
permission and the older `ASWebAuthenticationSession` initializer. NAM,
the A2 SIMD engine and DSP dependencies compile from source. Unguarded
availability diagnostics and linker warnings fail the build (duplicate
library notices are excluded). The verifier requires 15.0 in both app and
AUv3 plists and Mach-O headers. It checks embedded frameworks, extensions
and dylibs recursively for unsigned arm64 device code targeting at most
15.0, and checks bundle minimums when present.

## Signing and device testing

Sign nested code first, then the host. Use provisioning profiles for both
the app and AUv3 with matching bundle identifiers and the same App Group
entitlement. The compiled group is `group.com.TONE3000.TONE3000`.
If your team needs different IDs, pass `-DT3K_IOS_BUNDLE_ID=your.bundle.id`
at configure time so the compiled group changes too. See [AUv3](ios.md#auv3).
Signing tools that strip extensions or App Groups can break host discovery,
shared presets and sign-in.

**Runtime compatibility is unverified.** Static checks cannot guarantee
dynamic API availability, driver behavior or real-time performance on the
iPad Air 2. On a signed build, test cold launch, microphone permission,
audio routing, model loading and sustained playback for dropouts or memory
pressure. Verify browser sign-in, AUv3 discovery in a compatible host and
preset sharing. Repeat on iPadOS 16 or newer on supported hardware.
