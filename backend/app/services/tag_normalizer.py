"""Normalization and noise filtering for recognized product tags, colors, categories, and queries."""

import re

from app.schemas.catalog import RecognizedProduct

STOP_WORDS: frozenset[str] = frozenset(
    {
        "товар",
        "товара",
        "товаров",
        "товары",
        "фото",
        "фотография",
        "фотографии",
        "изображение",
        "картинка",
        "упаковка",
        "упаковки",
        "коробка",
        "этикетка",
        "бирка",
        "новый",
        "новая",
        "новое",
        "новые",
        "оригинал",
        "оригинальный",
        "цвет",
        "модель",
        "артикул",
        "код",
        "категория",
        "характеристика",
        "характеристики",
        "штука",
        "шт",
        "для",
        "или",
        "без",
        "под",
        "над",
        "при",
        "про",
        "это",
        "как",
        "the",
        "for",
        "with",
        "and",
        "new",
        "original",
        "photo",
        "image",
        "picture",
        "item",
        "product",
        "package",
        "box",
        "color",
        "model",
        "pcs",
    }
)

COLOR_SYNONYMS: dict[str, str] = {
    "черный": "черный",
    "черная": "черный",
    "черное": "черный",
    "черные": "черный",
    "black": "черный",
    "blk": "черный",
    "белый": "белый",
    "белая": "белый",
    "белое": "белый",
    "белые": "белый",
    "white": "белый",
    "wht": "белый",
    "серый": "серый",
    "серая": "серый",
    "серое": "серый",
    "серые": "серый",
    "серебристый": "серый",
    "серебристая": "серый",
    "silver": "серый",
    "gray": "серый",
    "grey": "серый",
    "gry": "серый",
    "синий": "синий",
    "синяя": "синий",
    "синее": "синий",
    "голубой": "синий",
    "blue": "синий",
    "красный": "красный",
    "красная": "красный",
    "красное": "красный",
    "red": "красный",
    "зеленый": "зеленый",
    "зеленая": "зеленый",
    "зеленое": "зеленый",
    "green": "зеленый",
    "желтый": "желтый",
    "желтая": "желтый",
    "желтое": "желтый",
    "yellow": "желтый",
    "оранжевый": "оранжевый",
    "оранжевая": "оранжевый",
    "orange": "оранжевый",
    "коричневый": "коричневый",
    "коричневая": "коричневый",
    "brown": "коричневый",
    "розовый": "розовый",
    "розовая": "розовый",
    "pink": "розовый",
    "фиолетовый": "фиолетовый",
    "фиолетовая": "фиолетовый",
    "purple": "фиолетовый",
    "золотой": "золотой",
    "золотистый": "золотой",
    "gold": "золотой",
    "стальной": "стальной",
    "нержавеющая сталь": "стальной",
}

CATEGORY_ALIASES: dict[str, str] = {
    "периферия": "Компьютерная периферия",
    "компьютерная периферия": "Компьютерная периферия",
    "компьютерные аксессуары": "Компьютерная периферия",
    "мыши": "Компьютерная периферия",
    "клавиатуры": "Компьютерная периферия",
    "электроинструмент": "Электроинструменты",
    "электроинструменты": "Электроинструменты",
    "инструменты": "Инструменты",
    "ручной инструмент": "Инструменты",
    "кабели и зарядки": "Кабели и зарядные устройства",
    "зарядные устройства": "Кабели и зарядные устройства",
    "кабели": "Кабели и зарядные устройства",
    "аудио": "Аудиотехника",
    "наушники": "Аудиотехника",
    "аудиотехника": "Аудиотехника",
    "посуда": "Посуда и термосы",
    "термосы": "Посуда и термосы",
    "посуда и термосы": "Посуда и термосы",
    "освещение": "Освещение",
    "лампы": "Освещение",
}

_ARTICLE_HYPHEN_RE = re.compile(r"\b[A-ZА-Я0-9]{2,}(?:-[A-ZА-Я0-9]{1,})+\b")
_ARTICLE_MIXED_RE = re.compile(r"\b(?=[A-ZА-Я0-9-]*[A-ZА-Я])(?=[A-ZА-Я0-9-]*\d)[A-ZА-Я0-9-]{4,}\b")
_ART_LABEL_RE = re.compile(r"(?:ART|АРТ|SKU|CODE)\s*[:#№]?\s*([A-ZА-Я0-9-]{4,})", flags=re.IGNORECASE)
_PUNCT_CLEAN_RE = re.compile(r"[^\w\s\-+./]", flags=re.UNICODE)

