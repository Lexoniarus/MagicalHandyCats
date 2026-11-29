"""Source-derived deterministic provider fixtures; no HTTP jobs."""

from __future__ import annotations

from typing import Any

from magical_handy_cats.application.social_candidates import JokeCatalog
from magical_handy_cats.application.social_content import (
    SocialCategory,
    SocialProvider,
    default_provider,
    prepare_social_content,
)
from magical_handy_cats.application.social_fetch import (
    SocialFetchRequest,
    SocialFetchResult,
)
from tests.support.payloads import fact_payload, joke_payload

TEST_JOKE_CATALOG = JokeCatalog(0, 100000, 253402300799.0)


class SocialTestClock:
    def __init__(self) -> None:
        self.now = 1800000000.0

    def __call__(self) -> float:
        return self.now


class ManualSocialWorker:
    def __init__(self, *, clock: SocialTestClock | None = None) -> None:
        self.requests: list[tuple[SocialCategory, object]] = []
        self.providers: list[SocialProvider] = []
        self.clock = clock or SocialTestClock()
        self.result: SocialFetchResult | None = None
        self.closed = False
        self.plans: list[SocialFetchRequest | None] = []

    def start(
        self,
        category: SocialCategory,
        token: object,
        provider: SocialProvider | None = None,
        *,
        request: SocialFetchRequest | None = None,
    ) -> None:
        self.plans.append(request)
        self.requests.append((category, token))
        self.providers.append(provider or default_provider(category))

    def poll(self) -> SocialFetchResult | None:
        result, self.result = (self.result, None)
        return result

    def complete(self, identifier: int, *, fail: bool = False) -> None:
        category, token = self.requests[-1]
        provider = self.providers[-1]
        payload = (
            fact_payload(str(identifier))
            if category == SocialCategory.FACT
            else joke_payload(category, identifier)
        )
        field = (
            "text"
            if category == SocialCategory.FACT
            else "joke"
            if category == SocialCategory.SINGLE
            else "setup"
        )
        payload[field] = f"Test {identifier}."
        if provider == SocialProvider.QUOTATIONS:
            payload = dict(
                quote=f"Test {identifier}.",
                language="de",
                link=f"https://www.zitat-service.de/de/quotations/{identifier}",
                authorName="Testautor",
            )
        elif provider == SocialProvider.WITZAPI:
            payload = dict(
                language="de",
                text=f"Test {identifier}? Antwort {identifier}."
                if category == SocialCategory.TWO_PARTS
                else f"Test {identifier}.",
            )
        content = (
            None
            if fail
            else prepare_social_content(category, payload, provider=provider)
        )
        self.clock.now += 10
        self.result = SocialFetchResult(
            token,
            category,
            content,
            failure="temporary" if fail else None,
            retry_at=self.clock.now + 60 if fail else None,
        )

    def close(self) -> None:
        self.closed = True


def quote_payload(identifier: int = 1) -> dict[str, Any]:
    return dict(
        quote="Der Zweifel ist der Weisheit Anfang.",
        language="de",
        link=f"https://www.zitat-service.de/de/quotations/{identifier}",
        authorName="René Descartes",
        authorId=262,
        authorLink="https://de.wikipedia.org/wiki/Ren%C3%A9_Descartes",
        source="Test-Ausgabe",
        sourceLink="https://example.org/original",
    )


def quotation(payload: dict[str, Any]):
    return prepare_social_content(
        SocialCategory.SINGLE, payload, provider=SocialProvider.QUOTATIONS
    )
