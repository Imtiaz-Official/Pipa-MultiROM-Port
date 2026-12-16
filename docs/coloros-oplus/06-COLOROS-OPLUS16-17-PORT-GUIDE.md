# ColorOS / OPlus 16 (`OPD2514`) & 17 on Xiaomi Pad 6 (`pipa`) — Complete Engineering Reference & Removal Handoff

> **Status at archival (Dec 16, 2026):**
> Both OPlus/ColorOS donor trees, unpacked workspaces, staging directories, scripts, and output zips/images have been removed per user request to reclaim disk space and focus on better-matched SD870 ROM bases.
> This document records **every discovery, binary patch offset, Smali edit, prop/XML recipe, live benchmark, and remaining open fix** from the ColorOS 16 (`OPD2514`) and ColorOS 17 bringup so any developer or AI can rebuild cleanly without starting from scratch.

---

## 1. Tested Targets & Base Pairing

- **Target device:** Xiaomi Pad 6 (`pipa`, Qualcomm Snapdragon 870 `sm8250` / `kona`, 8 GB RAM, `1800x2880` 144 Hz IPS LCD, Adreno 650).
- **Vendor / Boot Base (`hos3pad6/images`):**
  - Untouched `pipa` firmware (`abl`, `aop`, `bluetooth`, `cmnlib*`, `devcfg`, `dsp`, `dtbo`, `featenabler`, `hyp`, `imagefv`, `keymaster`, `modem`, `qupfw`, `tz`, `uefisecapp`, `vendor_boot`, `xbl*`), `vendor.img`, `odm.img`.
  - `boot.img` (Header v3, KernelSU-Next `4.19.246` on clean flash; tested via DSU on top of `5.10.404R` HyperOS host kernel on serial `47768419`).
  - `vbmeta.img` & `vbmeta_system.img` patched with `flags=3` (AVB disabled).
- **Primary ColorOS 16 Donor (`live1` -> `live14` booted):**
  - **OnePlus Pad 4 Global (`OPD2514`)** — `OPD2514_16.0.10.501(EX01)`, build `OnePlus/OPD2514/OP657AL1:16/BP2A.250605.015/B.R4T3.3cd1bf3-17b9069-17b4b68:user/release-keys` (Android 16 / SDK 36).
- **Earlier ColorOS 17 Donor:**
  - Android 17 ColorOS/OPlus 17 image using the same `pipa` 4.19 bridge architecture (`pipa_netbpfload`, 32-bit `/system/lib/` bridge, VNDK v30, FCM level 5, SELinux `30.0.cil`, ext4 `com.android.virt.apex` + uncompressed APEX repacks). Stalled on early boot while effort pivoted to Global `OPD2514` (OPlus 16), which booted to full desktop (`com.android.launcher/.Launcher`) with working Wi-Fi, BT, Audio, Display 144 Hz, Frost Blur, `MiuiCamera`, and KernelSU-Next.

---

## 2. Why ColorOS 16 (`OPD2514`) Was Dropped (Honest Viability Analysis)

Even with `144.00 Hz` unlocked, `AudioPolicy` fixed, `PipaOplusHardwareOverlay` active, and `0` `SystemServer` crashes, **ColorOS 16 from `OPD2514` (Snapdragon 8 Elite tablet) remained noticeably sluggish in app open/close animations on `pipa` (Snapdragon 870)** for structural reasons:

1. **Missing OPlus Performance & Scheduler HALs (no CPU/UI boost):**
   - `OPD2514` relies on `vendor.oplus.hardware.performance.IPerformance/default` (missing on `pipa` -> `PerformanceManager.getPerformanceService()` throws `NullPointerException` on focus switches in `OomAdjusterExtImpl.adjustUxProcess`), `vendor.oplus.hardware.urcc.IUrcc/default` (`SELinux denied` / not declared -> `UAH-UahAdaptHelper` fails), and kernel `OplusUIFirst` / `Hmbird` / `QosScheduler` (`qos feature no enable`).
   - Xiaomi `pipa` vendor runs QTI `perf@2.2` (`libqti-perfd-client.so`), which `OPD2514`'s OPlus framework never triggers during app launch animations, leaving cores unboosted at ~`844–1286 MHz` under `schedutil`.
