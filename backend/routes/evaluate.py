from flask import Blueprint, request, jsonify, Response, stream_with_context
from ml_model import get_scorer
from sklearn.metrics.pairwise import cosine_similarity
import requests
import json
import time
from urllib.parse import quote_plus
from concurrent.futures import ThreadPoolExecutor
from utils.doi_handler import clean_doi
from utils.reference_validator import evaluate_reference
from utils.query_parser import parse_query, apply_post_filters
from utils.openalex_client import lookup_author_id


def _clean_text(value):
    if not value:
        return None
    value = str(value).strip()
    if value in {"-", "_", "—", "–", "null", "none"}:
        return None
    return value


def _resolve_venue(item, source):
    candidates = [
        _clean_text((item.get("biblio") or {}).get("venue")),
        _clean_text(source.get("display_name")),
        _clean_text((item.get("host_venue") or {}).get("display_name")),
    ]
    for candidate in candidates:
        if candidate:
            return candidate
    return None


def _friendly_doc_type(work_type, title=""):
    wt = (work_type or "").lower()
    title_lower = (title or "").lower()

    if "survey" in title_lower:
        return "survey paper"
    if "review" in title_lower:
        return "review paper"
    if "tutorial" in title_lower:
        return "tutorial"
    if "thesis" in title_lower or "dissertation" in title_lower:
        return "dissertation"

    # OpenAlex type mapping
    mapping = {
        "journal-article": "research article",
        "article": "research article",
        "review": "review paper",
        "proceedings-article": "conference paper",
        "book-chapter": "book chapter",
        "book-part": "book part",
        "preprint": "preprint",
        "dissertation": "dissertation",
        "report": "report",
    }
    return mapping.get(wt, work_type or "unknown")


def _decode_abstract(inverted_index):
    if not inverted_index:
        return ""
    try:
        max_pos = max(
            (max(pos_list) for pos_list in inverted_index.values() if pos_list),
            default=-1
        )
        if max_pos < 0:
            return ""
        words = [""] * (max_pos + 1)
        for word, positions in inverted_index.items():
            for pos in positions:
                if 0 <= pos < len(words):
                    words[pos] = word
        return " ".join(w for w in words if w).strip()
    except Exception:
        return ""


def _extract_source(item, primary_location):
    # 1. Try primary location
    source = (primary_location or {}).get("source") or {}
    if source.get("display_name"):
        return source

    # 2. Scan ALL locations
    for loc in item.get("locations", []) or []:
        loc_source = (loc or {}).get("source") or {}
        if loc_source.get("display_name"):
            return loc_source

    # 3. Host venue fallback
    host = item.get("host_venue") or {}
    if host.get("display_name"):
        return {
            "display_name": host.get("display_name"),
            "publisher": host.get("publisher"),
            "type": host.get("type"),
            "issn_l": host.get("issn_l"),
        }

    # 4. LAST fallback infer publisher from URL
    url = (primary_location or {}).get("landing_page_url", "") or ""
    
    if "ieeexplore.ieee.org" in url:
        return {"display_name": "IEEE Xplore"}
    if "sciencedirect.com" in url:
        return {"display_name": "ScienceDirect"}
    if "springer" in url:
        return {"display_name": "Springer"}

    return {"display_name": None}


# def _build_indexing(source):
#     issn = source.get("issn_l")

#     indexing = {
#         "scopus": False,
#         "scopus_via_sjr": False,
#         "doaj": False
#     }

#     if not issn:
#         return indexing

#     publisher = (source.get("name") or "").lower()

#     if any(x in publisher for x in ["ieee", "springer", "elsevier"]):
#         indexing["scopus_via_sjr"] = True

#     return indexing


def _build_verification_links(item, source, doi):
    from urllib.parse import quote_plus

    title = item.get("display_name") or ""
    doi_url = f"https://doi.org/{doi}" if doi else None

    scholar_query = quote_plus(f"{title} {doi or ''}".strip())

    return {
        "doi": doi_url,
        "crossref": f"https://api.crossref.org/works/{doi}" if doi else None,
        "openalex_work": item.get("id"),
        "openalex_source": source.get("id"),
        
        "google_scholar": f"https://scholar.google.com/scholar?q={scholar_query}"
    }


def _validate_single_item(item):
    if not item["paper_doi"]:
        return "invalid_metadata"
    return evaluate_reference(item["paper_url"], item["paper_doi"])


