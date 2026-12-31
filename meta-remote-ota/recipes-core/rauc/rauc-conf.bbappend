# The community QEMU layer does not ship its own keyring. Reuse the public
# development CA bundled by meta-rauc-community. Never use this demo CA in
# deployed products.
FILESEXTRAPATHS:prepend := "${COREBASE}/../meta-rauc-community/meta-rauc-raspberrypi/recipes-core/rauc/files:"