2. **SurfaceFlinger VSync pipeline defaulted to ~3x the 144 Hz budget:**
   - Live `dumpsys SurfaceFlinger` measured `app duration: 10.11 ms`, `SF duration: 9.72 ms` (`~19.83 ms` total against a `6.94 ms` 144 Hz frame period), `Total missed frame count: 8739` (`8581` HWC / `6827` GPU), and Launcher `20,919` high input latency events / `32.61%` legacy jank (`50th = 8 ms, 90th = 20 ms, 95th = 26 ms, 99th = 46 ms`).
3. **Heavy RenderEngine shader/blur load + Adreno 650 Vulkan regression:**
   - ColorOS 16 runs 15 RenderEngine runtime effects (`u_blurStrength`, `u_glowRadius`, `u_boxBlurSize`) + `animationBlurrySwitch=1` + `system_material_blur_enable=1`.
   - Tested A/B live (`live14`, 3x `Settings <-> Launcher`):
     - **`Skia (Vulkan)` (`debug.hwui.renderer=skiavk`):** `50th = 12 ms`, `90th = 34 ms`, `95th = 61 ms`, `99th = 150 ms`, `Janky = 26.09%`, `Legacy jank = 52.17%`.
     - **`Skia (OpenGL)` (`skiagl`):** `50th = 8 ms`, `90th = 32 ms`, `95th = 40 ms`, `99th = 53 ms`, `Janky = 20.05%`, `Legacy jank = 40.45%`.
   - **Rule:** Never use `skiavk` on `pipa` Adreno 650 with this HAL stack; `Skia (OpenGL)` is significantly faster.
4. **Per-frame `CompositionEngine` log spam & memory pressure:**
   - During animations, `surfaceflinger` logs `CompositionEngine: map unknown (BT709 sRGB Full range)/(Unknown RenderIntent) to default color mode` on every commit (~144/s), plus `HWComposer: getLuts failed ... UNSUPPORTED (8)` (~4/s). Setting `ro.surface_flinger.use_color_management=false` in `system/build.prop` is ignored because `vendor` sets it `true` earlier (`init` `ro.*` write-once).
   - Live RAM usage on 8 GB `pipa` hovered around `7.61 GB used / 222 MB free` (`Swap: 4 GB`) with AI/HeyTap/OPlus daemons active (`AIUnit`, `PadConnect`, `horae`, `athena`, `DCS`).

### Better-Matched Alternatives for `pipa`
- **Lenovo Xiaoxin Pad Pro 12.7 2023 (`TB371FC`) — ZUI 16 (Android 14) / ZUI 17 (Android 15):** Same **Snapdragon 870 + Adreno 650 + 144 Hz LCD** lineage; uses QTI `QPerformance` and has much lighter compositor overhead (`scripts/zui17/port_pipa_zui17.py` in repo targets `TB320FC`).
- **OPPO Pad 1 (`OPD2101`) — ColorOS 14 (Android 14):** Native **Snapdragon 870** ColorOS tablet without ColorOS 15/16's missing flagship AIDL/Hmbird HALs.
- **HyperOS 2/3 (`pipa` native or `liuqin`) / Pixel Tablet (`tangorpro`) / Clean AOSP:** Native QTI HAL alignment or zero OEM-scheduler overhead.

---

## 3. Architecture & Boot Bringup Fixes (Solved & Verified on `pipa`)

If rebuilding ColorOS 16/17 on `pipa`, **every single item below is required to boot cleanly past `init`, `zygote64`, `netd`, `apexd`, and `system_server`**:

### A. Partition Layout, VINTF & SELinux
1. **Merge OPlus `/my_*` partitions into `system.img`:**
   - Merge `my_product`, `my_stock`, `my_region`, `my_manifest`, `my_company`, `my_carrier`, `my_engineering`, `my_heytap`, `my_preload`, `my_bigball`, `my_version` into `merged/system/<mp>/` so both DSU (`dynamic_partitions`) and Fastbootd `super` see them cleanly. Create an empty `/mi_ext` directory in `system` and ship a clean empty stub `mi_ext.img` (`0xe0f5e1e2`).
   - Strip conflicting `/my_*` `fs_config`/`file_contexts` conflicts and replace `ro.boot.*`/device IDs carefully (`25978` OP overlays removed).
