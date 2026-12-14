import time
import pymupdf

PDF_PATH = "test_bill.pdf"

start = time.perf_counter()

with pymupdf.open(PDF_PATH) as doc:
    pages = []

    for page in doc:
        text = page.get_text("text", sort=True)
        pages.append(text)

    result = "\n\n".join(pages)

elapsed = time.perf_counter() - start

print(result)

print("\n" + "=" * 50)
print(f"Total characters: {len(result)}")
print(f"Processing time: {elapsed:.4f} seconds")

with open("fast_output.txt", "w", encoding="utf-8") as f:
    f.write(result)
