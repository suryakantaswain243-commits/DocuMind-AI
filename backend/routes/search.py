
import re
import uuid
import logging
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.auth import get_current_user
from backend.database import get_db
from backend.services.embedding_service import generate_embedding


# =====================================================
# ROUTER CONFIGURATION
# =====================================================

router = APIRouter(
    prefix="/api/search",
    tags=["Semantic Search"]
)

logger = logging.getLogger(__name__)


# =====================================================
# SEARCH REQUEST MODEL
# =====================================================

class SearchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=1000)
    top_k: int = Field(default=5, ge=1, le=20)
    document_id: uuid.UUID | None = None
    file_type: Literal["all", "pdf", "docx", "txt", "image"] = "all"
    filename_filter: str | None = Field(default=None, max_length=200)
    sort_by: Literal["relevance", "similarity", "keywords", "page"] = "relevance"


def _classify_file_type(filename: str) -> str:
    ext = Path(filename or "").suffix.lower()
    if ext == ".pdf":
        return "PDF"
    if ext == ".docx":
        return "DOCX"
    if ext == ".txt":
        return "TXT"
    if ext in {".png", ".jpg", ".jpeg"}:
        return "IMAGE"
    return "FILE"


def _find_matched_terms(content: str, keywords: list[str]) -> list[str]:
    if not content or not keywords:
        return []
    matched = []
    content_lower = content.lower()
    for keyword in keywords:
        if keyword.isascii():
            if re.search(rf"\b{re.escape(keyword)}\b", content, flags=re.IGNORECASE):
                matched.append(keyword)
        elif keyword in content_lower:
            matched.append(keyword)
    return matched


# =====================================================
# TEXT PROCESSING
# =====================================================

STOPWORDS = {
    "the", "is", "are", "was", "were", "a", "an",
    "and", "or", "of", "in", "on", "to", "for",
    "with", "by", "from", "what", "which", "who",
    "when", "where", "why", "how", "does", "do",
    "did", "can", "could", "would", "should",
    "this", "that", "these", "those", "it", "its",
    "about", "into", "their", "they", "them"
}


def extract_keywords(query):
    """Extract meaningful Unicode-aware search terms."""

    words = re.findall(
        r"\w+",
        query.lower(),
        flags=re.UNICODE
    )

    keywords = []

    for word in words:

        if (
            word not in STOPWORDS
            and len(word) > 1
            and word not in keywords
        ):
            keywords.append(word)

    return keywords[:8]


def _build_keyword_sql(keywords, prefix="keyword", column="dc.content"):
    """
    Build safe SQL predicates using PostgreSQL word-boundary regex (\\m...\\M)
    for ASCII words (prevents 'ai' matching 'email'/'train') and ILIKE for
    non-ASCII scripts such as Hindi/Odia.
    """
    conditions = []
    score_parts = []
    params = {}

    for index, keyword in enumerate(keywords):
        param_name = f"{prefix}_{index}"
        if keyword.isascii():
            # Word boundaries prevent substring false positives.
            conditions.append(f"{column} ~* :{param_name}")
            score_parts.append(
                f"CASE WHEN {column} ~* :{param_name} THEN 1 ELSE 0 END"
            )
            params[param_name] = rf"\m{re.escape(keyword)}\M"
        else:
            conditions.append(f"{column} ILIKE :{param_name}")
            score_parts.append(
                f"CASE WHEN {column} ILIKE :{param_name} THEN 1 ELSE 0 END"
            )
            params[param_name] = f"%{keyword}%"

    if not conditions:
        return "FALSE", "0", {}

    return " OR ".join(conditions), " + ".join(score_parts), params


