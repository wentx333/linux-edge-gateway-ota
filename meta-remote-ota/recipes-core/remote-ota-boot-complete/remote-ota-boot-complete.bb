SUMMARY = "QEMU demo boot readiness gate for RAUC slot confirmation"
DESCRIPTION = "Adds network readiness ordering to systemd's built-in boot-complete.target for the QEMU demo."
LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/MIT;md5=0835ade698e0bcf8506ecda2f7b4f302"

SRC_URI = "file://boot-complete.target.d/10-remote-ota.conf"
S = "${WORKDIR}"

inherit allarch systemd

RDEPENDS:${PN} += "systemd"

do_install() {
    install -D -m 0644 ${WORKDIR}/boot-complete.target.d/10-remote-ota.conf \
        ${D}${systemd_system_unitdir}/boot-complete.target.d/10-remote-ota.conf
}

FILES:${PN} += "${systemd_system_unitdir}/boot-complete.target.d/10-remote-ota.conf"
