do_install:append:class-native() {
    # patch.bbclass executes this generated wrapper directly.
    chmod 0755 ${D}${bindir}/quilt
}
