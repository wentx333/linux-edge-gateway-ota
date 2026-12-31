SUMMARY = "Provision a RAUC hawkBit target without embedding credentials in the image"
DESCRIPTION = "Writes target-specific hawkBit connection settings and enables the updater service."
LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/MIT;md5=0835ade698e0bcf8506ecda2f7b4f302"

SRC_URI = "file://remote-ota-provision"
S = "${WORKDIR}"

RDEPENDS:${PN} += "systemd"

do_install() {
    install -D -m 0755 ${WORKDIR}/remote-ota-provision \
        ${D}${sbindir}/remote-ota-provision
}

FILES:${PN} += "${sbindir}/remote-ota-provision"
