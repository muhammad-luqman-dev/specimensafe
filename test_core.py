"""Quick self-test: python test_core.py"""
import core
from PIL import Image

p = core.lookup_patient("ric-100001")
assert p and p["full_name"] == "Muhammad Ayaz Khan"
assert core.lookup_patient("RIC-999999") is None
assert core.is_valid_format("RIC-100001") and not core.is_valid_format("??")
ids = core.suggest_keyword("Trop I, CK-MB, CBC, lipid profile, PT/INR, LFT")
assert set(ids) == {"TROP", "CKMB", "CBC", "LIPID", "PTINR", "LFT"}, ids
items = core.stickers_for(p, ids)
assert len(items) == 3  # EDTA, SST, Citrate
assert len(core.pdf_bytes([i for _, _, i in items])) > 1000
# round-trip: draw a barcode, then decode it
assert core.decode_barcode(core.demo_barcode_png("RIC-100001")) == "RIC-100001"
items[0][2].save("/tmp/sticker_test.png")
print("All tests passed")
