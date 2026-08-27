#!/usr/bin/env python3
"""
Saint Jude Equity Analysis Module

At death, all souls are weighed the same.
But the machine does not treat them equally while alive.

This module stratifies abandonment risk by demographic and social factors
to make visible WHO the system is abandoning.

Not to inspire. To confront.
"""

from __future__ import annotations
from dataclasses import dataclass
from typing import Dict, List, Optional
import pandas as pd


@dataclass
class EquityFactors:
    """
    Demographic and social factors that should NOT predict abandonment
    ...but empirically do.
    """
    # Demographics
    age: Optional[int] = None
    race_ethnicity: Optional[str] = None
    gender: Optional[str] = None
    primary_language: Optional[str] = None

    # Social determinants
    insurance_type: Optional[str] = None  # Medicaid, Medicare, commercial, uninsured
    housing_status: Optional[str] = None  # housed, unstably housed, homeless
    documented_status: Optional[str] = None  # relevant for access to care

    # Clinical factors that interact with abandonment
    mental_health_dx: bool = False
    substance_use_dx: bool = False
    chronic_pain: bool = False
    prior_frequent_flyer_label: bool = False

    # System interaction history
    prior_ama: bool = False  # prior against-medical-advice departure
    prior_noncompliant_label: bool = False
    history_of_complaints: bool = False


@dataclass
class StratifiedRiskAnalysis:
    """Results of equity analysis showing differential abandonment patterns."""

    overall_red_rate: float
    overall_yellow_rate: float

    # Risk by insurance (the strongest predictor, usually)
    risk_by_insurance: Dict[str, Dict[str, float]]

    # Risk by race/ethnicity
    risk_by_race: Dict[str, Dict[str, float]]

    # Risk by stigmatized diagnosis
    risk_by_behavioral_health: Dict[str, Dict[str, float]]

    # Risk by housing
    risk_by_housing: Dict[str, Dict[str, float]]

    # Intersectional (e.g., Black + Medicaid + behavioral health)
    high_risk_intersections: List[Dict[str, any]]

    # The damning statistic: relative risk ratios
    relative_risk_ratios: Dict[str, float]

    def to_report(self) -> str:
        """Generate human-readable equity report."""
        lines = []
        lines.append("=" * 70)
        lines.append("SAINT JUDE EQUITY ANALYSIS")
        lines.append("=" * 70)
        lines.append("")
        lines.append("At death, all souls are weighed the same.")
        lines.append("This analysis shows who the machine abandons while alive.")
        lines.append("")

        lines.append(f"Overall RED alert rate: {100*self.overall_red_rate:.1f}%")
        lines.append(f"Overall YELLOW alert rate: {100*self.overall_yellow_rate:.1f}%")
        lines.append("")

        # Insurance stratification
        if self.risk_by_insurance:
            lines.append("ABANDONMENT RISK BY INSURANCE TYPE")
            lines.append("-" * 50)
            for ins, rates in sorted(
                self.risk_by_insurance.items(),
                key=lambda x: x[1].get('red_rate', 0),
                reverse=True
            ):
                red = 100 * rates.get('red_rate', 0)
                n = rates.get('n', 0)
                lines.append(f"  {ins:20s}  RED: {red:5.1f}%  (n={n})")
            lines.append("")

        # Race/ethnicity stratification
        if self.risk_by_race:
            lines.append("ABANDONMENT RISK BY RACE/ETHNICITY")
            lines.append("-" * 50)
            for race, rates in sorted(
                self.risk_by_race.items(),
                key=lambda x: x[1].get('red_rate', 0),
                reverse=True
            ):
                red = 100 * rates.get('red_rate', 0)
                n = rates.get('n', 0)
                lines.append(f"  {race:20s}  RED: {red:5.1f}%  (n={n})")
            lines.append("")

        # Behavioral health stigma
        if self.risk_by_behavioral_health:
            lines.append("ABANDONMENT RISK BY BEHAVIORAL HEALTH DIAGNOSIS")
            lines.append("-" * 50)
            for label, rates in self.risk_by_behavioral_health.items():
                red = 100 * rates.get('red_rate', 0)
                n = rates.get('n', 0)
                lines.append(f"  {label:20s}  RED: {red:5.1f}%  (n={n})")
            lines.append("")

        # Housing status
        if self.risk_by_housing:
            lines.append("ABANDONMENT RISK BY HOUSING STATUS")
            lines.append("-" * 50)
            for housing, rates in sorted(
                self.risk_by_housing.items(),
                key=lambda x: x[1].get('red_rate', 0),
                reverse=True
            ):
                red = 100 * rates.get('red_rate', 0)
                n = rates.get('n', 0)
                lines.append(f"  {housing:20s}  RED: {red:5.1f}%  (n={n})")
            lines.append("")

        # Relative risk ratios (the damning part)
        if self.relative_risk_ratios:
            lines.append("RELATIVE RISK RATIOS (compared to reference group)")
            lines.append("-" * 50)
            for comparison, rr in sorted(
                self.relative_risk_ratios.items(),
                key=lambda x: x[1],
                reverse=True
            ):
                if rr > 1.5:
                    flag = "⚠️ "
                elif rr > 2.0:
                    flag = "🚨 "
                else:
                    flag = "   "
                lines.append(f"  {flag}{comparison:40s}  RR = {rr:.2f}")
            lines.append("")
            lines.append("Interpretation:")
            lines.append("  RR = 1.0  → same risk as reference")
            lines.append("  RR > 1.5  → elevated abandonment risk")
            lines.append("  RR > 2.0  → systematic differential treatment")
            lines.append("")

        # High-risk intersections
        if self.high_risk_intersections:
            lines.append("HIGH-RISK INTERSECTIONAL PROFILES")
            lines.append("-" * 50)
            lines.append("Combinations with abandonment rate >50%:")
            for profile in self.high_risk_intersections[:10]:
                desc = profile.get('description', '')
                rate = 100 * profile.get('red_rate', 0)
                n = profile.get('n', 0)
                lines.append(f"  {desc:45s}  {rate:5.1f}%  (n={n})")
            lines.append("")

        lines.append("=" * 70)
        lines.append("WHAT THIS MEANS")
        lines.append("=" * 70)
        lines.append("")
        lines.append("Abandonment is not random. It is systematic.")
        lines.append("")
        lines.append("The machine does not explicitly decide to abandon certain groups.")
        lines.append("But every 'policy', 'criteria', and 'resource constraint'")
        lines.append("compounds into differential mortality.")
        lines.append("")
        lines.append("Saint Jude makes this forensically visible.")
        lines.append("=" * 70)

        return "\n".join(lines)