2. **VINTF & SELinux 30.0 compatibility (from `hos3pad6` base):**
   - Copy `compatibility_matrix.5.xml` into `system/etc/vintf/`.
   - In `system/etc/vintf/compatibility_matrix.device.xml`, mark HALs missing from `pipa` `vendor`/`odm` as `optional="true"` (check against extracted `vendor/etc/vintf` + `odm/etc/vintf`).
   - Copy `30.0.cil` and `30.0.compat.cil` into `system/etc/selinux/mapping/` and `system_ext/etc/selinux/mapping/`. For `product`, copy `31.0.cil` -> `30.0.cil` replacing `_31_0` with `_30_0`.
   - **Critical `system_ext_file_contexts` fix:** Strip donor `25978` block-device rules that hijack `pipa` labels: `/dev/block/sda2`, `/dev/block/bootdevice/by-name/persist`, `/by-name/ddr`, `/by-name/xbl_sc_logs`.
   - Re-sign/patch `system/etc/selinux/plat_mac_permissions.xml` for `work/extras/pipa_release.jks` (`pipa_custom` / `pipa_release` certificate) so signed overlays & APK replacements (`PipaOplusHardwareOverlay`, `OplusBootReg`) pass SELinux seinfo assignment.

### B. Kernel 4.19 / Early-Kernel Bridges (`eBPF` + `APEX` + `32-bit Bionic`)
1. **`pipa_netbpfload` binary patch (`system/bin/pipa_netbpfload`):**
   - Android 16 (25Q2/25Q4) `netbpfload` aborts on kernels `< 5.4` (`tbz w10, #0`) and `< 5.10` (`tbz w8, #0`).
   - Extracted from `OPD2514` `com.android.tethering` apex (`bin/netbpfload`) and patched two ARM64 branches in `.text`:
     - `0x00B0B4`: `tbz w10, #0, #0xb0ec` -> `b #0xb0ec` (`0x1400000e`)
     - `0x00B0FC`: `tbz w8, #0, #0xb120` -> `b #0xb120` (`0x14000009`)
   - Wired via `system/etc/init/hw/init.rc` (`exec_start bpfloader` -> `exec_start pipa_bpfloader`) and service block in `system/etc/init/netbpfload.rc` with SELinux context `u:object_r:bpfloader_exec:s0`.
