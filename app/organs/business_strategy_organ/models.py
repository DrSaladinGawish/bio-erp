"""
Business Strategy Organ — SQLAlchemy 2.0 Models
=================================================
13 techniques: Five Forces, Competitive Positioning, Differentiation,
Cost Leadership, Focus Strategy, Customer Value Proposition, Brand Strategy,
Innovation Strategy, Competitive Response, Market Entry (CAGE),
Competitive Intelligence, Blue Ocean Shift, Strategic Alliances.

Tables are audit-trail records (bs_* prefix). Calculation engines are
stateless — persistence is optional.
"""

import enum
from typing import Optional

from sqlalchemy import Integer, String, Float, DateTime, Text, Enum, JSON, Boolean
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.base import BaseMixin, AuditableMixin


class BusinessStrategyTechnique(str, enum.Enum):
    FIVE_FORCES = "five_forces"
    COMPETITIVE_POSITIONING = "competitive_positioning"
    DIFFERENTIATION = "differentiation"
    COST_LEADERSHIP = "cost_leadership"
    FOCUS_STRATEGY = "focus_strategy"
    VALUE_PROPOSITION = "value_proposition"
    BRAND_STRATEGY = "brand_strategy"
    INNOVATION_STRATEGY = "innovation_strategy"
    COMPETITIVE_RESPONSE = "competitive_response"
    MARKET_ENTRY = "market_entry"
    COMPETITIVE_INTELLIGENCE = "competitive_intelligence"
    BLUE_OCEAN_SHIFT = "blue_ocean_shift"
    STRATEGIC_ALLIANCES = "strategic_alliances"


class EntryMode(str, enum.Enum):
    EXPORT = "export"
    LICENSING = "licensing"
    JOINT_VENTURE = "joint_venture"
    FDI = "fdi"


