import spacy

nlp = spacy.load("en_core_web_sm")

META_WORDS = {
    "research", "paper", "papers", "study", "studies", "article", "articles",
    "literature", "review", "reviews", "survey", "surveys", "thesis", "report",
    "reports", "publication", "publications", "work", "works", "document",
    "documents", "journal", "journals", "find", "give", "show", "get",
    "provide", "related", "about", "regarding", "concerning"
}

DOC_TYPE_PHRASES = {
    "research paper": "article",
    "research papers": "article",
    "journal article": "article",
    "journal articles": "article",
    "conference paper": "proceedings-article",
    "conference papers": "proceedings-article",
    "review paper": "review",
    "review papers": "review",
    "book chapter": "book-chapter",
    "book chapters": "book-chapter",
}

DOC_TYPE_MAP = {
    "survey": "review", "surveys": "review",
    "review": "review", "reviews": "review",
    "article": "article", "articles": "article",
    "preprint": "preprint", "preprints": "preprint",
    "thesis": "dissertation", "dissertation": "dissertation",
    "report": "report", "reports": "report",
    "conference": "proceedings-article",
}

WEAK_INCLUSION_SIGNALS = {"for", "of", "in", "at", "to"}

INCLUSION_SIGNALS = {
    "using", "with", "including", "involves", "involving",
    "applying", "based", "focusing", "focused", "on", "about"
}

EXCLUSION_SIGNALS = {
    "without", "excluding", "except", "avoiding", "not", "no",
    "omitting", "ignoring"
}

SOFT_SIGNALS = {
    "preferably", "especially", "particularly", "mainly",
    "primarily", "mostly", "ideally"
}

AUTHOR_SIGNALS = {"by", "authored", "written"}

TITLE_VERBS_IGNORE = {
    "need", "needs", "use", "uses", "make", "makes",
    "get", "gets", "go", "goes", "do", "does",
    "is", "are", "was", "were", "be", "been", "being"  # ← add these
}

def _normalize_token(token):
    return "".join(ch for ch in token.lower().strip() if ch.isalnum())


def _term_variants(term):
    norm = _normalize_token(term)
    if not norm:
        return set()

    variants = {norm}
    if norm.endswith("ies") and len(norm) > 3:
        variants.add(norm[:-3] + "y")
    if norm.endswith("s") and len(norm) > 3:
        variants.add(norm[:-1])
    else:
        variants.add(norm + "s")
    return variants


def _text_token_set(text):
    return {_normalize_token(tok) for tok in text.split() if _normalize_token(tok)}


def _matches_term(text, term):
    text_lower = text.lower()
    term_lower = term.lower().strip()
    if not term_lower:
        return False

    # Exact phrase match is the strongest signal for multi-word terms.
    if " " in term_lower and term_lower in text_lower:
        return True

    text_tokens = _text_token_set(text_lower)
    term_tokens = [t for t in term_lower.split() if t]
    if not term_tokens:
        return False

    # Every token in the term should be present (with light plural normalization).
    for tok in term_tokens:
        variants = _term_variants(tok)
        if not variants or not any(v in text_tokens for v in variants):
            return False
    return True


def is_title_query(raw, doc):
    meaningful_verbs = [
        t for t in doc
        if t.pos_ == "VERB" and t.text.lower() not in TITLE_VERBS_IGNORE
    ]
    has_signal = any(
        t.text.lower() in (INCLUSION_SIGNALS | EXCLUSION_SIGNALS | SOFT_SIGNALS | AUTHOR_SIGNALS)
        for t in doc
    )
    if not meaningful_verbs and not has_signal and len(list(doc)) <= 10:
        return True
    return False


def is_author_only_query(doc):
    non_space = [t for t in doc if not t.is_space and not t.is_punct]
    return non_space and all(t.pos_ == "PROPN" for t in non_space)


def extract_author(doc):
    tokens = list(doc)
    for i, token in enumerate(tokens):
        if token.text.lower() in AUTHOR_SIGNALS:
            name_parts = []
            for j in range(i + 1, len(tokens)):
                if tokens[j].pos_ in ("PROPN", "NOUN") and tokens[j].text.lower() not in META_WORDS:
                    name_parts.append(tokens[j].text)
                else:
                    break
            if name_parts:
                return " ".join(name_parts)
    return None


def extract_noun_phrases(doc, author_name=None):
    phrases = []
    for chunk in doc.noun_chunks:
        if author_name and chunk.text.strip().lower() == author_name.lower():
            continue
        content_tokens = [
            t.text.lower() for t in chunk
            if t.text.lower() not in META_WORDS and not t.is_stop
        ]
        if content_tokens:
            phrases.append({
                "text": chunk.text,
                "root": chunk.root.text,
                "clean": " ".join(content_tokens)
            })
    return phrases


