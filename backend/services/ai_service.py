
import logging
import re
import math
from collections import Counter
from difflib import SequenceMatcher

from transformers import pipeline

logger = logging.getLogger(__name__)


# =====================================================
# 1. CONFIGURATION
# =====================================================

QA_MODEL = "google/flan-t5-small"

qa_model = None

SUMMARY_SETTINGS = {
    "simple": {
        "min_words": 200,
        "max_words": 350,
        "max_sentences": 25
    },
    "standard": {
        "min_words": 300,
        "max_words": 450,
        "max_sentences": 30
    },
    "detailed": {
        "min_words": 450,
        "max_words": 550,
        "max_sentences": 3
    }
}

STOP_WORDS = {
    "a", "an", "the", "and", "or", "but", "if", "while",
    "is", "am", "are", "was", "were", "be", "been",
    "being", "to", "of", "in", "on", "at", "by", "for",
    "from", "with", "as", "into", "about", "between",
    "through", "during", "before", "after", "above",
    "below", "it", "its", "this", "that", "these",
    "those", "he", "she", "they", "them", "we", "our",
    "you", "your", "i", "my", "me", "his", "her",
    "their", "which", "who", "whom", "what", "when",
    "where", "why", "how", "can", "could", "will",
    "would", "should", "may", "might", "must", "do",
    "does", "did", "done", "have", "has", "had",
    "not", "no", "yes", "than", "then", "also",
    "such", "there", "here", "all", "any", "each",
    "more", "most", "some", "many", "much", "very"
}

EXCLUDED_SECTION_HEADINGS = {
    "certificate",
    "certificates",
    "declaration",
    "acknowledgement",
    "acknowledgment",
    "table of contents",
    "contents",
    "list of figures",
    "list of tables",
    "list of abbreviations",
    "references",
    "bibliography",
    "appendix",
    "appendices"
}

IMPORTANT_SECTION_KEYWORDS = {
    "abstract",
    "introduction",
    "problem statement",
    "objectives",
    "scope",
    "methodology",
    "proposed system",
    "system architecture",
    "implementation",
    "results",
    "discussion",
    "applications",
    "limitations",
    "future scope",
    "conclusion"
}

SECTION_WEIGHTS = {
    "abstract": 1.35,
    "introduction": 1.20,
    "problem": 1.30,
    "objective": 1.35,
    "scope": 1.15,
    "methodology": 1.30,
    "proposed": 1.30,
    "architecture": 1.25,
    "implementation": 1.30,
    "result": 1.35,
    "discussion": 1.15,
    "application": 1.10,
    "limitation": 1.05,
    "future": 1.05,
    "conclusion": 1.35
}


# =====================================================
# 2. LOAD LOCAL CHATBOT MODEL
# =====================================================

def get_qa_model():
    global qa_model

    if qa_model is None:
        logger.info("Loading local FLAN-T5 chatbot model...")

        qa_model = pipeline(
            "text2text-generation",
            model=QA_MODEL,
            device=-1
        )

        logger.info("Local chatbot model loaded.")

    return qa_model


# =====================================================
# 3. TEXT PREPROCESSING
# =====================================================

def normalize_text(text):

    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\x00", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()


def normalize_heading(line):

    line = line.strip()

    line = re.sub(
        r"^(chapter|section)\s+\d+[\s:.\-]*",
        "",
        line,
        flags=re.IGNORECASE
    )

    line = re.sub(
        r"^\d+(?:\.\d+)*[.)]?\s*",
        "",
        line
    )

    return re.sub(
        r"[^a-z0-9 ]",
        "",
        line.lower()
    ).strip()


def is_heading(line):

    line = line.strip()

    if not line or len(line) > 100:
        return False

    if re.match(
        r"^(chapter|section)\s+\d+",
        line,
        flags=re.IGNORECASE
    ):
        return True

    if re.match(r"^\d+(?:\.\d+)*[.)]?\s+[A-Z]", line):
        return True

    letters = [char for char in line if char.isalpha()]

    if letters:

        uppercase_ratio = (
            sum(char.isupper() for char in letters) / len(letters)
        )

        if uppercase_ratio >= 0.85 and len(line.split()) <= 12:
            return True

    normalized = normalize_heading(line)

    return normalized in IMPORTANT_SECTION_KEYWORDS


def is_noise_line(line):

    line = line.strip()

    if not line:
        return True

    if re.fullmatch(r"\d+", line):
        return True

    if re.fullmatch(
        r"(?:page\s*)?\d+(?:\s*/\s*\d+)?",
        line,
        flags=re.IGNORECASE
    ):
        return True

    if len(line) < 12:
        return True

    if re.fullmatch(r"[\W\d_]+", line):
        return True

    return False

