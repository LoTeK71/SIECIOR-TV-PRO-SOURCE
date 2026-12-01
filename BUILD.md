# Build

Validated development environment:

- Ubuntu 22.04 / WSL
- Python 3.10
- Buildozer 1.6.0
- Java 17
- Android NDK r28c
- Android SDK 33 and 36
- Android build tools 37.0.0
- armeabi-v7a
- LibVLC Android 3.7.8

compileSdk: 36
targetSdk: 33
minSdk: 24

Command:

    buildozer android release

The SDK configuration is maintained by p4a_hook.py.

A cached development build has been verified.
Independent clean builds may require local SDK path
and dependency adjustments.

Release signing keys are not distributed.
