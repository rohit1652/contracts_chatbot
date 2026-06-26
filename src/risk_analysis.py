"""
Risk Analysis Module for Contract Documents.

Identifies common contract risks including:
- Liability caps and limitations
- Termination clauses
- Payment terms and penalties
- Indemnification clauses
- Force majeure provisions
- Confidentiality obligations
- Dispute resolution mechanisms
- Unusual or one-sided terms
"""
import logging
import re
from typing import List, Dict, Optional, Any
from dataclasses import dataclass
from enum import Enum
from datetime import datetime

from langchain_openai import ChatOpenAI
from langchain_core.prompts import PromptTemplate
from langchain_core.output_parsers import JsonOutputParser

from src.config import Config
from src.db.utils import PostgresDBUtils
from src.functionalities import Functionalities

logger = logging.getLogger(__name__)


class RiskLevel(Enum):
    """Severity levels for identified risks."""
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class RiskCategory(Enum):
    """Categories of contract risks."""
    LIABILITY = "Liability"
    TERMINATION = "Termination"
    PAYMENT = "Payment"
    INDEMNIFICATION = "Indemnification"
    FORCE_MAJEURE = "Force Majeure"
    CONFIDENTIALITY = "Confidentiality"
    DISPUTE_RESOLUTION = "Dispute Resolution"
    INTELLECTUAL_PROPERTY = "Intellectual Property"
    COMPLIANCE = "Compliance"
    UNUSUAL_TERMS = "Unusual Terms"


@dataclass
class RiskIdentified:
    """A single risk identified in a contract."""
    category: RiskCategory
    level: RiskLevel
    title: str
    description: str
    location: str  # Page/section reference
    recommendation: str
    text_snippet: Optional[str] = None


@dataclass
class RiskReport:
    """Complete risk analysis report for a document."""
    document_name: str
    analysis_date: datetime
    overall_risk_score: float  # 0-100
    risks: List[RiskIdentified]
    summary: str