def is_toc_line(line):
    """Identify table-of-contents and figure-list entries."""

    line = line.strip()

    # Dotted leaders followed by page numbers.
    if re.search(r"\.{3,}\s*\d+\s*$", line):
        return True

    # Repeated dotted leaders with section numbering.
    if re.search(r"\.{2,}", line):
        return True

    return False


def clean_document_text(text):
    """
    Clean extracted text while preserving meaningful
    report content and removing common front/back matter.
    """

    if not text:
        return ""

    text = normalize_text(text)

    text = re.sub(
        r"(?<=[A-Za-z])-\s*\n\s*(?=[a-z])",
        "",
        text
    )

    lines = text.split("\n")

    cleaned_lines = []
    seen_lines = set()
    skipping_section = False

    for original_line in lines:

        line = re.sub(
            r"\s+",
            " ",
            original_line
        ).strip()

        if not line:
            cleaned_lines.append("")
            continue

        if is_noise_line(line):
            continue

        if is_toc_line(line):
            continue

        if is_heading(line):

            heading = normalize_heading(line)

            if heading in EXCLUDED_SECTION_HEADINGS:
                skipping_section = True
                continue

            skipping_section = False

        if skipping_section:
            continue

        normalized = re.sub(
            r"\W+",
            " ",
            line.lower()
        ).strip()

        if normalized in seen_lines:
            continue

        seen_lines.add(normalized)
        cleaned_lines.append(line)

    paragraphs = []
    current_lines = []

    def flush_paragraph():

        nonlocal current_lines

        if current_lines:

            paragraph = " ".join(current_lines).strip()

            if len(paragraph.split()) >= 3:
                paragraphs.append(paragraph)

            current_lines = []

    for line in cleaned_lines:

        if not line:
            flush_paragraph()
            continue

        current_lines.append(line)

    flush_paragraph()

    unique_paragraphs = []
    seen_paragraphs = set()

    for paragraph in paragraphs:

        normalized = re.sub(
            r"\W+",
            " ",
            paragraph.lower()
        ).strip()

        if len(normalized) < 15:
            continue

        if normalized in seen_paragraphs:
            continue

        seen_paragraphs.add(normalized)
        unique_paragraphs.append(paragraph)

    return "\n\n".join(unique_paragraphs)


# =====================================================
# 4. SENTENCE EXTRACTION
# =====================================================

def split_into_sentences(text):
    """Split document text into readable sentences."""

    if not text:
        return []

    text = re.sub(r"\s+", " ", text).strip()

    abbreviations = [
        "Mr.", "Mrs.", "Ms.", "Dr.", "Prof.",
        "Fig.", "No.", "e.g.", "i.e.", "etc."
    ]

    for index, abbreviation in enumerate(abbreviations):

        text = text.replace(
            abbreviation,
            f"ABBREVIATION{index}"
        )

    sentences = re.split(
        r'(?<=[.!?])\s+(?=[A-Z0-9"\'])',
        text
    )

    restored = []

    for sentence in sentences:

        for index, abbreviation in enumerate(abbreviations):

            sentence = sentence.replace(
                f"ABBREVIATION{index}",
                abbreviation
            )

        sentence = sentence.strip()

        word_count = len(sentence.split())

        if word_count < 5:
            continue

        if word_count > 100:
            continue

        restored.append(sentence)

    return restored


def remove_duplicate_sentences(sentences):
    """Remove exact and near-duplicate sentences."""

    unique = []

    for sentence in sentences:

        normalized = re.sub(
            r"[^a-z0-9 ]",
            "",
            sentence.lower()
        )

        words = set(normalized.split())

        if not words:
            continue

        duplicate_index = None

        for index, existing in enumerate(unique):

            existing_normalized = re.sub(
                r"[^a-z0-9 ]",
                "",
                existing.lower()
            )

            existing_words = set(existing_normalized.split())

            intersection = len(words & existing_words)

            containment = intersection / max(
                min(len(words), len(existing_words)),
                1
            )

            similarity = SequenceMatcher(
                None,
                normalized,
                existing_normalized
            ).ratio()

            if containment >= 0.85 or similarity >= 0.78:

                duplicate_index = index
                break

        if duplicate_index is None:

            unique.append(sentence)

        elif len(sentence.split()) > len(
            unique[duplicate_index].split()
        ):

            unique[duplicate_index] = sentence

    return unique


# =====================================================
# 5. TOKENIZATION AND TF-IDF
# =====================================================

