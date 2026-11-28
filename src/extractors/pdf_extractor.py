import pymupdf
import pytesseract
from PIL import Image

def extract_pdf_text(pdf_content: bytes) -> str:
    """
    Extrai texto de um PDF.

    Primeiro tenta a extração convencional com PyMuPDF.
    Quando uma página não possui texto, utiliza OCR com Tesseract
    no idioma português.
    """

    try:
        document = pymupdf.open(
            stream=pdf_content,
            filetype="pdf"
        )

        pages_text = []

        try:
            for page in document:
                page_text = page.get_text("text").strip()

                # Se a página não possui texto, utiliza OCR.
                if not page_text:
                    pixmap = page.get_pixmap(
                        dpi=200,
                        colorspace=pymupdf.csRGB,
                        alpha=False
                    )

                    image = Image.frombytes(
                        "RGB",
                        [pixmap.width, pixmap.height],
                        pixmap.samples
                    )

                    page_text = pytesseract.image_to_string(
                        image,
                        lang="por",
                        config="--psm 3"
                    ).strip()

                pages_text.append(page_text)

        finally:
            document.close()

        return "\n\n".join(pages_text)

    except Exception as error:
        raise ValueError(
            f"Não foi possível processar o PDF: {error}"
        ) from error

