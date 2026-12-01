[app]
android.release_artifact = apk
title = SIECIOR TV PRO
package.name = tvpro
package.domain = pl.siecior
source.dir = .
source.include_exts = py,png,jpg,kv,atlas
source.exclude_dirs = venv, tests, bin, .buildozer, .git, backup_v1.0, backup_v1.1, backup_v1.2, backup_v1.3, backup_v1.4, backup_v1.51, backup_v1.52, backup_v1.6, backup_v1.7, backup_v1.71, backup_v1.8, backup_v1.81, screenshots, .github
version = 0.1.35
android.numeric_version = 1024135
requirements = python3,kivy,pyjnius,openssl,certifi
icon.filename = %(source.dir)s/icon.png
presplash.filename = %(source.dir)s/presplash.png
android.presplash_color = #040506

orientation = landscape
fullscreen = 1

android.permissions = INTERNET,ACCESS_NETWORK_STATE,WAKE_LOCK,REQUEST_INSTALL_PACKAGES
android.api = 33
android.minapi = 24
android.archs = armeabi-v7a
android.allow_backup = False
android.accept_sdk_license = True
android.enable_androidx = True
android.gradle_dependencies = org.videolan.android:libvlc-all:3.7.8,androidx.core:core:1.10.1

p4a.bootstrap = sdl2
p4a.hook = p4a_hook.py


[buildozer]
log_level = 2
warn_on_root = 1
