# Upstream integration-test fixtures

These two small reference files are copied from `meta-rauc-community/meta-rauc-qemux86` at commit `319b38400524d4d310e87f188c33a2192a68cfcc`, the revision pinned in the project KAS manifest. They let the lightweight tests run after unpacking the delivery archive, before KAS has fetched the upstream layers.

- `qemux86-grub-efi.wks` is the upstream QEMU partition layout.
- `fstab` is the upstream QEMU mount table.
- `COPYING.MIT` is the upstream layer's license text.

Upstream project: https://github.com/rauc/meta-rauc-community
- `system.conf` is the upstream RAUC slot and bootloader configuration used by the QEMU machine.
