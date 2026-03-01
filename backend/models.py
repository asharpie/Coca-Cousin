from sqlalchemy import Column, Integer, String, Float, DateTime, Boolean, Text, JSON
from sqlalchemy.sql import func
from database import Base


class CounterfeitListing(Base):
    __tablename__ = "counterfeit_listings"

    id = Column(Integer, primary_key=True, index=True)
    marketplace = Column(String(50), nullable=False)
    product_title = Column(String(500), nullable=False)
    product_url = Column(String(1000))
    image_url = Column(String(1000))
    price = Column(Float)
    currency = Column(String(10), default="USD")
    expected_msrp = Column(Float)
    seller_name = Column(String(200))
    seller_rating = Column(Float)
    seller_reviews = Column(Integer, default=0)
    is_authorized = Column(Boolean, default=False)
    risk_score = Column(Integer, default=0)
    risk_flags = Column(JSON)
    similarity_score = Column(Float)
    status = Column(String(50), default="flagged")  # flagged, reviewed, takedown_sent, removed
    matched_official_product = Column(String(200))
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class SuspiciousDomain(Base):
    __tablename__ = "suspicious_domains"

    id = Column(Integer, primary_key=True, index=True)
    domain = Column(String(255), nullable=False, unique=True)
    risk_score = Column(Integer, default=0)
    risk_flags = Column(JSON)
    registration_date = Column(DateTime)
    registrar = Column(String(200))
    is_typosquat = Column(Boolean, default=False)
    typosquat_target = Column(String(255))
    has_ssl = Column(Boolean)
    hosting_provider = Column(String(200))
    page_title = Column(String(500))
    screenshot_path = Column(String(500))
    status = Column(String(50), default="flagged")  # flagged, reviewed, takedown_sent, taken_down
    content_analysis = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class AmbushIncident(Base):
    __tablename__ = "ambush_incidents"

    id = Column(Integer, primary_key=True, index=True)
    brand = Column(String(100), nullable=False)
    platform = Column(String(50), nullable=False)  # meta, twitter, instagram, outdoor
    content_type = Column(String(50))  # ad, post, billboard, activation
    content_text = Column(Text)
    content_url = Column(String(1000))
    image_url = Column(String(1000))
    location_city = Column(String(100))
    location_stadium = Column(String(200))
    lat = Column(Float)
    lng = Column(Float)
    risk_level = Column(String(20), default="medium")  # low, medium, high, critical
    association_type = Column(String(100))
    reach_estimate = Column(Integer)
    evidence_urls = Column(JSON)
    status = Column(String(50), default="detected")  # detected, under_review, legal_action, resolved
    analysis_notes = Column(Text)
    detected_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class SentimentData(Base):
    __tablename__ = "sentiment_data"

    id = Column(Integer, primary_key=True, index=True)
    platform = Column(String(50), nullable=False)
    post_text = Column(Text)
    post_url = Column(String(1000))
    author = Column(String(200))
    sentiment = Column(String(20))  # positive, negative, neutral
    confidence = Column(Float)
    topics = Column(JSON)
    language = Column(String(10), default="en")
    engagement_count = Column(Integer, default=0)
    location = Column(String(200))
    match_context = Column(String(200))
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class CrisisAlert(Base):
    __tablename__ = "crisis_alerts"

    id = Column(Integer, primary_key=True, index=True)
    severity = Column(String(20), nullable=False)  # low, medium, high, critical
    title = Column(String(500))
    description = Column(Text)
    trigger_metric = Column(String(100))
    current_value = Column(Float)
    threshold_value = Column(Float)
    sample_posts = Column(JSON)
    status = Column(String(50), default="active")  # active, acknowledged, resolved
    acknowledged_by = Column(String(100))
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    resolved_at = Column(DateTime(timezone=True))


class DashboardSnapshot(Base):
    __tablename__ = "dashboard_snapshots"

    id = Column(Integer, primary_key=True, index=True)
    threat_level = Column(String(20), default="low")
    total_counterfeits_flagged = Column(Integer, default=0)
    counterfeits_removed = Column(Integer, default=0)
    domains_flagged = Column(Integer, default=0)
    domains_taken_down = Column(Integer, default=0)
    ambush_incidents = Column(Integer, default=0)
    sentiment_positive_pct = Column(Float, default=0.0)
    sentiment_trend = Column(String(10), default="stable")
    social_volume = Column(Integer, default=0)
    active_crises = Column(Integer, default=0)
    snapshot_data = Column(JSON)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
