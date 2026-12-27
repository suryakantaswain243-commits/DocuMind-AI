
import logging
import pymupdf as fitz
import pytesseract
import subprocess
import tempfile
import shutil
from io import BytesIO
from pathlib import Path
from PIL import Image, ImageOps, ImageEnhance


logger = logging.getLogger(__name__)


# =====================================================
# CONFIGURATION
# =====================================================

pytesseract.pytesseract.tesseract_cmd = (
    r"C:\Program Files\Tesseract-OCR\tesseract.exe"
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


# =====================================================
# IMAGE PREPROCESSING
# =====================================================

def preprocess_image(image):
    """Improve image readability before OCR."""

    try:
        image = ImageOps.exif_transpose(image)
        image = image.convert("RGB")
        image = ImageOps.grayscale(image)
        image = ImageEnhance.Contrast(image).enhance(1.5)

        return image

    except Exception:
        logger.exception("Image preprocessing failed")
        return image


# =====================================================
# OCR EXTRACTION
# =====================================================

def extract_text_using_ocr(
    image,
    language=DEFAULT_OCR_LANGUAGE
):
    """Extract readable text from an image using Tesseract."""

    try:
        processed_image = preprocess_image(image)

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

    except Exception as e:
        raise ValueError(
            f"OCR extraction failed: {str(e)}"
        )


# =====================================================
# PDF EXTRACTION
# =====================================================

def extract_pdf_text(
    file_content: bytes,
    ocr_language=DEFAULT_OCR_LANGUAGE
):
    """Extract text from normal and scanned PDF documents."""

    try:
        pdf = fitz.open(
            stream=BytesIO(file_content),
            filetype="pdf"
        )

        extracted_pages = []

        try:
            for page_number, page in enumerate(pdf, start=1):

                text = page.get_text("text").strip()

                # Use OCR when a page contains no readable text.
                if not text:

                    logger.info(
                        "Running OCR on PDF page %s",
                        page_number
                    )

                    pix = page.get_pixmap(
                        matrix=fitz.Matrix(2, 2),
                        alpha=False
                    )

                    image = Image.open(
                        BytesIO(pix.tobytes("png"))
                    )

                    text = extract_text_using_ocr(
                        image,
                        ocr_language
                    )

                extracted_pages.append({
                    "page_number": page_number,
                    "content": text,
                    "text": text
                })

        finally:
            pdf.close()

        return extracted_pages

    except Exception as e:
        raise ValueError(
            f"PDF extraction failed: {str(e)}"
        )


# =====================================================
# IMAGE EXTRACTION
# =====================================================

def extract_image_text(
    file_content: bytes,
    ocr_language=DEFAULT_OCR_LANGUAGE
):
    """Extract text from JPG and PNG images."""

    try:
        image = Image.open(
            BytesIO(file_content)
        )

        return extract_text_using_ocr(
            image,
            ocr_language
        )

    except Exception as e:
        raise ValueError(
            f"Image OCR failed: {str(e)}"
        )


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

    This preserves physical PDF page numbers instead of
    assigning the entire Word document to page 1.
    """

    try:

        libreoffice = Path(LIBREOFFICE_PATH)

        if not libreoffice.exists():
            raise FileNotFoundError(
                "LibreOffice was not found at: "
                f"{LIBREOFFICE_PATH}"
            )

        with tempfile.TemporaryDirectory(
            prefix="documind_docx_"
        ) as temp_directory:

            temp_path = Path(temp_directory)

            docx_path = temp_path / "input.docx"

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

            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=180,
                check=False
            )

            pdf_path = temp_path / "input.pdf"

            if result.returncode != 0 or not pdf_path.exists():

                logger.error(
                    "LibreOffice conversion failed: %s",
                    result.stderr
                )

                raise RuntimeError(
                    "Unable to convert DOCX to PDF. "
                    f"LibreOffice output: {result.stderr}"
                )

            pdf_content = pdf_path.read_bytes()

            if not pdf_content:
                raise RuntimeError(
                    "LibreOffice generated an empty PDF."
                )

            logger.info(
                "DOCX successfully converted to PDF."
            )

            # Extract every page separately.
            extracted_pages = extract_pdf_text(
                pdf_content,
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
    """
    Automatically extract text from supported document formats.

    Supported formats:
        PDF, DOCX, TXT, PNG, JPG, JPEG
    """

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