class BSFiveForcesAnalysis(Base, BaseMixin, AuditableMixin):
    """Porter's Five Forces analysis record."""

    __tablename__ = "bs_five_forces_analyses"

    organization_name: Mapped[str] = mapped_column(String(255), nullable=False)
    industry: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    rivalry_intensity: Mapped[float] = mapped_column(Float, nullable=False)
    supplier_power: Mapped[float] = mapped_column(Float, nullable=False)
    buyer_power: Mapped[float] = mapped_column(Float, nullable=False)
    threat_of_new_entrants: Mapped[float] = mapped_column(Float, nullable=False)
    threat_of_substitutes: Mapped[float] = mapped_column(Float, nullable=False)
    average_intensity: Mapped[float] = mapped_column(Float, nullable=False)
    industry_attractiveness: Mapped[float] = mapped_column(Float, nullable=False)
    attractiveness_rating: Mapped[str] = mapped_column(String(20), nullable=False)
    strongest_force: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    weakest_force: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    forces_detail: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class BSPositioningAnalysis(Base, BaseMixin, AuditableMixin):
    """Competitive Positioning map analysis record."""

    __tablename__ = "bs_positioning_analyses"

    organization_name: Mapped[str] = mapped_column(String(255), nullable=False)
    price_level: Mapped[float] = mapped_column(Float, nullable=False)
    quality_score: Mapped[float] = mapped_column(Float, nullable=False)
    feature_completeness: Mapped[float] = mapped_column(Float, nullable=False)
    value_index: Mapped[float] = mapped_column(Float, nullable=False)
    value_for_money_ratio: Mapped[float] = mapped_column(Float, nullable=False)
    position_quadrant: Mapped[str] = mapped_column(String(30), nullable=False)
    nearest_competitor: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    nearest_distance: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    competitor_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    gaps_detail: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class BSDifferentiationAnalysis(Base, BaseMixin, AuditableMixin):
    """Differentiation Strategy analysis record."""

    __tablename__ = "bs_differentiation_analyses"

    organization_name: Mapped[str] = mapped_column(String(255), nullable=False)
    differentiator_count: Mapped[int] = mapped_column(Integer, nullable=False)
    differentiation_strength: Mapped[float] = mapped_column(Float, nullable=False)
    strength_rating: Mapped[str] = mapped_column(String(20), nullable=False)
    top_differentiator: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    total_maintenance_cost: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    differentiators_detail: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class BSCostLeadershipAnalysis(Base, BaseMixin, AuditableMixin):
    """Cost Leadership Strategy analysis record."""

    __tablename__ = "bs_cost_leadership_analyses"

    organization_name: Mapped[str] = mapped_column(String(255), nullable=False)
    driver_count: Mapped[int] = mapped_column(Integer, nullable=False)
    total_current_cost: Mapped[float] = mapped_column(Float, nullable=False)
    total_best_in_class_cost: Mapped[float] = mapped_column(Float, nullable=False)
    cost_index: Mapped[float] = mapped_column(Float, nullable=False)
    cost_position: Mapped[str] = mapped_column(String(30), nullable=False)
    cost_gap_absolute: Mapped[float] = mapped_column(Float, nullable=False)
    achievable_savings: Mapped[float] = mapped_column(Float, nullable=False)
    scale_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    roadmap_detail: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class BSFocusStrategyAnalysis(Base, BaseMixin, AuditableMixin):
    """Focus (Niche) Strategy analysis record."""

    __tablename__ = "bs_focus_strategy_analyses"

    organization_name: Mapped[str] = mapped_column(String(255), nullable=False)
    segment_count: Mapped[int] = mapped_column(Integer, nullable=False)
    recommended_niche: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    top_attractiveness: Mapped[float] = mapped_column(Float, nullable=False)
    avg_attractiveness: Mapped[float] = mapped_column(Float, nullable=False)
    focus_recommendation: Mapped[str] = mapped_column(String(30), nullable=False)
    defensibility_score: Mapped[float] = mapped_column(Float, nullable=False)
    segments_detail: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class BSValuePropositionAnalysis(Base, BaseMixin, AuditableMixin):
    """Customer Value Proposition analysis record."""

    __tablename__ = "bs_value_proposition_analyses"

    organization_name: Mapped[str] = mapped_column(String(255), nullable=False)
    need_count: Mapped[int] = mapped_column(Integer, nullable=False)
    avg_your_performance: Mapped[float] = mapped_column(Float, nullable=False)
    avg_competitor_performance: Mapped[float] = mapped_column(Float, nullable=False)
    overall_value_gap: Mapped[float] = mapped_column(Float, nullable=False)
    relative_advantage: Mapped[float] = mapped_column(Float, nullable=False)
    needs_detail: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class BSBrandEquityAnalysis(Base, BaseMixin, AuditableMixin):
    """Brand Equity assessment record (Aaker model)."""

    __tablename__ = "bs_brand_equity_analyses"

    brand_name: Mapped[str] = mapped_column(String(255), nullable=False)
    awareness: Mapped[float] = mapped_column(Float, nullable=False)
    associations: Mapped[float] = mapped_column(Float, nullable=False)
    perceived_quality: Mapped[float] = mapped_column(Float, nullable=False)
    loyalty: Mapped[float] = mapped_column(Float, nullable=False)
    brand_equity_score: Mapped[float] = mapped_column(Float, nullable=False)
    equity_rating: Mapped[str] = mapped_column(String(20), nullable=False)
    strongest_dimension: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    weakest_dimension: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    market_context: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    recommendations: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)