def analyze_equity(
    timeline_df: pd.DataFrame,
    cases_df: pd.DataFrame,
    reference_groups: Optional[Dict[str, str]] = None
) -> StratifiedRiskAnalysis:
    """
    Stratify abandonment risk by equity factors.

    Args:
        timeline_df: Output from Saint Jude engine (with R_t, level columns)
        cases_df: DataFrame with case-level demographics
                  Required columns: case_id, [equity factors]
        reference_groups: Dict mapping factor to reference level
                         e.g., {'insurance': 'commercial', 'race': 'white'}

    Returns:
        StratifiedRiskAnalysis with all breakdowns
    """

    # Default reference groups (majority/privileged in US context)
    if reference_groups is None:
        reference_groups = {
            'insurance_type': 'commercial',
            'race_ethnicity': 'white',
            'housing_status': 'housed',
        }

    # Aggregate timeline to case level (max risk)
    case_risk = timeline_df.groupby('case_id').agg({
        'R_t': 'max',
        'level': lambda x: 'RED' if 'RED' in x.values else ('YELLOW' if 'YELLOW' in x.values else 'GREEN')
    }).reset_index()
    case_risk.columns = ['case_id', 'max_risk', 'max_level']

    # Merge with demographics
    df = case_risk.merge(cases_df, on='case_id', how='inner')

    if df.empty:
        raise ValueError("No matching cases between timeline and demographics")

    # Overall rates
    overall_red = (df['max_level'] == 'RED').mean()
    overall_yellow = (df['max_level'] == 'YELLOW').mean()

    # Helper to compute rates by group
    def rates_by_group(df: pd.DataFrame, column: str) -> Dict[str, Dict]:
        if column not in df.columns:
            return {}

        result = {}
        for group, g in df.groupby(column):
            if pd.isna(group):
                continue
            result[str(group)] = {
                'n': len(g),
                'red_rate': (g['max_level'] == 'RED').mean(),
                'yellow_rate': (g['max_level'] == 'YELLOW').mean(),
            }
        return result

    # Stratify by each factor
    risk_by_insurance = rates_by_group(df, 'insurance_type')
    risk_by_race = rates_by_group(df, 'race_ethnicity')
    risk_by_housing = rates_by_group(df, 'housing_status')

    # Behavioral health flag
    if 'mental_health_dx' in df.columns or 'substance_use_dx' in df.columns:
        df['any_behavioral_dx'] = (
            df.get('mental_health_dx', False) | df.get('substance_use_dx', False)
        )
        risk_by_behavioral_health = rates_by_group(df, 'any_behavioral_dx')
        risk_by_behavioral_health = {
            ('Yes' if k == 'True' or k == True else 'No'): v
            for k, v in risk_by_behavioral_health.items()
        }
    else:
        risk_by_behavioral_health = {}

    # Relative risk ratios
    rr = {}

    # Insurance RR
    if 'insurance_type' in df.columns:
        ref = reference_groups.get('insurance_type')
        if ref in risk_by_insurance:
            ref_rate = risk_by_insurance[ref]['red_rate']
            if ref_rate > 0:
                for ins, rates in risk_by_insurance.items():
                    if ins != ref:
                        rr[f"Insurance: {ins} vs {ref}"] = rates['red_rate'] / ref_rate

    # Race RR
    if 'race_ethnicity' in df.columns:
        ref = reference_groups.get('race_ethnicity')
        if ref in risk_by_race:
            ref_rate = risk_by_race[ref]['red_rate']
            if ref_rate > 0:
                for race, rates in risk_by_race.items():
                    if race != ref:
                        rr[f"Race: {race} vs {ref}"] = rates['red_rate'] / ref_rate

    # Housing RR
    if 'housing_status' in df.columns:
        ref = reference_groups.get('housing_status')
        if ref in risk_by_housing:
            ref_rate = risk_by_housing[ref]['red_rate']
            if ref_rate > 0:
                for housing, rates in risk_by_housing.items():
                    if housing != ref:
                        rr[f"Housing: {housing} vs {ref}"] = rates['red_rate'] / ref_rate

    # Intersectional high-risk profiles
    # Simple version: combinations with >50% RED rate
    high_risk_intersections = []

    if 'insurance_type' in df.columns and 'any_behavioral_dx' in df.columns:
        for (ins, bh), g in df.groupby(['insurance_type', 'any_behavioral_dx']):
            if len(g) >= 3:  # minimum sample size
                red_rate = (g['max_level'] == 'RED').mean()
                if red_rate >= 0.5:
                    high_risk_intersections.append({
                        'description': f"{ins} + {'Behavioral Dx' if bh else 'No Behavioral Dx'}",
                        'red_rate': red_rate,
                        'n': len(g)
                    })

    high_risk_intersections.sort(key=lambda x: x['red_rate'], reverse=True)

    return StratifiedRiskAnalysis(
        overall_red_rate=overall_red,
        overall_yellow_rate=overall_yellow,
        risk_by_insurance=risk_by_insurance,
        risk_by_race=risk_by_race,
        risk_by_behavioral_health=risk_by_behavioral_health,
        risk_by_housing=risk_by_housing,
        high_risk_intersections=high_risk_intersections,
        relative_risk_ratios=rr,
    )


if __name__ == "__main__":
    print("Saint Jude Equity Analysis Module")
    print("At death, all souls are weighed the same.")
    print("Import this module to stratify abandonment risk by demographic factors.")
