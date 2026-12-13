"""Public integration API, independent of desktop_bench and all UI/network frameworks."""

from .admission import AdmissionRegistry, SourceGrant
from .cache import TemporaryCache
from .engine import MarketPriceEngine
from .models import DeviceVariant, DiagnosticResult, MarketSnapshot, Offer, QualityPolicy, Query
from .normalization import from_v1
from .pricing import PricingRules, Recommendation, RulesService
from .providers import Page, PriceProvider

__all__ = [
    "AdmissionRegistry",
    "DiagnosticResult",
    "DeviceVariant",
    "MarketPriceEngine",
    "MarketSnapshot",
    "Offer",
    "Page",
    "PriceProvider",
    "PricingRules",
    "QualityPolicy",
    "Query",
    "Recommendation",
    "RulesService",
    "SourceGrant",
    "TemporaryCache",
    "from_v1",
]
