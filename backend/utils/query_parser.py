import spacy

nlp = spacy.load("en_core_web_sm")

META_WORDS = {
    "research", "paper", "papers", "study", "studies", "article", "articles",
    "literature", "review", "reviews", "survey", "surveys", "thesis", "report",
    "reports", "publication", "publications", "work", "works", "document",
    "documents", "journal", "journals", "find", "give", "show", "get",
    "provide", "related", "about", "regarding", "concerning"
}

DOC_TYPE_MAP = {
    "survey": "review", "surveys": "review",
    "review": "review", "reviews": "review",
    "article": "article", "articles": "article",
    "preprint": "preprint", "preprints": "preprint",
    "thesis": "dissertation", "dissertation": "dissertation",
    "report": "report", "reports": "report",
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
    "get", "gets", "go", "goes", "do", "does"
}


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

    # Extract author from signal words (e.g. "by Einstein")
    author = extract_author(doc)

    # Title detection only if no author signal
    if not author and is_title_query(raw, doc):
        print(f"🔍 Title query detected — passing raw: {raw}")
        return {
            "openalex_query": raw,
            "ml_instruction": raw,
            "inclusions": [],
            "exclusions": [],
            "soft": [],
            "doc_type": None,
            "author": None,
            "is_title_query": True
        }

    # Doc type
    doc_type = None
    for token in doc:
        if token.text.lower() in DOC_TYPE_MAP:
            doc_type = DOC_TYPE_MAP[token.text.lower()]
            break

    noun_phrases = extract_noun_phrases(doc, author_name=author)
    base, inclusions, exclusions, soft = classify_phrases(doc, noun_phrases)

    openalex_query = " ".join(base) if base else raw
    print(f"   Base phrases: {base}")

    ml_parts = base + inclusions + soft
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
        if exclusions and any(exc.lower() in text for exc in exclusions):
            continue
        
        # Skip if inclusions specified but NONE are present
        if inclusions and not any(inc.lower() in text for inc in inclusions):
            continue
            
        filtered.append(paper)
    return filtered