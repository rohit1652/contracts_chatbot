import os
import logging
import streamlit as st
from dotenv import load_dotenv

from src.embedder import Embedder
from src.data_indexing import DataIndexing
from src.functionalities import Functionalities
from src.config import Config
from src.validation import FileValidator
from src.risk_analysis import RiskAnalyzer, RiskLevel

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Load environment variables
load_dotenv()

# Validate configuration
try:
    Config.validate()
except ValueError as e:
    st.error(f"Configuration Error: {e}")
    st.stop()

# Page configuration
st.set_page_config(
    page_title=Config.APP_TITLE,
    page_icon=Config.APP_ICON,
    layout="wide"
)

# Initialize session state variables
if 'data_indexing' not in st.session_state:
    st.session_state.data_indexing = None
if 'uploaded_files' not in st.session_state:
    st.session_state.uploaded_files = []
if 'chat_history' not in st.session_state:
    st.session_state.chat_history = []
if 'selected_document' not in st.session_state:
    st.session_state.selected_document = "All Documents"

# Ensure uploads directory exists
os.makedirs(Config.UPLOAD_DIR, exist_ok=True)

# Title and description
st.title(f"{Config.APP_ICON} {Config.APP_TITLE}")
st.markdown("---")

# Create three tabs: upload, query, and risk analysis
tab1, tab2, tab3 = st.tabs(["📤 Upload Documents", "💬 Query Documents", "⚠️ Risk Analysis"])

# ===== TAB 1: Upload Documents =====
with tab1:
    st.header("Upload Contract Documents")
    st.write("Upload your PDF or Word contracts to index them in the database. They will be processed and converted to embeddings.")

    # File uploader
    document = st.file_uploader(
        "Choose a PDF or Word file",
        type=["pdf", "docx", "doc"],
        help="Upload a PDF or Word contract document to index"
    )

    # Upload button
    if document:
        col1, col2 = st.columns([3, 1])
        with col1:
            st.info(f"📁 Selected file: **{document.name}**")
        with col2:
            upload_button = st.button("🚀 Process & Upload", type="primary")

        if upload_button:
            with st.spinner("Validating and processing document... This may take a moment."):
                try:
                    # Validate the uploaded file
                    file_content = document.getvalue()
                    validation_result = FileValidator.validate(document.name, file_content)

                    if not validation_result.is_valid:
                        st.error(f"❌ Validation Error: {validation_result.error_message}")
                        st.stop()

                    # Sanitize filename
                    safe_filename = FileValidator.sanitize_filename(document.name)

                    # Save the uploaded file
                    file_path = os.path.join(Config.UPLOAD_DIR, safe_filename)
                    with open(file_path, "wb") as f:
                        f.write(file_content)

                    # Process and index the document based on file type
                    st.session_state.data_indexing = DataIndexing(safe_filename)
                    file_extension = os.path.splitext(safe_filename)[1].lower()

                    if file_extension == '.pdf':
                        st.session_state.data_indexing.load_into_db()
                    elif file_extension in ['.docx', '.doc']:
                        st.session_state.data_indexing.load_word_document_into_db()
                    else:
                        st.error(f"Unsupported file type: {file_extension}")
                        st.stop()

                    # Add to uploaded files list
                    if safe_filename not in st.session_state.uploaded_files:
                        st.session_state.uploaded_files.append(safe_filename)

                    st.success(f"✅ Document **{safe_filename}** has been successfully processed and indexed!")
                    st.balloons()

                except Exception as e:
                    logger.error(f"Error processing document: {e}")
                    st.error(f"❌ Error processing document: {str(e)}")

    # Show previously uploaded files
    st.markdown("---")
    st.subheader("📚 Indexed Documents")
    if st.session_state.uploaded_files:
        for idx, file_name in enumerate(st.session_state.uploaded_files, 1):
            st.write(f"{idx}. {file_name}")
    else:
        st.info("No documents have been indexed yet. Upload a document above to get started!")

