"""
Business Strategy Organ Services — 13 Techniques with Real Business Logic
BIO-ERP v5.3.0 — business_strategy_organ

All engines are stateless (static methods only). Each analyze() returns:
    {"result": {...}, "interpretation": {...}}
"""

from typing import ClassVar


# =============================================================================
# 1. PORTER'S FIVE FORCES
# =============================================================================


class FiveForcesEngine:
    """Industry competitive-force intensity → structural attractiveness."""

    FORCE_KEYS: ClassVar[dict] = {
        "rivalry_intensity": "Rivalry Among Existing Competitors",
        "supplier_power": "Bargaining Power of Suppliers",
        "buyer_power": "Bargaining Power of Buyers",
        "threat_of_new_entrants": "Threat of New Entrants",
        "threat_of_substitutes": "Threat of Substitutes",
    }

    COUNTER_TACTICS: ClassVar[dict] = {
        "rivalry_intensity": (
            "Shift the basis of competition away from price — differentiate, "
            "raise switching costs, and segment to escape head-to-head rivalry."
        ),
        "supplier_power": (
            "Dual-source critical inputs, pursue backward integration, or lock "
            "long-term contracts to neutralize supplier leverage."
        ),
        "buyer_power": (
            "Segment buyers and differentiate the offering; build lock-in via "
            "service ecosystems and switching costs to dilute buyer leverage."
        ),
        "threat_of_new_entrants": (
            "Raise entry barriers — scale economies, capital requirements, "
            "exclusive channel access, and regulatory positioning."
        ),
        "threat_of_substitutes": (
            "Reposition the price-performance curve versus substitutes; bundle "
            "offerings and innovate features substitutes cannot match."
        ),
    }

    @staticmethod
    def _severity(score: float) -> str:
        if score >= 8.0:
            return "CRITICAL"
        if score >= 6.5:
            return "HIGH"
        if score >= 4.0:
            return "MODERATE"
        return "LOW"

    @staticmethod
    def analyze(forces: dict, industry: str | None = None) -> dict:
        rows = []
        for key, label in FiveForcesEngine.FORCE_KEYS.items():
            f = forces[key]
            rows.append(
                {
                    "force": key,
                    "label": label,
                    "score": f["score"],
                    "severity": FiveForcesEngine._severity(f["score"]),
                    "factors": f.get("factors", []),
                }
            )

        avg_intensity = round(sum(r["score"] for r in rows) / len(rows), 2)
        attractiveness = round(10.0 - avg_intensity, 2)
        rating = "HIGH" if attractiveness >= 6 else (
            "MEDIUM" if attractiveness >= 4 else "LOW"
        )
        strongest = max(rows, key=lambda r: r["score"])
        weakest = min(rows, key=lambda r: r["score"])
        profit_pool_pressure_pct = round(avg_intensity * 10, 1)

        critical_forces = [r for r in rows if r["severity"] == "CRITICAL"]

        result = {
            "industry": industry,
            "forces": [
                {k: v for k, v in r.items()} for r in rows
            ],
            "average_intensity": avg_intensity,
            "industry_attractiveness": attractiveness,
            "attractiveness_rating": rating,
            "strongest_force": strongest["force"],
            "weakest_force": weakest["force"],
            "profit_pool_pressure_pct": profit_pool_pressure_pct,
            "critical_forces": [r["force"] for r in critical_forces],
        }
        interpretation = {
            "summary": (
                f"Average force intensity {avg_intensity}/10 yields industry "
                f"attractiveness {attractiveness}/10 ({rating}). Dominant force: "
                f"'{strongest['label']}' ({strongest['score']}); least threatening: "
                f"'{weakest['label']}' ({weakest['score']}). Estimated pressure on "
                f"industry profit pool: ~{profit_pool_pressure_pct}%."
            ),
            "key_findings": [
                *(
                    f"'{r['label']}' is CRITICAL ({r['score']}) — structural threat "
                    f"requiring strategic countermeasures."
                    for r in critical_forces
                ),
                f"Weakest force '{weakest['label']}' ({weakest['score']}) is the "
                f"safest flank — exploit it for margin capture.",
            ],
            "recommendations": [
                FiveForcesEngine.COUNTER_TACTICS[strongest["force"]],
                *(
                    FiveForcesEngine.COUNTER_TACTICS[r["force"]]
                    for r in critical_forces
                    if r["force"] != strongest["force"]
                ),
            ][:3],
        }
        return {"result": result, "interpretation": interpretation}


# =============================================================================
# 2. COMPETITIVE POSITIONING
# =============================================================================


class CompetitivePositioningEngine:
    """Price / quality / feature map with proximity and white-space analysis."""

    WEIGHT_QUALITY: ClassVar[float] = 0.5
    WEIGHT_FEATURES: ClassVar[float] = 0.5

    @staticmethod
    def delivered_value(point: dict) -> float:
        return round(
            point["quality_score"] * CompetitivePositioningEngine.WEIGHT_QUALITY
            + point["feature_completeness"]
            * CompetitivePositioningEngine.WEIGHT_FEATURES,
            2,
        )

    @staticmethod
    def quadrant(price_level: float, value: float) -> str:
        hi_price = price_level >= 5.5
        hi_value = value >= 5.5
        if hi_price and hi_value:
            return "PREMIUM_VALUE_LEADER"
        if hi_price:
            return "OVERPRICED_AT_RISK"
        if hi_value:
            return "VALUE_DISRUPTOR"
        return "ECONOMY_BASE"

    @staticmethod
    def distance(a: dict, b: dict) -> float:
        return round(
            (
                (a["price_level"] - b["price_level"]) ** 2
                + (a["quality_score"] - b["quality_score"]) ** 2
                + (a["feature_completeness"] - b["feature_completeness"]) ** 2
            )
            ** 0.5,
            3,
        )

    @staticmethod
    def analyze(your_position: dict, competitors: list) -> dict:
        your_value = CompetitivePositioningEngine.delivered_value(your_position)
        your_vfm = round(your_value / your_position["price_level"], 3)
        your_quadrant = CompetitivePositioningEngine.quadrant(
            your_position["price_level"], your_value
        )

        comp_rows = []
        for c in competitors:
            value = CompetitivePositioningEngine.delivered_value(c)
            comp_rows.append(
                {
                    "name": c["name"],
                    "price_level": c["price_level"],
                    "quality_score": c["quality_score"],
                    "feature_completeness": c["feature_completeness"],
                    "delivered_value": value,
                    "value_for_money": round(value / c["price_level"], 3),
                    "quadrant": CompetitivePositioningEngine.quadrant(
                        c["price_level"], value
                    ),
                    "distance_from_you": CompetitivePositioningEngine.distance(
                        your_position, c
                    ),
                }
            )

        nearest = min(comp_rows, key=lambda r: r["distance_from_you"])
        best_value_comp = max(comp_rows, key=lambda r: r["delivered_value"])
        cheapest = min(comp_rows, key=lambda r: r["price_level"])

        quadrant_counts = {}
        for r in comp_rows:
            quadrant_counts.setdefault(r["quadrant"], []).append(r["name"])

        value_gap_vs_best = round(your_value - best_value_comp["delivered_value"], 2)
        price_gap_vs_cheapest = round(
            your_position["price_level"] - cheapest["price_level"], 2
        )

        threats = [
            r["name"]
            for r in comp_rows
            if r["delivered_value"] > your_value
            and r["price_level"] <= your_position["price_level"]
        ]

        result = {
            "your_position": {
                **your_position,
                "delivered_value": your_value,
                "value_for_money": your_vfm,
                "quadrant": your_quadrant,
            },
            "competitors": comp_rows,
            "nearest_competitor": nearest["name"],
            "nearest_distance": nearest["distance_from_you"],
            "market_map": {
                "quadrant_occupancy": {
                    k: len(v) for k, v in quadrant_counts.items()
                },
                "competitors_by_quadrant": quadrant_counts,
                "your_quadrant_crowding": len(
                    quadrant_counts.get(your_quadrant, [])
                ),
            },
            "relative_standing": {
                "value_gap_vs_best_competitor": value_gap_vs_best,
                "price_premium_vs_cheapest": price_gap_vs_cheapest,
                "undercutting_threats": threats,
            },
        }
        interpretation = {
            "summary": (
                f"You occupy the {your_quadrant} quadrant (value {your_value}, "
                f"value-for-money {your_vfm}). Nearest rival '{nearest['name']}' sits "
                f"{nearest['distance_from_you']} units away; best-value competitor is "
                f"'{best_value_comp['name']}' ({best_value_comp['delivered_value']})."
            ),
            "key_findings": [
                *(
                    f"'{n}' delivers more value at a lower-or-equal price — direct "
                    f"undercutting threat."
                    for n in threats[:3]
                ),
                *(
                    f"Your quadrant is crowded ({len(quadrant_counts.get(your_quadrant, []))} "
                    f"rivals) — differentiation pressure is high."
                    if len(quadrant_counts.get(your_quadrant, [])) >= 2
                    else []
                ),
                *(
                    f"OVERPRICED_AT_RISK position: value delivered lags price — "
                    f"correct quickly before share erosion compounds."
                    if your_quadrant == "OVERPRICED_AT_RISK"
                    else []
                ),
            ],
            "recommendations": [
                *(
                    [
                        "Close the value gap: lift quality/features toward the best-value "
                        "benchmark or reposition price downward.",
                    ]
                    if value_gap_vs_best < 0
                    else [
                        "Leverage value leadership: monetize via selective premium or "
                        "share gains at parity pricing.",
                    ]
                ),
                *(
                    [
                        f"Monitor '{nearest['name']}' closely — closest strategic-group "
                        f"neighbor and first mover to react.",
                    ]
                ),
            ],
        }
        return {"result": result, "interpretation": interpretation}