def tokenize_sentence(sentence):

    words = re.findall(
        r"[a-zA-Z][a-zA-Z0-9+#.-]*",
        sentence.lower()
    )

    return [
        word
        for word in words
        if word not in STOP_WORDS and len(word) > 1
    ]


def calculate_tfidf(sentence_tokens):
    """Calculate TF-IDF vectors locally."""

    document_frequency = Counter()

    for tokens in sentence_tokens:
        document_frequency.update(set(tokens))

    total_documents = max(len(sentence_tokens), 1)

    vectors = []

    for tokens in sentence_tokens:

        term_frequency = Counter(tokens)
        total_terms = max(len(tokens), 1)

        vector = {}

        for word, count in term_frequency.items():

            tf = count / total_terms

            idf = math.log(
                1 + total_documents /
                (1 + document_frequency[word])
            )

            vector[word] = tf * idf

        vectors.append(vector)

    return vectors


# =====================================================
# 6. TEXTRANK
# =====================================================

def cosine_similarity(vector_a, vector_b):

    if not vector_a or not vector_b:
        return 0.0

    common_words = set(vector_a) & set(vector_b)

    dot_product = sum(
        vector_a[word] * vector_b[word]
        for word in common_words
    )

    norm_a = math.sqrt(
        sum(value * value for value in vector_a.values())
    )

    norm_b = math.sqrt(
        sum(value * value for value in vector_b.values())
    )

    if norm_a == 0 or norm_b == 0:
        return 0.0

    return dot_product / (norm_a * norm_b)


def calculate_textrank(vectors, iterations=25, damping=0.85):
    """Rank sentences using a TextRank-style graph."""

    count = len(vectors)

    if count == 0:
        return []

    if count == 1:
        return [1.0]

    similarity_matrix = []

    for i in range(count):

        row = []

        for j in range(count):

            if i == j:
                row.append(0.0)

            else:
                row.append(
                    cosine_similarity(vectors[i], vectors[j])
                )

        similarity_matrix.append(row)

    scores = [1.0] * count

    for _ in range(iterations):

        new_scores = []

        for i in range(count):

            score = 1.0 - damping

            for j in range(count):

                if i == j:
                    continue

                outgoing_sum = sum(similarity_matrix[j])

                if outgoing_sum > 0:

                    score += (
                        damping
                        * similarity_matrix[j][i]
                        * scores[j]
                        / outgoing_sum
                    )

            new_scores.append(score)

        scores = new_scores

    maximum = max(scores) if scores else 1.0

    if maximum > 0:
        scores = [
            score / maximum
            for score in scores
        ]

    return scores


# =====================================================
# 7. SENTENCE IMPORTANCE SCORING
# =====================================================

def calculate_sentence_scores(sentences):

    tokens = [
        tokenize_sentence(sentence)
        for sentence in sentences
    ]

    vectors = calculate_tfidf(tokens)

    textrank_scores = calculate_textrank(vectors)

    all_words = [
        word
        for sentence_tokens in tokens
        for word in sentence_tokens
    ]

    frequency = Counter(all_words)

    maximum_frequency = max(
        frequency.values(),
        default=1
    )

    scores = []

    for index, sentence in enumerate(sentences):

        sentence_tokens = tokens[index]

        if not sentence_tokens:
            scores.append(0.0)
            continue

        keyword_score = sum(
            frequency[word] / maximum_frequency
            for word in sentence_tokens
        ) / len(sentence_tokens)

        position = index / max(len(sentences) - 1, 1)

        if position < 0.15:
            position_score = 1.0
        elif position < 0.40:
            position_score = 0.85
        else:
            position_score = 0.70

        word_count = len(sentence.split())

        if 12 <= word_count <= 35:
            length_score = 1.0
        elif 8 <= word_count <= 45:
            length_score = 0.8
        else:
            length_score = 0.5

        # Importance of project/report concepts.

        important_patterns = [
            r"\bproblem\b",
            r"\bobjective",
            r"\bgoal\b",
            r"\bpurpose\b",
            r"\bmethodology\b",
            r"\bproposed\b",
            r"\barchitecture\b",
            r"\bimplementation\b",
            r"\bdeveloped\b",
            r"\bdesigned\b",
            r"\bexperiment",
            r"\bresult",
            r"\bperformance\b",
            r"\bconclusion\b",
            r"\bachieved\b",
            r"\baccuracy\b",
            r"\bapplication\b",
            r"\bbenefit",
            r"\blimitation",
            r"\bfuture work\b"
        ]

        importance_score = sum(
            1
            for pattern in important_patterns
            if re.search(
                pattern,
                sentence,
                flags=re.IGNORECASE
            )
        )

        importance_score = min(
            importance_score / 3,
            1.0
        )

        technical_score = 0.0

        if re.search(
            r"\b(method|system|model|algorithm|data|result|"
            r"analysis|implementation|performance|proposed|"
            r"developed|designed|process|approach|objective)\b",
            sentence,
            flags=re.IGNORECASE
        ):
            technical_score = 1.0

        combined_score = (
            0.35 * textrank_scores[index]
            + 0.20 * keyword_score
            + 0.10 * position_score
            + 0.10 * length_score
            + 0.20 * importance_score
            + 0.05 * technical_score
        )

        scores.append(combined_score)

    return scores


