import fitz
import pytest
from src.extractors.pdf_extractor import extract_pdf_text

def create_test_pdf(text: str) -> bytes:
    document = fitz.open()
    page = document.new_page()
    page.insert_text((72, 72), text)
    pdf_content = document.tobytes()
    document.close()
    return pdf_content

def test_extract_pdf_text():
    pdf_content = create_test_pdf("Diario Oficial de Teste")
    result = extract_pdf_text(pdf_content)
    assert "Diario Oficial de Teste" in result

def test_extract_empty_pdf():
    document = fitz.open()
    document.new_page()
    pdf_content = document.tobytes()
    document.close()
    result = extract_pdf_text(pdf_content)
    assert result == ""

def test_invalid_pdf():
    invalid_content = b"Este nao e um PDF"
    with pytest.raises(ValueError):
        extract_pdf_text(invalid_content)
