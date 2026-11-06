"""
Business Strategy Organ — Pydantic v2 Schemas
===============================================
13 techniques: Five Forces, Competitive Positioning, Differentiation,
Cost Leadership, Focus Strategy, Customer Value Proposition, Brand Strategy,
Innovation Strategy, Competitive Response, Market Entry (CAGE),
Competitive Intelligence, Blue Ocean Shift, Strategic Alliances.
"""

from enum import Enum
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field


# ── Shared ───────────────────────────────────────────────────────────


class TechniqueResponse(BaseModel):
    model_config = {"from_attributes": True}

    success: bool = True
    technique: str
    result: Dict[str, Any]
    interpretation: str
    timestamp: str


class HealthResponse(BaseModel):
    model_config = {"from_attributes": True}

    status: str
    organ: str
    version: str
    techniques_count: int
    techniques_ready: List[str]
    timestamp: str


class ServiceInfoResponse(BaseModel):
    model_config = {"from_attributes": True}

    service: str
    version: str
    techniques_count: int
    techniques: List[str]
    docs: str
    health: str


# ── 1. Porter's Five Forces ──────────────────────────────────────────


class ForceInput(BaseModel):
    score: float = Field(..., ge=1, le=10, description="Force strength (1=weak, 10=strong)")
    factors: List[str] = Field(default_factory=list, description="Supporting factors for the score")


class FiveForcesRequest(BaseModel):
    organization_name: str = Field(..., min_length=1, max_length=255)
    industry: Optional[str] = None
    rivalry_intensity: ForceInput
    supplier_power: ForceInput
    buyer_power: ForceInput
    threat_of_new_entrants: ForceInput
    threat_of_substitutes: ForceInput
    notes: Optional[str] = None


# ── 2. Competitive Positioning ───────────────────────────────────────


class PositionPoint(BaseModel):
    name: str = Field(..., min_length=1)
    price_level: float = Field(..., ge=1, le=10, description="1=economy, 10=premium")
    quality_score: float = Field(..., ge=1, le=10)
    feature_completeness: float = Field(..., ge=1, le=10)


class CompetitivePositioningRequest(BaseModel):
    your_position: PositionPoint
    competitors: List[PositionPoint] = Field(..., min_length=1)


# ── 3. Differentiation Strategy ──────────────────────────────────────


class Differentiator(BaseModel):
    name: str = Field(..., min_length=1)
    uniqueness_score: float = Field(..., ge=1, le=10)
    customer_value: float = Field(..., ge=1, le=10)
    sustainability: float = Field(..., ge=1, le=10, description="How hard to imitate (1-10)")
    cost_to_maintain: float = Field(default=0.0, ge=0)


class DifferentiationStrategyRequest(BaseModel):
    organization_name: str = Field(..., min_length=1, max_length=255)
    differentiators: List[Differentiator] = Field(..., min_length=1)


# ── 4. Cost Leadership Strategy ──────────────────────────────────────


class CostDriver(BaseModel):
    name: str = Field(..., min_length=1)
    current_cost: float = Field(..., gt=0)
    best_in_class_cost: float = Field(..., gt=0)
    improvement_potential: float = Field(
        default=100.0, ge=0, le=100,
        description="% of the gap realistically closable",
    )


class ScaleFactor(BaseModel):
    name: str = Field(..., min_length=1)
    current_scale: float = Field(..., gt=0)
    minimum_efficient_scale: float = Field(..., gt=0, description="Industry MES benchmark")


class CostLeadershipRequest(BaseModel):
    organization_name: str = Field(..., min_length=1, max_length=255)
    cost_drivers: List[CostDriver] = Field(..., min_length=1)
    scale_factors: List[ScaleFactor] = Field(default_factory=list)


# ── 5. Focus Strategy ────────────────────────────────────────────────


class NicheSegment(BaseModel):
    name: str = Field(..., min_length=1)
    size: float = Field(..., gt=0, description="Niche market size (revenue units)")
    growth_rate_pct: float = Field(..., ge=-100, le=1000)
    competition_level: float = Field(..., ge=1, le=10, description="1=low competition")
    your_fit_score: float = Field(..., ge=1, le=10, description="Fit with your capabilities")


class FocusStrategyRequest(BaseModel):
    organization_name: str = Field(..., min_length=1, max_length=255)
    niche_segments: List[NicheSegment] = Field(..., min_length=1)


# ── 6. Customer Value Proposition ────────────────────────────────────


class CustomerNeed(BaseModel):
    name: str = Field(..., min_length=1)
    importance: float = Field(..., ge=1, le=10)
    your_performance: float = Field(..., ge=1, le=10)
    competitor_performance: float = Field(..., ge=1, le=10)


class ValuePropositionRequest(BaseModel):
    organization_name: str = Field(..., min_length=1, max_length=255)
    customer_needs: List[CustomerNeed] = Field(..., min_length=1)


# ── 7. Brand Strategy ────────────────────────────────────────────────


