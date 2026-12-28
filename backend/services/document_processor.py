
import logging
import shutil
import subprocess
import sys
import tempfile
import threading
from io import BytesIO

from pathlib import Path


logger = logging.getLogger(__name__)


# =====================================================
# CONFIGURATION
# =====================================================

TESSERACT_PATH = (
    shutil.which("tesseract")
    or r"C:\Program Files\Tesseract-OCR\tesseract.exe"
)

LIBREOFFICE_PATH = (
    shutil.which("soffice")
    or r"C:\Program Files\LibreOffice\program\soffice.exe"
)

OCR_LANGUAGE_OPTIONS = {
    "English": "eng",
    "Hindi": "hin",
    "Odia": "ori",
    "English + Hindi": "eng+hin",
    "English + Odia": "eng+ori",
    "English + Hindi + Odia": "eng+hin+ori"
}

DEFAULT_OCR_LANGUAGE = "eng"

# Lower resolution reduces temporary memory usage.
PDF_OCR_SCALE = 1.5
MIN_TEXT_CHARS_WITHOUT_OCR = 20

# Serialize heavy external subprocesses (LibreOffice / Tesseract) to avoid
# concurrent RAM spikes on 512 MB hosting instances.
_heavy_process_lock = threading.Lock()


# =====================================================
# IMAGE PREPROCESSING
# =====================================================

def preprocess_image(image):
    """Convert an image to grayscale and improve contrast."""
    from PIL import ImageOps, ImageEnhance

    current_image = image

    try:
        corrected_image = ImageOps.exif_transpose(current_image)

        if corrected_image is not current_image:
            current_image.close()

        current_image = corrected_image

        grayscale_image = current_image.convert("L")
        current_image.close()

        current_image = grayscale_image

        enhanced_image = ImageEnhance.Contrast(
            current_image
        ).enhance(1.5)

        current_image.close()

        current_image = enhanced_image

        return current_image

    except Exception:
        logger.exception("Image preprocessing failed")

        if current_image is not image:
            current_image.close()

        raise


# =====================================================
# OCR EXTRACTION
# =====================================================

def extract_text_using_ocr(
    image,
    language=DEFAULT_OCR_LANGUAGE
):
    """Extract text while releasing temporary image memory."""
    import pytesseract

    pytesseract.pytesseract.tesseract_cmd = TESSERACT_PATH

    processed_image = None

    try:
        processed_image = preprocess_image(image)

        with _heavy_process_lock:
            text = pytesseract.image_to_string(
                processed_image,
                lang=language,
                config="--psm 3"
            )

        return text.strip()

    except pytesseract.TesseractNotFoundError:
        raise ValueError(
            "Tesseract OCR is not installed or its path is incorrect."
        )

    except pytesseract.TesseractError as e:
        raise ValueError(
            f"OCR language data is unavailable or invalid: {str(e)}"
        )

    except ValueError:
        raise

    except Exception as e:
        raise ValueError(
            f"OCR extraction failed: {str(e)}"
        )

    finally:
        if processed_image is not None:
            processed_image.close()


# =====================================================
# INTERNAL PDF PAGE EXTRACTION
# =====================================================

def _extract_pdf_pages(pdf, ocr_language):
    """Extract text page by page from an already opened PDF."""
    import pymupdf as fitz
    from PIL import Image

    extracted_pages = []

    for page_number, page in enumerate(pdf, start=1):

        text = page.get_text("text").strip()
        non_space_chars = sum(1 for c in text if not c.isspace())

        # Run OCR when normal text extraction is empty or looks like
        # a scanned page with only a stray page number/header.
        should_ocr = (
            non_space_chars == 0
            or (
                non_space_chars < MIN_TEXT_CHARS_WITHOUT_OCR
                and bool(page.get_images(full=False))
            )
        )

        if should_ocr:

            logger.info(
                "Running OCR on PDF page %s",
                page_number
            )

            pix = None
            image = None

            try:
                pix = page.get_pixmap(
                    matrix=fitz.Matrix(
                        PDF_OCR_SCALE,
                        PDF_OCR_SCALE
                    ),
                    colorspace=fitz.csRGB,
                    alpha=False
                )

                # Avoid creating an intermediate PNG file/buffer.
                image = Image.frombytes(
                    "RGB",
                    (pix.width, pix.height),
                    pix.samples
                )

                text = extract_text_using_ocr(
                    image,
                    ocr_language
                )

            finally:
                if image is not None:
                    image.close()

                if pix is not None:
                    del pix

        extracted_pages.append({
            "page_number": page_number,
            "content": text,
            "text": text
        })

    return extracted_pages


# =====================================================
# PDF EXTRACTION
# =====================================================

def extract_pdf_text(
    file_content: bytes,
    ocr_language=DEFAULT_OCR_LANGUAGE
):
    """Extract text from normal and scanned PDF documents."""
    import pymupdf as fitz

    pdf = None

    try:
        pdf = fitz.open(
            stream=file_content,
            filetype="pdf"
        )

        return _extract_pdf_pages(
            pdf,
            ocr_language
        )

    except Exception as e:
        logger.exception("PDF extraction failed")

        raise ValueError(
            f"PDF extraction failed: {str(e)}"
        )

    finally:
        if pdf is not None:
            pdf.close()


