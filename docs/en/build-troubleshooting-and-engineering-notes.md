# Build Troubleshooting and Engineering Notes

## Temporary tools are not executable in a macOS shared folder

**Symptom:** BitBake reports `quilt: Permission denied` during `do_patch`. GCC configuration may later report `gnu-configize: Permission denied` as well.

**Cause:** Yocto generates and executes many native scripts during a build. In shared-state cache entries and work directories left by earlier failed builds, the executable bits on these scripts were incorrect. Moving the temporary directory alone does not repair cache entries that already exist.

**Fix:** Set `TMPDIR` and `SSTATE_DIR` on Colima's Linux ext4 disk. Add fixes for `quilt-native` and `gnu-config-native` to this project's Yocto layer so the required commands are explicitly installed as executable files. To inspect the effective build configuration from a KAS shell, run:

```sh
bitbake -e gnu-config-native | grep -E '^(TMPDIR|SSTATE_DIR)='
```

Old work directories can retain failed state after the cache location changes. Clean only recipes confirmed to be corrupted, then let BitBake rebuild them. Do not put the temporary build tree in a delivery archive.

## User-namespace restriction on Ubuntu 24.04

BitBake's `pseudo` may be affected by `kernel.apparmor_restrict_unprivileged_userns`. The build wrapper temporarily changes this setting only for a single KAS command and restores the original value with an exit handler. If a build is forcibly terminated, check that the setting was restored.

## RAUC development-certificate path differs from the example layer layout

**Symptom:** RAUC configuration points to `meta-rauc-community/files/rauc-example-keys/`, but that directory is absent from the pinned repository commit. Later image tasks cannot find the keyring, and RAUC bundle creation cannot find the certificate files.

**Fix:** Inspect the file tree at the pinned commit and use the development CA, certificate, and private-key paths that are actually present in that repository. Verify the certificate chain with `openssl verify`. The associated private key is only for signing the local QEMU demo. It is not included in the delivered source layer. Production devices must use customer-generated and customer-held keys.

## A remote build in Colima continues after the host is interrupted

**Symptom:** A KAS/BitBake task inside the Colima VM may keep running after the host terminal exits. Starting the build script again can create multiple build clients using the same temporary directory.

**Fix:** Inside Colima, check `kas`, `bitbake`, and `bitbake-worker` processes and the BitBake console log. Confirm that the old build has stopped before starting another one. Do not run concurrent builds using the same `TMPDIR`, BitBake socket, and lock files.

## Large Git downloads interrupted over HTTP/2

**Symptom:** During the first full build, fetching the Linux kernel from a Yocto Git source fails with `HTTP/2 stream ... PROTOCOL_ERROR` and `early EOF`. BitBake then attempts to fetch a full multi-gigabyte archive.

**Fix:** For macOS/Colima builds, override `FETCHCMD_git` to use HTTP/1.1 and enable shallow-history caches for pinned commits. During the recovery of this validation build, shallow histories for Linux, the kernel configuration repository, and systemd were also fetched individually from their official sources at the pinned commits and placed in the local `DL_DIR/git2` cache. The download cache is not included in the delivery ZIP. A first build on another machine still needs network access to the pinned upstream sources and enough time to download them.

## Running hawkBit on Apple Silicon

The official hawkBit container image targets x86_64. This project copies the application files from a pinned official image through its Dockerfile and runs them with a native ARM64 Java runtime, avoiding a long-term dependency on x86 container emulation. If the application does not start, first inspect Docker Compose logs and database health, then check the Java major version and memory limits.

## Running `qemux86-64` on Apple Silicon

**Symptom:** The default QEMU CPU model in ARM64 Colima warns that TCG does not support `x2apic` or `tsc-deadline`, and the guest may fail to boot.

**Fix:** On an ARM64 host, `scripts/run-qemu.sh` adds `-cpu max -smp 1`. This allows TCG to emulate the x86_64 instruction set needed by the Yocto image and reduces the delay caused by multi-vCPU software emulation. QEMU software emulation validates the OTA workflow. It is not a test of a customer's x86_64 target board and must not be used to estimate target-board performance.

## Duplicate `/data` and `/rescue` mount entries in the QEMU image

**Symptom:** After the first hawkBit installation of version 1.0.1, QEMU rebooted into emergency mode and RAUC later returned the device to slot A. Logs showed that `systemd-fstab-generator` created duplicate mount units for `/rescue` and `/data`. The first attempted fix removed static entries only during the root-filesystem stage. That removed duplicates from the cold-boot image but also left the rootfs tar in the RAUC update bundle without those mount points, so `/data` was not mounted after an update.

**Cause:** `base-files/fstab` in the RAUC community QEMU layer already lists `/dev/sda3` at `/rescue` and `/dev/sda6` at `/data`. WIC adds mount entries again based on `part /rescue` and `part /data` in the `.wks` file, but that change exists only in the final `.wic` image. A RAUC bundle uses the rootfs tar produced before WIC processing. Editing the two artifacts independently can therefore make them inconsistent.

**Fix:** Set `WIC_CREATE_EXTRA_ARGS = "--no-fstab-update"` in `kas-rauc-qemu.yml` so WIC preserves the root filesystem's original `fstab`. One static configuration then supplies the `/data` and `/rescue` entries needed by both the initial `.wic` image and the rootfs in the RAUC update bundle. Regression checks verify after both WIC boot and OTA slot switching that each mount point appears exactly once and mounts successfully.

## Boundaries of download, build, and test environments

- The first Yocto build downloads a large amount of source and compiles a toolchain. Keep the network stable and reserve enough disk space.
- QEMU `qemux86-64` is an x86_64 emulated target. On Apple Silicon it runs under emulation and has different performance from a real x86 gateway.
- The current HTTP setup, example CA, and development signing keys are for local demos only. Customer products need HTTPS, certificate verification, and customer-controlled production signing keys.
- Before changing a customer device, confirm that a target board, serial access, or on-site recovery operator is available. Agree on test windows for power loss, network loss, and failed updates.
