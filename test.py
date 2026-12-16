import time
from paddleocr import PaddleOCR

ocr = PaddleOCR(
    lang="en",
    ocr_version="PP-OCRv5",
    text_detection_model_name="PP-OCRv5_server_det",
    text_recognition_model_name="PP-OCRv5_server_rec",
    use_doc_orientation_classify=False,
    use_doc_unwarping=False,
    use_textline_orientation=False,
    device="cpu",
)

files = ["bill png 1.png", "bill png 2.png"]

for file in files:
    start = time.perf_counter()

    results = ocr.predict(file)

    print(f"\nFile: {file}")

    for result in results:
        print("\n".join(result["rec_texts"]))

    print(f"\nTime: {time.perf_counter() - start:.2f} seconds")
