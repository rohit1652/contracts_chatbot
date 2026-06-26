"""
File upload validation module.
Provides validation for file type, size, and content security.
"""
import os
import logging
from typing import Optional, Tuple
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class ValidationResult:
    """Result of file validation."""
    is_valid: bool
    error_message: Optional[str] = None
    detected_type: Optional[str] = None


class FileValidator:
    """
    Validates uploaded files for type, size, and security.
    """

    # Maximum file size (50 MB default)
    MAX_FILE_SIZE = int(os.getenv("MAX_FILE_SIZE", 50 * 1024 * 1024))

    # Allowed MIME types
    ALLOWED_MIME_TYPES = {
        "application/pdf": [".pdf"],
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document": [".docx"],
        "application/msword": [".doc"],
    }

    # Magic byte signatures for file type detection
    MAGIC_BYTES = {
        b"%PDF": "application/pdf",
        b"PK\x03\x04": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",  # .docx
        b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1": "application/msword",  # .doc (OLE2)
    }

    # Dangerous file extensions to block
    BLOCKED_EXTENSIONS = {
        ".exe", ".bat", ".cmd", ".com", ".pif", ".scr", ".vbs", ".js",
        ".jar", ".sh", ".ps1", ".vb", ".wsf", ".dll", ".sys", ".cpl"
    }

    # Patterns that might indicate malicious content in office files
    MALICIOUS_PATTERNS = [
        b"powershell",
        b"cmd.exe",
        b"/c ",
        b"Invoke-Expression",
        b"eval(",
        b"Shell(",
        b"CreateObject(",
    ]

    @classmethod
    def validate(cls, file_name: str, file_content: bytes) -> ValidationResult:
        """
        Perform comprehensive validation on uploaded file.

        Args:
            file_name: Name of the uploaded file
            file_content: Raw bytes of the file content

        Returns:
            ValidationResult with validation status and details
        """
        # Check file name
        if not file_name:
            return ValidationResult(False, "File name is empty")

        # Check file extension
        file_ext = os.path.splitext(file_name)[1].lower()
        if file_ext in cls.BLOCKED_EXTENSIONS:
            return ValidationResult(False, f"File type '{file_ext}' is not allowed")

        # Check file size
        file_size = len(file_content)
        if file_size > cls.MAX_FILE_SIZE:
            size_mb = file_size / (1024 * 1024)
            max_mb = cls.MAX_FILE_SIZE / (1024 * 1024)
            return ValidationResult(
                False,
                f"File size ({size_mb:.1f}MB) exceeds maximum allowed size ({max_mb}MB)"
            )

        if file_size == 0:
            return ValidationResult(False, "File is empty")

        # Detect actual file type from magic bytes
        detected_type = cls._detect_file_type(file_content)

        if detected_type is None:
            return ValidationResult(False, "Unable to detect file type. File may be corrupted.")

        # Validate file extension matches detected type
        if not cls._is_extension_valid_for_type(file_ext, detected_type):
            return ValidationResult(
                False,
                f"File extension '{file_ext}' does not match detected content type '{detected_type}'. "
                f"This may indicate a renamed file."
            )

        # Check for malicious content patterns (for office documents)
        if detected_type in ["application/msword", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"]:
            if cls._check_malicious_patterns(file_content):
                return ValidationResult(
                    False,
                    "File contains potentially malicious content patterns"
                )

        logger.info(f"File '{file_name}' passed validation (type: {detected_type}, size: {file_size} bytes)")
        return ValidationResult(True, detected_type=detected_type)

    @classmethod
    def _detect_file_type(cls, file_content: bytes) -> Optional[str]:
        """
        Detect file type from magic bytes (file header).

        Args:
            file_content: Raw file bytes

        Returns:
            Detected MIME type or None
        """
        header = file_content[:12]  # Read first 12 bytes

        for magic, mime_type in cls.MAGIC_BYTES.items():
            if header.startswith(magic):
                return mime_type

        return None

    @classmethod
    def _is_extension_valid_for_type(cls, extension: str, detected_type: str) -> bool:
        """
        Check if file extension matches detected type.

        Args:
            extension: File extension (e.g., '.pdf')
            detected_type: Detected MIME type

        Returns:
            True if extension is valid for detected type
        """
        valid_extensions = cls.ALLOWED_MIME_TYPES.get(detected_type, [])
        return extension in valid_extensions

    @classmethod
    def _check_malicious_patterns(cls, file_content: bytes) -> bool:
        """
        Check file content for potentially malicious patterns.

        Args:
            file_content: Raw file bytes

        Returns:
            True if suspicious patterns are found
        """
        # Only scan first 10KB for performance
        scan_area = file_content[:10240].lower()

        for pattern in cls.MALICIOUS_PATTERNS:
            if pattern.lower() in scan_area:
                logger.warning(f"Potentially malicious pattern detected: {pattern}")
                return True

        return False

    @classmethod
    def sanitize_filename(cls, filename: str) -> str:
        """
        Sanitize filename to prevent path traversal and other issues.

        Args:
            filename: Original filename

        Returns:
            Sanitized filename
        """
        # Remove path components
        filename = os.path.basename(filename)

        # Remove null bytes
        filename = filename.replace("\x00", "")

        # Limit length
        if len(filename) > 255:
            name, ext = os.path.splitext(filename)
            filename = name[:255 - len(ext)] + ext

        return filename
