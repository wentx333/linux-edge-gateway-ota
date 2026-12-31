do_install:append:class-native() {
    # This helper is invoked directly by GCC's preconfigure task.
    chmod 0755 ${D}${bindir}/gnu-configize
}