# =====================================================
# IMAGE EXTRACTION
# =====================================================

def extract_image_text(
    file_content: bytes,
    ocr_language=DEFAULT_OCR_LANGUAGE
):
    """Extract text from JPG and PNG images."""
    from PIL import Image

    image = None

    try:
        image = Image.open(BytesIO(file_content))
        return extract_text_using_ocr(
            image,
            ocr_language
        )

    except ValueError:
        raise

    except Exception as e:
        raise ValueError(
            f"Image OCR failed: {str(e)}"
        )

    finally:
        if image is not None:
            image.close()


# =====================================================
# DOCX EXTRACTION
# =====================================================

def extract_docx_text(
    file_content: bytes,
    ocr_language=DEFAULT_OCR_LANGUAGE
):
    """
    Convert DOCX into PDF using LibreOffice.
    Extract text separately from every converted PDF page.
    """

    try:
        libreoffice = Path(LIBREOFFICE_PATH)

        if not libreoffice.exists():
            raise FileNotFoundError(
                f"LibreOffice was not found at: {LIBREOFFICE_PATH}"
            )

        with tempfile.TemporaryDirectory(
            prefix="documind_docx_"
        ) as temp_directory:

            temp_path = Path(temp_directory)

            docx_path = temp_path / "input.docx"
            pdf_path = temp_path / "input.pdf"

            docx_path.write_bytes(file_content)

            profile_path = temp_path / "lo_profile"

            command = [
                str(libreoffice),
                "--headless",
                "--nologo",
                "--nodefault",
                "--nofirststartwizard",
                f"-env:UserInstallation={profile_path.as_uri()}",
                "--convert-to",
                "pdf",
                "--outdir",
                str(temp_path),
                str(docx_path)
            ]

            # Free the ONNX session before launching LibreOffice so the
            # combined RAM stays well under Render Free's 512 MB limit.
            emb_mod = sys.modules.get("backend.services.embedding_service")
            if emb_mod is not None and hasattr(emb_mod, "unload_embedding_model"):
                emb_mod.unload_embedding_model()

            with _heavy_process_lock:
                result = subprocess.run(
                    command,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                    text=True,
                    timeout=180,
                    check=False
                )

            if result.returncode != 0 or not pdf_path.exists():

                logger.error(
                    "LibreOffice conversion failed: %s",
                    result.stderr
                )

                raise RuntimeError(
                    "Unable to convert DOCX to PDF. "
                    f"LibreOffice output: {result.stderr}"
                )

            if pdf_path.stat().st_size == 0:
                raise RuntimeError(
                    "LibreOffice generated an empty PDF."
                )

            logger.info(
                "DOCX successfully converted to PDF."
            )

            # Open the PDF directly instead of reading the
            # entire converted PDF into another bytes object.
            import pymupdf as fitz

            with fitz.open(pdf_path) as pdf:

                extracted_pages = _extract_pdf_pages(
                    pdf,
                    ocr_language
                )

            logger.info(
                "Extracted %s pages from DOCX.",
                len(extracted_pages)
            )

            return extracted_pages

    except subprocess.TimeoutExpired:
        raise ValueError(
            "DOCX conversion timed out. "
            "Try uploading the document again."
        )

    except Exception as e:
        logger.exception("DOCX extraction failed")

        raise ValueError(
            f"DOCX extraction failed: {str(e)}"
        )


# =====================================================
# TXT EXTRACTION
# =====================================================

def extract_txt_text(file_content: bytes):
    """Extract text using common text encodings."""

    encodings = [
        "utf-8-sig",
        "utf-8",
        "utf-16",
        "cp1252"
    ]

    for encoding in encodings:

        try:
            text = file_content.decode(
                encoding
            ).strip()

            return [{
                "page_number": 1,
                "content": text,
                "text": text
            }]

        except UnicodeDecodeError:
            continue

    raise ValueError(
        "Unable to decode TXT file. "
        "Please use a supported text encoding."
    )


# =====================================================
# COMMON DOCUMENT EXTRACTION
# =====================================================

def extract_document_text(
    file_content: bytes,
    filename: str,
    ocr_language=DEFAULT_OCR_LANGUAGE
):
    """Extract text from supported document formats."""

    extension = Path(filename).suffix.lower()

    if extension == ".pdf":

        return extract_pdf_text(
            file_content,
            ocr_language
        )

    elif extension in [".png", ".jpg", ".jpeg"]:

        text = extract_image_text(
            file_content,
            ocr_language
        )

        return [{
            "page_number": 1,
            "content": text,
            "text": text
        }]

    elif extension == ".docx":

        return extract_docx_text(
            file_content,
            ocr_language
        )

    elif extension == ".txt":

        return extract_txt_text(
            file_content
        )

    else:

        raise ValueError(
            f"Unsupported document format: {extension}"
        )
