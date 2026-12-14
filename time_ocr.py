import sys
import time

import bill_store as s

path = sys.argv[1]

t = time.time()
s._get_docling()
print("create tool:", round(time.time() - t, 1), "s")

for n in (1, 2):
    t = time.time()
    md = s.pdf_to_markdown(path)
    print(f"convert run {n}:", round(time.time() - t, 1), "s,", len(md), "chars")