_CYR_TO_LATIN_SKU: dict[str, str] = {
    "А": "A",
    "В": "B",
    "Е": "E",
    "З": "3",
    "К": "K",
    "М": "M",
    "Н": "H",
    "О": "O",
    "Р": "P",
    "С": "C",
    "Т": "T",
    "Х": "X",
}


def normalize_ocr_article_token(token: str) -> str:
    """Repair common OCR Cyrillic lookalikes (e.g. 'З'->'3', 'О'->'0'/'O') in SKU codes."""
    upper = token.strip().upper()
    has_latin = any("A" <= ch <= "Z" for ch in upper)
    has_digit_or_hyphen = any(ch.isdigit() or ch == "-" for ch in upper)
    if not (has_latin or has_digit_or_hyphen):
        return upper
    # Pass 1: map unambiguous lookalikes (keep 'О' as marker for context-aware '0' vs 'O')
    first_pass = [
        ("О" if ch == "О" else _CYR_TO_LATIN_SKU.get(ch, ch))
        for ch in upper
    ]
    # Pass 2: Cyrillic 'О' adjacent to a digit becomes '0', otherwise 'O'
    out: list[str] = []
    for idx, ch in enumerate(first_pass):
        if ch == "О":
            prev_digit = idx > 0 and first_pass[idx - 1].isdigit()
            next_digit = idx + 1 < len(first_pass) and first_pass[idx + 1].isdigit()
            out.append("0" if (prev_digit or next_digit) else "O")
        else:
            out.append(ch)
    return "".join(out)