def _is_academic_work(item, source):
    source_type = (source.get("type") or "").lower()
    work_type = (item.get("type") or "").lower()
    title = (item.get("display_name") or "").lower()

    non_academic_markers = [
        "poem", "poetry", "blog", "news", "newsletter",
        "magazine", "opinion", "editorial", "column"
    ]
    if any(marker in title for marker in non_academic_markers):
        return False

    allowed_work_types = {
        "article", "review", "proceedings-article",
        "book-chapter", "book-part", "preprint",
        "dissertation", "report",
    }
    allowed_source_types = {
        "journal", "conference", "book series", "repository",
    }

    return work_type in allowed_work_types and (
        source_type in allowed_source_types or not source_type
    )


evaluate_bp = Blueprint('evaluate', __name__)


@evaluate_bp.route("/evaluate-stream", methods=["POST"])
def evaluate_stream():
    data = request.get_json()
    if not data or "query" not in data:
        return jsonify({"error": "Query required"}), 400

    raw_query    = data["query"]
    batch_number = data.get("batch", 1)

    parsed      = parse_query(raw_query)
    query       = parsed["openalex_query"]
    instruction = parsed["ml_instruction"]
    inclusions  = parsed["inclusions"]
    exclusions  = parsed["exclusions"]
    doc_type    = parsed["doc_type"]
    author      = parsed["author"]
    is_title    = parsed["is_title_query"]

    get_scorer()

    PAGE_BATCH = 1
    start_page = (batch_number - 1) * PAGE_BATCH + 1
    end_page   = batch_number * PAGE_BATCH
    
    def normalize_score(s):
        # empirical band for E5
        return max(0, min(100, (s - 0.4) / (0.9 - 0.4) * 100))

    def generate():
        raw_total  = 0
        total_sent = 0
        all_papers = []

        for page in range(start_page, end_page + 1):
            type_filter      = f"type:{doc_type}" if doc_type else None
            author_for_page  = author

            if author_for_page:
                author_id = lookup_author_id(author_for_page)
                author_id = lookup_author_id(author_for_page)

                if author_id:
                    params = {
                        "filter": f"authorships.author.id:{author_id}",
                        "per_page": 200,
                        "page": page
                    }
                else:
                    # fallback search WITHOUT strict filtering
                    params = {
                        "search": author_for_page,
                        "per_page": 200,
                        "page": page
                    }
                    
                if not author_id:
                    author_for_page = None
                    params = {
                        "search": query.strip() if query.strip() else raw_query.strip(),
                        "per_page": 200,
                        "page": page,
                        **({"filter": type_filter} if type_filter else {})
                    }
                else:
                    author_filter = f"authorships.author.id:{author_id}"
                    if query.strip():
                        params = {
                            "search": query.strip(),
                            "filter": ",".join(filter(None, [author_filter, type_filter])),
                            "per_page": 200,
                            "page": page
                        }
                    else:
                        params = {
                            "filter": ",".join(filter(None, [author_filter, type_filter])),
                            "per_page": 200,
                            "page": page
                        }

            elif is_title:
                title_filter = f"title.search:{query.strip()}"
                params = {
                    "filter": ",".join(filter(None, [title_filter, type_filter])),
                    "per_page": 200,
                    "page": page
                }

            else:
                search_query = query.strip()
                if inclusions:
                    search_query = f"{search_query} {' '.join(inclusions)}"
                params = {
                    "search": search_query.strip(),
                    "per_page": 200,
                    "page": page,
                    **({"filter": type_filter} if type_filter else {})
                }

            try:
                response = requests.get(
                    "https://api.openalex.org/works",
                    params=params,
                    timeout=10
                )
                response.raise_for_status()
                results = response.json().get("results", [])
                raw_total += len(results)

                if not results:
                    break

                print(f"📄 Page {page} — {len(results)} papers")

                for item in results:
                    primary_location = item.get("primary_location") or {}
                    source           = _extract_source(item, primary_location)

                    authorships = item.get("authorships") or []
                    if not authorships:
                        continue

                    authors = [
                        a.get("author", {}).get("display_name")
                        for a in authorships
                        if a.get("author", {}).get("display_name")
                    ]
                    if not authors:
                        continue

                    if not _is_academic_work(item, source):
                        continue

                    title = (item.get("display_name") or "").strip()
                    if not title:
                        continue

                    paper_doi        = clean_doi(item.get("doi"))
                    paper_url        = primary_location.get("landing_page_url")
                    open_access_info = item.get("open_access") or {}
                    abstract_text    = _decode_abstract(item.get("abstract_inverted_index"))
                    venue_name       = _resolve_venue(item, source)

                    paper = {
                        "title":          title,
                        "abstract":       abstract_text,
                        "year":           item.get("publication_year"),
                        "doi":            paper_doi,
                        "citations":      item.get("cited_by_count"),
                        "doc_type":       item.get("type"),
                        "doc_type_label": _friendly_doc_type(item.get("type"), item.get("display_name")),
                        "venue":          venue_name if venue_name else None,
                        "journal":        venue_name if "journal" in (source.get("type") or "") else None,
                        "url":            paper_url,
                        "authors":        authors,
                        "status":         "pending",
                        "ml_relevance":   "pending",
                        "open_access": {
                            "is_oa":     open_access_info.get("is_oa", False),
                            "oa_status": open_access_info.get("oa_status"),
                            "oa_url":    open_access_info.get("oa_url")
                        },
                        "source": {
                            "name":   source.get("display_name"),
                            "type":   source.get("type"),
                            "issn_l": source.get("issn_l"),
                            # "indexing": _build_indexing(source),
                        },
                        "verification_links": _build_verification_links(item, source, paper_doi),
                        "index": total_sent,
                        "page":  page
                    }

                    yield f"data: {json.dumps({'type': 'paper', 'data': paper})}\n\n"
                    all_papers.append({
                        "index":     total_sent,
                        "paper":     paper,
                        "paper_url": paper_url,
                        "paper_doi": paper_doi
                    })
                    total_sent += 1

            except Exception as e:
                print(f"❌ Error page {page}: {e}")
                break

        print(f"✅ {total_sent} papers streamed. Starting validation...")
        yield f"data: {json.dumps({'type': 'fetch_complete', 'has_more': raw_total >= 200, 'batch': batch_number})}\n\n"

        all_papers_data  = [p["paper"] for p in all_papers]
        filtered_data    = apply_post_filters(all_papers_data, inclusions, exclusions)
        filtered_indices = {p["index"] for p in filtered_data}
        all_papers       = [p for p in all_papers if p["index"] in filtered_indices]

        print(f"📊 After post-filter: {len(all_papers)} papers remain")

        BATCH_SIZE = 32
        for i in range(0, len(all_papers), BATCH_SIZE):
            batch = all_papers[i:i + BATCH_SIZE]
            print(f"🔍 Validating batch {i//BATCH_SIZE + 1}/{max(1, (len(all_papers)-1)//BATCH_SIZE + 1)}")

            scorer      = get_scorer()
            instr_texts = [f"query: {instruction}" for _ in batch]
            paper_texts = [
                f"passage: {(b['paper'].get('title') or '')} {(b['paper'].get('abstract') or '')}".strip()
                for b in batch
            ]
            instr_vecs       = scorer.model.encode(instr_texts, batch_size=BATCH_SIZE, convert_to_numpy=True)
            paper_vecs       = scorer.model.encode(paper_texts, batch_size=BATCH_SIZE, convert_to_numpy=True)
            scores           = [float(cosine_similarity([instr_vecs[j]], [paper_vecs[j]])[0][0]) for j in range(len(batch))]
            ml_statuses      = [scorer.classify_from_score(s) for s in scores]
            
            # confidence_scores = [round(s * 100, 2) for s in scores]
            confidence_scores = [round(normalize_score(s), 1) for s in scores]

            # Stream ML results immediately
            for j, item in enumerate(batch):
                yield f"data: {json.dumps({'type': 'ml_update', 'index': item['index'], 'ml_relevance': ml_statuses[j], 'confidence_percent': confidence_scores[j]})}\n\n"

            # Validate concurrently
            with ThreadPoolExecutor(max_workers=12) as executor:
                future_pairs = [
                    (item, ml_statuses[j], confidence_scores[j], executor.submit(_validate_single_item, item))
                    for j, item in enumerate(batch)
                ]
                for item, ml_status, confidence, future in future_pairs:
                    try:
                        val_status = future.result(timeout=8)
                    except Exception:
                        val_status = "broken"
                    yield f"data: {json.dumps({'type': 'status_update', 'index': item['index'], 'status': val_status, 'ml_relevance': ml_status, 'confidence_percent': confidence})}\n\n"
        
        
        print(f"🎉 Batch {batch_number} done: {total_sent} papers")

    return Response(
        stream_with_context(generate()),
        mimetype="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    )
