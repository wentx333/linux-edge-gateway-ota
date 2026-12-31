import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "kas-rauc-qemu.yml"
UPSTREAM_FSTAB = (
    ROOT
    / "layers/meta-rauc-community/meta-rauc-qemux86/recipes-core/base-files/base-files/fstab"
)
WKS = ROOT / "layers/meta-rauc-community/meta-rauc-qemux86/wic/qemux86-grub-efi.wks"
FIXTURE_DIR = ROOT / "tests/fixtures/meta-rauc-qemux86"


def read_upstream_reference(source_path, fixture_name):
    if source_path.is_file():
        return source_path.read_text(encoding="utf-8")
    return (FIXTURE_DIR / fixture_name).read_text(encoding="utf-8")


class FstabIntegrationTests(unittest.TestCase):
    def test_wic_preserves_same_mount_table_for_image_and_ota_bundle(self):
        manifest = MANIFEST.read_text(encoding="utf-8")
        fstab = read_upstream_reference(UPSTREAM_FSTAB, "fstab")
        wks = read_upstream_reference(WKS, "qemux86-grub-efi.wks")

        self.assertIn('WIC_CREATE_EXTRA_ARGS = "--no-fstab-update"', manifest)
        self.assertIn("part /rescue", wks)
        self.assertIn("part /data", wks)

        entries = [
            line.split()[:2]
            for line in fstab.splitlines()
            if line.strip() and not line.lstrip().startswith("#")
        ]
        self.assertEqual(entries.count(["/dev/sda3", "/rescue"]), 1)
        self.assertEqual(entries.count(["/dev/sda6", "/data"]), 1)


if __name__ == "__main__":
    unittest.main()