def normalize_text(text: str) -> str:
    """Lowercase, normalize 'ё'->'е', dashes, and collapse whitespace."""
    if not text:
        return ""
    cleaned = text.replace("ё", "е").replace("Ё", "Е")
    cleaned = cleaned.replace("—", "-").replace("–", "-")
    cleaned = re.sub(r"[*_`~#\[\]()<>]", " ", cleaned)
    cleaned = _PUNCT_CLEAN_RE.sub(" ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip().lower()
    return cleaned


def tokenize(text: str, *, remove_stop_words: bool = True, min_len: int = 2) -> list[str]:
    """Split normalized text into deduplicated tokens, removing noise stop-words."""
    norm = normalize_text(text)
    if not norm:
        return []
    tokens: list[str] = []
    seen: set[str] = set()
    for raw_tok in norm.split():
        tok = raw_tok.strip("-./+")
        if len(tok) < min_len:
            continue
        if remove_stop_words and tok in STOP_WORDS:
            continue
        if tok not in seen:
            seen.add(tok)
            tokens.append(tok)
    return tokens


def extract_article_candidates(text: str) -> list[str]:
    """Extract plausible SKU/article codes (e.g., LOGI-M330-BLK, DRL-BOS-12V, GSR120)."""
    if not text:
        return []
    upper = text.upper()
    candidates: list[str] = []
    seen: set[str] = set()

    for match in _ART_LABEL_RE.findall(upper):
        code = normalize_ocr_article_token(match.strip("-"))
        if len(code) >= 4 and code not in seen:
            seen.add(code)
            candidates.append(code)

    for pattern in (_ARTICLE_HYPHEN_RE, _ARTICLE_MIXED_RE):
        for match in pattern.findall(upper):
            raw = match.strip("-")
            if any("А" <= ch <= "Я" for ch in raw) and not any("A" <= ch <= "Z" for ch in raw) and not any(ch.isdigit() for ch in raw):
                continue
            code = normalize_ocr_article_token(raw)
            if len(code) >= 4 and any(ch.isdigit() for ch in code) and code not in seen:
                seen.add(code)
                candidates.append(code)
    return candidates


def normalize_color(color: str) -> str:
    """Normalize color phrase to canonical Russian color name when known."""
    norm = normalize_text(color)
    if not norm or norm in {"неизвестно", "нет", "none", "n/a", "не указан"}:
        return ""
    if norm in COLOR_SYNONYMS:
        return COLOR_SYNONYMS[norm]
    for tok in norm.split():
        if tok in COLOR_SYNONYMS:
            return COLOR_SYNONYMS[tok]
    return norm


def normalize_category(category: str) -> str:
    """Clean and normalize product category string."""
    if not category:
        return ""
    cleaned = re.sub(r"^(категория|category)\s*:\s*", "", category.strip(), flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    norm = normalize_text(cleaned)
    if not norm or norm in {"неизвестно", "разное", "прочее", "товар", "other", "unknown"}:
        return ""
    if norm in CATEGORY_ALIASES:
        return CATEGORY_ALIASES[norm]
    return cleaned


def clean_tag_list(items: list[str], *, max_items: int = 12) -> list[str]:
    """Filter noise and deduplicate tags/characteristics/queries."""
    cleaned: list[str] = []
    seen: set[str] = set()
    for raw in items:
        text = re.sub(r"\s+", " ", str(raw or "")).strip(" ,.;:|-")
        if not text:
            continue
        norm = normalize_text(text)
        if not norm or norm in STOP_WORDS or len(norm) < 2:
            continue
        if norm not in seen:
            seen.add(norm)
            cleaned.append(text)
            if len(cleaned) >= max_items:
                break
    return cleaned


def normalize_recognition(recognition: RecognizedProduct) -> RecognizedProduct:
    """Normalize all structured fields of RecognizedProduct and generate clean search queries."""
    category = normalize_category(recognition.category)
    color = normalize_color(recognition.color)
    name = re.sub(r"\s+", " ", recognition.name or "").strip()
    packaging_text = re.sub(r"\s+", " ", recognition.packaging_text or "").strip()
    raw_ocr_text = re.sub(r"\s+", " ", recognition.raw_ocr_text or "").strip()

    article = re.sub(r"\s+", "", recognition.article or "").strip(" ,.;:")
    if article.lower() in {"нет", "none", "n/a", "отсутствует", "неуказан"}:
        article = ""
    if not article:
        all_candidates: list[str] = []
        for source_text in (packaging_text, raw_ocr_text, name):
            all_candidates.extend(extract_article_candidates(source_text))
        if all_candidates:
            article = max(all_candidates, key=lambda c: ("-" in c, len(c)))

    characteristics = clean_tag_list(recognition.characteristics, max_items=10)

    raw_queries = list(recognition.search_queries)
    if article and article not in raw_queries:
        raw_queries.insert(0, article)
    if name:
        cleaned_name_tokens = tokenize(name, remove_stop_words=True)
        if cleaned_name_tokens:
            raw_queries.append(" ".join(cleaned_name_tokens[:4]))
    if not raw_queries and (packaging_text or raw_ocr_text):
        fallback_tokens = tokenize(packaging_text or raw_ocr_text, remove_stop_words=True)
        if fallback_tokens:
            raw_queries.append(" ".join(fallback_tokens[:4]))

    search_queries = clean_tag_list(raw_queries, max_items=8)

    return recognition.model_copy(
        update={
            "category": category,
            "name": name,
            "color": color,
            "characteristics": characteristics,
            "article": article,
            "packaging_text": packaging_text,
            "raw_ocr_text": raw_ocr_text,
            "search_queries": search_queries,
        }
    )


def build_query_candidates(recognition: RecognizedProduct) -> list[tuple[str, str]]:
    """Build ordered, deduplicated (q, category) search pairs from normalized recognition."""
    norm_rec = normalize_recognition(recognition)
    candidates: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()

    def add(q: str, cat: str = "") -> None:
        q_clean = re.sub(r"\s+", " ", q).strip()
        cat_clean = re.sub(r"\s+", " ", cat).strip()
        key = (normalize_text(q_clean), normalize_text(cat_clean))
        if (q_clean or cat_clean) and key not in seen:
            seen.add(key)
            candidates.append((q_clean, cat_clean))

    if norm_rec.article:
        add(norm_rec.article, "")
    if norm_rec.name:
        if norm_rec.category:
            add(norm_rec.name, norm_rec.category)
        add(norm_rec.name, "")
    for q in norm_rec.search_queries:
        add(q, "")
    if norm_rec.characteristics:
        char_tokens = tokenize(" ".join(norm_rec.characteristics[:3]), remove_stop_words=True)
        if char_tokens:
            add(" ".join(char_tokens[:4]), "")
    if norm_rec.packaging_text:
        pack_tokens = tokenize(norm_rec.packaging_text, remove_stop_words=True)
        if pack_tokens:
            add(" ".join(pack_tokens[:4]), "")
    if norm_rec.category:
        add("", norm_rec.category)
    return candidates
