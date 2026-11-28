import fitz

def extract_pdf_text(pdf_content: bytes) -> str:
    try:
        document = fitz.open(stream = pdf_content, filetype = "pdf")
        pages_text = []
        for page in document:
            page_text = page.get_text("text")
            pages_text.append(page_text.strip())
        document.close()
        return "\n\n".join(pages_text)

    except Exception as error:
        raise ValueError(f"Não foi possível processar o PDF: {error}") from error
