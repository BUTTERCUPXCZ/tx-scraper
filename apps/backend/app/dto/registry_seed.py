"""Boundary DTOs for configs/law_registry.json and configs/amendment_links.json (docs/05).

Everything is validated here, before the database is touched: a bad seed is rejected whole.
"""
import json
import re
from pathlib import Path
from typing import Annotated
from urllib.parse import urlsplit

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator, model_validator

from app.exceptions.scraping import DisallowedUrlError
from app.infrastructure.scrapers.elibrary.url_policy import check_elibrary_url
from app.infrastructure.scrapers.lawphil.domain.value_objects import GrNumber
from app.infrastructure.scrapers.lawphil.url_policy import check_lawphil_url
from app.infrastructure.scrapers.lawphil.url_scheme import LawphilUrlScheme
from app.models.vocabulary import CATEGORIES, DOCUMENT_TYPES, LINK_RELATIONSHIPS, PRIORITIES

_RA_IDENTIFIER = re.compile(r"^RA (\d+)$")
_GR_IDENTIFIER = re.compile(r"^G\.R\. No\. (\S+)$")
_DECISION_LINKS = LawphilUrlScheme("https://lawphil.net")
FALLBACK_SOURCE_KEY = "elibrary"


def _member_of(values: tuple[str, ...]):
    def check(value: str) -> str:
        if value not in values:
            raise ValueError(f"must be one of {', '.join(values)}")
        return value

    return AfterValidator(check)


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class SeedSource(_Strict):
    key: str = Field(pattern=r"^[a-z0-9_]+$")
    name: str = Field(min_length=1)
    base_url: str
    allowed_hosts: list[str] = Field(min_length=1)


class SeedEntry(_Strict):
    source_key: str
    jurisdiction: Annotated[str, _member_of(("PH",))]
    document_type: Annotated[str, _member_of(DOCUMENT_TYPES)]
    identifier: str
    short_name: str | None = Field(default=None, min_length=1, max_length=120)
    year: int = Field(ge=1900, le=2100)
    category: Annotated[str, _member_of(CATEGORIES)]
    expected_title: str | None = None
    target_url: str
    # E-Library page tried only when Lawphil answers not found (docs/SPEC-elibrary-fallback.md).
    fallback_url: str | None = None
    priority: Annotated[str, _member_of(PRIORITIES)]
    enabled: bool = True

    @field_validator("target_url")
    @classmethod
    def _allowed_url(cls, value: str) -> str:
        try:
            return check_lawphil_url(value)
        except DisallowedUrlError as exc:
            raise ValueError(str(exc)) from exc

    @field_validator("fallback_url")
    @classmethod
    def _allowed_fallback_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        try:
            return check_elibrary_url(value)
        except DisallowedUrlError as exc:
            raise ValueError(str(exc)) from exc

    @model_validator(mode="after")
    def _url_matches_identifier(self) -> "SeedEntry":
        """Catch copy-paste slips: the URL must name the same Act or G.R. number and year."""
        if self.fallback_url is not None and self.document_type != "republic_act":
            raise ValueError(f"{self.identifier}: a fallback address is for Republic Acts only")
        if self.document_type == "republic_act":
            match = _RA_IDENTIFIER.match(self.identifier)
            if not match:
                raise ValueError(f"Act identifier must look like 'RA 10863', got {self.identifier!r}")
            expected_path = f"/statutes/repacts/ra{self.year}/ra_{match.group(1)}_{self.year}.html"
            if urlsplit(self.target_url).path != expected_path:
                raise ValueError(f"{self.identifier} ({self.year}) expects URL path {expected_path}")
        else:
            match = _GR_IDENTIFIER.match(self.identifier)
            if not match:
                raise ValueError(f"decision identifier must look like 'G.R. No. 180046', got {self.identifier!r}")
            link = _DECISION_LINKS.parse_case_link(self.target_url)
            if link is None or not link.is_for(GrNumber(match.group(1))) or link.year != self.year:
                raise ValueError(f"{self.identifier} ({self.year}) does not match URL {self.target_url}")
        return self

    @property
    def identity(self) -> tuple[str, str, str]:
        return (self.jurisdiction, self.document_type, self.identifier)


class SeedLink(_Strict):
    """Between two Acts of the registry, by identifier (e.g. RA 10654 amends RA 8550)."""

    source: str
    relationship: Annotated[str, _member_of(LINK_RELATIONSHIPS)]
    target: str


class RegistrySeed(_Strict):
    sources: list[SeedSource]
    entries: list[SeedEntry]
    links: list[SeedLink] = []

    @model_validator(mode="after")
    def _consistent(self) -> "RegistrySeed":
        hosts = {source.key: set(source.allowed_hosts) for source in self.sources}
        if len(hosts) != len(self.sources):
            raise ValueError("duplicate source key")

        identities: set[tuple[str, str, str]] = set()
        for entry in self.entries:
            if entry.source_key not in hosts:
                raise ValueError(f"{entry.identifier}: unknown source {entry.source_key!r}")
            if urlsplit(entry.target_url).hostname not in hosts[entry.source_key]:
                raise ValueError(f"{entry.identifier}: URL host not allowed for source {entry.source_key!r}")
            if entry.fallback_url is not None and urlsplit(entry.fallback_url).hostname not in hosts.get(FALLBACK_SOURCE_KEY, ()):
                raise ValueError(f"{entry.identifier}: fallback address needs the {FALLBACK_SOURCE_KEY!r} source in the seed")
            if entry.identity in identities:
                raise ValueError(f"duplicate registry entry {entry.identity}")
            identities.add(entry.identity)

        acts = {entry.identifier for entry in self.entries if entry.document_type == "republic_act"}
        seen_links: set[tuple[str, str, str]] = set()
        for link in self.links:
            for end in (link.source, link.target):
                if end not in acts:
                    raise ValueError(f"link {link.source} {link.relationship} {link.target}: {end} is not in the registry")
            if link.source == link.target:
                raise ValueError(f"link from {link.source} to itself")
            key = (link.source, link.relationship, link.target)
            if key in seen_links:
                raise ValueError(f"duplicate link {key}")
            seen_links.add(key)
        return self

    @classmethod
    def load(cls, registry_path: Path, links_path: Path) -> "RegistrySeed":
        registry = json.loads(registry_path.read_text(encoding="utf-8"))
        links = json.loads(links_path.read_text(encoding="utf-8"))
        return cls.model_validate({**registry, "links": links["links"]})
