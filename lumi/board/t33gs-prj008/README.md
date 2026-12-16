# Ingenic T33gs board (T33 SoC, PRJ008)

This directory describes the current **T33gs** board: an SK032T4 board on the
Ingenic T33 SoC, identified in the captured firmware as PRJ008 and fitted with
an SC4336 image sensor. The board identity is T33gs; `t33` in this path and in
the build configuration names the SoC family. It is distinct from the other
T33 hardware targeted by the older TINA runtime. The SDK has SC4336 source for
PRJ007 only; the build stages that source under PRJ008. The sensor has now been
detected at I2C 0x30 and produced the validated primary RTSP stream; long-run
operation and alternate ISP features remain unverified.

## Optional Person 320 worker

Enable `BR2_PACKAGE_LUMI_T33_AI=y` only for the PRJ008 trial. Pass
`LUMI_T33_AI_BUNDLE` as the absolute path of the unpacked compact
Person 320 bundle from lumi-ingenic-ai-detection. Check the resulting
SquashFS against the 12 MiB root partition before deployment.

The package installs the detector, four SDK libraries and the verified
`model/yolov5s_person_fqat_nv12_320_t33_uclibc.mgk` under `/lumi/ai`.
S62 checks the path and SHA-256 before loading the model. Detection
requires no SD card. Update the detector and model together by firmware
update. The base defconfig keeps this package off.

On images marked with `/lumi/bin/guard-manager-v1`, Guard starts the
detector via `S62lumi-ai guard-run` and owns its restart policy. Check
`/run/lumi-guard/status.json`, then verify that `frame_id` advances at
`http://127.0.0.1:18089/health`. Process readiness alone does not indicate
frame progress.

The detector requires Core wire 7 with `lease_ai_frame`. Motion and AI
share the FS2 hardware scaler. The Person 320 profile supplies the required FS2 size. Core lends at most one of three NV12 buffers to the detector.
A private Unix socket carries the address and the completion ACK. If the
reader disconnects during DMA, Core isolates the buffer until reboot.

The trial targets five detections per second with `ai.interval_ms` set to
200 and `ai.cpu_limit_percent` set to 95. The shared FS2 worker increases
the interval to at least 333 ms at 90.25% system CPU. From 95% it pauses
capture and rechecks admission every 250 ms. CPU samples update once a second.
Live viewers send the session ID in `X-Live-Session` to align SSE results
with the video RTP clock.

S62 reads the same validated boot settings as S60. The default
`ai.view_subnet` is null for local access only. For read-only JSON on
a trusted LAN, set it to the camera's private IPv4 network in CIDR
notation (for example `10.10.60.0/23`) and reboot. Allow the configured TCP port (default 18089) only
from that subnet on the LAN interface in the provisioned firewall policy.
The detector cannot change firewall policy. Keep controls on localhost.
To disable sharing, restore null, remove the firewall exception and reboot.
The P2P viewer receives boxes over the camera SSE endpoint on port 18080.

### Measuring the compressed core and embedded model

Use `T33GS_CORE_NOR_SIZE=1` with `T33GS_CORE_FEATURES=t33gs-guard-manager`
on the streamer's `build-t33gs` target.
Build the detector with `BUNDLE_FIRMWARE_SIZE=1 BUNDLE_COMPACT=1` and
the Person 320 MGK. The relay trial used its QUIC profile with
`-Z build-std-features=optimize_for_size` and additional RUSTFLAGS
`-Zlocation-detail=none -Cforce-unwind-tables=no`.

```sh
python3 contrib/measure-t33gs-person.py --userspace "$USERSPACE" \
  --core "$CORE" --supervisor "$SUPERVISOR" --bundle "$BUNDLE" \
  --relay "$RELAY" --guard multicall
```

The tool checks the original image, rebuilds a temporary SquashFS and
compares the extracted core and MGK with the inputs. Exit status is
nonzero for an oversized image or a failed check. The size estimate uses
a trial inventory. Release packaging still requires a gateway build receipt
bound to the merged binary and verification of the final image.
The experimental S34 script expands the core into /run before S35board
uses lumi-config. Validate tmpfs capacity, boot time and all services on
hardware before enabling this path in a release.

## Build

