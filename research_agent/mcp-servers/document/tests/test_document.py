"""
Unit tests for Document MCP Server Providers.
"""
import pytest
import respx
import httpx

from providers.base import DocumentProcessor
from providers.web_processor import WebProcessor
from providers.pdf_processor import PdfProcessor


class MockProcessor(DocumentProcessor):
    pass


def test_chunk_text_strict_offsets():
    proc = MockProcessor()
    text = "0123456789"
    # Chunk size 4, overlap 2.
    # chunks:
    # 0: "0123" (start 0, end 4) -> step = 4 - 2 = 2
    # 1: "2345" (start 2, end 6)
    # 2: "4567" (start 4, end 8)
    # 3: "6789" (start 6, end 10)
    
    chunks = proc.chunk_text(text, "doc1", "src1", page_number=1, chunk_size=4, chunk_overlap=2)
    assert len(chunks) == 4
    
    assert chunks[0].text == "0123"
    assert chunks[0].start_char_offset == 0
    assert chunks[0].end_char_offset == 4
    
    assert chunks[1].text == "2345"
    assert chunks[1].start_char_offset == 2
    assert chunks[1].end_char_offset == 6
    
    assert chunks[3].text == "6789"
    assert chunks[3].start_char_offset == 6
    assert chunks[3].end_char_offset == 10


def test_chunk_text_empty():
    proc = MockProcessor()
    chunks = proc.chunk_text("", "doc1", "src1", 1)
    assert len(chunks) == 0


@pytest.mark.asyncio
@respx.mock
async def test_web_processor_html_cleaning():
    proc = WebProcessor()
    html = """
    <html>
    <head><title>Test Title</title></head>
    <body>
        <script>ignore me</script>
        <h1>Main Heading</h1>
        <p>Some paragraph text.</p>
        <style>ignore me too</style>
    </body>
    </html>
    """
    
    respx.get("https://example.com").mock(return_value=httpx.Response(200, text=html))
    
    fetched_html = await proc.fetch_webpage("https://example.com")
    processed = proc.process_html(fetched_html, "https://example.com", chunk_size=100)
    
    assert processed.metadata.title == "Test Title"
    assert processed.metadata.source_type == "web"
    
    # Check cleaned text logic via chunks
    full_text = "".join(c.text for c in processed.chunks)
    assert "ignore me" not in full_text
    assert "Main Heading" in full_text
    assert "Some paragraph text." in full_text


@pytest.mark.asyncio
@respx.mock
async def test_pdf_processor_with_mock_pdf():
    # Creating a minimal valid PDF using fitz
    import fitz
    
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text(fitz.Point(50, 50), "Hello PDF World")
    pdf_bytes = doc.write()
    doc.close()
    
    proc = PdfProcessor()
    respx.get("https://example.com/test.pdf").mock(
        return_value=httpx.Response(200, content=pdf_bytes)
    )
    
    fetched_bytes = await proc.download_pdf("https://example.com/test.pdf")
    processed = proc.process_pdf_bytes(fetched_bytes, "https://example.com/test.pdf")
    
    assert processed.metadata.page_count == 1
    assert processed.metadata.source_type == "pdf"
    assert len(processed.chunks) > 0
    assert "Hello PDF World" in processed.chunks[0].text
    
    # Duplicate document hashing check
    doc_id = processed.document_id
    assert doc_id == proc.compute_hash(pdf_bytes)


def test_pdf_processor_corrupted_pdf():
    proc = PdfProcessor()
    corrupted_bytes = b"Not a real PDF"
    with pytest.raises(ValueError, match="Failed to open PDF"):
        proc.process_pdf_bytes(corrupted_bytes, "src1")