class RiskAnalyzer:
    """
    Analyzes contract documents for potential risks using LLM-based analysis.
    """

    # Risk keywords for initial pattern matching
    RISK_PATTERNS = {
        RiskCategory.LIABILITY: [
            r"liability.*cap",
            r"limit.*liability",
            r"exclude.*liability",
            r"consequential.*damage",
            r"indirect.*damage",
        ],
        RiskCategory.TERMINATION: [
            r"terminat.*without.*cause",
            r"terminat.*immediate",
            r"terminat.*penalty",
            r"material.*breach",
            r"notice.*period",
        ],
        RiskCategory.PAYMENT: [
            r"payment.*term",
            r"late.*payment.*penalty",
            r"interest.*late",
            r"invoice.*due",
            r"net\s*\d+\s*day",
        ],
        RiskCategory.INDEMNIFICATION: [
            r"indemnif",
            r"hold.*harmless",
            r"defend.*claim",
        ],
        RiskCategory.FORCE_MAJEURE: [
            r"force.*majeur",
            r"act.*god",
            r"unforeseeable.*circumstance",
        ],
        RiskCategory.CONFIDENTIALITY: [
            r"confidential",
            r"non.disclos",
            r"proprietary.*information",
            r"trade.*secret",
        ],
        RiskCategory.DISPUTE_RESOLUTION: [
            r"arbitration",
            r"mediation",
            r"jurisdiction",
            r"governing.*law",
            r"litigation",
        ],
        RiskCategory.INTELLECTUAL_PROPERTY: [
            r"intellectual.*property",
            r"patent.*right",
            r"copyright",
            r"trademark",
        ],
    }

    def __init__(self):
        """Initialize the risk analyzer with LLM."""
        Config.validate()
        self.llm = ChatOpenAI(model=Config.OPENAI_LLM_MODEL, temperature=0)
        self.functionalities = Functionalities()

    def analyze_document(self, document_name: str) -> RiskReport:
        """
        Perform comprehensive risk analysis on a document.

        Args:
            document_name: Name of the document to analyze

        Returns:
            RiskReport with all identified risks
        """
        logger.info(f"Starting risk analysis for document: {document_name}")

        try:
            # Get document content from database
            db = PostgresDBUtils()
            query_embedding = self.functionalities.embedding_model.embed_query(
                f"all content terms clauses liability termination payment indemnification"
            )
            embedding_df = db.get_embeddings(query_embedding, document_name)

            if embedding_df.empty:
                raise ValueError(f"No content found for document: {document_name}")

            # Build full context from all chunks
            full_context = self.functionalities.build_llm_context_from_embedding_df(embedding_df)

            # Perform pattern-based risk detection
            pattern_risks = self._detect_risk_patterns(full_context, document_name)

            # Perform LLM-based risk analysis
            llm_risks = self._analyze_with_llm(full_context[:15000], document_name)  # Limit context size

            # Combine and deduplicate risks
            all_risks = self._merge_risks(pattern_risks, llm_risks)

            # Calculate overall risk score
            risk_score = self._calculate_risk_score(all_risks)

            # Generate summary
            summary = self._generate_summary(all_risks, document_name)

            report = RiskReport(
                document_name=document_name,
                analysis_date=datetime.now(),
                overall_risk_score=risk_score,
                risks=all_risks,
                summary=summary
            )

            logger.info(f"Risk analysis complete for {document_name}: {len(all_risks)} risks identified, score: {risk_score}")
            return report

        except Exception as e:
            logger.error(f"Failed to analyze document {document_name}: {e}")
            raise

    def _detect_risk_patterns(self, context: str, document_name: str) -> List[RiskIdentified]:
        """
        Detect risks using regex pattern matching.

        Args:
            context: Document text content
            document_name: Name of the document

        Returns:
            List of identified risks
        """
        risks = []
        context_lower = context.lower()

        for category, patterns in self.RISK_PATTERNS.items():
            for pattern in patterns:
                matches = re.finditer(pattern, context_lower, re.IGNORECASE)
                for match in matches:
                    # Get surrounding context
                    start = max(0, match.start() - 50)
                    end = min(len(context), match.end() + 50)
                    snippet = context[start:end]

                    risks.append(RiskIdentified(
                        category=category,
                        level=RiskLevel.MEDIUM,  # Default for pattern matches
                        title=f"{category.value} Clause Detected",
                        description=f"A {category.value.lower()} related clause was identified.",
                        location=f"Document: {document_name}",
                        recommendation="Review this clause carefully with legal counsel.",
                        text_snippet=snippet[:200] + "..." if len(snippet) > 200 else snippet
                    ))

        logger.info(f"Pattern matching found {len(risks)} potential risks")
        return risks

    def _analyze_with_llm(self, context: str, document_name: str) -> List[RiskIdentified]:
        """
        Perform deep risk analysis using LLM.

        Args:
            context: Document text content (limited size)
            document_name: Name of the document

        Returns:
            List of identified risks
        """
        prompt = PromptTemplate(
            template="""You are a legal risk analysis expert. Analyze the following contract document excerpt and identify potential risks.

Document: {document_name}

Contract Content:
{context}

Please identify risks in the following categories and return a JSON array:
1. Liability risks (caps, limitations, exclusions)
2. Termination risks (notice periods, penalties, automatic termination)
3. Payment risks (late fees, penalty interest, unfavorable terms)
4. Indemnification risks (broad indemnification, one-sided terms)
5. Force majeure risks (unusual exclusions, narrow definitions)
6. Confidentiality risks (overly broad restrictions, perpetual terms)
7. Dispute resolution risks (unfavorable jurisdiction, arbitration requirements)
8. Intellectual property risks (ownership, licensing issues)
9. Unusual or one-sided terms

For each risk identified, provide:
- category: One of the categories above
- level: "critical", "high", "medium", or "low"
- title: Brief title of the risk
- description: Detailed explanation of the risk
- recommendation: Specific recommendation for addressing the risk
- text_snippet: Relevant text from the contract (if available)

Return ONLY a valid JSON array. Do not include any explanatory text outside the JSON.

Example format:
[
  {{
    "category": "Liability",
    "level": "high",
    "title": "Uncapped Liability",
    "description": "The agreement does not include any liability cap, exposing the company to unlimited damages.",
    "recommendation": "Consider adding a liability cap tied to contract value or insurance coverage.",
    "text_snippet": "...liability shall not be limited..."
  }}
]""",
            input_variables=["document_name", "context"]
        )

        try:
            chain = prompt | self.llm
            response = chain.invoke({
                "document_name": document_name,
                "context": context
            }).content

            # Parse JSON response
            import json
            risks_data = json.loads(response)

            risks = []
            for risk_data in risks_data:
                try:
                    category = RiskCategory(risk_data.get("category", "Unusual Terms"))
                    level = RiskLevel(risk_data.get("level", "medium").lower())
                except (ValueError, KeyError):
                    category = RiskCategory.UNUSUAL_TERMS
                    level = RiskLevel.MEDIUM

                risks.append(RiskIdentified(
                    category=category,
                    level=level,
                    title=risk_data.get("title", "Unnamed Risk"),
                    description=risk_data.get("description", ""),
                    location=f"Document: {document_name}",
                    recommendation=risk_data.get("recommendation", "Review with legal counsel."),
                    text_snippet=risk_data.get("text_snippet")
                ))

            logger.info(f"LLM analysis identified {len(risks)} risks")
            return risks

        except json.JSONDecodeError as e:
            logger.warning(f"Failed to parse LLM response as JSON: {e}")
            return []
        except Exception as e:
            logger.error(f"LLM risk analysis failed: {e}")
            return []

    def _merge_risks(self, pattern_risks: List[RiskIdentified], llm_risks: List[RiskIdentified]) -> List[RiskIdentified]:
        """
        Merge risks from pattern matching and LLM analysis, removing duplicates.

        Args:
            pattern_risks: Risks from pattern matching
            llm_risks: Risks from LLM analysis

        Returns:
            Deduplicated list of risks
        """
        # Use LLM risks as primary (more detailed), add pattern risks not covered by LLM
        merged = llm_risks.copy()
        seen_categories = {risk.category for risk in llm_risks}

        for risk in pattern_risks:
            # Add pattern risk if we don't already have an LLM risk in this category
            if risk.category not in seen_categories:
                merged.append(risk)

        # Sort by risk level (critical first)
        level_order = {
            RiskLevel.CRITICAL: 0,
            RiskLevel.HIGH: 1,
            RiskLevel.MEDIUM: 2,
            RiskLevel.LOW: 3,
            RiskLevel.INFO: 4
        }
        merged.sort(key=lambda r: level_order.get(r.level, 5))

        return merged

    def _calculate_risk_score(self, risks: List[RiskIdentified]) -> float:
        """
        Calculate overall risk score (0-100) based on identified risks.

        Args:
            risks: List of identified risks

        Returns:
            Risk score from 0 to 100
        """
        if not risks:
            return 0.0

        # Weight by risk level
        level_weights = {
            RiskLevel.CRITICAL: 25,
            RiskLevel.HIGH: 15,
            RiskLevel.MEDIUM: 8,
            RiskLevel.LOW: 3,
            RiskLevel.INFO: 1
        }

        total_score = sum(level_weights.get(risk.level, 0) for risk in risks)

        # Cap at 100
        return min(100.0, total_score)

    def _generate_summary(self, risks: List[RiskIdentified], document_name: str) -> str:
        """
        Generate a human-readable summary of the risk analysis.

        Args:
            risks: List of identified risks
            document_name: Name of the document

        Returns:
            Summary text
        """
        if not risks:
            return f"No significant risks were identified in {document_name}."

        # Count by level
        level_counts = {}
        category_counts = {}
        for risk in risks:
            level_counts[risk.level] = level_counts.get(risk.level, 0) + 1
            category_counts[risk.category] = category_counts.get(risk.category, 0) + 1

        # Build summary
        summary_lines = [
            f"Risk analysis completed for {document_name}.",
            f"Total risks identified: {len(risks)}."
        ]

        # Add risk level breakdown
        if level_counts:
            summary_lines.append("\nRisk Level Breakdown:")
            for level in [RiskLevel.CRITICAL, RiskLevel.HIGH, RiskLevel.MEDIUM, RiskLevel.LOW]:
                if level in level_counts:
                    summary_lines.append(f"  - {level.value.upper()}: {level_counts[level]}")

        # Add category breakdown
        if category_counts:
            summary_lines.append("\nRisk Categories:")
            for category, count in sorted(category_counts.items(), key=lambda x: x[1], reverse=True):
                summary_lines.append(f"  - {category.value}: {count}")

        return "\n".join(summary_lines)

    def compare_documents(self, document_names: List[str]) -> Dict[str, Any]:
        """
        Compare risk profiles across multiple documents.

        Args:
            document_names: List of document names to compare

        Returns:
            Comparison dictionary with scores and common risks
        """
        reports = []
        for doc_name in document_names:
            try:
                report = self.analyze_document(doc_name)
                reports.append(report)
            except Exception as e:
                logger.error(f"Failed to analyze {doc_name}: {e}")

        if not reports:
            return {"error": "No documents could be analyzed"}

        # Build comparison
        comparison = {
            "documents": [report.document_name for report in reports],
            "scores": [
                {
                    "document": report.document_name,
                    "score": report.overall_risk_score,
                    "risk_count": len(report.risks)
                }
                for report in reports
            ],
            "common_categories": self._find_common_categories(reports),
            "highest_risk_document": max(reports, key=lambda r: r.overall_risk_score).document_name,
            "analysis_date": datetime.now().isoformat()
        }

        return comparison

    def _find_common_categories(self, reports: List[RiskReport]) -> List[Dict[str, Any]]:
        """
        Find risk categories that appear across multiple documents.

        Args:
            reports: List of risk reports

        Returns:
            List of common categories with counts
        """
        category_counts = {}
        for report in reports:
            for risk in report.risks:
                key = risk.category.value
                category_counts[key] = category_counts.get(key, 0) + 1

        common = [
            {"category": cat, "count": count, "documents": count}
            for cat, count in sorted(category_counts.items(), key=lambda x: x[1], reverse=True)
        ]

        return common