# ===== TAB 2: Query Documents =====
with tab2:
    st.header("Query Your Contracts")
    st.write("Ask questions and the AI will search through the database embeddings to provide answers.")

    # Document selector dropdown
    st.subheader("📁 Select Document")
    try:
        functionalities_for_docs = Functionalities()
        available_docs = functionalities_for_docs.get_available_documents()
        doc_options = ["All Documents"] + available_docs
    except Exception as e:
        logger.warning(f"Could not load documents from database: {e}")
        doc_options = ["All Documents"]
        st.warning(f"Could not load documents from database. Make sure documents are indexed first.")

    selected_doc = st.selectbox(
        "Choose a document to query",
        options=doc_options,
        index=doc_options.index(st.session_state.selected_document) if st.session_state.selected_document in doc_options else 0,
        help="Select 'All Documents' to search across all indexed contracts, or choose a specific document"
    )
    st.session_state.selected_document = selected_doc

    if selected_doc != "All Documents":
        st.info(f"🔍 Queries will be filtered to: **{selected_doc}**")

    st.markdown("---")

    # Display chat history
    st.subheader("💬 Conversation")

    # Create a container for chat messages
    chat_container = st.container()
    with chat_container:
        for message in st.session_state.chat_history:
            if message["role"] == "user":
                st.chat_message("user").write(message["content"])
            else:
                st.chat_message("assistant").write(message["content"])

    # Chat input
    user_input = st.chat_input("Ask a question (e.g., 'What are the payment terms?', 'What is the termination clause?')")

    if user_input:
        # Add user message to chat history
        st.session_state.chat_history.append({"role": "user", "content": user_input})

        # Display user message immediately
        with chat_container:
            st.chat_message("user").write(user_input)

        # Process the query
        with st.spinner("🤔 Searching database..."):
            try:
                functionalities = Functionalities()

                # Query the database for relevant embeddings (filtered by selected document)
                related_embeddings = functionalities.query_documents(user_input, st.session_state.selected_document)

                # Build context from embeddings
                llm_context = functionalities.build_llm_context_from_embedding_df(related_embeddings)

                # Get answer from LLM with database context
                response = functionalities.answer_question(user_input, llm_context)

                # Add assistant response to chat history
                st.session_state.chat_history.append({"role": "assistant", "content": response})

                # Limit chat history size to prevent memory issues
                if len(st.session_state.chat_history) > 100:
                    st.session_state.chat_history = st.session_state.chat_history[-100:]

                # Display assistant response
                with chat_container:
                    st.chat_message("assistant").write(response)

                # Rerun to update the chat display
                st.rerun()

            except Exception as e:
                logger.error(f"Error processing query: {e}")
                error_message = f"❌ Error: {str(e)}"
                st.session_state.chat_history.append({"role": "assistant", "content": error_message})
                with chat_container:
                    st.chat_message("assistant").write(error_message)

    # Clear chat button
    if st.session_state.chat_history:
        if st.button("🗑️ Clear Chat History"):
            st.session_state.chat_history = []
            st.rerun()