class BrandDimensions(BaseModel):
    awareness: float = Field(..., ge=1, le=10)
    associations: float = Field(..., ge=1, le=10)
    perceived_quality: float = Field(..., ge=1, le=10)
    loyalty: float = Field(..., ge=1, le=10)


class BrandStrategyRequest(BaseModel):
    brand_name: str = Field(..., min_length=1, max_length=255)
    brand_dimensions: BrandDimensions
    market_context: Optional[str] = None


# ── 8. Innovation Strategy ───────────────────────────────────────────


class InnovationType(str, Enum):
    INCREMENTAL = "incremental"
    RADICAL = "radical"
    DISRUPTIVE = "disruptive"


class InnovationProject(BaseModel):
    name: str = Field(..., min_length=1)
    type: InnovationType
    expected_roi_pct: float
    time_to_market_months: int = Field(..., ge=1, le=120)
    resource_requirement: float = Field(..., gt=0, description="Resource units (e.g., budget or FTEs)")
    risk_level: float = Field(..., ge=1, le=10)


class InnovationStrategyRequest(BaseModel):
    organization_name: str = Field(..., min_length=1, max_length=255)
    innovation_projects: List[InnovationProject] = Field(..., min_length=1)


# ── 9. Competitive Response ──────────────────────────────────────────


class CompetitorAction(BaseModel):
    name: str = Field(..., min_length=1)
    probability: float = Field(..., ge=0, le=1, description="Likelihood the action occurs")
    expected_impact: float = Field(..., gt=0, description="Impact severity if it occurs")


class ResponseOption(BaseModel):
    name: str = Field(..., min_length=1)
    cost: float = Field(..., ge=0)
    effectiveness: float = Field(..., ge=0, le=1, description="Fraction of impact neutralized")


class CompetitiveResponseRequest(BaseModel):
    organization_name: str = Field(..., min_length=1, max_length=255)
    position_strength: float = Field(..., ge=1, le=10, description="Your competitive position strength")
    competitor_actions: List[CompetitorAction] = Field(..., min_length=1)
    your_responses: List[ResponseOption] = Field(..., min_length=1)


# ── 10. Market Entry (CAGE) ──────────────────────────────────────────


class CAGEDistances(BaseModel):
    cultural_distance: float = Field(..., ge=1, le=10)
    administrative_distance: float = Field(..., ge=1, le=10)
    geographic_distance: float = Field(..., ge=1, le=10)
    economic_distance: float = Field(..., ge=1, le=10)


class MarketEntryRequest(BaseModel):
    organization_name: str = Field(..., min_length=1, max_length=255)
    target_market: str = Field(..., min_length=1, max_length=255)
    cage_distances: CAGEDistances
    capability_score: float = Field(..., ge=1, le=10, description="Transferable capability strength")
    resource_availability: float = Field(..., ge=1, le=10, description="Resources available for entry")


# ── 11. Competitive Intelligence ─────────────────────────────────────


class IntelligenceArea(BaseModel):
    area: str = Field(
        ...,
        description="One of: competitor_financials, market_moves, technology_trends, regulatory_changes (or custom)",
    )
    coverage_pct: float = Field(default=50.0, ge=0, le=100)
    reliability_score: float = Field(..., ge=1, le=10)
    collection_methods: List[str] = Field(default_factory=list)


class CompetitiveIntelligenceRequest(BaseModel):
    organization_name: str = Field(..., min_length=1, max_length=255)
    intelligence_areas: List[IntelligenceArea] = Field(..., min_length=1)


# ── 12. Blue Ocean Shift ─────────────────────────────────────────────


class IndustryFactor(BaseModel):
    name: str = Field(..., min_length=1)
    importance: float = Field(..., ge=1, le=10, description="Importance to buyers")
    current_level: float = Field(..., ge=1, le=10, description="Industry's current offering level")


class NonCustomerReason(BaseModel):
    segment: str = Field(
        default="refusing",
        description="'soon-to-be', 'refusing', or 'unexplored' non-customer tier",
    )
    reason: str = Field(..., min_length=1)


class BlueOceanShiftRequest(BaseModel):
    organization_name: str = Field(..., min_length=1, max_length=255)
    industry: Optional[str] = None
    industry_factors: List[IndustryFactor] = Field(..., min_length=1)
    non_customers: List[NonCustomerReason] = Field(default_factory=list)


# ── 13. Strategic Alliances ──────────────────────────────────────────


class PotentialPartner(BaseModel):
    name: str = Field(..., min_length=1)
    strategic_fit: float = Field(..., ge=1, le=10)
    resource_complementarity: float = Field(..., ge=1, le=10)
    cultural_fit: float = Field(..., ge=1, le=10)
    risk_level: float = Field(..., ge=1, le=10, description="1=low risk, 10=high risk")


class StrategicAlliancesRequest(BaseModel):
    organization_name: str = Field(..., min_length=1, max_length=255)
    potential_partners: List[PotentialPartner] = Field(..., min_length=1)
