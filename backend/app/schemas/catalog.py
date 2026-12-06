from datetime import datetime
from typing import Any
from pydantic import BaseModel, Field


class RecognizedProduct(BaseModel):
    """Structured vision recognition output from a Vision provider."""

    category: str = ""
    name: str = ""
    color: str = ""
    characteristics: list[str] = Field(default_factory=list)
    article: str = ""
    packaging_text: str = ""
    search_queries: list[str] = Field(default_factory=list)
    raw_response: str = ""
    raw_ocr_text: str = ""
    provider: str = ""


class WarehouseStock(BaseModel):
    warehouse: str
    characteristic: str = ""
    quantity: float = 0.0


class ProductCard(BaseModel):
    id: str
    code: str = ""
    name: str
    full_name: str = ""
    article: str = ""
    category: str = ""
    unit: str = "шт"
    comment: str = ""
    price: float = 0.0
    currency: str = "RUB"
    stock: float = 0.0
    warehouses: list[WarehouseStock] = Field(default_factory=list)
    characteristics: list[str] = Field(default_factory=list)
    attributes: dict[str, Any] = Field(default_factory=dict)
    score: float = 0.0
    has_image: bool = False
    image_ext: str = ""
    image_base64: str = ""


class PhotoSearchResponse(BaseModel):
    log_id: int
    status: str
    query_used: str
    image_hash: str = ""
    execution_time_ms: int | None = None
    vision_provider: str = ""
    recognition: RecognizedProduct
    total: int
    items: list[ProductCard]


class TextSearchResponse(BaseModel):
    query: str
    category: str = ""
    total: int
    items: list[ProductCard]


class HealthResponse(BaseModel):
    status: str
    database: str
    onec_service: dict[str, Any]


class SearchResultLogItem(BaseModel):
    onec_item_id: str
    article: str
    name: str
    category: str
    price: float
    currency: str
    stock: float
    score: float
    rank: int


class SearchLogRead(BaseModel):
    id: int
    user_id: int | None = None
    source: str
    external_user_id: str | None = None
    external_chat_id: str | None = None
    status: str
    image_filename: str | None = None
    image_hash: str | None = None
    vision_provider: str | None = None
    raw_ocr_text: str | None = None
    query_used: str | None = None
    error_message: str | None = None
    execution_time_ms: int | None = None
    total_found: int
    created_at: datetime
    results: list[SearchResultLogItem] = Field(default_factory=list)