The current T33gs kernel release is `4.4.94-lumi-t33gs`. Run
`make BOARD=lumi_t33gs_prj008_sc4336 -j4` to build from local sources through
Buildroot and produce full NOR firmware and an OTA archive. `make t33gs-full`
is a compatibility alias. See the [CI/local build guide](../../../ci/t33gs/README.md) for
source paths, SDK inputs and build options. To build only the kernel and matching
modules, use `contrib/build-t33gs-k4494.sh --all`.

The [4.4.94 runbook](https://github.com/rd-lumi-software/lumi-ipc-streamer/blob/main/harness-docs/runbooks/t33gs-kernel-4494.md)
documents verification and the recovery boundary. A build is a candidate until
board checks pass. The old Buildroot board configuration is retired from the
current build path.

Compact runtime builds after 2026-10-11 install core, integrated HTTP/RTSP/P2P
gateway and a POSIX supervisor; recorder and combined voice worker are optional.
The image hook removes the old RTSP, motor, P2P and two voice executables, and the
boot scripts no longer launch/watch standalone P2P. Keep the external relay
connector when configured. Historical process descriptions below refer to the
earlier image.

Voice credentials/model are
separately provisioned under root-owned mode-0700 `/overlay/lumi-voice`, with
mode-0600 `ENABLED`, `READY`, `model.tflite`, `voice.conf`.
Rootfs ships tuned non-secret defaults at `/lumi/webrtc_profile.ini` (80 Hz mic
high-pass filter, `kLow` noise suppression, and `+12 dB` / `-3 dBFS` fixed-digital
mic AGC paired with `IMP_AI_SetGain=27`) and `/lumi/luvox-init.json` (auto `CAMERA-<MAC>`
external ID with built-in `take_snapshot`, `control_ptz`, `get_volume`, and `control_volume` tools); optional mode-0600
files under `/overlay/lumi-voice/` override those defaults when present.
`ENABLED` retains `cpu16k-v1`. S60 copies the model/AEC/init state to RAM before core
starts. S60 checks and sources `/overlay/lumi-voice/voice.conf` (shell export
assignments), reapplies the JSON settings, then validates them using the voice worker's
safe `--check-config` before starting the supervisor/core. Each process reads
its own environment through clap; changes require a reboot on T33. Provision
`tools/voice-runtime/config/voice.conf.example` from the streamer repository
with this device's secret; the main supervisor owns combined voice restart. None of those private
credentials belongs in the firmware. Without a mounted card, the recorder stays alive
to manage hotplug/format; recording waits for usable storage.

## Persistent camera configuration

On PRJ008 the single writable configuration is
`/overlay/lumi-gateway/config.json` (200:200, mode 0600). Both boot and
runtime use that path. An existing `/overlay/config.json` only seeds a
missing gateway file. Preserve the gateway directory during an OTA.
Do not replace a provisioned file with the factory profile.

At boot, `lumi-config init` merges missing fields from
`/lumi/camera-profile.json` into the device settings. Existing values win.
PRJ008 images previously forced the main stream even if the stored
legacy P2P path said `/second`. The initial migration of a file without
`webrtc` restores the effective `/main` selection. Later choices of
`/second` are honored. RTSP width, height and FPS compatibility fields
are derived from the selected channel. Invalid settings leave the file
untouched and stop runtime startup. The boot environment and config
snapshot in `/tmp` are generated files.

### Device schema v2

The factory `defaults` object has the same layout as the writable file.
Keep the top-level `schema_version` at 2. The enclosing camera profile
has its own version. On first boot after an upgrade, the loader accepts
unversioned JSON and writes v2 atomically after validation. Save the old
file before upgrading if a firmware rollback is planned. Restore the
matching JSON when rolling back. Older images cannot read v2.

| Group | Settings and migration |
|---|---|
| `system` | Camera name, generation, UTC offset, LED, HTTP LAN binding, gateway workers (1–2) and reset hold (1000–60000 ms). The gateway maintains generation. |
| `video` | Stream enablement, FPS (1–25), GOP (1–2 × FPS), H.264 intra budget (25–120%), exposure limit, sharpness, SINTER, TEMPER, capture keepalive and idle polling (4–20 ms). |
| `audio` | Capture, talkback, speaker volume, microphone gain and mute. |
| `image` | Orientation, night vision and `isp_running_mode`. The latter also supplies the automation manual mode. |
| `ai` | Port, confidence filter, frame interval, retry ceiling, CPU and duty limits, memory, nice level and LAN subnet. `box_score_percent` uses a strict greater-than comparison (5–99%). |
| `voice` | Wakeword threshold, Luvox playback timing and interruption. |
| `webrtc` | Pacing (1–32 Mbps), four descending bitrate profiles, viewer limit, local bind, stream path, H.264 profile, adaptive policy and retransmission cache (1–512 packets). Fixed rate applies when adaptive control is off. |
| `rtsp` | `port` also drives automatic relay forwarding. `lan` and `system.http_lan` select all IPv4 interfaces when true and loopback when false. |
| `recording` | Stream, mode, schedule, prebuffer, quota, audio, query workers (1–4), read isolation and index format. Leave `hourly` null to detect the card layout. |
| `ptz` | Inversion, presets, automatic homing, motor rate (1–100 halfsteps/s), sweep (1000–15000 ms) and axis ranges in halfsteps. Null derives a range from sweep time. |
| `automation` | Motion policy, idle rate, dwell timers, exposure and day/night control. |
| `guard` | Health thresholds, worker retries, reboot limits and watchdog timing. |
| `relay` | Relay destinations, protocol, routing policy and logging. HTTP targets loopback port 18080 and QUIC certificate verification stays enabled. |
| `modules` | Boot switches for supported modules. |
| `diagnostics` | Performance diagnostics and snapshot timing. |

The loader maps legacy `startup` and `connectors` values into their
functional groups. Use JSON numbers for ports, limits, rates and thresholds,
and JSON booleans for switches. The internal boot snapshot and API retain
their runtime representation. S60 and S62 read the generated environment.
Keep the qualified `board_defaults` in the firmware profile. A migrated
nondefault override appears as `video.bitstream_profile`, `ai.allow_zero_pixfmt`
or `ai.shared_fs2_side`. AI requires 320 on this model. Uncompiled transport
profilers and disabled live ISP tuning are omitted from the device file.

When the `voice` group is absent, boot imports literal tuning assignments
from `/overlay/lumi-voice/voice.conf` once. Use a JSON number for
`wake_threshold` (strictly between 0 and 1), a boolean for `interrupt`, and
integer milliseconds for `goal_ms`, `capacity_ms`, `prefill_ms`,
`tail_wait_ms` and `report_interval_ms`. Keep secrets, token endpoint,
model assets, AEC profile, init payload and provisioning markers separate.
The firmware selects RISC-V and embedded workers from the installed build.
Standalone AI automation and diagnostic trial files are outside the boot profile.

BusyBox reads validated `guard.watchdog.feed_ms` and `timeout_ms` as whole
seconds from `/tmp/lumi-watchdog.seconds`. Feed every 1–10 seconds, with
a timeout of 10–30 seconds and at least three times the feed period. If
boot preparation fails, the independent watchdog uses 10 and 30 seconds.

To check the profile with host binaries, run
`lumi/scripts/tests/test-prj008-config.sh /path/to/streamer/target/debug`
after building lumi-config, ipc-stream-core and ipc-stream-services.

For maintenance, edit a private copy of the full device file and run
`/lumi/bin/lumi-config validate /lumi/camera-profile.json /path/to/candidate.json`.
Keep the owner and mode when replacing the device file atomically.
Reboot to apply changes to these boot groups. Live API updates preserve them.
Avoid concurrent file and API edits. A live save detects a changed boot
group and rejects the stale write. Hardware dimensions, sensor and FS2
cadence, model assets, identity, credentials and firewall policy remain
separate. The AI package must be installed for AI settings to take effect.

The runtime uses H.264 on both channels, compact1 bitstream buffers,
shared AI zero-pixfmt mode and disabled work profiling.

The embedded worker image uses a 35% H.264 intra budget to limit the
time spent encrypting and sending keyframes. At 4096 kbps this caps the
I-picture at 1433 Kbits. Both H.264 channels use this setting, including
the main stream shared with recording. The separate worker image retains
50%. The WebRTC pacer keeps its 32 Mbps default. The 35% profile was
measured on .241 with one viewer. Fine detail may vary with the scene.

For a newly initialized device, `overlay/lumi/camera-profile.json` enables the
microphone and talkback and selects continuous main-stream recording with audio,
300-second segments and a 2 GiB recording quota. These are initialization
defaults: an OTA retaining overlay preserves the existing device configuration.
Wi-Fi, device identity, voice credentials, flip and day/night choices remain
device-specific and are not copied from either camera into the shared profile.
The external Web Viewer and its receiver playout hints are separate from firmware.

The full build compiles userspace and checks the resulting rootfs before image
packaging. Image build is not flash authorization or board qualification.

## Historical board bring-up

The former board bring-up path has been removed from the active source tree.
Its measurements remain in [peripherals.md](peripherals.md) and the streamer
evidence records. The former build created an
OpenIPC musl rootfs and kernel, then uses the SDK GCC 5.4 uClibc toolchain to
build the TX-ISP and SC4336 modules. The SDK ISP archive and media libraries
are copied only into the ignored output directory and the generated test
image; they are not checked into Git.

The T33 SDK `libimp.so` uses uClibc, while OpenIPC userland uses musl. The
build puts `libimp`, its support libraries, and the matching SDK uClibc
runtime under `/opt/ingenic-t33/lib`; they must not be added to the normal
musl library path. The bundled probe uses its private uClibc interpreter and
library path when launched directly.

The current firmware build embeds the repository-owned runtime, including API,
RTSP, snapshot decoder, recorder, motor executable, WebRTC worker and relay.
See the integrated-image section below; older separately deployed releases are
historical.

The experimental `t33-sensor-probe` utility uses the T33 SDK sample's sensor
registration sequence for SC4336 on I2C0 at `0x30`, CSI0/MCLK0, reset GPIO
PA20 and the SDK sample's sensor-switch GPIO PA25. Start the board driver
modules, then run:

```sh
/opt/ingenic-t33/t33-sensor-probe
```

It prints whether `IMP_ISP_AddSensor` and `IMP_ISP_EnableSensor` succeed and
leaves the sensor active so `dmesg` and `/sys/bus/i2c/devices` can be checked.
Press Ctrl-C to disable and remove the sensor cleanly. PA20 comes from the SDK
sample and still needs confirmation against this board's wiring.

`t33-frame-probe` runs the complete ISP and FrameSource initialization, reads
three frames from a one-buffer 2560x1440 NV12 channel, samples five offsets
from each buffer, then releases the frames:

```sh
/opt/ingenic-t33/t33-frame-probe
```

The buffer depth is kept at one because the T33gs runtime has limited RAM. The
board has 128 MiB DRAM. Its original 64 MiB Linux / 64 MiB TX-ISP split was
reduced to 96 MiB / 32 MiB through the U-Boot environment. The current
one-sensor RTSP pipeline booted and streamed with that split; the build script
uses 96/32 by default. Keep the 32 MiB TX-ISP region until broader ISP features
or a memory high-water measurement justify reducing it. Long-duration capture
remains to be checked. Scanning whole frames in userspace can exhaust RAM.
The current SDK returns `pixfmt=0` in frame metadata even when NV12 is
requested; the header labels zero as YUV420P, so verify plane layout before
passing these buffers to a streamer.

T33gs SC4336 registration requires the matching PRJ008 day and night ISP tuning bins
at `/etc/sensor/sc4336-PRJ008-{day,night}.bin`. The build extracts these from
the supplied original camera firmware into ignored SDK work output and installs
them in the image; the proprietary binaries are not stored in Git. The TX-ISP
module uses its SDK defaults for `direct_mode` and `ivdc_mem_line`; forcing
direct mode with a fixed IVDC line count produced ISP UV overflow and zeroed
FrameSource buffers on this 2560x1440 sensor.

## RAM boot

Use `output/t33-openipc-driver-test/tftp/openipc-t33/boot-openipc-t33.txt` as
the U-Boot command reference. Serve that directory over TFTP, set `serverip`
to the TFTP host and `ipaddr` to an unused camera address, then run the listed
`tftp` and `bootm` commands at the U-Boot prompt. The script uses an initramfs
and does not write NOR or save U-Boot environment changes.

The generated 16 MiB NOR candidate uses this layout:

| Region | Range | Size |
| --- | --- | ---: |
| SPL + U-Boot | `0x000000–0x03ffff` | 256 KiB |
| Kernel | `0x040000–0x2bffff` | 2.5 MiB |
| SquashFS root | `0x2c0000–0x6bffff` | 4 MiB |
| `rootfs_data` | `0x6c0000–0xff7fff` | 9.21875 MiB |
| U-Boot environment | `0xff8000–0xffffff` | 32 KiB erase block (16 KiB data) |

The final NOR erase block is reserved for U-Boot environment data. The image
seeds a valid CRC environment and installs `/etc/fw_env.config`, preventing
`fw_printenv` from scanning invalid offsets and delaying startup. Wi-Fi tools
include `iw`, `wpa_supplicant`, and `wpa_passphrase`. To scan and connect:

```sh
iw dev wlan0 scan
fw_setenv wlanssid 'your-ssid'
fw_setenv wlanpass 'your-password'
/etc/init.d/S40network restart
```

The boot log showed `check_mac` taking about 32 seconds when fw_env had no
configuration; it invokes the failing env utilities several times. This is the
measured dominant avoidable delay. The prior image also lacked kernel overlayfs
support, so OpenIPC's persistent root overlay did not mount and writes to `/etc`
and `/mnt` failed. The env configuration fixes the fw_env delay; writable-root
support remains a separate kernel limitation in this SDK port.

The T33gs kernel fragment disables `CONFIG_JZ_MAC`: its GMAC pin group overlaps
the eight ULN motor inputs (GPIOs 38–43, 45, 46). `S35board` puts these inputs
in GPIO output-low mode through `lumi-t33gs-motor-gpio-init` and releases its
claims for a motor controller. It
skips already exported pins and retains a claim if low readback fails. This
prepares the pins; it does not establish coil order or enable the PTZ API.
The earlier kernel enabled GMAC but failed to initialize Ethernet. Linux
Ethernet and Linux TFTP are unavailable with the new fragment; U-Boot has its
own independent pinmux/network configuration.
The kernel-only rollout and boot GPIO checks are recorded in
[motor pinmux verification](motor-pinmux-20261005.md). The current read-only
rootfs invokes the same helper from its writable supervisor wrapper; the
updated `S35board` will be included in a future rootfs build.
Serial console uses `ttyS1` at 115200 baud. The current kernel/rootfs were
deployed over the attached serial workflow and booted successfully; U-Boot and
its environment were not rewritten.

The current PRJ008N NOR candidate is
`output/t33-openipc-driver-test/images/openipc-t33gs-prj008n-nor-16m-mem96-rmem32-s65-mmc-loginfix.bin`.
It was assembled from that output directory's `uImage`, `rootfs.squashfs`, and
PRJ008N `u-boot-with-spl.bin` using `contrib/pack-t33gs-nor16.py`. The image is
16 MiB; SHA-256:
`25ed3d408cc8034949c958f203a5ab6a75ba6d040d1b77d2edcd393c00ec7ad9`.
The packer checks the MIPS/LZMA uImage header and CRC, SquashFS v4 metadata,
partition capacities, and writes a CRC-seeded U-Boot environment with the
96 MiB Linux / 32 MiB TX-ISP arguments. Its kernel slot hash is
`ff4aaad79f37079eb70657856049978c0ca2d7dd35c8b13fd0bcbef0ad179b15`; its
rootfs slot hash is
`1a15e3a0f8003b8397db02238dd98c71db9b9048a22754c0e7363875a0dd1ef4`. Those
two partitions have been flashed and booted on T33gs; the full NOR candidate
has not been staged to `10.10.60.6`. The older `s61` image remains on that
staging host and is superseded. The current boot validates Wi-Fi auto-connect,
persistent streamer startup, and the primary RTSP profile. The detected
`mmcblk0` has no partition table or filesystem, so recording storage is not
available. See the streamer's `t33gs-rtsp-2026-09-30.md` evidence log for
runtime results.

After a RAM boot, inspect `dmesg`, `/proc/mtd`, module load status, I²C
adapters, and sensor detection before attempting other hardware features. The
SC4336 driver was derived from the SDK's PRJ007 source; initial sensor
detection and one primary stream are validated, but sustained operation and
secondary profiles are not.


## Integrated firmware — 2026-10-08

The historical image bundled `package-t33gs-p2p-runtime` from the sibling
streamer checkout and installs its verified package into
`/usr/lib/lumi-ipc-streamer` in SquashFS. Device configuration remains under
`/overlay/lumi-ipc-streamer`; binaries are not copied into JFFS2 at startup.
The package includes core, RTSP worker, HTTP services, supervisor, motor owner,
snapshot decoder, recorder, WebRTC worker and the compressed relay-agent.
The matching native motor module is compiled from sibling `lumi-ipc-linux`.
No relay identity key is embedded.

The former post-build hook checked executables, package checksums and packaged
relay identity keys. The current 4.4.94 assembly path is described above.

This replaces the old 4 MiB root/9.2 MiB runtime layout:

| Region | Offset | Capacity |
| --- | --- | --- |
| SPL + U-Boot | `0x000000` | 256 KiB |
| Kernel | `0x040000` | 2560 KiB |
| SquashFS with runtime | `0x2c0000` | 12288 KiB |
| Writable configuration | `0xec0000` | 1248 KiB |
| Environment erase block | `0xff8000` | 32 KiB |

Use the full NOR image for migration from the old layout. Flashing only the
expanded rootfs with old bootargs would overlap rootfs_data. Full NOR flashing
resets Wi-Fi settings and device configuration. The seeded environment and
PRJ008N U-Boot fallback both use the new map and mem96/rmem32. The SquashFS
XZ block is 256 KiB; the existing kernel supports XZ SquashFS.

After Wi-Fi obtains an IPv4 address, S60 starts the stack and S61 monitors it.
The default listeners are `0.0.0.0:18080` for HTTP and `0.0.0.0:18554` for RTSP.
Main video uses H.264 for the embedded WebRTC worker. Public API examples:

Timestamp and Lumi logo are enabled by default on both streams and direct ISP
PNG capture. To disable OSD on current images, set `modules.osd` to false
in `/overlay/lumi-gateway/config.json` and reboot.

```sh
curl http://CAMERA_IP:18080/health
curl http://CAMERA_IP:18080/api/v1/media/status
curl -X POST http://CAMERA_IP:18080/api/v1/media/snapshot -o capture.png
curl http://CAMERA_IP:18080/api/v1/ptz/capabilities
```

Recorder is launched from firmware only when SD/USB storage is mounted under
`/mnt`. WebRTC starts with the public example configuration. Relay starts only
after a device-specific key is provisioned in `relay-key.json` (root:0600).
On current images, check `modules.ptz` in the same JSON file for the
device's PTZ setting. Enable PTZ only on qualified boards.
The motor driver defaults to 50 halfsteps/s. Talkback, home and other unimplemented
features retain their existing unsupported responses.

Build/packaging and simulated init checks do not establish board behavior.
Record an actual boot, API snapshot, RTSP and PTZ qualification separately.

### WebRTC transport profile

The unified runtime recipe pins `T33GS_GATEWAY_DMA_AES=1`,
`T33GS_GATEWAY_DMA_GCM_BATCH=1`, and `T33GS_GATEWAY_DMA_GCM_MXU2=1`.
The preceding qualified runtime used this profile; selecting DMA AES alone
leaves GHASH on the CPU and is not an equivalent build configuration.

Packaging checks `ipc-stream-services.build-info` against the actual ELF and
requires the DMA batch/direct MXU2 backend. The installed
`/lumi/gateway-profile.json` records that backend, feature list and ELF SHA256;
the assembled-rootfs verifier checks them again. `python3
ci/t33gs/test_pipeline.py` covers the build environment, a downgraded profile,
missing receipts and a receipt belonging to another ELF. Native FPS/CPU and
simultaneous audio/video operation still require camera validation.

### Phase 3 process manager trial, 16 December 2026

The measurement above removes the shell supervisor and compares the extracted
Core, detector, Relay and MGK with the source bytes. Guard multicall uses Rust
opt-level s and a size-optimized standard library. The December 16 direct FS2
image built on the December 9 sdformat base used 12,488,704 bytes, leaving
92 KiB. Both test devices booted this image and passed rootfs SHA-256
readback. Recheck size after changes. The measurement command produces no OTA.

S34 unpacks three executables into private tmpfs and verifies all hashes
before binding Core last. Guard uses a separate PID via a symlink to the
Core executable. S61 retains network and log maintenance and the bounded
reboot path. BusyBox retains the hardware watchdog. Verify boot memory,
process ownership, crash recovery and intentional stops on hardware
before changing the default image.