# =====================================================
# 8. REDUNDANCY-AWARE SENTENCE SELECTION
# =====================================================

def select_summary_sentences(sentences, scores, settings):
    """
    Select informative sentences while reducing redundancy.
    Prefer sentences covering different report topics.
    """

    selected_indices = []
    remaining = set(range(len(sentences)))

    selected_word_count = 0

    max_words = settings["max_words"]
    max_sentences = settings["max_sentences"]
    min_words = settings["min_words"]

    while remaining and len(selected_indices) < max_sentences:

        best_index = None
        best_score = float("-inf")

        for index in remaining:

            sentence = sentences[index]
            word_count = len(sentence.split())

            if selected_word_count + word_count > max_words:
                continue

            sentence_words = set(
                tokenize_sentence(sentence)
            )

            redundancy = 0.0

            for selected_index in selected_indices:

                selected_words = set(
                    tokenize_sentence(sentences[selected_index])
                )

                overlap = len(
                    sentence_words & selected_words
                )

                similarity = overlap / max(
                    min(
                        len(sentence_words),
                        len(selected_words)
                    ),
                    1
                )

                redundancy = max(
                    redundancy,
                    similarity
                )

            # Reward coverage of important project concepts.

            coverage_terms = {
                "problem", "objective", "purpose",
                "methodology", "architecture", "implementation",
                "result", "conclusion", "performance",
                "application", "developed", "proposed",
                "future", "limitation", "system"
            }

            coverage_bonus = 0.0

            if sentence_words & coverage_terms:
                coverage_bonus = 0.12

            final_score = (
                scores[index]
                + coverage_bonus
                - (0.40 * redundancy)
            )

            if final_score > best_score:

                best_score = final_score
                best_index = index

        if best_index is None:
            break

        selected_indices.append(best_index)

        selected_word_count += len(
            sentences[best_index].split()
        )

        remaining.remove(best_index)

        if selected_word_count >= min_words:
            break

    # Preserve original document order.

    selected_indices.sort()

    return [
        sentences[index]
        for index in selected_indices
    ]


# =====================================================
# 9. EXTRACTIVE SUMMARY GENERATION
# =====================================================

def summarize_text(
    text: str,
    language: str = "English",
    style: str = "simple",
    source_language: str = "English"
):
    """
    Generate an English extractive summary using:

    1. Document cleaning
    2. Sentence extraction
    3. Duplicate removal
    4. TF-IDF scoring
    5. TextRank
    6. Importance scoring
    7. Redundancy-aware selection

    No generative summarization model or paid API is used.
    """

    if not text or not text.strip():

        return "No readable text found in this document."

    if language != "English" or source_language != "English":

        raise ValueError(
            "AI Summarizer currently supports English "
            "documents and English summaries only."
        )

    style = style.lower().strip()

    if style not in SUMMARY_SETTINGS:

        raise ValueError(
            "Invalid summary style. "
            "Use simple, standard or detailed."
        )

    try:

        cleaned_text = clean_document_text(text)

        if not cleaned_text:

            return "No meaningful content was found to summarize."

        sentences = split_into_sentences(cleaned_text)

        sentences = remove_duplicate_sentences(sentences)

        if not sentences:
            return cleaned_text[:1000]

        settings = SUMMARY_SETTINGS[style]

        total_words = len(cleaned_text.split())

        # Short documents do not need aggressive extraction.

        if total_words <= settings["max_words"]:

            return " ".join(sentences)

        # Calculate sentence importance.

        scores = calculate_sentence_scores(sentences)

        # Select diverse, relevant sentences.

        summary_sentences = select_summary_sentences(
            sentences,
            scores,
            settings
        )

        final_summary = " ".join(
            summary_sentences
        ).strip()

        if not final_summary:

            raise ValueError(
                "No meaningful summary sentences could be selected."
            )

        logger.info(
            "Extractive summary generated: "
            "style=%s, source_words=%s, summary_words=%s",
            style,
            total_words,
            len(final_summary.split())
        )

        return final_summary

    except Exception as e:

        logger.exception(
            "Extractive document summarization failed"
        )

        raise ValueError(
            f"AI summarization failed: {str(e)}"
        )


