
import re
import logging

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

        sentence_lower = sentence.lower()

        score = sum(
            1 for keyword in keywords
            if keyword in sentence_lower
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
        # 2. Prepare keyword conditions
        # -------------------------------------------------

        keywords = extract_keywords(search_query)

        keyword_parameters = {}

        if keywords:

            keyword_conditions = []
            keyword_score_parts = []

            for index, keyword in enumerate(keywords):

                parameter_name = f"keyword_{index}"

                keyword_conditions.append(
                    f"dc.content ILIKE :{parameter_name}"
                )

                keyword_score_parts.append(
                    f"CASE WHEN dc.content ILIKE :{parameter_name} "
                    "THEN 1 ELSE 0 END"
                )

                keyword_parameters[parameter_name] = (
                    f"%{keyword}%"
                )

            keyword_where = " OR ".join(keyword_conditions)

            keyword_score_expression = " + ".join(
                keyword_score_parts
            )

        else:

            keyword_where = "FALSE"
            keyword_score_expression = "0"

        # -------------------------------------------------
        # 3. Retrieve semantic and keyword candidates
        # -------------------------------------------------

        candidate_limit = min(
            max(request.top_k * 8, 40),
            100
        )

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
                    AND ({keyword_where})

                GROUP BY dc.id, dc.content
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

                dc.id AS chunk_id,
                dc.content AS content,
                dc.page_number AS page_number,

                c.similarity,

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

            ORDER BY
                ranking_score DESC,
                c.similarity DESC

            LIMIT :limit
        """)

        parameters = {
            "embedding": vector_string,
            "user_id": current_user["user_id"],
            "candidate_limit": candidate_limit,
            "limit": request.top_k
        }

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

            matches.append({

                "document_id": str(
                    result["document_id"]
                ),

                "filename": result["filename"],

                "chunk_id": str(
                    result["chunk_id"]
                ),

                "page_number": result["page_number"],

                "content": snippet,

                "similarity": round(
                    float(result["similarity"]),
                    4
                )

            })

        # -------------------------------------------------
        # 5. Return response
        # -------------------------------------------------

        return {
            "message": "Hybrid search completed successfully",
            "query": search_query,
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
