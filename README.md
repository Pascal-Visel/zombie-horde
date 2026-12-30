# Zombie Horde

A small incremental shooter for Android, written in Blood 0.0.26. The soldier shoots on his own;
you spend coins on damage, fire rate, multishot and base health. A boss comes every 5th wave.

## Get the APK

Every push runs "Build APK" (Actions tab). When it succeeds, open **Releases** on your phone,
download `zombie-horde.apk` and install it (Android asks you to allow installing from that source).

Phone requirements: Android 9 or newer, 64-bit ARM, Vulkan.

## Known limits

- The APK build has not been run yet, and the game has not been seen on a phone.
- Progress is lost when the app is fully closed.
- Each build is signed with a new debug key: uninstall the old version before installing a new one.

## Tweaking

Game rules and balance are in `core.blood`, drawing and the shop in `view.blood`.