def generate_relevant_snippet(content, query, max_length=650):
    """Extract a relevant and readable snippet."""

    if not content:
        return ""

    content = re.sub(r"\s+", " ", content).strip()

    if len(content) <= max_length:
        return content

    sentences = re.split(
        r'(?<=[.!?])\s+',
        content
    )

    keywords = extract_keywords(query)

    scored_sentences = []

    for index, sentence in enumerate(sentences):

        score = sum(
            1 for keyword in keywords
            if (
                re.search(rf"\b{re.escape(keyword)}\b", sentence, flags=re.IGNORECASE)
                if keyword.isascii()
                else keyword in sentence.lower()
            )
        )

        if score > 0:
            scored_sentences.append({
                "index": index,
                "score": score,
                "sentence": sentence.strip()
            })

    if not scored_sentences:
        return content[:max_length].rsplit(" ", 1)[0] + "..."

    best_match = max(
        scored_sentences,
        key=lambda item: item["score"]
    )

    selected = [best_match["sentence"]]

    previous_index = best_match["index"] - 1
    next_index = best_match["index"] + 1

    if previous_index >= 0:

        previous = sentences[previous_index].strip()

        if len(previous) + len(selected[0]) + 1 <= max_length:
            selected.insert(0, previous)

    if next_index < len(sentences):

        following = sentences[next_index].strip()

        if sum(map(len, selected)) + len(following) + 2 <= max_length:
            selected.append(following)

    snippet = " ".join(selected)

    if len(snippet) > max_length:
        snippet = snippet[:max_length].rsplit(" ", 1)[0] + "..."

    elif snippet != content:
        snippet = "..." + snippet + "..."

    return snippet


# =====================================================
# HYBRID SEARCH
# =====================================================