2. **`com.android.tethering` inner `libnetd_updatable.so` 4.19 BPF bypass:**
   - Kept `kernelVersion() >= 5.4` intact (so BPF map creation doesn't break), and bypassed the 5 unsupported 5.4/5.10-only open/attach gates in `/lib64/libnetd_updatable.so` (`.text` virtual addresses):
     - `0x51B8`: `43020054` (`b.lo #0x5200`) -> `12000014` (`b #0x5200`) (skip `cgroupsockrelease` open)
     - `0x53BC`: `89040054` (`b.ls #0x544c`) -> `24000014` (`b #0x544c`) (skip `get/setsockopt` open)
     - `0x559C`: `63010054` (`b.lo #0x55c8`) -> `0b000014` (`b #0x55c8`) (skip `cgroupsockrelease` attach)
     - `0x56C0`: `69020054` (`b.ls #0x570c`) -> `13000014` (`b #0x570c`) (skip `get/setsockopt` attach)
     - `0x9830`: `43010054` (`b.lo #0x9858`) -> `0a000014` (`b #0x9858`) (skip `>= 5.10` branch)
   - Rebuilt `apex_payload.img` (`debugfs` + `e2fsck -fy` + AVB hashtree footer with `SHA256_RSA4096`) and re-signed APEX (`zipalign 4096` + `apksigner` v1/v2/v3 `min-sdk 29`).
3. **Compressed-EROFS APEX repack & `com.android.virt.apex` checksum trap:**
   - Kernel 4.19 cannot mount donor EROFS `big_pcluster` / compressed APEX payloads (`apexd-bootstrap` fails!).
   - **Critical pitfall solved (`live8`):** Do **NOT** swap `com.android.virt.apex` with the `hos3pad6` base APEX! Replacing OPlus 16's `com.android.virt.apex` changed its boot-jar checksum (`0xa2b4fc9b` vs `0x04a06478`), making `system/framework/oat/arm64/boot-framework-adservices.oat` fail ART verification and bootloop `system_server`.
   - **Solution:** Keep **OPlus 16's own `com.android.virt.apex`** (plus all compressed-EROFS APEXes) and convert their inner `apex_payload.img` from compressed EROFS -> **ext4** (`mkfs.ext4` via WSL, preserving SELinux xattrs and AVB hashtree footer + `apex_pubkey` + re-signing the outer `.apex` ZIP + matching `pb` / build info). Also copy `com.android.vndk.v30.apex` into `system_ext/apex/`.
4. **32-bit vendor HAL `/system/lib` + Bionic bridge (`live7` fix):**
   - Extract `/system/bin/bootstrap/linker` and `/system/lib/` (excluding `.tango`, preserving `/system/lib/modules` symlink) from `hos3pad6` `system.img` into `merged/system/system/lib/` + `system/bin/linker`.
   - **Critical trap solved:** `OPD2514`'s `com.android.runtime.apex` is **64-bit only**, leaving `/system/lib/{libc.so,libdl.so,libdl_android.so,libm.so}` as dangling symlinks to `/apex/com.android.runtime/lib/bionic/...` and breaking 32-bit vendor HALs (`android.hardware.audio.service` / `android.hardware.bluetooth@1.0-service`). Copy real 32-bit binaries from `/system/lib/bootstrap/{libc.so,libdl.so,libdl_android.so,libm.so}` directly into `/system/lib/`.

### C. `zygote64` Native Loader, Connectivity RC & Hardware Removals
1. **`MiuiCamera` `libnativeloader.so` abort (`live7` fix):**
   - `zygote64` aborted if `/system_ext/etc/public.libraries-miuicamera.txt` didn't match the `.xiaomi.so` file naming! Write the list to **`/system_ext/etc/public.libraries-xiaomi.txt`** instead (exact `.so` filenames from `system_ext/lib64`).
2. **Broken init scripts / hardware features stripped:**
   - Remove `system_ext/etc/init/init.oplus.custom_logo.rc` and `system_ext/bin/do_replace_splash_logo.sh`.
   - Disable `service rusWifiBootCheck` in `system_ext/etc/init/init.sys.oplus.connectivity.rc` (calls missing `init.sys.oplus.wifi.RusUpgrade.sh`).
   - Strip OP25978 overlays (`android_framework_res_overlay.display.product.25978.apk`, `com.android.SystemUIResOverlay.25978.apk`), `SystemUIFingerprintRes_17_0_*`, `my_product/etc/permissions/android.hardware.fingerprint.xml`.
   - Strip OLED/LTPO-only features (`oplus.software.display.adfr_v32_lp`, `dolby_vision_support`, `hdr_vision_support`, `dsr_support`, `game_color_enhance_1.0`, `screen_heteromorphism`) for `pipa`'s IPS LCD.
   - Copy `pipa`'s `product/etc/displayconfig/*` into `merged/product/etc/displayconfig/`.

---

## 4. Audio, ColorMode RRO, 144 Hz, & Framework Patches (Solved & Verified)

### A. AudioPolicy `-22` (`-EINVAL`) Fix (`live8` -> verified `live9+`)
- Loading raw `pipa` `vendor/etc/audio/audio_policy_configuration.xml` in Android 16 `libaudiopolicycomponents.so` fails deserialization with `-EINVAL` (`-22`) due to 5 Xiaomi-only tokens.
- Clean `pipa`'s XML via regex and place it at **`/my_product/etc/audio_policy_configuration.xml`** (searched before `/vendor/etc/audio/` by 64-bit `libaudiopolicycomponents.so`, requiring **no vendor edits or ELF patches**):
  - Remove `<mixPort name="virtual_deep_buffer">`, `<mixPort name="uplink downlink input">`, `<mixPort name="voip record">`, `<devicePort tagName="Multiroute">`, and `<route>` sinks `"Multiroute"`, `"uplink downlink input"`, `"voip record"`, and the `"voip_tx"` mic-route variant.
  - Strip `,AUDIO_CHANNEL_IN_7POINT1` and `,virtual_deep_buffer`.
  - Verify none of these remain: `AUDIO_DEVICE_OUT_MULTIROUTE`, `AUDIO_OUTPUT_FLAG_VIRTUAL_DEEP_BUFFER`, `AUDIO_INPUT_FLAG_INCALL_UPLINK_DOWNLINK`, `AUDIO_INPUT_FLAG_VOIP_RECORD`, `AUDIO_CHANNEL_IN_7POINT1`.
- Result: full `Speaker`, `Wired Headset`, `BT A2DP`, and `USB` audio outputs load cleanly.

### B. `PipaOplusHardwareOverlay.apk` & ColorMode Crash Fix (`live9` -> `live10` fix)
- **Bug 1 (`live9`):** Android 16 rejects static RRO overlays with `android:priority > 9999`. Change `99999` -> **`android:priority="9999"`** (`PackageParser` accepts `0..9999`).
- **Bug 2 (`live9`):** `OPlus ColorManager` calls `ColorDisplayService.setColorModeInternal(303)`, crashing `SystemServer` with `IllegalArgumentException: Invalid colorMode: 303`.
- **Two-part fix:**
  1. Inject `config_availableColorModes` into `PipaOplusHardwareOverlay.apk` (`res/values/arrays_oplus_colormode.xml`) containing: `0..3`, `256..265`, `301..308`, `320`, `321`, `500..505`, `507`.
  2. Patch `services.jar` (`ColorDisplayService.smali` -> `setColorModeInternal(I)V`) to log a warning (`Unavailable colorMode X; clamping to natural (0)`) and clamp invalid modes to `0` instead of throwing.

### C. Unlocking True 144.00 Hz (`live11` -> verified `live13/live14`)
Verified live in `dumpsys SurfaceFlinger`: `activeMode={id=1, hwcId=1, 1800x2880, vsyncRate=144.00 Hz}`, `renderRate=144.00 Hz`.
- **Smali (`oplus-services.jar`):**
  - `OplusRefreshRateConfigs.smali`: `getDefaultMaxRate()F` -> `144.0f` (`0x43100000`), `isSupport144Hz(String)Z` -> `true` (`0x1`).
  - `OplusRefreshRatePolicyImpl.smali`: `getMaxRateIdInLimit144()I` -> return `mSupportMaxRefreshId`; `forceMaxRefreshRateSettings(I)I` -> return `p1` unchanged.
  - `OplusRefreshRateConfigs$RefreshRateConfigUpdater.smali`: `defaultMaxRate` fallback `0x78` (`120`) -> `0x90` (`144`).
  - `OplusRefreshRateUtils.smali`: `getDefaultRefreshRateId(0)` `:pswitch_0` `0x2` (`60`) -> `0x4` (`144`).
- **Config files (`my_product/etc/`):**
  - `refresh_rate_config.xml`: `ipePencilRateId="3"` -> `"4"`, `maxrefreshsettings="3"` -> `maxrefreshsettings="4" defaultMaxRate="144"`, `rateId="3-` -> `rateId="4-`, `-3"` -> `-4"`, and core UI packages (`com.android.launcher`, `com.android.systemui`, `com.android.settings`, `com.oplus.wirelesssettings`) `rateId="4-2-2-4"` -> `rateId="4-4-4-4"`.
  - `sys_dynamic_frame_config.xml`: `targetFramerate="120"` -> `"144"` (also tested enabling `10011`/`10012`/`10013` Legacy/Animator/ViewPropertyAnimator).
  - `oplus_vrr_config.json`: set `touch_idle`, `hw_enable`, `sw_enable`, `mvt_enable`, `cvt`, `frtc`, `mvt`, `touch_frame_change`, `limit_fps_when_app_exit` -> `False`; `frtc_capability` -> `144`.
- **Props (`my_product/build.prop`):** `ro.surface_flinger.game_default_frame_rate_override=144`, `persist.oplus.display.vrr=0`, `persist.oplus.display.ogfr.exclusive=144`, `ro.oplus.display.max_refresh_rate=144`.

### D. Core Framework & Short-Press Power Smali Patches
- **`services.jar`:**
  - `WindowState.isSecureLocked()Z` -> `false` (disable `FLAG_SECURE`).
  - `PackageManagerServiceUtils`: `compareSignatures` -> `0`, `verifySignatures` -> `false`, `checkDowngrade` -> void, `isDowngradePermitted` -> `true` (CorePatch).
  - `AppIdPermissionPolicy.checkPrivilegedPermissionAllowlistIfNeeded(...)Z` -> `true`.
  - `UsbDeviceManager$UsbHandler`: `usb-screen-unlocked-config-%d` fallbacks `""` -> `"mtp"`.
  - Clear stale `services.*` and `oplus-services.*` `.art`/`.odex`/`.vdex`/`.fsv_meta`/`.prof`/`.bprof` caches from `/system/framework` & `/system/framework/oat/arm64`.
- **`oplus-services.jar`:**
  - `PermissionManagerServiceExtImpl.hookShouldGrantPermissionBySignature`: whitelist `com.android.camera`, `com.pipa.customisation`, `com.pipa.oplus.hardware.overlay`.
  - **Short-press Power sleep/wake lag fix (`live13` verified: `6 ms` sleep / `70 ms` wake):**
    - `SinglePowerKeyMonitor$OplusPowerKeyRule.getMaxMultiPressCount()I` -> `1` (removes `300 ms` double-press wait).
    - `PhoneWindowManagerExtImpl.smali`: `const-wide/16 p3, 0xdc` before `OplusPowerKeyHandler.sendMessageDelayed` -> `0x0` (removes `220 ms` OPlus delay).

### E. `--debug-adb` Pitfalls (For DSU Bringup vs Final Release)
- **Critical `live8` trap:** Using `compat_adbd` (`extras_originos6/adbd`) in `/system/bin/adbd` **MUST unlink** the 5 `adbd_dbg_libs` (`adbd_flags_c_lib.so`, `libadb_pairing_auth.so`, `libadb_pairing_connection.so`, `libadb_pairing_server.so`, `libadbconnection_client.so`) from `/system/lib64/` — otherwise they shadow `/apex/com.android.adbd/lib64/` and crash `SystemServer` with `EVP_pkey_rsa` symbol errors.
- Gate USB teardown on `property:sys.boot_completed=1` in `init.usb.configfs.rc` and remove `updatable` in `init.usb.rc` during bringup only.
- Note: Under `--debug-adb`, `adbd` runs in the `bootstrap` mount namespace so `adb shell screencap` and `uiautomator` fail looking for `/apex/com.android.os.statsd/lib64/libstatssocket.so`. Use `adb shell input keyevent 120` (`KEYCODE_SYSRQ`) and pull from `/sdcard/Pictures/Screenshots/` (works cleanly outside Setup Wizard). Always omit `--debug-adb` for clean release builds.

---

## 5. Open / Remaining Fixes & Tuning Traps (Pick Up Here If Revisiting)

If someone resumes ColorOS 16 (`OPD2514`) on `pipa`, these are the exact remaining items we isolated on `live14`:

1. **Setup Wizard Wi-Fi Skip (`OplusBootReg.apk` + `WirelessSettings.apk`):**
   - *Symptom:* Tapping **Skip** (`app:id/leave_wifi_setup_wizard` in `com.oplus.wirelesssettings/com.android.settings.SettingsActivity`) launches `com.coloros.bootreg/.settings.activity.WizardSwitchPage` (`act=com.oplus.bootreg.action.wifisetting_to_bootreg`), which returns immediately to Wi-Fi Setup Wizard.
   - *Exact root cause found on `live14`:*
     - Keep `OplusBootReg` `res/values/strings.xml` `<string name="exit_to_action_in_initial_setup" />` **stock empty** (populating it triggers `CommonUtil.isGoogleToCompletePage() == true`, stalling on missing `google_post_setup` wizard stack).
     - `RouterUtil.smali` (`jumpToHomePage` suspend point `goto :goto_0` -> `goto :cond_4` + `activity.finish()` after `resumeNextAction`) **already fixes `"Let's go" -> Launcher`** on `CompletePage`.
     - **Remaining edit needed in `OplusBootReg.apk`:** In `WizardSwitchPage.smali` -> `handleWifiSettingsSwitch()` (lines `~735–755`), `checkValidWizardStack("welcome")` / `"quick_start"` logs `"handleWifiSettingsSwitch, suspend point warning!"` and falls through to `goNextFromWelcomeOrSkipQs()`, which calls `WizardManagerWrapper.resumeNextActionWithCode(this, 0xca)` — a **no-op** when `wizardStack.peek()` is `null`. Patch that missing-stack branch to call `RouterUtil.jumpToCompletePage(p0)` + `finish()` + `return` (or `jumpToNextPage`).
     - *(Quick ADB bypass on live test device: `settings put global device_provisioned 1; settings put secure user_setup_complete 1; am force-stop com.coloros.bootreg; am force-stop com.google.android.setupwizard; am force-stop com.oplus.wirelesssettings; am start -n com.android.launcher/.Launcher`.)*

2. **Long-Press Power Menu vs Assistant Default:**
   - *Root cause found on `live14`:* `SettingsProvider`/OPlus initializes `Settings.System.quick_turn_on_voice_assistant = 1` into the database on first boot, overriding any `getInt(..., 0)` fallback in `StrategyShutdown.smali`.
   - *Exact remaining fix in `StrategyShutdown.smali` (`refreshShutdownStyle()`):* Also replace `:cond_2`'s `ShutdownStyle::POWER_VOLUMEUP` with `ShutdownStyle::POWER` (in addition to `POWER_LONG` -> `POWER`), or clear/override the initializer in `SettingsProvider` so holding Power for ~`500 ms` (`onLongPress`) always triggers `ActionsDialog` directly from first boot.

3. **Smoothness, Blur & VSync Rules (Avoid What Broke `live12`/`live13`/`live14`):**
   - **Never set `ro.surface_flinger.supports_background_blur=0` alone:** Leaves ColorOS App Drawer / folders translucent without blur so background widgets/clock/icons overlap unreadably (`live13` regression, confirmed in screenshot). Keep `supports_background_blur=1`; if GPU load needs reduction, turn off **`animationBlurrySwitch=0`** and **`system_material_blur_enable=0`** instead.
   - **Use `Skia (OpenGL)` (`skiagl`), NOT `Skia (Vulkan)` (`skiavk`):** `skiavk` increased Launcher median frame time by +50% and tripled 99th-percentile spikes on Adreno 650.
   - **Never set `debug.sf.use_phase_offsets_as_durations=1` without also overriding `vendor`'s negative `-4ms` phase offsets (`live12` crash):** `vendor/build.prop` sets `debug.sf.high_fps_early_phase_offset_ns=-4000000`, `high_fps_early_gl_phase_offset_ns=-4000000`, `high_fps_late_sf_phase_offset_ns=-4000000`, causing `WorkDuration::validateSysprops()` `SIGABRT` if `use_phase_offsets_as_durations=1` reads any negative prop. Conversely, without `use_phase_offsets_as_durations=1`, `SurfaceFlinger` ignores `debug.sf.late.*.duration` and uses its `~19.8 ms` multi-frame fallback. Override **both** `debug.sf.high_fps_*` AND `debug.sf.{early,earlyGl,late}.{sf,app}.duration` positively (e.g. `4500000` / `5000000` for 144 Hz, or consider `120 Hz` cap `8.33 ms` for fewer dropped frames on SD870).
   - **Missing boost workaround:** Because `IPerformance` / `IUrcc` don't exist on `pipa`, `top-app` CPU `uclamp.min` / `schedutil` tuning via an `init` `.rc` (and debloating non-essential AI/telemetry daemons) is needed if pushing ColorOS 16 daily-driver smoothness on SD870.
