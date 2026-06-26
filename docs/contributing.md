# Contributing Guide

## Development Setup

1. **Fork and clone the repository**
```bash
git clone https://github.com/your-username/contracts_chatbot.git
cd contracts_chatbot
```

2. **Set up virtual environment**
```bash
python -m venv venv
source venv/bin/activate  # Linux/macOS
# or
venv\Scripts\activate     # Windows
```

3. **Install dependencies**
```bash
pip install -r requirements.txt
```

4. **Set up pre-commit hooks** (optional)
```bash
pip install pre-commit
pre-commit install
```

## Code Style

We use the following tools for code quality:

- **Black**: Code formatting
- **Ruff**: Linting
- **MyPy**: Type checking

```bash
# Format code
black src/ tests/

# Lint code
ruff check src/ tests/

# Type check
mypy src/
```

## Running Tests

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=src --cov-report=html

# Run specific test file
pytest tests/test_validation.py -v

# Run with verbose output
pytest -vv
```

## Project Structure

```
contracts_chatbot/
├── src/
│   ├── config.py           # Configuration (add new config values here)
│   ├── validation.py       # Security validation
│   ├── data_indexing.py    # Document processing
│   ├── functionalities.py  # Core business logic
│   ├── risk_analysis.py    # Risk identification
│   ├── cache.py            # Caching layer
│   ├── rate_limiter.py     # Rate limiting
│   └── db/
│       ├── utils.py        # Database operations
│       └── migrations.py   # Schema management
├── tests/                  # Test files
├── docs/                   # Documentation
└── main.py                 # Application entry point
```

## Adding New Features

### 1. Feature Template

When adding a new feature, follow this pattern:

```python
"""
Module description.
"""
import logging
from typing import Optional, List
from src.config import Config

logger = logging.getLogger(__name__)

class NewFeature:
    """Feature description."""

    def __init__(self, param: str):
        """Initialize feature."""
        Config.validate()
        self.param = param

    def do_something(self) -> str:
        """Do something and return result."""
        try:
            result = "something"
            logger.info(f"Did something: {result}")
            return result
        except Exception as e:
            logger.error(f"Failed to do something: {e}")
            raise
```

### 2. Adding Tests

Create a test file in `tests/`:

```python
"""
Tests for new feature.
"""
import pytest
from src.new_feature import NewFeature

class TestNewFeature:
    def test_init(self):
        feature = NewFeature("test")
        assert feature.param == "test"

    def test_do_something(self):
        feature = NewFeature("test")
        result = feature.do_something()
        assert result == "something"
```

### 3. Adding Configuration

Add to `src/config.py`:

```python
class Config:
    # New Feature Configuration
    NEW_FEATURE_ENABLED: bool = os.getenv("NEW_FEATURE_ENABLED", "true").lower() == "true"
    NEW_FEATURE_PARAM: str = os.getenv("NEW_FEATURE_PARAM", "default")
```

### 4. Database Changes

Create a migration:

```python
# In src/db/migrations/V002__new_feature_table.sql
CREATE TABLE IF NOT EXISTS personal_apps.new_feature_table (
    id SERIAL PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

## Pull Request Process

1. **Create a feature branch**
```bash
git checkout -b feature/your-feature-name
```

2. **Make your changes**
   - Write clean, documented code
   - Add tests for new functionality
   - Update documentation

3. **Run tests and linting**
```bash
pytest
black src/ tests/
ruff check src/ tests/
mypy src/
```

4. **Commit your changes**
```bash
git add .
git commit -m "feat: add description of your changes"
```

5. **Push and create PR**
```bash
git push origin feature/your-feature-name
# Create PR on GitHub
```

## Commit Message Convention

We follow semantic commit messages:

- `feat:` New feature
- `fix:` Bug fix
- `docs:` Documentation changes
- `style:` Code style changes (formatting)
- `refactor:` Code refactoring
- `test:` Test changes
- `chore:` Maintenance tasks

Examples:
```
feat: add support for DOCX file parsing
fix: handle OCR failures gracefully
docs: update API documentation
test: add tests for file validation
```

## Questions or Issues?

- Open an issue on GitHub for bugs or feature requests
- Check existing issues before creating new ones
- Be descriptive in issue titles and descriptions

## Code Review Guidelines

When reviewing code:
- Check for security vulnerabilities
- Ensure tests cover edge cases
- Verify documentation is updated
- Confirm code style matches project standards