def classify_phrases(doc, noun_phrases):
    base = []
    inclusions = []
    exclusions = []
    soft = []

    for phrase in noun_phrases:
        root_token = None
        for token in doc:
            if token.text == phrase["root"]:
                root_token = token
                break

        if root_token is None:
            base.append(phrase["clean"])
            continue

        ancestor_texts = {anc.text.lower() for anc in root_token.ancestors}
        head_text = root_token.head.text.lower()

        if head_text in WEAK_INCLUSION_SIGNALS:
            base.append(phrase["clean"])
        elif ancestor_texts & EXCLUSION_SIGNALS or head_text in EXCLUSION_SIGNALS:
            exclusions.append(phrase["clean"])
        elif ancestor_texts & SOFT_SIGNALS or head_text in SOFT_SIGNALS:
            soft.append(phrase["clean"])
        elif ancestor_texts & INCLUSION_SIGNALS or head_text in INCLUSION_SIGNALS:
            inclusions.append(phrase["clean"])
        else:
            base.append(phrase["clean"])

    return base, inclusions, exclusions, soft


def parse_query(raw_query):
    raw = raw_query.strip()
    doc = nlp(raw)

    # Author-only check first
    if is_author_only_query(doc):
        print(f"🔍 Author-only query detected: {raw}")
        return {
            "openalex_query": raw,
            "ml_instruction": raw,
            "inclusions": [],
            "exclusions": [],
            "soft": [],
            "doc_type": None,
            "author": raw,
            "is_title_query": False
        }

    # Extract author from signal words
    author = extract_author(doc)

    # Doc type detection FIRST — strip from raw before anything else
    raw_lower = raw.lower()
    doc_type = None
    cleaned_raw = raw

    for phrase, oa_type in sorted(DOC_TYPE_PHRASES.items(), key=lambda x: len(x[0]), reverse=True):
        if phrase in raw_lower:
            doc_type = oa_type
            cleaned_raw = raw_lower.replace(phrase, "").strip()
            break

    if not doc_type:
        for token in doc:
            if token.text.lower() in DOC_TYPE_MAP:
                doc_type = DOC_TYPE_MAP[token.text.lower()]
                cleaned_raw = " ".join(
                    t for t in raw.split()
                    if t.lower() != token.text.lower()
                ).strip()
                break
    
    # After stripping doc type phrase, also strip leading signal words
    STRIP_LEADING = {"on", "about", "for", "in", "of", "regarding", "concerning"}
    cleaned_words = cleaned_raw.split()
    
    while cleaned_words and cleaned_words[0].lower() in STRIP_LEADING:
        cleaned_words.pop(0)
        
    cleaned_raw = " ".join(cleaned_words).strip()
    
    # Re-parse cleaned raw
    doc_cleaned = nlp(cleaned_raw) if cleaned_raw != raw else doc

    # Title detection on cleaned query
    if not author and is_title_query(cleaned_raw, doc_cleaned):
        print(f"🔍 Title query detected — passing raw: {cleaned_raw}")
        return {
            "openalex_query": cleaned_raw,
            "ml_instruction": cleaned_raw,
            "inclusions": [],
            "exclusions": [],
            "soft": [],
            "doc_type": doc_type,
            "author": None,
            "is_title_query": True
        }

    # Noun phrase extraction on cleaned doc
    noun_phrases = extract_noun_phrases(doc_cleaned, author_name=author)
    base, inclusions, exclusions, soft = classify_phrases(doc_cleaned, noun_phrases)

    openalex_query = " ".join(base) if base else cleaned_raw
    print(f"   Base phrases: {base}")

    survey_hint = ["survey"] if any(t.text.lower() in {"survey", "surveys"} for t in doc) else []
    ml_parts = base + inclusions + soft + survey_hint
    ml_instruction = " ".join(ml_parts) if ml_parts else openalex_query

    print(f"🔍 Parsed query:")
    print(f"   OpenAlex: {openalex_query}")
    print(f"   ML instruction: {ml_instruction}")
    print(f"   Inclusions: {inclusions}")
    print(f"   Exclusions: {exclusions}")
    print(f"   Soft: {soft}")
    print(f"   Doc type: {doc_type}")
    print(f"   Author: {author}")

    return {
        "openalex_query": openalex_query,
        "ml_instruction": ml_instruction,
        "inclusions": inclusions,
        "exclusions": exclusions,
        "soft": soft,
        "doc_type": doc_type,
        "author": author,
        "is_title_query": False
    }
    

def apply_post_filters(papers, inclusions, exclusions):
    filtered = []
    for paper in papers:
        text = f"{paper.get('title') or ''} {paper.get('abstract') or ''}".lower()
        
        # Skip if any exclusion term is present
        if exclusions and any(_matches_term(text, exc) for exc in exclusions):
            continue
        
        # Skip if inclusions specified but NONE are present
        if inclusions and not any(_matches_term(text, inc) for inc in inclusions):
            continue
            
        filtered.append(paper)
    return filtered