# ===== TAB 3: Risk Analysis =====
with tab3:
    st.header("⚠️ Contract Risk Analysis")
    st.write("Analyze contracts for potential risks and get AI-powered recommendations.")

    # Document selector for risk analysis
    st.subheader("📁 Select Document for Analysis")
    try:
        functionalities_for_risk = Functionalities()
        risk_docs = functionalities_for_risk.get_available_documents()
    except Exception as e:
        logger.warning(f"Could not load documents for risk analysis: {e}")
        risk_docs = []

    if not risk_docs:
        st.info("No documents available for analysis. Please upload and index documents first.")
    else:
        col1, col2 = st.columns([2, 1])
        with col1:
            selected_risk_doc = st.selectbox(
                "Choose a document to analyze",
                options=risk_docs,
                help="Select a contract document for risk analysis"
            )
        with col2:
            analyze_button = st.button("🔍 Analyze Risks", type="primary")

        # Compare documents option
        st.markdown("---")
        st.subheader("📊 Compare Documents")
        compare_mode = st.checkbox("Compare multiple documents")
        selected_compare_docs = []
        if compare_mode:
            selected_compare_docs = st.multiselect(
                "Select documents to compare",
                options=risk_docs,
                default=[selected_risk_doc] if selected_risk_doc else [],
                help="Select multiple documents for comparison"
            )

        if analyze_button and selected_risk_doc:
            with st.spinner(f"Analyzing {selected_risk_doc} for risks... This may take a moment."):
                try:
                    analyzer = RiskAnalyzer()
                    report = analyzer.analyze_document(selected_risk_doc)

                    # Display risk score
                    st.markdown("### 🎯 Overall Risk Score")
                    score_color = "🔴" if report.overall_risk_score >= 50 else "🟡" if report.overall_risk_score >= 25 else "🟢"
                    st.metric(
                        f"{score_color} Risk Score",
                        f"{report.overall_risk_score:.1f}/100",
                        help="Higher scores indicate more risk"
                    )

                    # Display summary
                    st.markdown("### 📋 Summary")
                    st.info(report.summary)

                    # Display risks by category
                    st.markdown("### 🔍 Identified Risks")

                    if not report.risks:
                        st.success("No significant risks were identified in this document.")
                    else:
                        # Group risks by level
                        critical_risks = [r for r in report.risks if r.level == RiskLevel.CRITICAL]
                        high_risks = [r for r in report.risks if r.level == RiskLevel.HIGH]
                        medium_risks = [r for r in report.risks if r.level == RiskLevel.MEDIUM]
                        low_risks = [r for r in report.risks if r.level == RiskLevel.LOW]

                        # Display critical risks
                        if critical_risks:
                            st.error(f"#### 🔴 Critical Risks ({len(critical_risks)})")
                            for risk in critical_risks:
                                with st.expander(f"**{risk.title}** - {risk.category.value}"):
                                    st.write(f"**Description:** {risk.description}")
                                    st.write(f"**Location:** {risk.location}")
                                    st.write(f"**Recommendation:** {risk.recommendation}")
                                    if risk.text_snippet:
                                        st.write(f"**Text Snippet:** _{risk.text_snippet[:200]}..._")

                        # Display high risks
                        if high_risks:
                            st.warning(f"#### ⚠️ High Risks ({len(high_risks)})")
                            for risk in high_risks:
                                with st.expander(f"**{risk.title}** - {risk.category.value}"):
                                    st.write(f"**Description:** {risk.description}")
                                    st.write(f"**Recommendation:** {risk.recommendation}")

                        # Display medium risks
                        if medium_risks:
                            st.info(f"#### 🟡 Medium Risks ({len(medium_risks)})")
                            for risk in medium_risks[:5]:  # Show first 5
                                with st.expander(f"**{risk.title}** - {risk.category.value}"):
                                    st.write(f"**Description:** {risk.description}")
                                    st.write(f"**Recommendation:** {risk.recommendation}")
                            if len(medium_risks) > 5:
                                st.caption(f"_...and {len(medium_risks) - 5} more medium risks_")

                        # Display low risks
                        if low_risks:
                            st.success(f"#### 🟢 Low Risks ({len(low_risks)})")
                            for risk in low_risks[:3]:  # Show first 3
                                with st.expander(f"**{risk.title}** - {risk.category.value}"):
                                    st.write(f"**Description:** {risk.description}")
                            if len(low_risks) > 3:
                                st.caption(f"_...and {len(low_risks) - 3} more low risks_")

                    st.balloons()

                except Exception as e:
                    logger.error(f"Error analyzing document: {e}")
                    st.error(f"❌ Error analyzing document: {str(e)}")

        # Compare documents
        if compare_mode and len(selected_compare_docs) >= 2 and st.button("📊 Compare Documents"):
            with st.spinner("Comparing documents..."):
                try:
                    analyzer = RiskAnalyzer()
                    comparison = analyzer.compare_documents(selected_compare_docs)

                    st.markdown("### 📊 Risk Comparison")

                    # Display scores
                    scores_df = []
                    for item in comparison["scores"]:
                        scores_df.append({
                            "Document": item["document"],
                            "Risk Score": item["score"],
                            "Risk Count": item["risk_count"]
                        })

                    st.dataframe(scores_df, use_container_width=True)

                    # Highest risk document
                    st.warning(f"⚠️ **Highest Risk Document:** {comparison['highest_risk_document']}")

                    # Common categories
                    if comparison.get("common_categories"):
                        st.markdown("#### 📁 Common Risk Categories Across Documents")
                        for cat in comparison["common_categories"]:
                            st.write(f"**{cat['category']}:** Found in {cat['documents']} document(s)")

                except Exception as e:
                    logger.error(f"Error comparing documents: {e}")
                    st.error(f"❌ Error comparing documents: {str(e)}")

# Sidebar with information
with st.sidebar:
    st.header("ℹ️ About")
    st.write("This app helps you analyze contract documents using AI.")

    st.markdown("---")
    st.header("📖 How to Use")
    st.write("""
    1. **Upload Documents**: Go to the 'Upload Documents' tab and upload your PDF contracts
    2. **Process**: Click the 'Process & Upload' button to index the document
    3. **Query**: Switch to the 'Query Documents' tab to ask questions
    4. **Get Answers**: The AI will search through your documents and provide relevant answers
    5. **Risk Analysis**: Use the 'Risk Analysis' tab to identify potential contract risks
    """)

    st.markdown("---")
    st.header("💡 Example Queries")
    st.write("""
    - "What are the payment terms?"
    - "Summarize the contract"
    - "What is the termination clause?"
    - "Who are the parties in this agreement?"
    - "What are the key obligations?"
    - "What are the liability limitations?"
    """)

    st.markdown("---")
    st.write(f"**Indexed Documents:** {len(st.session_state.uploaded_files)}")