# =============================================================================
# 3. DIFFERENTIATION STRATEGY
# =============================================================================


class DifferentiationEngine:
    """Unique-value-proposition scoring across claimed differentiators."""

    WEIGHTS: ClassVar[dict] = {
        "customer_value": 0.40,
        "uniqueness": 0.30,
        "sustainability": 0.30,
    }

    @staticmethod
    def strength(d: dict) -> float:
        w = DifferentiationEngine.WEIGHTS
        return round(
            d["customer_value"] * w["customer_value"]
            + d["uniqueness_score"] * w["uniqueness"]
            + d["sustainability"] * w["sustainability"],
            2,
        )

    @staticmethod
    def rating(score: float) -> str:
        if score >= 7.5:
            return "VERY_STRONG"
        if score >= 6.0:
            return "STRONG"
        if score >= 4.5:
            return "MODERATE"
        return "WEAK"

    @staticmethod
    def analyze(differentiators: list) -> dict:
        costs = sorted(d["cost_to_maintain"] for d in differentiators)
        median_cost = costs[len(costs) // 2]

        rows = []
        for d in differentiators:
            s = DifferentiationEngine.strength(d)
            efficiency = (
                round(d["customer_value"] / d["cost_to_maintain"], 3)
                if d["cost_to_maintain"] > 0
                else None
            )
            flags = []
            if s < 5.0 and d["cost_to_maintain"] >= median_cost:
                flags.append("COSTLY_WEAK_DIFFERENTIATOR")
            if d["sustainability"] < 4.0:
                flags.append("EASILY_IMITATED")
            if d["customer_value"] < 5.0:
                flags.append("LOW_BUYER_VALUE")
            rows.append(
                {
                    "name": d["name"],
                    "uniqueness_score": d["uniqueness_score"],
                    "customer_value": d["customer_value"],
                    "sustainability": d["sustainability"],
                    "cost_to_maintain": d["cost_to_maintain"],
                    "strength": s,
                    "value_per_cost": efficiency,
                    "flags": flags,
                }
            )

        overall = round(sum(r["strength"] for r in rows) / len(rows), 2)
        top = max(rows, key=lambda r: r["strength"])
        total_cost = round(sum(d["cost_to_maintain"] for d in differentiators), 4)
        premium_headroom_pct = round(max(0.0, overall - 5.0) * 3.0, 1)

        result = {
            "differentiators": rows,
            "differentiation_strength": overall,
            "strength_rating": DifferentiationEngine.rating(overall),
            "top_differentiator": top["name"],
            "total_maintenance_cost": total_cost,
            "premium_pricing_headroom_pct": premium_headroom_pct,
            "flagged": {
                r["name"]: r["flags"] for r in rows if r["flags"]
            },
        }
        interpretation = {
            "summary": (
                f"Portfolio differentiation strength {overall}/10 "
                f"({DifferentiationEngine.rating(overall)}) across {len(rows)} "
                f"differentiator(s). Strongest: '{top['name']}' ({top['strength']}). "
                f"Estimated premium-pricing headroom ≈ {premium_headroom_pct}%."
            ),
            "key_findings": [
                *(
                    f"'{name}' flagged: {', '.join(flags)}."
                    for name, flags in result["flagged"].items()
                ),
                *(
                    f"'{r['name']}' combines high buyer value with imitation barriers "
                    f"— anchor the value proposition on it."
                    for r in rows
                    if r["strength"] >= 7 and not r["flags"]
                ),
            ][:5],
            "recommendations": [
                *(
                    f"Divest or rebuild '{name}' — it consumes budget without moving "
                    f"buyer choice."
                    for name, flags in result["flagged"].items()
                    if "COSTLY_WEAK_DIFFERENTIATOR" in flags
                ),
                *(
                    f"Deepen imitation barriers for '{r['name']}' (patents, complexity, "
                    f"path dependency) before rivals close the gap."
                    for r in rows
                    if "EASILY_IMITATED" in r["flags"]
                ),
            ][:4]
            or [
                "Maintain and communicate the current differentiators consistently "
                "across all buyer touchpoints.",
            ],
        }
        return {"result": result, "interpretation": interpretation}


# =============================================================================
# 4. COST LEADERSHIP STRATEGY
# =============================================================================


class CostLeadershipEngine:
    """Cost-advantage assessment vs best-in-class benchmarks and MES scale."""

    @staticmethod
    def position(index: float) -> str:
        if index <= 90:
            return "COST_LEADER"
        if index <= 100:
            return "COST_COMPETITIVE"
        if index <= 110:
            return "NEAR_PARITY"
        return "COST_DISADVANTAGED"

    @staticmethod
    def analyze(cost_drivers: list, scale_factors: list) -> dict:
        total_current = round(sum(d["current_cost"] for d in cost_drivers), 4)
        total_best = round(sum(d["best_in_class_cost"] for d in cost_drivers), 4)
        cost_index = round(total_current / total_best * 100, 2) if total_best else 0.0
        cost_gap = round(total_current - total_best, 4)

        driver_rows = []
        for d in cost_drivers:
            gap = max(0.0, d["current_cost"] - d["best_in_class_cost"])
            savings = round(gap * d["improvement_potential"] / 100, 4)
            driver_rows.append(
                {
                    "name": d["name"],
                    "current_cost": d["current_cost"],
                    "best_in_class_cost": d["best_in_class_cost"],
                    "gap": round(gap, 4),
                    "improvement_potential_pct": d["improvement_potential"],
                    "achievable_savings": savings,
                    "cost_share_pct": round(
                        d["current_cost"] / total_current * 100, 2
                    )
                    if total_current
                    else 0.0,
                }
            )

        achievable_savings = round(sum(r["achievable_savings"] for r in driver_rows), 4)

        scale_rows = []
        for s in scale_factors:
            ratio = round(s["current_scale"] / s["minimum_efficient_scale"], 3)
            scale_rows.append(
                {
                    "name": s["name"],
                    "current_scale": s["current_scale"],
                    "minimum_efficient_scale": s["minimum_efficient_scale"],
                    "mes_ratio": ratio,
                    "scale_score": round(min(10.0, ratio * 5.0), 2),
                    "flag": "SUB_SCALE" if ratio < 1 else "AT_OR_ABOVE_MES",
                }
            )
        scale_score = (
            round(sum(r["scale_score"] for r in scale_rows) / len(scale_rows), 2)
            if scale_rows
            else None
        )

        roadmap = sorted(driver_rows, key=lambda r: -r["achievable_savings"])
        cumulative = 0.0
        for step in roadmap:
            cumulative += step["achievable_savings"]
            step["cumulative_savings"] = round(cumulative, 4)

        post_index = (
            round((total_current - achievable_savings) / total_best * 100, 2)
            if total_best
            else 0.0
        )

        result = {
            "cost_drivers": driver_rows,
            "scale_factors": scale_rows,
            "totals": {
                "total_current_cost": total_current,
                "total_best_in_class_cost": total_best,
                "cost_gap_absolute": cost_gap,
                "achievable_savings": achievable_savings,
            },
            "cost_index": cost_index,
            "post_improvement_cost_index": post_index,
            "cost_position": CostLeadershipEngine.position(cost_index),
            "scale_score": scale_score,
            "sub_scale_factors": [r["name"] for r in scale_rows if r["flag"] == "SUB_SCALE"],
            "roadmap": [
                {
                    "step": i + 1,
                    "driver": r["name"],
                    "savings": r["achievable_savings"],
                    "cumulative_savings": r["cumulative_savings"],
                }
                for i, r in enumerate(roadmap)
            ],
        }
        interpretation = {
            "summary": (
                f"Cost index {cost_index} (best-in-class = 100) → "
                f"{CostLeadershipEngine.position(cost_index)}. Closing "
                f"{round(achievable_savings, 2)} of the {round(cost_gap, 2)} gap would "
                f"move the index to {post_index}."
                + (
                    f" Scale score {scale_score}/10 with sub-scale: "
                    f"{', '.join(result['sub_scale_factors'])}."
                    if result["sub_scale_factors"]
                    else ""
                )
            ),
            "key_findings": [
                *(
                    f"'{roadmap[0]['name']}' offers the largest closable saving "
                    f"({roadmap[0]['achievable_savings']}) — start the program there."
                    if roadmap and roadmap[0]["achievable_savings"] > 0
                    else []
                ),
                *(
                    f"'{name}' operates below minimum efficient scale — volume, "
                    f"consolidation or exit decision required."
                    for name in result["sub_scale_factors"]
                ),
            ],
            "recommendations": [
                *(
                    f"Step {i + 1}: attack '{r['driver']}' for {r['savings']} savings."
                    for i, r in enumerate(roadmap[:3])
                ),
                *(
                    [
                        "Cost position is already leading — defend via continuous "
                        "improvement rather than step-change programs.",
                    ]
                    if cost_index <= 90
                    else []
                ),
            ]
            or ["Benchmark costs annually against best-in-class operators."],
        }
        return {"result": result, "interpretation": interpretation}


# =============================================================================
# 5. FOCUS STRATEGY
# =============================================================================


class FocusStrategyEngine:
    """Niche-market attractiveness scoring for focus/niche strategy."""

    WEIGHTS: ClassVar[dict] = {
        "size": 0.25,
        "growth": 0.25,
        "fit": 0.30,
        "low_competition": 0.20,
    }

    @staticmethod
    def growth_score(growth_rate_pct: float) -> float:
        return round(min(10.0, max(0.0, 5.0 + growth_rate_pct / 20.0)), 2)

    @staticmethod
    def attractiveness(seg: dict, max_size: float) -> dict:
        w = FocusStrategyEngine.WEIGHTS
        size_norm = seg["size"] / max_size * 10
        growth = FocusStrategyEngine.growth_score(seg["growth_rate_pct"])
        low_comp = 11.0 - seg["competition_level"]
        score = round(
            size_norm * w["size"]
            + growth * w["growth"]
            + seg["your_fit_score"] * w["fit"]
            + low_comp * w["low_competition"],
            2,
        )
        return {
            "name": seg["name"],
            "size": seg["size"],
            "growth_rate_pct": seg["growth_rate_pct"],
            "competition_level": seg["competition_level"],
            "your_fit_score": seg["your_fit_score"],
            "component_scores": {
                "size_normalized": round(size_norm, 2),
                "growth": growth,
                "fit": seg["your_fit_score"],
                "low_competition": round(low_comp, 2),
            },
            "attractiveness": score,
            "viable": score >= 5.5,
        }

    @staticmethod
    def analyze(niche_segments: list) -> dict:
        max_size = max(s["size"] for s in niche_segments)
        rows = [
            FocusStrategyEngine.attractiveness(s, max_size) for s in niche_segments
        ]
        rows.sort(key=lambda r: -r["attractiveness"])

        top = rows[0]
        viable = [r for r in rows if r["viable"]]
        avg_attr = round(sum(r["attractiveness"] for r in rows) / len(rows), 2)

        if top["attractiveness"] >= 7 and len(viable) >= 2:
            recommendation = "MULTI_NICHE_PORTFOLIO"
        elif top["attractiveness"] >= 7:
            recommendation = "SINGLE_NICHE_FOCUS"
        elif top["attractiveness"] >= 5:
            recommendation = "SELECTIVE_NICHE_ENTRY"
        else:
            recommendation = "NICHE_UNATTRACTIVE_REASSESS"

        defensibility = round(
            top["your_fit_score"] * (11.0 - top["competition_level"]) / 10.0, 2
        )

        result = {
            "segments": rows,
            "recommended_niche": top["name"],
            "top_attractiveness": top["attractiveness"],
            "avg_attractiveness": avg_attr,
            "viable_segments": [r["name"] for r in viable],
            "focus_recommendation": recommendation,
            "defensibility_score": defensibility,
        }
        interpretation = {
            "summary": (
                f"'{top['name']}' ranks highest ({top['attractiveness']}/10) of "
                f"{len(rows)} niche(s); {len(viable)} clear the viability bar (5.5). "
                f"Recommended posture: {recommendation}. Niche defensibility "
                f"{defensibility}/10."
            ),
            "key_findings": [
                *(
                    f"'{r['name']}' is viable — attractiveness {r['attractiveness']} "
                    f"(fit {r['your_fit_score']}, competition {r['competition_level']})."
                    for r in viable[:3]
                ),
                *(
                    f"'{r['name']}' fails mainly on fit ({r['your_fit_score']}) — "
                    f"capability build or partner before entering."
                    for r in rows
                    if not r["viable"] and r["component_scores"]["fit"] < 5
                ),
            ][:4],
            "recommendations": [
                *(
                    [
                        f"Concentrate resources on '{top['name']}'; dominate before "
                        f"expanding to adjacent niches."
                    ]
                    if recommendation == "SINGLE_NICHE_FOCUS"
                    else []
                ),
                *(
                    [
                        f"Sequence entry: '{viable[0]['name']}' first, then "
                        f"'{viable[1]['name']}' once position is secured."
                    ]
                    if recommendation == "MULTI_NICHE_PORTFOLIO" and len(viable) >= 2
                    else []
                ),
                *(
                    [
                        "No niche clears the bar — revisit segmentation criteria or "
                        "the capability base before committing."
                    ]
                    if recommendation == "NICHE_UNATTRACTIVE_REASSESS"
                    else []
                ),
                "Deepen niche defensibility via specialization, relationships and "
                "switching costs — focus strategies fail when niches become "
                "mainstream targets.",
            ],
        }
        return {"result": result, "interpretation": interpretation}


# =============================================================================
# 6. CUSTOMER VALUE PROPOSITION
# =============================================================================


class ValuePropositionEngine:
    """Importance-weighted value delivery vs competitor performance."""

    ADVANTAGE_GAP: ClassVar[float] = 1.0

    @staticmethod
    def classify(gap: float) -> str:
        if gap >= ValuePropositionEngine.ADVANTAGE_GAP:
            return "ADVANTAGE"
        if gap <= -ValuePropositionEngine.ADVANTAGE_GAP:
            return "DISADVANTAGE"
        return "PARITY"

    @staticmethod
    def analyze(customer_needs: list) -> dict:
        total_importance = sum(n["importance"] for n in customer_needs)
        rows = []
        for n in customer_needs:
            gap = round(n["your_performance"] - n["competitor_performance"], 2)
            rows.append(
                {
                    "need": n["name"],
                    "importance": n["importance"],
                    "your_performance": n["your_performance"],
                    "competitor_performance": n["competitor_performance"],
                    "gap": gap,
                    "classification": ValuePropositionEngine.classify(gap),
                    "weighted_gap": round(
                        gap * n["importance"] / total_importance, 3
                    )
                    if total_importance
                    else 0.0,
                }
            )

        weighted_yours = round(
            sum(n["your_performance"] * n["importance"] for n in customer_needs)
            / total_importance,
            2,
        )
        weighted_competitors = round(
            sum(n["competitor_performance"] * n["importance"] for n in customer_needs)
            / total_importance,
            2,
        )
        overall_gap = round(weighted_yours - weighted_competitors, 2)
        relative_advantage = (
            round(weighted_yours / weighted_competitors * 100, 1)
            if weighted_competitors
            else 0.0
        )

        advantages = [r for r in rows if r["classification"] == "ADVANTAGE"]
        disadvantages = [r for r in rows if r["classification"] == "DISADVANTAGE"]
        parities = [r for r in rows if r["classification"] == "PARITY"]

        critical_fixes = sorted(
            (r for r in disadvantages if r["importance"] >= 7),
            key=lambda r: -(r["importance"] * abs(r["gap"])),
        )
        protect_amplify = sorted(
            (r for r in advantages if r["importance"] >= 7),
            key=lambda r: -(r["importance"] * r["gap"]),
        )

        result = {
            "needs": rows,
            "summary_metrics": {
                "need_count": len(rows),
                "avg_your_performance": round(
                    sum(n["your_performance"] for n in customer_needs) / len(rows), 2
                ),
                "avg_competitor_performance": round(
                    sum(n["competitor_performance"] for n in customer_needs)
                    / len(rows),
                    2,
                ),
                "weighted_your_performance": weighted_yours,
                "weighted_competitor_performance": weighted_competitors,
                "overall_value_gap": overall_gap,
                "relative_advantage_index": relative_advantage,
            },
            "advantages": [r["need"] for r in advantages],
            "disadvantages": [r["need"] for r in disadvantages],
            "parities": [r["need"] for r in parities],
            "critical_fixes": [r["need"] for r in critical_fixes],
            "protect_and_amplify": [r["need"] for r in protect_amplify],
        }
        interpretation = {
            "summary": (
                f"On importance-weighted delivery you score {weighted_yours} vs "
                f"competitors' {weighted_competitors} — overall value gap "
                f"{overall_gap:+.2f} (relative advantage index {relative_advantage}). "
                f"{len(advantages)} advantage(s), {len(parities)} parity, "
                f"{len(disadvantages)} disadvantage(s)."
            ),
            "key_findings": [
                *(
                    f"HIGH-IMPORTANCE disadvantage on '{r['need']}' "
                    f"(importance {r['importance']}, gap {r['gap']}) — leaks the most "
                    f"value-weighted equity."
                    for r in critical_fixes[:3]
                ),
                *(
                    f"'{r['need']}' is a high-importance advantage — make it the "
                    f"headline of the value proposition."
                    for r in protect_amplify[:2]
                ),
            ]
            or ["Performance is at parity across all needs — no sharp edge yet."],
            "recommendations": [
                *(
                    f"Fix '{r['need']}' first — largest importance-weighted deficit."
                    for r in critical_fixes[:1]
                ),
                *(
                    f"Amplify '{r['need']}' in messaging, pricing and sales enablement."
                    for r in protect_amplify[:2]
                ),
                *(
                    [
                        "Retire or de-emphasize claims on parity attributes — they "
                        "consume message bandwidth without winning choice.",
                    ]
                    if parities and not disadvantages
                    else []
                ),
            ]
            or ["Hold current proposition; re-test after competitor moves."],
        }
        return {"result": result, "interpretation": interpretation}


# =============================================================================
# 7. BRAND STRATEGY (Aaker Brand Equity Model)
# =============================================================================


class BrandStrategyEngine:
    """Aaker four-dimension brand equity assessment."""

    WEIGHTS: ClassVar[dict] = {
        "awareness": 0.20,
        "associations": 0.25,
        "perceived_quality": 0.35,
        "loyalty": 0.20,
    }

    DIMENSION_ACTIONS: ClassVar[dict] = {
        "awareness": (
            "Invest in reach-building: distinctive brand assets, PR moments and "
            "consistent presence in category buying occasions."
        ),
        "associations": (
            "Sharpen positioning — codify brand codes and align every touchpoint "
            "to 2-3 ownable associations."
        ),
        "perceived_quality": (
            "Close product/service quality gaps; publicize proof points, "
            "certifications and guarantees to reset quality perceptions."
        ),
        "loyalty": (
            "Build retention economics: loyalty program, community, subscription "
            "or repeat-purchase mechanics with measurable churn targets."
        ),
    }

    @staticmethod
    def rating(score: float) -> str:
        if score >= 8.5:
            return "ICONIC_BRAND"
        if score >= 6.5:
            return "ESTABLISHED_BRAND"
        if score >= 4.5:
            return "EMERGING_BRAND"
        return "BRAND_CHALLENGE"

    @staticmethod
    def analyze(brand_dimensions: dict, brand_name: str, market_context: str | None = None) -> dict:
        w = BrandStrategyEngine.WEIGHTS
        equity = round(
            sum(brand_dimensions[k] * wt for k, wt in w.items()), 2
        )
        strongest = max(brand_dimensions, key=brand_dimensions.get)
        weakest = min(brand_dimensions, key=brand_dimensions.get)
        spread = round(
            brand_dimensions[strongest] - brand_dimensions[weakest], 2
        )
        balance = (
            "BALANCED" if spread <= 1.5 else (
                "MODERATELY_BALANCED" if spread <= 3.0 else "LOPSIDED"
            )
        )
        pricing_headroom_pct = round(max(0.0, equity - 5.0) * 2.0, 1)

        result = {
            "brand_name": brand_name,
            "dimension_scores": dict(brand_dimensions),
            "weights": dict(w),
            "brand_equity_score": equity,
            "equity_rating": BrandStrategyEngine.rating(equity),
            "strongest_dimension": strongest,
            "weakest_dimension": weakest,
            "balance": {"spread": spread, "status": balance},
            "pricing_headroom_pct": pricing_headroom_pct,
            "market_context": market_context,
        }
        interpretation = {
            "summary": (
                f"'{brand_name}' scores {equity}/10 brand equity "
                f"({BrandStrategyEngine.rating(equity)}). Strongest pillar: "
                f"'{strongest}' ({brand_dimensions[strongest]}); weakest: "
                f"'{weakest}' ({brand_dimensions[weakest]}). Dimensions are "
                f"{balance.lower()} (spread {spread})."
            ),
            "key_findings": [
                f"Loyalty ({brand_dimensions['loyalty']}) is the most defensible "
                f"pillar — "
                + (
                    "it is solid; protect it with retention investment."
                    if brand_dimensions["loyalty"] >= 6.5
                    else "it is underdeveloped; equity remains rented, not owned."
                ),
                f"Perceived quality carries the heaviest weight "
                f"({w['perceived_quality']}) — currently "
                f"{brand_dimensions['perceived_quality']}.",
                *(
                    [
                        f"Pricing headroom ≈ {pricing_headroom_pct}% above category "
                        f"average before elasticity risk rises sharply.",
                    ]
                ),
            ],
            "recommendations": [
                BrandStrategyEngine.DIMENSION_ACTIONS[weakest],
                *(
                    [BrandStrategyEngine.DIMENSION_ACTIONS[strongest]]
                    if brand_dimensions[strongest] < 8
                    else [
                        f"Milk and extend '{strongest}' strength into adjacent "
                        f"categories via brand extensions.",
                    ]
                ),
            ],
        }
        return {"result": result, "interpretation": interpretation}


# =============================================================================
# 8. INNOVATION STRATEGY
# =============================================================================


class InnovationStrategyEngine:
    """Innovation portfolio mix, risk-adjusted returns and balance analysis."""

    BENCHMARK_MIX: ClassVar[dict] = {
        "incremental": 70.0,
        "radical": 20.0,
        "disruptive": 10.0,
    }

    @staticmethod
    def risk_discount(risk_level: float) -> float:
        return (11.0 - risk_level) / 10.0

    @staticmethod
    def normalize_type(raw) -> str:
        return str(getattr(raw, "value", raw)).lower()

    @staticmethod
    def analyze(innovation_projects: list) -> dict:
        total_resource = sum(p["resource_requirement"] for p in innovation_projects)

        mix = {k: 0.0 for k in InnovationStrategyEngine.BENCHMARK_MIX}
        weighted_roi = 0.0
        weighted_risk = 0.0
        risk_adj_numerator = 0.0

        rows = []
        for p in innovation_projects:
            ptype = InnovationStrategyEngine.normalize_type(p["type"])
            share = p["resource_requirement"] / total_resource * 100
            if ptype in mix:
                mix[ptype] += share
            discount = InnovationStrategyEngine.risk_discount(p["risk_level"])
            adj_roi = p["expected_roi_pct"] * discount
            risk_adj_numerator += adj_roi * p["resource_requirement"]
            weighted_roi += p["expected_roi_pct"] * p["resource_requirement"]
            weighted_risk += p["risk_level"] * p["resource_requirement"]

            flags = []
            if p["time_to_market_months"] > 24:
                flags.append("LONG_CYCLE")
            if p["risk_level"] >= 8:
                flags.append("HIGH_RISK_BET")
            if adj_roi <= 0:
                flags.append("NEGATIVE_RISK_ADJUSTED_RETURN")

            rows.append(
                {
                    "name": p["name"],
                    "type": ptype,
                    "expected_roi_pct": p["expected_roi_pct"],
                    "risk_discounted_roi_pct": round(adj_roi, 2),
                    "time_to_market_months": p["time_to_market_months"],
                    "resource_share_pct": round(share, 2),
                    "risk_level": p["risk_level"],
                    "flags": flags,
                }
            )

        weighted_avg_roi = round(weighted_roi / total_resource, 2)
        risk_adjusted_roi = round(risk_adj_numerator / total_resource, 2)
        portfolio_risk = round(weighted_risk / total_resource, 2)

        deviation = sum(
            abs(mix[k] - InnovationStrategyEngine.BENCHMARK_MIX[k])
            for k in mix
        )
        if deviation <= 30:
            balance_rating = "BALANCED"
        elif deviation <= 60:
            balance_rating = "MODERATELY_BALANCED"
        else:
            balance_rating = "IMBALANCED"

        ranking = sorted(rows, key=lambda r: -r["risk_discounted_roi_pct"])

        result = {
            "projects": rows,
            "portfolio_mix_pct": {k: round(v, 2) for k, v in mix.items()},
            "benchmark_mix_pct": dict(InnovationStrategyEngine.BENCHMARK_MIX),
            "mix_deviation_from_benchmark": round(deviation, 2),
            "balance_rating": balance_rating,
            "weighted_avg_roi_pct": weighted_avg_roi,
            "risk_adjusted_roi_pct": risk_adjusted_roi,
            "portfolio_risk_score": portfolio_risk,
            "priority_ranking": [r["name"] for r in ranking],
            "flagged_projects": {
                r["name"]: r["flags"] for r in rows if r["flags"]
            },
        }
        interpretation = {
            "summary": (
                f"{len(rows)} project(s), {total_resource:.0f} resource units. Mix: "
                f"{round(mix['incremental'], 1)}% incremental / "
                f"{round(mix['radical'], 1)}% radical / "
                f"{round(mix['disruptive'], 1)}% disruptive vs 70/20/10 benchmark "
                f"({balance_rating.lower()}). Resource-weighted ROI {weighted_avg_roi}% "
                f"falls to {risk_adjusted_roi}% after risk discounting "
                f"(portfolio risk {portfolio_risk}/10)."
            ),
            "key_findings": [
                *(
                    [
                        f"Top risk-adjusted bet: '{ranking[0]['name']}' "
                        f"({ranking[0]['risk_discounted_roi_pct']}% adjusted ROI).",
                    ]
                    if ranking
                    else []
                ),
                *(
                    f"'{name}' flagged: {', '.join(flags)}."
                    for name, flags in list(result["flagged_projects"].items())[:3]
                ),
                *(
                    [
                        f"Mix skews {'incremental' if mix['incremental'] > 80 else 'speculative'} "
                        f"— rebalance toward the 70/20/10 heuristic.",
                    ]
                    if balance_rating == "IMBALANCED"
                    else []
                ),
            ],
            "recommendations": [
                *(
                    f"Fund '{r['name']}' at top priority — best risk-adjusted return "
                    f"in the portfolio."
                    for r in ranking[:1]
                ),
                *(
                    f"Stage-gate '{name}': define kill criteria before further "
                    f"commitment."
                    for name, flags in result["flagged_projects"].items()
                    if "NEGATIVE_RISK_ADJUSTED_RETURN" in flags
                ),
                *(
                    [
                        "Protect a dedicated disruptive-innovation lane insulated from "
                        "incremental funding cycles.",
                    ]
                    if mix["disruptive"] < 5
                    else []
                ),
            ]
            or ["Review portfolio balance and stage-gates quarterly."],
        }
        return {"result": result, "interpretation": interpretation}


# =============================================================================
# 9. COMPETITIVE RESPONSE (Game Theory)
# =============================================================================


class CompetitiveResponseEngine:
    """Expected-threat exposure and net-value-optimal response selection."""

    @staticmethod
    def equilibrium(strength: float, best_effectiveness: float, best_net: float) -> str:
        if strength >= 7.0:
            return "DETERRENT_EQUILIBRIUM"
        if best_net > 0 and best_effectiveness >= 0.6:
            return "STABLE_MATCHED_RESPONSE"
        if best_net <= 0:
            return "ACCOMMODATION_REGIME"
        return "CONTESTED_DYNAMIC"

    @staticmethod
    def analyze(
        position_strength: float,
        competitor_actions: list,
        your_responses: list,
    ) -> dict:
        gross_exposure = round(
            sum(a["probability"] * a["expected_impact"] for a in competitor_actions),
            4,
        )
        vulnerability_factor = round((11.0 - position_strength) / 10.0, 3)
        threat_exposure = round(gross_exposure * vulnerability_factor, 4)

        action_rows = [
            {
                "action": a["name"],
                "probability": a["probability"],
                "expected_impact": a["expected_impact"],
                "expected_damage": round(a["probability"] * a["expected_impact"], 4),
            }
            for a in competitor_actions
        ]
        action_rows.sort(key=lambda r: -r["expected_damage"])

        response_rows = []
        for r in your_responses:
            neutralized = round(r["effectiveness"] * gross_exposure, 4)
            net = round(neutralized - r["cost"], 4)
            response_rows.append(
                {
                    "response": r["name"],
                    "cost": r["cost"],
                    "effectiveness": r["effectiveness"],
                    "impact_neutralized": neutralized,
                    "net_value": net,
                    "efficiency_ratio": round(neutralized / r["cost"], 4)
                    if r["cost"] > 0
                    else None,
                }
            )

        optimal = max(response_rows, key=lambda r: r["net_value"])
        residual = round(threat_exposure * (1 - optimal["effectiveness"]), 4)
        equilibrium_type = CompetitiveResponseEngine.equilibrium(
            position_strength, optimal["effectiveness"], optimal["net_value"]
        )
        deterrence_probability = round(min(0.95, 0.30 + position_strength * 0.06), 2)

        result = {
            "position_strength": position_strength,
            "position_vulnerability_factor": vulnerability_factor,
            "gross_threat_exposure": gross_exposure,
            "threat_exposure": threat_exposure,
            "expected_loss_if_unanswered": threat_exposure,
            "competitor_actions_ranked": action_rows,
            "response_options": response_rows,
            "optimal_response": optimal["response"],
            "optimal_net_value": optimal["net_value"],
            "residual_exposure_after_response": residual,
            "equilibrium_type": equilibrium_type,
            "deterrence_probability": deterrence_probability,
        }
        interpretation = {
            "summary": (
                f"Gross threat exposure {gross_exposure} scales to {threat_exposure} "
                f"after position-strength adjustment (vulnerability factor "
                f"{vulnerability_factor}). Optimal move: '{optimal['response']}' "
                f"(net value {optimal['net_value']}, neutralizes "
                f"{round(optimal['effectiveness'] * 100)}% of impact). Regime: "
                f"{equilibrium_type.replace('_', ' ').title()}."
            ),
            "key_findings": [
                *(
                    f"'{a['action']}' is the gravest threat "
                    f"(expected damage {a['expected_damage']})."
                    for a in action_rows[:1]
                ),
                *(
                    [
                        f"Strong position ({position_strength}/10) plausibly deters "
                        f"attack altogether (~{round(deterrence_probability * 100)}%).",
                    ]
                    if position_strength >= 7
                    else []
                ),
                *(
                    [
                        "No response clears its cost — accommodation (selective "
                        "concession) beats fighting on every option evaluated.",
                    ]
                    if optimal["net_value"] <= 0
                    else []
                ),
            ],
            "recommendations": [
                *(
                    [
                        f"Commit early to '{optimal['response']}' — pre-commitment "
                        f"raises deterrence credibility and lowers realized damage.",
                    ]
                    if optimal["net_value"] > 0
                    else [
                        "Signal selective accommodation while building position "
                        "strength; re-engage when net-value turns positive.",
                    ]
                ),
                *(
                    f"Prepare contingency playbook for '{a['action']}' with trigger "
                    f"thresholds and pre-authorized budget."
                    for a in action_rows[:2]
                ),
            ],
        }
        return {"result": result, "interpretation": interpretation}


# =============================================================================
# 10. MARKET ENTRY STRATEGY (CAGE)
# =============================================================================


class MarketEntryEngine:
    """Ghemawat CAGE distance framework → entry-mode selection."""

    WEIGHTS: ClassVar[dict] = {
        "cultural_distance": 0.25,
        "administrative_distance": 0.30,
        "geographic_distance": 0.15,
        "economic_distance": 0.30,
    }

    MITIGATIONS: ClassVar[dict] = {
        "cultural_distance": (
            "Localize the offering, hire local leadership and invest in cultural "
            "bridging before scaling."
        ),
        "administrative_distance": (
            "Engage local partners, regulatory counsel and government relations to "
            "navigate legal/political divergence."
        ),
        "geographic_distance": (
            "Use regional hubs, logistics partnerships or digital-first channels to "
            "compress physical distance."
        ),
        "economic_distance": (
            "Adapt price architecture and sourcing to local income levels; stage "
            "investment against proven demand."
        ),
    }

    MODE_RATIONALES: ClassVar[dict] = {
        "fdi": "Low distance and high readiness justify full-control direct investment.",
        "joint_venture": (
            "Moderate distance — share risk and gain local knowledge through a JV."
        ),
        "licensing": (
            "Meaningful distance — license to a local operator to monetize the "
            "offering with limited exposure."
        ),
        "export": (
            "High distance or low readiness — export from the home base while "
            "building market knowledge."
        ),
    }

    @staticmethod
    def distance_rating(distance: float) -> str:
        if distance <= 3.5:
            return "LOW"
        if distance <= 5.5:
            return "MODERATE"
        if distance <= 7.5:
            return "HIGH"
        return "SEVERE"

    @staticmethod
    def recommend_mode(distance: float, readiness: float) -> str:
        if distance <= 4.0 and readiness >= 7.5:
            return "fdi"
        if distance <= 6.0 and readiness >= 6.0:
            return "joint_venture"
        if readiness >= 4.5:
            return "licensing"
        return "export"

    @staticmethod
    def analyze(
        cage_distances: dict,
        capability_score: float,
        resource_availability: float,
        target_market: str,
    ) -> dict:
        w = MarketEntryEngine.WEIGHTS
        overall = round(
            sum(cage_distances[k] * wt for k, wt in w.items()), 2
        )
        raw_readiness = capability_score * 0.55 + resource_availability * 0.45
        readiness = round(
            min(10.0, max(1.0, raw_readiness - (overall - 5.0) * 0.4)), 2
        )
        mode = MarketEntryEngine.recommend_mode(overall, readiness)
        risk_adjusted_entry_score = round(readiness * (10.0 - overall) / 10.0, 2)

        dominant_barrier = max(cage_distances, key=cage_distances.get)
        barrier_rows = [
            {
                "dimension": k,
                "distance": v,
                "weight": w[k],
                "contribution": round(v * w[k], 2),
            }
            for k, v in cage_distances.items()
        ]
        barrier_rows.sort(key=lambda r: -r["contribution"])

        result = {
            "target_market": target_market,
            "cage_distances": dict(cage_distances),
            "distance_weights": dict(w),
            "overall_cage_distance": overall,
            "distance_rating": MarketEntryEngine.distance_rating(overall),
            "dominant_barrier": dominant_barrier,
            "barrier_contributions": barrier_rows,
            "raw_capability_resource_score": round(raw_readiness, 2),
            "readiness_score": readiness,
            "recommended_mode": mode,
            "mode_rationale": MarketEntryEngine.MODE_RATIONALES[mode],
            "risk_adjusted_entry_score": risk_adjusted_entry_score,
        }
        interpretation = {
            "summary": (
                f"Overall CAGE distance to {target_market}: {overall}/10 "
                f"({MarketEntryEngine.distance_rating(overall)}), dominated by "
                f"'{dominant_barrier}' ({cage_distances[dominant_barrier]}). Readiness "
                f"{readiness}/10 → recommended mode: {mode.upper()} (risk-adjusted "
                f"entry score {risk_adjusted_entry_score}/10)."
            ),
            "key_findings": [
                f"Dominant barrier '{dominant_barrier}' contributes "
                f"{barrier_rows[0]['contribution']} of total weighted distance.",
                *(
                    [
                        f"Capability ({capability_score}) vs resources "
                        f"({resource_availability}): "
                        + (
                            "capability leads — protect it with focused resource "
                            "commitment."
                            if capability_score >= resource_availability
                            else "resources lead — convert them into transferable "
                            "capability before deeper commitment."
                        ),
                    ]
                ),
            ],
            "recommendations": [
                MarketEntryEngine.MITIGATIONS[dominant_barrier],
                *(
                    [
                        f"Enter via {mode.upper()} with defined escalation triggers to "
                        f"deeper modes once distance barriers fall.",
                    ]
                ),
                *(
                    [
                        "Risk-adjusted score is marginal — pilot with minimal "
                        "irreversible commitments and re-assess within 12 months.",
                    ]
                    if risk_adjusted_entry_score < 4.0
                    else []
                ),
            ],
        }
        return {"result": result, "interpretation": interpretation}


# =============================================================================
# 11. COMPETITIVE INTELLIGENCE
# =============================================================================


class CompetitiveIntelligenceEngine:
    """Intelligence coverage / reliability audit with blind-spot detection."""

    COVERAGE_WEIGHT: ClassVar[float] = 0.5
    RELIABILITY_WEIGHT: ClassVar[float] = 0.5

    @staticmethod
    def maturity(ci_index: float) -> str:
        if ci_index >= 7.0:
            return "WORLD_CLASS_CI"
        if ci_index >= 5.5:
            return "FUNCTIONAL_CI"
        if ci_index >= 4.0:
            return "BASIC_AWARENESS"
        return "REACTIVE"

    @staticmethod
    def analyze(intelligence_areas: list) -> dict:
        rows = []
        for a in intelligence_areas:
            score = round(
                a["coverage_pct"] / 10 * CompetitiveIntelligenceEngine.COVERAGE_WEIGHT
                + a["reliability_score"]
                * CompetitiveIntelligenceEngine.RELIABILITY_WEIGHT,
                2,
            )
            gaps = []
            if a["coverage_pct"] < 50:
                gaps.append("LOW_COVERAGE")
            if a["reliability_score"] < 5:
                gaps.append("LOW_RELIABILITY")
            if len(a["collection_methods"]) < 2:
                gaps.append("METHOD_POOR")
            rows.append(
                {
                    "area": a["area"],
                    "coverage_pct": a["coverage_pct"],
                    "reliability_score": a["reliability_score"],
                    "collection_methods": a["collection_methods"],
                    "area_score": score,
                    "gaps": gaps,
                }
            )

        n = len(rows)
        avg_reliability = round(
            sum(a["reliability_score"] for a in intelligence_areas) / n, 2
        )
        avg_coverage = round(
            sum(a["coverage_pct"] for a in intelligence_areas) / n, 2
        )
        ci_index = round(sum(r["area_score"] for r in rows) / n, 2)

        gap_areas = [r for r in rows if r["gaps"]]
        priority = min(rows, key=lambda r: r["area_score"])

        if ci_index < 4.5 or len(gap_areas) >= (n + 1) // 2:
            blind_spot_risk = "HIGH"
        elif gap_areas:
            blind_spot_risk = "MEDIUM"
        else:
            blind_spot_risk = "LOW"

        result = {
            "areas": rows,
            "area_count": n,
            "avg_reliability": avg_reliability,
            "avg_coverage_pct": avg_coverage,
            "ci_index": ci_index,
            "maturity": CompetitiveIntelligenceEngine.maturity(ci_index),
            "gap_count": len(gap_areas),
            "gap_areas": [r["area"] for r in gap_areas],
            "top_priority_area": priority["area"],
            "blind_spot_risk": blind_spot_risk,
        }
        interpretation = {
            "summary": (
                f"CI index {ci_index}/10 "
                f"({CompetitiveIntelligenceEngine.maturity(ci_index).replace('_', ' ').title()}) "
                f"across {n} area(s): avg coverage {avg_coverage}%, avg reliability "
                f"{avg_reliability}/10. {len(gap_areas)} area(s) carry gaps; "
                f"blind-spot risk: {blind_spot_risk}."
            ),
            "key_findings": [
                *(
                    f"'{r['area']}' gaps: {', '.join(r['gaps'])} — lowest-scoring "
                    f"area ({r['area_score']})."
                    for r in [priority]
                    if r["gaps"]
                ),
                *list(
                    f"'{r['area']}' is well covered (score {r['area_score']}) — "
                    f"maintain cadence."
                    for r in rows
                    if not r["gaps"]
                )[:2],
                *(
                    [
                        "High blind-spot risk: decisions are being made on thin or "
                        "biased intelligence.",
                    ]
                    if blind_spot_risk == "HIGH"
                    else []
                ),
            ],
            "recommendations": [
                *(
                    f"Prioritize '{priority['area']}': raise coverage above 50% with "
                    f"at least two independent collection methods."
                    if priority["gaps"]
                    else f"Sustain '{priority['area']}' leadership and rotate depth "
                    f"across other areas."
                ),
                *list(
                    f"Diversify methods for '{r['area']}' — single-source "
                    f"intelligence systematically biases conclusions."
                    for r in rows
                    if "METHOD_POOR" in r["gaps"]
                )[:2],
                "Institute an intelligence review cycle tied to strategy refreshes; "
                "all collection must remain legal and ethical (public sources, "
                "trade shows, expert networks).",
            ],
        }
        return {"result": result, "interpretation": interpretation}


# =============================================================================
# 12. BLUE OCEAN SHIFT (ERRC Grid)
# =============================================================================


class BlueOceanShiftEngine:
    """ERRC grid construction and shift-attractiveness scoring."""

    TIER_LABELS: ClassVar[dict] = {
        "soon-to-be": "Soon-to-be non-customers (on the edge, minimally buying)",
        "refusing": "Refusing non-customers (consciousably reject the industry)",
        "unexplored": "Unexplored non-customers (never considered the market)",
    }

    @staticmethod
    def classify_factor(importance: float, current_level: float) -> str:
        if importance <= 3 and current_level >= 5:
            return "ELIMINATE"
        if importance >= 8 and current_level <= 4:
            return "CREATE"
        if importance - current_level >= 2 and importance >= 6:
            return "RAISE"
        if current_level - importance >= 2:
            return "REDUCE"
        return "SUSTAIN"

    @staticmethod
    def proposed_level(action: str, importance: float, current_level: float) -> int:
        if action == "ELIMINATE":
            return 1
        if action == "REDUCE":
            return max(1, round((importance + current_level) / 2))
        if action in ("RAISE", "CREATE"):
            return min(10, round(importance + 1))
        return round(current_level)

    @staticmethod
    def analyze(
        industry_factors: list,
        non_customers: list,
        industry: str | None = None,
    ) -> dict:
        grid = {
            "ELIMINATE": [],
            "REDUCE": [],
            "RAISE": [],
            "CREATE": [],
            "SUSTAIN": [],
        }
        canvas_rows = []
        underserve_points = 0.0
        overserve_points = 0.0

        for f in industry_factors:
            action = BlueOceanShiftEngine.classify_factor(
                f["importance"], f["current_level"]
            )
            grid[action].append(f["name"])
            underserve_points += max(0.0, f["importance"] - f["current_level"])
            overserve_points += max(0.0, f["current_level"] - f["importance"])
            canvas_rows.append(
                {
                    "factor": f["name"],
                    "importance": f["importance"],
                    "industry_current_level": f["current_level"],
                    "errc_action": action,
                    "proposed_level": BlueOceanShiftEngine.proposed_level(
                        action, f["importance"], f["current_level"]
                    ),
                }
            )

        tiers = sorted({nc.get("segment", "refusing") for nc in non_customers})
        tier_bonus = min(3.0, float(len(tiers)))
        shift_attractiveness = round(
            min(
                10.0,
                (len(grid["RAISE"]) + len(grid["CREATE"]))
                + (len(grid["ELIMINATE"]) + len(grid["REDUCE"])) * 0.5
                + tier_bonus,
            ),
            2,
        )
        rating = (
            "EXCEPTIONAL" if shift_attractiveness >= 8 else (
                "HIGH" if shift_attractiveness >= 6 else (
                    "MODERATE" if shift_attractiveness >= 4 else "LOW"
                )
            )
        )

        tier_analysis = []
        for tier in tiers:
            reasons = [nc["reason"] for nc in non_customers if nc.get("segment", "refusing") == tier]
            tier_analysis.append(
                {
                    "tier": tier,
                    "description": BlueOceanShiftEngine.TIER_LABELS.get(tier, tier),
                    "reason_count": len(reasons),
                    "reasons": reasons,
                }
            )

        underserved_top = sorted(
            canvas_rows,
            key=lambda r: -(r["importance"] - r["industry_current_level"]),
        )[0]

        result = {
            "industry": industry,
            "factor_count": len(industry_factors),
            "errc_grid": {k: v for k, v in grid.items()},
            "errc_counts": {
                "eliminate": len(grid["ELIMINATE"]),
                "reduce": len(grid["REDUCE"]),
                "raise": len(grid["RAISE"]),
                "create": len(grid["CREATE"]),
                "sustain": len(grid["SUSTAIN"]),
            },
            "strategy_canvas": canvas_rows,
            "underserve_points": round(underserve_points, 2),
            "overserve_points": round(overserve_points, 2),
            "non_customer_count": len(non_customers),
            "non_customer_tiers": tiers,
            "non_customer_analysis": tier_analysis,
            "shift_attractiveness": shift_attractiveness,
            "attractiveness_rating": rating,
        }
        interpretation = {
            "summary": (
                f"ERRC grid: eliminate {len(grid['ELIMINATE'])}, reduce "
                f"{len(grid['REDUCE'])}, raise {len(grid['RAISE'])}, create "
                f"{len(grid['CREATE'])} (sustain {len(grid['SUSTAIN'])}). "
                f"{len(non_customers)} non-customer insight(s) across {len(tiers)} "
                f"tier(s). Shift attractiveness {shift_attractiveness}/10 ({rating})."
            ),
            "key_findings": [
                *(
                    [
                        f"Biggest buyer-value gap: '{underserved_top['factor']}' "
                        f"(importance {underserved_top['importance']} vs industry "
                        f"level {underserved_top['industry_current_level']}).",
                    ]
                    if underserved_top["importance"]
                    - underserved_top["industry_current_level"]
                    >= 2
                    else []
                ),
                *(
                    [
                        f"Industry over-serves on {len(grid['ELIMINATE']) + len(grid['REDUCE'])} "
                        f"factor(s) — cost side of value innovation is funded there.",
                    ]
                    if (len(grid["ELIMINATE"]) + len(grid["REDUCE"])) > 0
                    else []
                ),
                *(
                    f"'{t['tier']}' tier: {t['reason_count']} blocker(s) — unlocking "
                    f"them expands demand beyond head-to-head competition."
                    for t in tier_analysis[:2]
                ),
            ],
            "recommendations": [
                *(
                    [
                        "Pursue the shift: execute ERRC simultaneously — eliminate/"
                        "reduce fund the raise/create moves that unlock new demand.",
                    ]
                    if shift_attractiveness >= 6
                    else [
                        "Shift potential is modest — deepen buyer-utility research "
                        "before committing to a blue-ocean move.",
                    ]
                ),
                *(
                    f"Run buyer-utility mapping with '{tiers[0]}' non-customers to "
                    f"convert their blockers into create-factor candidates."
                    if tiers
                    else []
                ),
            ],
        }
        return {"result": result, "interpretation": interpretation}


# =============================================================================
# 13. STRATEGIC ALLIANCES
# =============================================================================


class StrategicAlliancesEngine:
    """Partner evaluation with governance-structure recommendation."""

    WEIGHTS: ClassVar[dict] = {
        "strategic_fit": 0.35,
        "resource_complementarity": 0.30,
        "cultural_fit": 0.20,
        "low_risk": 0.15,
    }

    STRUCTURES: ClassVar[list] = [
        (8.0, 4.0, "JOINT_VENTURE"),
        (7.0, 6.0, "EQUITY_ALLIANCE"),
        (5.5, 10.0, "CONTRACTUAL_ALLIANCE"),
        (4.5, 10.0, "PILOT_COLLABORATION"),
    ]

    @staticmethod
    def attractiveness(p: dict) -> float:
        w = StrategicAlliancesEngine.WEIGHTS
        return round(
            p["strategic_fit"] * w["strategic_fit"]
            + p["resource_complementarity"] * w["resource_complementarity"]
            + p["cultural_fit"] * w["cultural_fit"]
            + (11.0 - p["risk_level"]) * w["low_risk"],
            2,
        )

    @staticmethod
    def recommend_structure(score: float, risk_level: float) -> str:
        for min_score, max_risk, structure in StrategicAlliancesEngine.STRUCTURES:
            if score >= min_score and risk_level <= max_risk:
                return structure
        return "NO_DEAL"

    @staticmethod
    def analyze(potential_partners: list) -> dict:
        rows = []
        for p in potential_partners:
            score = StrategicAlliancesEngine.attractiveness(p)
            structure = StrategicAlliancesEngine.recommend_structure(
                score, p["risk_level"]
            )
            flags = []
            if p["cultural_fit"] <= 4:
                flags.append("CULTURAL_RED_FLAG")
            if p["risk_level"] >= 8:
                flags.append("HIGH_RISK_SAFEGUARDS_REQUIRED")
            if p["strategic_fit"] >= 8 and p["resource_complementarity"] >= 8:
                flags.append("STRATEGIC_ANCHOR_CANDIDATE")
            rows.append(
                {
                    "partner": p["name"],
                    "strategic_fit": p["strategic_fit"],
                    "resource_complementarity": p["resource_complementarity"],
                    "cultural_fit": p["cultural_fit"],
                    "risk_level": p["risk_level"],
                    "attractiveness_score": score,
                    "recommended_structure": structure,
                    "flags": flags,
                }
            )

        rows.sort(key=lambda r: -r["attractiveness_score"])
        top = rows[0]
        anchors = [r["partner"] for r in rows if "STRATEGIC_ANCHOR_CANDIDATE" in r["flags"]]
        red_flags = [r["partner"] for r in rows if "CULTURAL_RED_FLAG" in r["flags"]]
        no_deals = [r["partner"] for r in rows if r["recommended_structure"] == "NO_DEAL"]

        structure_counts = {}
        for r in rows:
            structure_counts.setdefault(r["recommended_structure"], []).append(
                r["partner"]
            )

        result = {
            "partners": rows,
            "top_partner": top["partner"],
            "top_attractiveness": top["attractiveness_score"],
            "anchor_candidates": anchors,
            "cultural_red_flags": red_flags,
            "no_deal_partners": no_deals,
            "structure_distribution": {
                k: len(v) for k, v in structure_counts.items()
            },
        }
        interpretation = {
            "summary": (
                f"{len(rows)} partner(s) evaluated. Leading candidate: "
                f"'{top['partner']}' (attractiveness {top['attractiveness_score']}/10) "
                f"→ {top['recommended_structure'].replace('_', ' ').title()}. "
                f"{len(anchors)} anchor candidate(s), {len(red_flags)} cultural "
                f"red flag(s), {len(no_deals)} walk-away(s)."
            ),
            "key_findings": [
                *(
                    f"'{name}' is a strategic anchor — rare fit-plus-complementarity "
                    f"combination; prioritize exclusively."
                    for name in anchors[:2]
                ),
                *(
                    f"'{name}' shows cultural red flags — governance design matters "
                    f"more than contract terms here."
                    for name in red_flags[:2]
                ),
                *(
                    [
                        f"'{top['partner']}' scores highest but carries elevated risk "
                        f"— proceed only with exit clauses and IP firewalls."
                    ]
                    if "HIGH_RISK_SAFEGUARDS_REQUIRED" in top["flags"]
                    else []
                ),
            ],
            "recommendations": [
                *(
                    [
                        f"Open due diligence with '{top['partner']}' at "
                        f"{top['recommended_structure'].replace('_', ' ').title()} "
                        f"structure; define joint KPIs and dispute-resolution "
                        f"mechanics up front."
                    ]
                    if top["recommended_structure"] != "NO_DEAL"
                    else [
                        "No partner clears the deal threshold — build capabilities "
                        "in-house or revisit the partner landscape.",
                    ]
                ),
                *list(
                    f"Structure '{name}' as a limited pilot before any equity "
                    f"commitment."
                    for name, r in [(x["partner"], x) for x in rows]
                    if x["recommended_structure"] == "PILOT_COLLABORATION"
                )[:2],
                "Embed learning intent: alliances should transfer knowledge, not "
                "just split value — define what each side learns and owns post-term.",
            ],
        }
        return {"result": result, "interpretation": interpretation}