@router.post("/")
def semantic_search(
    request: SearchRequest,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    search_query = request.query.strip()

    if len(search_query) < 2:
        raise HTTPException(
            status_code=400,
            detail="Search query must contain at least 2 characters."
        )

    try:

        # -------------------------------------------------
        # 1. Generate query embedding
        # -------------------------------------------------

        embedding = generate_embedding(search_query)

        if len(embedding) != 384:
            raise ValueError(
                "Invalid query embedding dimension. Expected 384."
            )

        vector_string = (
            "["
            + ",".join(str(value) for value in embedding)
            + "]"
        )

        # -------------------------------------------------
        # 2. Verify optional document ownership
        # -------------------------------------------------

        if request.document_id is not None:
            owned_doc = db.execute(
                text("""
                    SELECT 1 FROM documents
                    WHERE id = CAST(:document_id AS uuid)
                      AND owner_auth_id = :user_id
                """),
                {
                    "document_id": str(request.document_id),
                    "user_id": current_user["user_id"]
                }
            ).scalar()

            if not owned_doc:
                raise HTTPException(
                    status_code=404,
                    detail="Selected document was not found in your library."
                )

        # -------------------------------------------------
        # 3. Prepare keyword conditions (word-boundary safe)
        # -------------------------------------------------

        keywords = extract_keywords(search_query)

        keyword_where, keyword_score_expression, keyword_parameters = (
            _build_keyword_sql(keywords, prefix="keyword", column="dc.content")
        )

        # -------------------------------------------------
        # 3. Retrieve semantic and keyword candidates
        # -------------------------------------------------

        candidate_limit = min(
            max(request.top_k * 8, 40),
            100
        )

        filter_clauses = []
        filter_params = {}

        if request.document_id is not None:
            filter_clauses.append("AND d.id = CAST(:document_id AS uuid)")
            filter_params["document_id"] = str(request.document_id)

        filename_filter = (request.filename_filter or "").strip()
        if filename_filter:
            filter_clauses.append("AND d.original_filename ILIKE :filename_filter")
            filter_params["filename_filter"] = f"%{filename_filter}%"

        if request.file_type == "pdf":
            filter_clauses.append("AND LOWER(d.original_filename) LIKE '%.pdf'")
        elif request.file_type == "docx":
            filter_clauses.append("AND LOWER(d.original_filename) LIKE '%.docx'")
        elif request.file_type == "txt":
            filter_clauses.append("AND LOWER(d.original_filename) LIKE '%.txt'")
        elif request.file_type == "image":
            filter_clauses.append(
                "AND (LOWER(d.original_filename) LIKE '%.png' "
                "OR LOWER(d.original_filename) LIKE '%.jpg' "
                "OR LOWER(d.original_filename) LIKE '%.jpeg')"
            )

        document_filter_sql = "\n                  ".join(filter_clauses)

        order_by_map = {
            "relevance": "ranking_score DESC, c.similarity DESC",
            "similarity": "c.similarity DESC, ranking_score DESC",
            "keywords": "c.keyword_score DESC, c.similarity DESC",
            "page": "d.original_filename ASC, dc.page_number ASC NULLS LAST, dc.chunk_index ASC",
        }
        order_by_sql = order_by_map[request.sort_by]

        sql_query = text(f"""
            WITH vector_candidates AS (

                SELECT
                    de.chunk_id,

                    1 - (
                        de.embedding <=> CAST(:embedding AS vector)
                    ) AS similarity,

                    ROW_NUMBER() OVER (
                        ORDER BY
                            de.embedding <=> CAST(:embedding AS vector)
                    ) AS vector_rank

                FROM document_embeddings de

                INNER JOIN documents d
                    ON d.id = de.document_id

                WHERE d.owner_auth_id = :user_id
                  {document_filter_sql}

                ORDER BY
                    de.embedding <=> CAST(:embedding AS vector)

                LIMIT :candidate_limit
            ),

            keyword_matches AS (

                SELECT
                    dc.id AS chunk_id,

                    ({keyword_score_expression}) AS keyword_score

                FROM document_chunks dc

                INNER JOIN documents d
                    ON d.id = dc.document_id

                WHERE
                    d.owner_auth_id = :user_id
                    {document_filter_sql}
                    AND ({keyword_where})
            ),

            keyword_candidates AS (

                SELECT
                    chunk_id,
                    keyword_score,

                    ROW_NUMBER() OVER (
                        ORDER BY keyword_score DESC, chunk_id
                    ) AS keyword_rank

                FROM keyword_matches

                ORDER BY keyword_score DESC, chunk_id

                LIMIT :candidate_limit
            ),

            combined_candidates AS (

                SELECT
                    COALESCE(
                        v.chunk_id,
                        k.chunk_id
                    ) AS chunk_id,

                    COALESCE(
                        v.similarity,
                        0.0
                    ) AS similarity,

                    v.vector_rank,
                    k.keyword_rank,

                    COALESCE(
                        k.keyword_score,
                        0
                    ) AS keyword_score

                FROM vector_candidates v

                FULL OUTER JOIN keyword_candidates k
                    ON v.chunk_id = k.chunk_id
            )

            SELECT
                d.id AS document_id,
                d.original_filename AS filename,
                d.content_type AS content_type,

                dc.id AS chunk_id,
                dc.content AS content,
                dc.page_number AS page_number,

                c.similarity,
                c.keyword_score,

                (
                    COALESCE(
                        1.0 / (60 + c.vector_rank),
                        0.0
                    )
                    +
                    COALESCE(
                        1.0 / (60 + c.keyword_rank),
                        0.0
                    )
                ) AS ranking_score

            FROM combined_candidates c

            INNER JOIN document_chunks dc
                ON dc.id = c.chunk_id

            INNER JOIN documents d
                ON d.id = dc.document_id

            WHERE d.owner_auth_id = :user_id
              {document_filter_sql}

            ORDER BY
                {order_by_sql}

            LIMIT :limit
        """)

        parameters = {
            "embedding": vector_string,
            "user_id": current_user["user_id"],
            "candidate_limit": candidate_limit,
            "limit": request.top_k
        }

        parameters.update(filter_params)
        parameters.update(keyword_parameters)

        results = db.execute(
            sql_query,
            parameters
        ).mappings().all()

        # -------------------------------------------------
        # 4. Generate relevant snippets
        # -------------------------------------------------

        matches = []

        for result in results:

            original_content = result["content"] or ""

            snippet = generate_relevant_snippet(
                original_content,
                search_query
            )

            matched_terms = _find_matched_terms(
                original_content,
                keywords
            )

            matches.append({

                "document_id": str(
                    result["document_id"]
                ),

                "filename": result["filename"],

                "content_type": result["content_type"],

                "file_type": _classify_file_type(result["filename"]),

                "chunk_id": str(
                    result["chunk_id"]
                ),

                "page_number": result["page_number"],

                "content": snippet,

                "matched_terms": matched_terms,

                "similarity": round(
                    float(result["similarity"]),
                    4
                ),

                "keyword_score": int(result["keyword_score"] or 0),

                "ranking_score": round(
                    float(result["ranking_score"] or 0.0),
                    6
                )

            })

        # -------------------------------------------------
        # 5. Return response
        # -------------------------------------------------

        return {
            "message": "Hybrid search completed successfully",
            "query": search_query,
            "document_id": (
                str(request.document_id)
                if request.document_id is not None
                else None
            ),
            "file_type": request.file_type,
            "filename_filter": filename_filter or None,
            "sort_by": request.sort_by,
            "total_results": len(matches),
            "results": matches
        }

    except HTTPException:
        raise

    except Exception:

        logger.exception(
            "Hybrid search failed for current user."
        )

        raise HTTPException(
            status_code=500,
            detail="Search failed. Check backend logs."
        )
