"""
Tests for the file validation module.
"""
import pytest
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from src.validation import FileValidator, ValidationResult


class TestFileValidator:
    """Test cases for FileValidator class."""

    def test_validate_pdf_file(self):
        """Test validation of a valid PDF file."""
        # PDF magic bytes
        pdf_content = b"%PDF-1.4\n%test content"

        result = FileValidator.validate("test.pdf", pdf_content)

        assert result.is_valid is True
        assert result.detected_type == "application/pdf"
        assert result.error_message is None

    def test_validate_docx_file(self):
        """Test validation of a valid DOCX file."""
        # DOCX magic bytes (PK header)
        docx_content = b"PK\x03\x04\x14\x00\x00\x00\x00\x00"

        result = FileValidator.validate("test.docx", docx_content)

        assert result.is_valid is True
        assert result.detected_type == "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

    def test_validate_blocked_extension(self):
        """Test that blocked file extensions are rejected."""
        exe_content = b"MZ\x90\x00"  # EXE magic bytes

        result = FileValidator.validate("test.exe", exe_content)

        assert result.is_valid is False
        assert "not allowed" in result.error_message.lower()

    def test_validate_file_too_large(self):
        """Test that files exceeding size limit are rejected."""
        # Create a large file (over default 50MB limit)
        large_content = b"%PDF-1.4\n" + (b"X" * (51 * 1024 * 1024))

        result = FileValidator.validate("large.pdf", large_content)

        assert result.is_valid is False
        assert "exceeds maximum" in result.error_message.lower()

    def test_validate_empty_file(self):
        """Test that empty files are rejected."""
        empty_content = b""

        result = FileValidator.validate("empty.pdf", empty_content)

        assert result.is_valid is False
        assert "empty" in result.error_message.lower()

    def test_validate_extension_mismatch(self):
        """Test that renamed files are detected."""
        # PDF content with .docx extension
        pdf_content = b"%PDF-1.4\n%test content"

        result = FileValidator.validate("fake.docx", pdf_content)

        assert result.is_valid is False
        assert "does not match" in result.error_message.lower()

    def test_sanitize_filename(self):
        """Test filename sanitization strips all path components (path traversal)."""
        # Test path traversal attempt
        malicious = "../../../etc/passwd"
        sanitized = FileValidator.sanitize_filename(malicious)

        # All directory components must be stripped, leaving only the basename
        assert sanitized == "passwd"
        assert "../" not in sanitized
        assert "/" not in sanitized

    def test_sanitize_long_filename(self):
        """Test that long filenames are truncated."""
        long_name = "a" * 300 + ".pdf"
        sanitized = FileValidator.sanitize_filename(long_name)

        assert len(sanitized) <= 255
        assert sanitized.endswith(".pdf")

    def test_detect_pdf_from_magic_bytes(self):
        """Test PDF detection from magic bytes."""
        pdf_content = b"%PDF-1.4\n%test content"

        detected = FileValidator._detect_file_type(pdf_content)

        assert detected == "application/pdf"

    def test_detect_unknown_file_type(self):
        """Test detection of unknown file types."""
        unknown_content = b"random content without magic bytes"

        detected = FileValidator._detect_file_type(unknown_content)

        assert detected is None

    def test_check_malicious_patterns(self):
        """Test detection of potentially malicious patterns."""
        # Content with suspicious pattern
        malicious_content = b"powershell -command Invoke-Expression"

        is_malicious = FileValidator._check_malicious_patterns(malicious_content)

        assert is_malicious is True

    def test_check_safe_content(self):
        """Test that safe content passes pattern check."""
        safe_content = b"This is a normal contract document text."

        is_malicious = FileValidator._check_malicious_patterns(safe_content)

        assert is_malicious is False