class BSInnovationPortfolioAnalysis(Base, BaseMixin, AuditableMixin):
    """Innovation Portfolio analysis record."""

    __tablename__ = "bs_innovation_portfolio_analyses"

    organization_name: Mapped[str] = mapped_column(String(255), nullable=False)
    project_count: Mapped[int] = mapped_column(Integer, nullable=False)
    incremental_pct: Mapped[float] = mapped_column(Float, nullable=False)
    radical_pct: Mapped[float] = mapped_column(Float, nullable=False)
    disruptive_pct: Mapped[float] = mapped_column(Float, nullable=False)
    balance_rating: Mapped[str] = mapped_column(String(30), nullable=False)
    weighted_avg_roi_pct: Mapped[float] = mapped_column(Float, nullable=False)
    risk_adjusted_roi_pct: Mapped[float] = mapped_column(Float, nullable=False)
    portfolio_risk_score: Mapped[float] = mapped_column(Float, nullable=False)
    projects_detail: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class BSCompetitiveResponseAnalysis(Base, BaseMixin, AuditableMixin):
    """Game-theory Competitive Response analysis record."""

    __tablename__ = "bs_competitive_response_analyses"

    organization_name: Mapped[str] = mapped_column(String(255), nullable=False)
    position_strength: Mapped[float] = mapped_column(Float, nullable=False)
    threat_exposure: Mapped[float] = mapped_column(Float, nullable=False)
    optimal_response: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    optimal_net_value: Mapped[float] = mapped_column(Float, nullable=False)
    equilibrium_type: Mapped[str] = mapped_column(String(40), nullable=False)
    actions_detail: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    responses_detail: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class BSMarketEntryAnalysis(Base, BaseMixin, AuditableMixin):
    """CAGE-based Market Entry analysis record."""

    __tablename__ = "bs_market_entry_analyses"

    organization_name: Mapped[str] = mapped_column(String(255), nullable=False)
    target_market: Mapped[str] = mapped_column(String(255), nullable=False)
    cultural_distance: Mapped[float] = mapped_column(Float, nullable=False)
    administrative_distance: Mapped[float] = mapped_column(Float, nullable=False)
    geographic_distance: Mapped[float] = mapped_column(Float, nullable=False)
    economic_distance: Mapped[float] = mapped_column(Float, nullable=False)
    overall_cage_distance: Mapped[float] = mapped_column(Float, nullable=False)
    readiness_score: Mapped[float] = mapped_column(Float, nullable=False)
    recommended_mode: Mapped[EntryMode] = mapped_column(
        Enum(EntryMode), nullable=False, default=EntryMode.EXPORT
    )
    risk_adjusted_entry_score: Mapped[float] = mapped_column(Float, nullable=False)
    cage_detail: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class BSIntelligenceAssessment(Base, BaseMixin, AuditableMixin):
    """Competitive Intelligence framework assessment record."""

    __tablename__ = "bs_intelligence_assessments"

    organization_name: Mapped[str] = mapped_column(String(255), nullable=False)
    area_count: Mapped[int] = mapped_column(Integer, nullable=False)
    avg_reliability: Mapped[float] = mapped_column(Float, nullable=False)
    avg_coverage_pct: Mapped[float] = mapped_column(Float, nullable=False)
    top_priority_area: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    gap_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    areas_detail: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class BSBlueOceanAnalysis(Base, BaseMixin, AuditableMixin):
    """Blue Ocean Shift (ERRC grid) analysis record."""

    __tablename__ = "bs_blue_ocean_analyses"

    organization_name: Mapped[str] = mapped_column(String(255), nullable=False)
    industry: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    factor_count: Mapped[int] = mapped_column(Integer, nullable=False)
    eliminate_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    reduce_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    raise_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    create_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    non_customer_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    shift_attractiveness: Mapped[float] = mapped_column(Float, nullable=False)
    attractiveness_rating: Mapped[str] = mapped_column(String(20), nullable=False)
    errc_grid: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class BSAllianceEvaluation(Base, BaseMixin, AuditableMixin):
    """Strategic Alliance partner evaluation record."""

    __tablename__ = "bs_alliance_evaluations"

    organization_name: Mapped[str] = mapped_column(String(255), nullable=False)
    partner_name: Mapped[str] = mapped_column(String(255), nullable=False)
    strategic_fit: Mapped[float] = mapped_column(Float, nullable=False)
    resource_complementarity: Mapped[float] = mapped_column(Float, nullable=False)
    cultural_fit: Mapped[float] = mapped_column(Float, nullable=False)
    risk_level: Mapped[float] = mapped_column(Float, nullable=False)
    attractiveness_score: Mapped[float] = mapped_column(Float, nullable=False)
    recommended_structure: Mapped[str] = mapped_column(String(40), nullable=False)
    partners_detail: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
