# QEMU OTA PoC Acceptance Checklist

## Acceptance scope

This checklist validates the `qemux86-64` GRUB A/B example, RAUC signed bundles, hawkBit device registration, and update-status reporting. It validates the engineering workflow and does not replace boot, storage, power-loss, or recovery tests on a customer's target board.

## Environment

- Yocto release series: Scarthgap
- KAS: 5.5
- Test target: `qemux86-64`
- RAUC / `meta-rauc`: repository commits pinned by the KAS file
- hawkBit: 1.2.2
- hawkBit and QEMU: running in the local Colima VM
- Demo CA: public development certificate shipped with `meta-rauc-community`, for testing only

## Procedure

1. Start hawkBit and MySQL. Confirm that the hawkBit management page and API are reachable.
2. Build the initial `core-image-minimal` and a signed RAUC bundle.
3. Boot QEMU from the initial `.wic` image. Record `remote-ota-demo-version` and `rauc status`.
4. Create a test target in hawkBit and provision its device-specific token. Confirm that the provisioning utility writes the file to the separate `/data` partition and that the updater starts once the configuration is present.
5. Build a bundle with a different version. Upload it through the Management API and distribute it to the test target.
6. Check the hawkBit action, device version, active slot, mark-good service, and updater log.
7. Modify a copy of the update bundle and try to install it in QEMU. Record whether RAUC rejects it during signature verification or image-integrity verification, and confirm that the active system remains usable.

## Acceptance criteria

- RAUC installs a valid signed bundle into the inactive slot.
- After QEMU restarts, it reports the target version and `rauc status` shows that the active slot changed.
- `rauc-mark-good.service` completes successfully and the slot is confirmed as usable.
- The hawkBit action records device download and installation results.
- After the A/B root filesystem changes, the updater starts automatically, the target configuration remains on persistent `/data`, and the device reconnects to hawkBit. Record only file existence and permissions. Never record token contents.
- A tampered bundle is rejected, and the active system version and slot remain unchanged.

## Run record

Test date: 2026-12-31. The build, hawkBit, and QEMU all ran in the Colima Linux VM on an Apple Silicon host. `qemux86-64` used single-vCPU TCG emulation.

- Test target: `qemu-gateway-final-20261231`. The record contains no device token.
- Initial WIC baseline: version 1.0.0, boot slot A. WIC SHA-256: `515fc494bac3359d4b198b6fa64e3db60ad677677c3fe86f2c4b93b8bf876580`.
- Version 1.0.3 bundle SHA-256: `8e5ede5a781a69861c5487f106433447f44d22383c6bf741592ba7ba4852e4d6`.
- Final version 1.0.5 bundle SHA-256: `12af56e85277c95887c7b02421d19066e89cfbf60eddb1daafcc0703eba7df79`.

| Test | Result | Evidence summary |
| --- | --- | --- |
| Cold boot from initial image | Passed | `/data` and `/rescue` mounted. Each has one entry in `/etc/fstab`. |
| hawkBit release of 1.0.3 | Passed | Action 3 completed. Device switched from A to B and reported version 1.0.3. |
| First-boot confirmation | Passed | Slot B was `good`; mark-good service had `Result=success` and exit code 0. |
| Data and service persisted across slot switch | Passed | `/data` configuration file existed with mode `640 root:rauc-hawkbit`. Updater was enabled and running. |
| Signature from an untrusted certificate | Passed | Checked the 1.0.5 bundle with the system public CA bundle. `rauc info` returned `unable to get local issuer certificate` and exit code 1. |
| Tampered-bundle negative test | Rejected; recovery was required afterward | Changed one data byte at offset 1 MiB in a bundle copy. After RAUC verified the manifest signature, dm-verity detected corruption while reading the payload and installation exited with an I/O error. The running B slot at version 1.0.3 remained `good`; the incomplete A slot was marked `bad`. |
| Retry after failed installation | Passed with the documented recovery steps | The first 1.0.4 action (action 4) failed because a tar child process under the RAUC service still held `/dev/sda4`. After confirming that B remained active and usable, `rauc.service` was restarted to clear the stale process, then version 1.0.5 was published. |
| hawkBit release of 1.0.5 | Passed | Action 5 completed. The device switched back to slot A and ran version 1.0.5. |
| Final system state | Passed | Both A and B were `good`; mark-good succeeded; no failed units remained; the updater ran; `/data` and `/rescue` were mounted without duplicate-mount warnings. |
| Automated checks | Passed | All 14 unit tests passed. Python compilation checks and shell syntax checks passed. |

This run separately validated rejection of a bundle signed by an untrusted CA and rejection of a damaged payload. The signature check used `rauc info` with an incorrect trust store. The bundle was not installed on the active device. Network-interruption retry, automatic fallback after boot failure, power-loss injection, production HTTPS, and multi-device staged rollout were not tested. The test target was not customer hardware.

During QEMU soft reboot, the serial console once showed SCSI read errors and a warning that the FAT filesystem had not been cleanly unmounted. Subsequent boots reached the target slot, `/data` and `/rescue` mounted, slot confirmation succeeded, and there were no failed units. Recheck this behavior on the customer's target board and boot chain. It does not establish hardware-level reliability.