# =====================================================
# 10. DOCUMENT CATEGORIZATION
# =====================================================

def categorize_document(text: str):

    if not text or not text.strip():
        return "Other"

    text = text.lower()

    categories = {

        "Resume": [
            "resume",
            "curriculum vitae",
            "work experience",
            "professional experience",
            "skills",
            "education",
            "employment history"
        ],

        "Invoice": [
            "invoice",
            "bill to",
            "total amount",
            "payment due",
            "tax amount",
            "invoice number"
        ],

        "Research Paper": [
            "abstract",
            "methodology",
            "literature review",
            "references",
            "research paper",
            "conclusion"
        ],

        "Letter": [
            "dear sir",
            "dear madam",
            "sincerely",
            "yours faithfully",
            "regards"
        ]
    }

    scores = {}

    for category, keywords in categories.items():

        scores[category] = sum(
            1
            for keyword in keywords
            if keyword in text
        )

    best_category = max(
        scores,
        key=scores.get
    )

    if scores[best_category] == 0:
        return "Other"

    return best_category


# =====================================================
# 11. LOCAL DOCUMENT-GROUNDED AI CHATBOT
# =====================================================



# =====================================================
# 11. LOCAL DOCUMENT-AWARE AI CHATBOT
# =====================================================

def _limit_text_tokens(text, tokenizer, max_tokens):
    """Limit text using the model tokenizer."""

    if not text:
        return ""

    token_ids = tokenizer.encode(
        text,
        add_special_tokens=False
    )

    if len(token_ids) <= max_tokens:
        return text

    return tokenizer.decode(
        token_ids[:max_tokens],
        skip_special_tokens=True
    )




def generate_answer(
    question: str,
    context: str,
    conversation_history: list | None = None
):
    """
    Generate document-grounded answers using local FLAN-T5-Small.
    """

    if not question or not question.strip():
        raise ValueError("Question cannot be empty.")

    if not context or not context.strip():
        return (
            "I couldn't find relevant information in the "
            "selected document to answer this question."
        )

    try:
        model = get_qa_model()
        tokenizer = model.tokenizer

        # Prepare short history for follow-up questions.
        history_parts = []

        if conversation_history:
            for item in conversation_history[-2:]:
                if not isinstance(item, dict):
                    continue

                role = item.get("role")
                content = item.get("content")

                if (
                    role in ("user", "assistant")
                    and isinstance(content, str)
                    and content.strip()
                ):
                    history_parts.append(
                        f"{role}: {content[:150]}"
                    )

        history_text = "\n".join(history_parts)

        # Use a simple instruction format for FLAN-T5.
        prompt_prefix = (
            "Answer the question using the document context. "
            "Explain the relevant technical concepts in simple English. "
            "Connect the explanation to the project. "
            "Do not invent project features, results or measurements. "
            "If the document does not specify something, say so.\n\n"
            f"Previous conversation: {history_text or 'None'}\n\n"
            f"Document context:\n{context.strip()}\n\n"
            f"Question: {question.strip()}\n"
            "Answer:"
        )

        # Keep the complete prompt within the input token budget.
        input_limit = 480

        prompt_tokens = tokenizer.encode(
            prompt_prefix,
            add_special_tokens=True,
            truncation=True,
            max_length=input_limit
        )

        prompt = tokenizer.decode(
            prompt_tokens,
            skip_special_tokens=True
        )

        # Generate the response.
        result = model(
            prompt,
            max_new_tokens=120,
            num_beams=4,
            do_sample=False,
            truncation=True
        )

        if not result or not result[0].get("generated_text"):
            raise ValueError("Empty chatbot response.")

        answer = result[0]["generated_text"].strip()

        # Reject empty or clearly unusable outputs.
        if (
            not answer
            or len(answer.split()) < 4
            or answer.lower().startswith("answer the question using")
        ):
            logger.warning(
                "FLAN-T5 generated an unusable response: %s",
                answer
            )
            return (
                "I couldn't generate a reliable explanation. "
                "Please try rephrasing your question."
            )

        logger.info(
            "Chatbot response generated successfully. Words: %s",
            len(answer.split())
        )

        return answer

    except Exception as e:
        logger.exception("Chatbot generation failed.")

        raise ValueError(
            f"Chatbot answer generation failed: {str(e)}"
        )


