[app]
title = Pipou
package.name = pipou
package.domain = fr.ateliercorneille
source.dir = .
source.include_exts = py,png,json
source.exclude_dirs = bin,.buildozer,.github,android
version = 1.0.0

requirements = python3,kivy,pyjnius,android,plyer

icon.filename = %(source.dir)s/assets/icon.png
presplash.filename = %(source.dir)s/assets/presplash.png
android.presplash_color = #8f9ef5

orientation = portrait, landscape, portrait-reverse, landscape-reverse
fullscreen = 0

android.permissions = INTERNET, ACCESS_NETWORK_STATE, RECORD_AUDIO
android.api = 34
android.minapi = 24
android.archs = arm64-v8a, armeabi-v7a
android.accept_sdk_license = True
# Garde l'écran allumé (pratique pour une tablette posée)
android.wakelock = True

# HTTP en clair vers le serveur local + accès au moteur de synthèse vocale
android.extra_manifest_application_arguments = %(source.dir)s/android/application_arguments.xml
android.extra_manifest_xml = %(source.dir)s/android/manifest_extra.xml

[buildozer]
log_level = 2
warn_on_root = 0
