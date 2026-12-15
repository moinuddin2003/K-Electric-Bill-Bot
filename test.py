import time
import pymupdf
import numpy as np

from rapidocr import RapidOCR

PDF_PATH = "home_nov_bill.pdf"

start = time.perf_counter()

ocr = RapidOCR()

print(f"OCR initialization: {time.perf_counter() - start:.4f}s")


def extract_region(page, rect):
    pix = page.get_pixmap(
        matrix=pymupdf.Matrix(3, 3),
        clip=rect,
        colorspace=pymupdf.csRGB,
        alpha=False,
    )

    image = np.frombuffer(
        pix.samples,
        dtype=np.uint8,
    ).reshape(pix.height, pix.width, 3)

    result = ocr(image)

    if result.txts:
        return "\n".join(result.txts)

    return ""


with pymupdf.open(PDF_PATH) as doc:
    page = doc[0]

    targets = {
        "Payment Record": "Payment ID",
        "Due Date": "27th Nov 2026",
    }

    for name, keyword in targets.items():
        matches = page.search_for(keyword)

        if not matches:
            print(f"\n{name}: Anchor not found")
            continue

        anchor = matches[0]

        rect = pymupdf.Rect(
            anchor.x0 - 25,
            anchor.y0 - 65,
            anchor.x1 + 100,
            anchor.y1 + 25,
        )

        rect = rect & page.rect

        region_start = time.perf_counter()

        text = extract_region(page, rect)

        print(f"\n--- {name} ---")
        print(text)

        print(f"OCR time: {time.perf_counter() - region_start:.4f}s")

print(f"\nTotal time: {time.perf_counter() - start:.4f}s")
