"""Python-side multi-signal reranking and fuzzy matching for 1C:UNF catalog candidates."""

from difflib import SequenceMatcher

from app.schemas.catalog import ProductCard, RecognizedProduct
from app.services.tag_normalizer import normalize_color, normalize_text, tokenize


def _item_text_blobs(item: ProductCard) -> tuple[str, str]:
    """Return (name_blob, full_metadata_blob) normalized for matching."""
    name_blob = normalize_text(f"{item.name} {item.full_name}")
    attrs_parts = [f"{k} {v}" for k, v in (item.attributes or {}).items()]
    meta_blob = normalize_text(
        " ".join(
            [
                item.name,
                item.full_name,
                item.article,
                item.category,
                item.comment,
                " ".join(item.characteristics or []),
                " ".join(attrs_parts),
            ]
        )
    )
    return name_blob, meta_blob


def score_product_match(item: ProductCard, recognition: RecognizedProduct) -> float:
    """Compute a combined relevance score using 1C score + fuzzy/attribute/color/category signals."""
    score = float(item.score or 0.0)

    rec_article = normalize_text(recognition.article).replace(" ", "")
    item_article = normalize_text(item.article).replace(" ", "")
    if rec_article and item_article:
        if rec_article == item_article:
            score += 25.0
        elif rec_article in item_article or item_article in rec_article:
            score += 10.0

    name_blob, meta_blob = _item_text_blobs(item)
    meta_tokens = set(tokenize(meta_blob, remove_stop_words=True))

    rec_name = normalize_text(recognition.name)
    if rec_name and name_blob:
        ratio = SequenceMatcher(None, rec_name, normalize_text(item.name)).ratio()
        score += ratio * 12.0

        rec_name_tokens = set(tokenize(rec_name, remove_stop_words=True))
        if rec_name_tokens:
            overlap = len(rec_name_tokens & meta_tokens)
            score += overlap * 3.5

    # Packaging / OCR text overlap
    ocr_source = f"{recognition.packaging_text} {recognition.raw_ocr_text}".strip()
    if ocr_source:
        ocr_tokens = set(tokenize(ocr_source, remove_stop_words=True))
        if ocr_tokens:
            score += min(len(ocr_tokens & meta_tokens), 6) * 2.0

    # Category match
    rec_cat = normalize_text(recognition.category)
    item_cat = normalize_text(item.category)
    if rec_cat and item_cat:
        if rec_cat == item_cat or rec_cat in item_cat or item_cat in rec_cat:
            score += 5.0
        else:
            cat_overlap = len(set(tokenize(rec_cat)) & set(tokenize(item_cat)))
            score += cat_overlap * 2.5

    # Color priority
    rec_color = normalize_color(recognition.color)
    if rec_color:
        if rec_color in meta_blob or rec_color in meta_tokens:
            score += 4.0

    # Characteristics / attributes overlap
    if recognition.characteristics:
        char_tokens = set(tokenize(" ".join(recognition.characteristics), remove_stop_words=True))
        if char_tokens:
            score += min(len(char_tokens & meta_tokens), 5) * 2.0

    # Small tie-breaker for items currently in stock
    if item.stock and item.stock > 0:
        score += 1.5

    return round(score, 2)


def rerank_products(
    items: list[ProductCard],
    recognition: RecognizedProduct,
    *,
    limit: int = 5,
) -> list[ProductCard]:
    """Rescore and sort candidate items descending by combined relevance."""
    reranked: list[ProductCard] = []
    for item in items:
        combined = score_product_match(item, recognition)
        reranked.append(item.model_copy(update={"score": combined}))

    reranked.sort(key=lambda x: (-x.score, -(x.stock or 0.0), x.name.lower()))
    return reranked[:limit]
