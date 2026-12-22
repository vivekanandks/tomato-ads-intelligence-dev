"""Referential integrity tests for the staging models.

Validates all foreign-key relationships:
  - orders.restaurant_id → restaurants.restaurant_id
  - ad_clicks.restaurant_id → restaurants.restaurant_id
  - ad_clicks.campaign_id → campaigns.campaign_id
  - ad_impressions.campaign_id → campaigns.campaign_id
  - campaigns.restaurant_id → restaurants.restaurant_id
"""

from __future__ import annotations

import pytest


@pytest.mark.referential_integrity
def test_orders_restaurant_id_valid(con):
    """Every order references a valid restaurant."""
    invalid = con.execute(
        """SELECT COUNT(*) FROM stg_orders o
           LEFT JOIN stg_restaurants r ON o.restaurant_id = r.restaurant_id
           WHERE r.restaurant_id IS NULL"""
    ).fetchone()[0]
    assert invalid == 0, f"{invalid} orders have invalid restaurant_id"


@pytest.mark.referential_integrity
def test_clicks_restaurant_id_valid(con):
    """Every click references a valid restaurant."""
    invalid = con.execute(
        """SELECT COUNT(*) FROM stg_ad_clicks c
           LEFT JOIN stg_restaurants r ON c.restaurant_id = r.restaurant_id
           WHERE r.restaurant_id IS NULL"""
    ).fetchone()[0]
    assert invalid == 0, f"{invalid} clicks have invalid restaurant_id"


@pytest.mark.referential_integrity
def test_clicks_campaign_id_valid(con):
    """Every click references a valid campaign."""
    invalid = con.execute(
        """SELECT COUNT(*) FROM stg_ad_clicks c
           LEFT JOIN stg_campaigns cp ON c.campaign_id = cp.campaign_id
           WHERE cp.campaign_id IS NULL"""
    ).fetchone()[0]
    assert invalid == 0, f"{invalid} clicks have invalid campaign_id"


@pytest.mark.referential_integrity
def test_impressions_campaign_id_valid(con):
    """Every impression row references a valid campaign."""
    invalid = con.execute(
        """SELECT COUNT(*) FROM stg_ad_impressions i
           LEFT JOIN stg_campaigns cp ON i.campaign_id = cp.campaign_id
           WHERE cp.campaign_id IS NULL"""
    ).fetchone()[0]
    assert invalid == 0, f"{invalid} impression rows have invalid campaign_id"


@pytest.mark.referential_integrity
def test_campaigns_restaurant_id_valid(con):
    """Every campaign references a valid restaurant."""
    invalid = con.execute(
        """SELECT COUNT(*) FROM stg_campaigns cp
           LEFT JOIN stg_restaurants r ON cp.restaurant_id = r.restaurant_id
           WHERE r.restaurant_id IS NULL"""
    ).fetchone()[0]
    assert invalid == 0, f"{invalid} campaigns have invalid restaurant_id"
