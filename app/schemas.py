from __future__ import annotations

from datetime import date, time
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

Tradition = Literal["north_indian", "tamil", "telugu", "kannada", "kerala"]
Language = Literal["en", "hi", "ta", "te", "kn", "ml"]
Relation = Literal["self", "partner", "family", "friend", "other"]
Ayanamsa = Literal["lahiri", "lahiri_vp285", "raman", "krishnamurti", "true_chitrapaksha"]
TimeBasis = Literal["zone", "lmt", "fixed"]


class ChartSettings(BaseModel):
    ayanamsa: Ayanamsa = "lahiri"
    node: Literal["mean", "true"] = "mean"
    dasha_year_days: float = Field(365.25, ge=360, le=366)
    include_node_aspects: bool = False


class BirthData(BaseModel):
    birth_date: date
    birth_time: time | None = None
    birth_time_uncertainty_minutes: int = Field(0, ge=0, le=720)
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)
    timezone: str | None = Field(None, max_length=64)
    time_basis: TimeBasis = "zone"
    fixed_offset_hours: float | None = Field(None, ge=-14, le=14)

    @field_validator("birth_date")
    @classmethod
    def _range(cls, v: date) -> date:
        if not date(1800, 1, 1) <= v <= date(2399, 12, 31):
            raise ValueError("Birth date must be between 1800 and 2399 (ephemeris range).")
        return v

    @model_validator(mode="after")
    def _tz(self):
        if self.time_basis == "zone" and not self.timezone:
            raise ValueError("timezone is required when time_basis is 'zone'")
        if self.time_basis == "fixed" and self.fixed_offset_hours is None:
            raise ValueError("fixed_offset_hours is required when time_basis is 'fixed'")
        return self


class ChartRequest(BirthData):
    settings: ChartSettings = ChartSettings()


class ProfileIn(BirthData):
    relation: Relation = "self"
    full_name: str = Field(..., min_length=1, max_length=120)
    gender: Literal["female", "male", "non_binary", "prefer_not_to_say"] | None = None
    birthplace: str = Field(..., min_length=1, max_length=200)
    state: str | None = Field(None, max_length=120)
    country: str | None = Field(None, max_length=120)
    timezone: str = Field(..., min_length=1, max_length=64)
    preferred_language: Language = "en"
    tradition: Tradition = "north_indian"
    consent_confirmed: bool = False
    is_primary: bool = False

    @field_validator("full_name", "birthplace")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("must not be blank")
        return v

    @model_validator(mode="after")
    def _consent(self):
        if self.relation != "self" and not self.consent_confirmed:
            raise ValueError("Please confirm you have this person's consent to store their birth details.")
        return self


class ProfileOut(ProfileIn):
    id: UUID
    created_at: str
    updated_at: str


class PreferencesIn(BaseModel):
    tradition: Tradition = "north_indian"
    chart_style: Literal["north", "south"] = "north"
    ayanamsa: Ayanamsa = "lahiri"
    node_type: Literal["mean", "true"] = "mean"
    dasha_year_days: float = Field(365.25, ge=360, le=366)
    theme: Literal["dark", "light", "system"] = "dark"
    preferred_language: Language = "en"
    display_name: str | None = Field(None, max_length=120)
