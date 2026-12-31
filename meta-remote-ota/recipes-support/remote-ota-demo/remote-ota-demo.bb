SUMMARY = "Version probe for the remote OTA integration demo"
DESCRIPTION = "A tiny image package used to verify a successful A/B update end to end."
LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/MIT;md5=0835ade698e0bcf8506ecda2f7b4f302"

inherit allarch

do_install() {
    install -d ${D}${sysconfdir} ${D}${bindir}
    printf 'REMOTE_OTA_VERSION=%s\n' "${OTA_BUNDLE_VERSION}" \
        > ${D}${sysconfdir}/remote-ota-demo-release
    cat > ${D}${bindir}/remote-ota-demo-version <<'EOF'
#!/bin/sh
. /etc/remote-ota-demo-release
printf 'Remote OTA demo version %s\n' "$REMOTE_OTA_VERSION"
EOF
    chmod 0755 ${D}${bindir}/remote-ota-demo-version
}

FILES:${PN} += "${sysconfdir}/remote-ota-demo-release ${bindir}/remote-ota-demo-version"
