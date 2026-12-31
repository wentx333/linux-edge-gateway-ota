FILESEXTRAPATHS:prepend := "${THISDIR}/files:"

SRC_URI += "file://config.conf.template"

# The updater is present and enabled in every A/B rootfs. Its systemd drop-in
# only starts it after the per-device configuration exists on persistent /data.
SYSTEMD_AUTO_ENABLE:${PN} = "enable"

SRC_URI += "file://rauc-hawkbit-updater.service.d/10-persistent-config.conf"

do_install:append() {
    install -m 0644 ${WORKDIR}/config.conf.template \
        ${D}${sysconfdir}/${PN}/config.conf.template
    rm -f ${D}${sysconfdir}/${PN}/config.conf
    ln -s /data/${PN}/config.conf ${D}${sysconfdir}/${PN}/config.conf

    install -d ${D}${systemd_system_unitdir}/rauc-hawkbit-updater.service.d
    install -m 0644 ${WORKDIR}/rauc-hawkbit-updater.service.d/10-persistent-config.conf \
        ${D}${systemd_system_unitdir}/rauc-hawkbit-updater.service.d/10-persistent-config.conf
}

FILES:${PN}:append = " ${systemd_system_unitdir}/rauc-hawkbit-updater.service.d/10-persistent-config.conf"
