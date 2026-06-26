import os
import io
import logging
from typing import List, Optional, Tuple, Dict
from dataclasses import dataclass
from enum import Enum

import pytesseract
from langchain_community.document_loaders import PyPDFLoader
from langchain_text_splitters.character import RecursiveCharacterTextSplitter
from langchain_openai import OpenAIEmbeddings
from langchain_core.documents import Document as LangchainDocument
import pandas as pd
from PIL import Image
import fitz  # PyMuPDF
from docx import Document as DocxDocument

from src.config import Config
from src.db.utils import PostgresDBUtils

logger = logging.getLogger(__name__)

# Configure Tesseract path based on platform
try:
    pytesseract.pytesseract.tesseract_cmd = Config.get_tesseract_path()
except Exception as e:
    logger.warning(f"Could not configure Tesseract path: {e}")


class ExtractionMethod(Enum):
    """Methods used for text extraction."""
    DIRECT = "direct"
    OCR = "ocr"
    FALLBACK = "fallback"
    FAILED = "failed"


@dataclass
class PageExtractionResult:
    """Result of extracting content from a single page."""
    page_number: int
    content: List[str]
    method: ExtractionMethod
    warnings: List[str]


class DataIndexing:
    """
    Handles document indexing for contract documents (PDF and Word).
    Extracts content, chunks it, generates embeddings, and stores in database.

    Features:
    - Resilient OCR with multiple fallback strategies
    - Graceful degradation when extraction fails
    - Detailed logging of extraction methods
    """

    def __init__(self, file_name: str):
        """
        Initialize DataIndexing for a specific file.

        Args:
            file_name: Name of the file to process
        """
        Config.validate()

        self.file_name = file_name
        self.file_extension = os.path.splitext(file_name)[1].lower()
        self.loader = None
        self.pages = None
        self.chunks = None
        self.extraction_results: List[PageExtractionResult] = []

        # OCR Configuration
        self.ocr_config = '--oem 3 --psm 6'  # Default OCR config
        self.ocr_fallback_configs = [
            '--oem 1 --psm 3',  # Legacy engine with auto page segmentation
            '--oem 3 --psm 1',  # LSTM with automatic page segmentation
            '--oem 3 --psm 11', # Sparse text
        ]

        # Only load PDF files in init, Word documents are handled separately
        if self.file_extension == '.pdf':
            self._load_pdf()

    def _load_pdf(self):
        """Load PDF document using PyPDFLoader."""
        file_path = os.path.join(Config.UPLOAD_DIR, self.file_name)
        try:
            self.loader = PyPDFLoader(file_path)
            self.pages = self.loader.load()
            logger.info(f"Loaded PDF: {self.file_name} with {len(self.pages)} pages")
        except Exception as e:
            logger.error(f"Failed to load PDF {self.file_name}: {e}")
            raise

    def any_images(self, page) -> bool:
        """
        Check if a specific page has any images.

        Args:
            page: PyMuPDF page object

        Returns:
            True if page contains images
        """
        images = page.get_images(full=True)
        return len(images) > 0

    def _extract_text_with_ocr(self, image_pil: Image.Image, config: str = None) -> Tuple[str, bool]:
        """
        Extract text from image using OCR with retry logic.

        Args:
            image_pil: PIL Image object
            config: Tesseract configuration string

        Returns:
            Tuple of (extracted_text, success_flag)
        """
        if config is None:
            config = self.ocr_config

        try:
            # Preprocess image for better OCR
            # Convert to grayscale
            if image_pil.mode != 'L':
                image_pil = image_pil.convert('L')

            # Apply OCR
            text = pytesseract.image_to_string(image_pil, config=config)

            # Check if we got meaningful text
            if text.strip() and len(text.strip()) > 3:
                return text, True
            return "", False

        except pytesseract.TesseractError as e:
            logger.debug(f"Tesseract error: {e}")
            return "", False
        except Exception as e:
            logger.warning(f"Unexpected OCR error: {e}")
            return "", False

    def _extract_image_from_page(self, doc, page_num: int, xref: int) -> Optional[Image.Image]:
        """
        Safely extract image from PDF page.

        Args:
            doc: PyMuPDF document
            page_num: Page number
            xref: Image reference

        Returns:
            PIL Image or None if extraction fails
        """
        try:
            pix = fitz.Pixmap(doc, xref)

            # Skip CMYK images (not supported by PIL) - convert to RGB
            if pix.n >= 5:
                pix = fitz.Pixmap(fitz.csRGB, pix)

            # Skip very small images (likely icons/decorations)
            if pix.width < 50 or pix.height < 50:
                pix = None
                return None

            img_bytes = pix.tobytes("png")
            image_pil = Image.open(io.BytesIO(img_bytes))

            # Clean up
            pix = None
            return image_pil

        except Exception as e:
            logger.debug(f"Failed to extract image on page {page_num + 1}: {e}")
            return None

    def _extract_page_with_images(self, page, page_num: int, doc) -> PageExtractionResult:
        """
        Extract content from a page containing images using OCR with fallbacks.

        Args:
            page: PyMuPDF page object
            page_num: Page number (0-indexed)
            doc: PyMuPDF document

        Returns:
            PageExtractionResult with extracted content and metadata
        """
        content = []
        warnings = []
        method = ExtractionMethod.OCR

        # First, try to extract any direct text from the page
        direct_text = page.get_text().strip()
        if direct_text:
            content.append(direct_text)
            method = ExtractionMethod.DIRECT
            logger.info(f"Page {page_num + 1}: Found direct text alongside images")

        # Process images with OCR
        images = page.get_images(full=True)
        successful_ocr = 0

        for img_idx, img in enumerate(images):
            xref = img[0]
            image_pil = self._extract_image_from_page(doc, page_num, xref)

            if image_pil is None:
                continue

            # Try default OCR config first
            text, success = self._extract_text_with_ocr(image_pil)

            # If default fails, try fallback configs
            if not success:
                for fallback_config in self.ocr_fallback_configs:
                    text, success = self._extract_text_with_ocr(image_pil, fallback_config)
                    if success:
                        logger.info(f"Page {page_num + 1}, img {img_idx + 1}: Fallback OCR config succeeded")
                        break

            if success:
                content.append(text)
                successful_ocr += 1
            else:
                warnings.append(f"Failed to extract text from image {img_idx + 1}")

        if not content:
            warnings.append("No content could be extracted from this page")
            method = ExtractionMethod.FAILED
        elif successful_ocr == 0 and direct_text:
            method = ExtractionMethod.DIRECT
        elif successful_ocr > 0:
            method = ExtractionMethod.OCR

        return PageExtractionResult(
            page_number=page_num + 1,
            content=content,
            method=method,
            warnings=warnings
        )

    def _extract_text_page(self, page, page_num: int) -> PageExtractionResult:
        """
        Extract content from a text-based page.

        Args:
            page: PyMuPDF page object
            page_num: Page number (0-indexed)

        Returns:
            PageExtractionResult with extracted content
        """
        try:
            text = page.get_text()
            content = [text] if text.strip() else []

            return PageExtractionResult(
                page_number=page_num + 1,
                content=content,
                method=ExtractionMethod.DIRECT,
                warnings=[] if content else ["No text found on page"]
            )
        except Exception as e:
            logger.error(f"Failed to extract text from page {page_num + 1}: {e}")
            return PageExtractionResult(
                page_number=page_num + 1,
                content=[],
                method=ExtractionMethod.FAILED,
                warnings=[str(e)]
            )

    def extract_pdf_content(self) -> List[List[str]]:
        """
        Extract content from PDF, using OCR for image-based pages with multiple fallbacks.

        Returns:
            List of pages, where each page is a list of text content strings
        """
        file_path = os.path.join(Config.UPLOAD_DIR, self.file_name)
        pdf_content = []
        self.extraction_results = []

        try:
            with fitz.open(file_path) as doc:
                total_pages = len(doc)
                logger.info(f"Processing {total_pages} pages from {self.file_name}")

                for page_num, page in enumerate(doc):
                    if self.any_images(page):
                        result = self._extract_page_with_images(page, page_num, doc)
                    else:
                        result = self._extract_text_page(page, page_num)

                    self.extraction_results.append(result)
                    pdf_content.append(result.content)

                    # Log warnings
                    if result.warnings:
                        for warning in result.warnings:
                            logger.warning(f"Page {result.page_number}: {warning}")

                # Summary logging
                method_counts = {}
                for result in self.extraction_results:
                    method_counts[result.method] = method_counts.get(result.method, 0) + 1

                logger.info(f"Extraction summary for {self.file_name}: {method_counts}")
                logger.info(f"Extracted content from {len(pdf_content)} pages")

        except Exception as e:
            logger.error(f"Failed to extract PDF content from {self.file_name}: {e}")
            raise

        return pdf_content

    def get_pages(self) -> Optional[List]:
        """Get loaded pages."""
        return self.pages

    def get_extraction_summary(self) -> Dict[str, int]:
        """
        Get summary of extraction methods used.

        Returns:
            Dictionary with counts of each extraction method
        """
        summary = {}
        for result in self.extraction_results:
            summary[result.method.value] = summary.get(result.method.value, 0) + 1
        return summary

    def pdf_chunking(self, pdf_content: List[List[str]]) -> List[LangchainDocument]:
        """
        Split PDF content into chunks and return as Document objects.

        Args:
            pdf_content: List of pages, each containing text content

        Returns:
            List of LangchainDocument objects with metadata
        """
        text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=Config.CHUNK_SIZE,
            chunk_overlap=Config.CHUNK_OVERLAP,
            length_function=len,
        )
        all_chunks = []

        for page_num, page_content in enumerate(pdf_content):
            for content in page_content:
                if content.strip():  # Only process non-empty content
                    chunks = text_splitter.split_text(content)
                    # Convert string chunks to Document objects
                    for chunk in chunks:
                        doc = LangchainDocument(
                            page_content=chunk,
                            metadata={
                                "page": page_num + 1,
                                "source": self.file_name,
                                "extraction_method": self.extraction_results[page_num].method.value if page_num < len(self.extraction_results) else "unknown"
                            }
                        )
                        all_chunks.append(doc)

        logger.info(f"Created {len(all_chunks)} chunks from {self.file_name}")
        self.chunks = all_chunks
        return self.chunks

    def load_into_db(self) -> bool:
        """
        Extract PDF content, chunk it, and load into database.

        Returns:
            True if successful
        """
        try:
            self.pdf_content = self.extract_pdf_content()
            chunks = self.pdf_chunking(self.pdf_content)

            if not chunks:
                raise ValueError("No content chunks were created from the document")

            texts = [chunk.page_content for chunk in chunks]

            embedding_model = OpenAIEmbeddings(model=Config.OPENAI_EMBEDDING_MODEL)
            embeddings = embedding_model.embed_documents(texts)

            df = pd.DataFrame({
                "content": texts,
                "embedding_value": embeddings
            })
            df['file_name'] = self.file_name

            db = PostgresDBUtils()
            db.insert_embeddings(df)

            logger.info(f"Successfully indexed {self.file_name} into database")
            logger.info(f"Extraction summary: {self.get_extraction_summary()}")
            return True

        except Exception as e:
            logger.error(f"Failed to load {self.file_name} into database: {e}")
            raise

    def parse_word_document(self) -> str:
        """
        Parse text content from a Word document.

        Returns:
            Full text content of the document
        """
        file_path = os.path.join(Config.UPLOAD_DIR, self.file_name)
        document = DocxDocument(file_path)
        doc_text = ''

        try:
            for paragraph in document.paragraphs:
                doc_text += paragraph.text + '\n'

            # Also extract text from tables
            for table in document.tables:
                for row in table.rows:
                    for cell in row.cells:
                        doc_text += cell.text + ' '
                    doc_text += '\n'

            logger.info(f"Parsed Word document: {self.file_name}")
        except Exception as e:
            logger.error(f"Failed to parse Word document {self.file_name}: {e}")
            raise

        return doc_text

    def word_chunking(self, doc_text: str) -> List[str]:
        """
        Split Word document text into chunks.

        Args:
            doc_text: Full text content

        Returns:
            List of text chunks
        """
        text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=Config.CHUNK_SIZE,
            chunk_overlap=Config.CHUNK_OVERLAP,
            length_function=len,
        )
        chunks = text_splitter.split_text(doc_text)
        logger.info(f"Created {len(chunks)} chunks from Word document")
        return chunks

    def load_word_document_into_db(self) -> bool:
        """
        Parse Word document, chunk it, and load into database.

        Returns:
            True if successful
        """
        try:
            doc_text = self.parse_word_document()

            if not doc_text.strip():
                raise ValueError("No text content found in Word document")

            doc_chunks = self.word_chunking(doc_text)
            texts = doc_chunks  # doc_chunks are already strings

            embedding_model = OpenAIEmbeddings(model=Config.OPENAI_EMBEDDING_MODEL)
            embeddings = embedding_model.embed_documents(texts)

            df = pd.DataFrame({
                "content": texts,
                "embedding_value": embeddings
            })
            df['file_name'] = self.file_name

            db = PostgresDBUtils()
            db.insert_embeddings(df)

            logger.info(f"Successfully indexed Word document {self.file_name} into database")
            return True

        except Exception as e:
            logger.error(f"Failed to load Word document {self.file_name} into database: {e}")
            raise
