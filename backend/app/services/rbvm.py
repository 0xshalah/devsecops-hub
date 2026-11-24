from dataclasses import dataclass
import httpx

from app.core.config import settings

EXPOSURE_WEIGHTS: dict[str, float] = {
    "internet_facing_prod": 1.0,
    "internal_prod": 0.75,
    "staging": 0.45,
    "dev": 0.25,
}


@dataclass(frozen=True)
class RiskScore:
    cvss_score: float
    epss_score: float
    is_kev: bool
    asset_exposure: str
    composite_risk_score: float
    priority_band: str


def compute_risk_score(
    cvss_score: float,
    epss_score: float,
    is_kev: bool,
    asset_exposure: str = "internal_prod",
) -> RiskScore:
    cvss_norm = min(max(cvss_score, 0.0), 10.0) / 10.0
    epss_norm = min(max(epss_score, 0.0), 1.0)
    exp_weight = EXPOSURE_WEIGHTS.get(asset_exposure, 0.75)
    kev_bonus = 25.0 if is_kev else 0.0

    raw = (cvss_norm * 35.0) + (epss_norm * 30.0) + (exp_weight * 15.0) + kev_bonus
    composite = round(min(raw, 100.0), 2)

    if is_kev or composite >= 80.0:
        band = "P0_CRITICAL"
    elif composite >= 60.0:
        band = "P1_HIGH"
    elif composite >= 35.0:
        band = "P2_MEDIUM"
    else:
        band = "P3_LOW"

    return RiskScore(
        cvss_score=cvss_score,
        epss_score=epss_score,
        is_kev=is_kev,
        asset_exposure=asset_exposure,
        composite_risk_score=composite,
        priority_band=band,
    )


async def fetch_epss_scores(cves: list[str], timeout: float = 10.0) -> dict[str, float]:
    unique = sorted({c.upper() for c in cves if c})
    if not unique:
        return {}
    async with httpx.AsyncClient(timeout=timeout) as client:
        resp = await client.get(settings.epss_api_url, params={"cve": ",".join(unique)})
        resp.raise_for_status()
        data = resp.json().get("data") or []
    return {row["cve"].upper(): float(row["epss"]) for row in data if "cve" in row and "epss" in row}


async def fetch_cisa_kev_set(timeout: float = 15.0) -> set[str]:
    async with httpx.AsyncClient(timeout=timeout) as client:
        resp = await client.get(settings.cisa_kev_url)
        resp.raise_for_status()
        vulns = resp.json().get("vulnerabilities") or []
    return {str(v["cveID"]).upper() for v in vulns if v.get("cveID")}
