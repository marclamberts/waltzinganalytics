"""Scrape Transfermarkt goalkeeper profiles (club, age, height, foot, market value, contract)
for a given league and fuzzy-match to Opta GK names.
"""
from __future__ import annotations

import re
import time
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

import pandas as pd
import requests
from bs4 import BeautifulSoup

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}

LEAGUE_TM_URLS: dict[str, str] = {
    "Eredivisie 2026-2027": "https://www.transfermarkt.com/eredivisie/startseite/wettbewerb/NL1/plus/?saison_id=2026",
    "Jupiler Pro League 2026-2027": "https://www.transfermarkt.com/jupiler-pro-league/startseite/wettbewerb/BE1/plus/?saison_id=2026",
}


def _norm_name(s: str) -> str:
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9 ]", "", s.lower()).strip()


def parse_market_value_eur(raw: str) -> float:
    """Convert Transfermarkt strings like '€2.50m' or '€400k' to numeric EUR."""
    if not raw:
        return 0.0
    txt = raw.lower().replace("€", "").replace(",", "").strip()
    m = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*([mk]?)", txt)
    if not m:
        return 0.0
    val = float(m.group(1))
    unit = m.group(2)
    if unit == "m":
        return val * 1_000_000.0
    if unit == "k":
        return val * 1_000.0
    return val


def _get_soup(session: requests.Session, url: str) -> BeautifulSoup:
    for attempt in range(3):
        resp = session.get(url, headers=HEADERS, timeout=25)
        if resp.status_code == 200:
            return BeautifulSoup(resp.text, "lxml")
        time.sleep(2 * (attempt + 1))
    resp.raise_for_status()
    return BeautifulSoup("", "lxml")


def scrape_league_gks(league_name: str, cache_path: Path | None = None) -> pd.DataFrame:
    """Scrape all goalkeepers from Transfermarkt for `league_name`."""
    if league_name not in LEAGUE_TM_URLS:
        raise ValueError(f"Unsupported Transfermarkt league: {league_name}")

    url = LEAGUE_TM_URLS[league_name]
    session = requests.Session()
    soup = _get_soup(session, url)

    # Extract club links from league table (#yw1)
    clubs: list[tuple[str, str]] = []
    seen_urls: set[str] = set()
    for a in soup.select("table.items td.hauptlink a[href*='/startseite/verein/']"):
        href = a.get("href", "")
        cname = a.get_text(strip=True)
        if href and cname and href not in seen_urls:
            seen_urls.add(href)
            # Convert /startseite/verein/<id>/saison_id/2026 -> /kader/verein/<id>/saison_id/2026/plus/1
            kader_href = href.replace("/startseite/", "/kader/")
            if "/plus/1" not in kader_href:
                kader_href = kader_href.rstrip("/") + "/plus/1"
            clubs.append((cname, "https://www.transfermarkt.com" + kader_href))

    rows: list[dict[str, Any]] = []
    for cname, curl in clubs:
        try:
            csoup = _get_soup(session, curl)
        except Exception:
            continue
        for tr in csoup.select("table.items > tbody > tr"):
            pos_td = tr.select_one("td.posrela table tr:nth-of-type(2) td")
            pos_txt = pos_td.get_text(strip=True) if pos_td else ""
            if "goalkeeper" not in pos_txt.lower():
                continue

            name_a = tr.select_one("td.posrela td.hauptlink a")
            if not name_a:
                continue
            pname = name_a.get_text(strip=True)
            purl = "https://www.transfermarkt.com" + name_a.get("href", "")

            tds = tr.find_all("td", recursive=False)
            # Typical Transfermarkt /kader/plus/1 columns:
            # 0: number, 1: player+pos, 2: dob (age), 3: nat, 4: height, 5: foot, 6: joined, 7: prev club, 8: contract, 9: market value
            age = None
            dob = ""
            height_cm = None
            foot = ""
            contract = ""
            mv_raw = ""
            nationality = ""

            for td in tds:
                txt = td.get_text(" ", strip=True)
                # Age pattern: "Aug 14, 1998 (28)"
                m_age = re.search(r"\((\d{2})\)$", txt)
                if m_age and not age:
                    age = int(m_age.group(1))
                    dob = re.sub(r"\s*\(\d{2}\)$", "", txt).strip()
                # Height pattern: "1,91 m" or "1.91 m"
                m_ht = re.search(r"(\d)[,.](\d{2})\s*m", txt)
                if m_ht and not height_cm:
                    height_cm = int(m_ht.group(1)) * 100 + int(m_ht.group(2))
                if txt.lower() in ("right", "left", "both"):
                    foot = txt.capitalize()
                if re.match(r"^[A-Z][a-z]{2}\s+\d{1,2},\s+\d{4}$", txt) or re.match(r"^\d{2}\.\d{2}\.\d{4}$", txt):
                    # Keep the later date as contract expiry (joined comes before contract)
                    contract = txt
                if "€" in txt or txt == "-":
                    if "€" in txt:
                        mv_raw = txt

            nat_imgs = tr.select("img.flaggenrahmen")
            if nat_imgs:
                nationality = ", ".join(
                    dict.fromkeys(img.get("title", "") for img in nat_imgs if img.get("title"))
                )

            rows.append(
                {
                    "tm_name": pname,
                    "tm_club": cname,
                    "tm_age": age,
                    "tm_dob": dob,
                    "tm_nationality": nationality,
                    "tm_height_cm": height_cm,
                    "tm_foot": foot,
                    "tm_contract": contract,
                    "tm_market_value_raw": mv_raw or "€0",
                    "tm_market_value_eur": parse_market_value_eur(mv_raw),
                    "tm_url": purl,
                }
            )
        time.sleep(0.35)

    df = pd.DataFrame(rows).drop_duplicates(subset=["tm_url"]).reset_index(drop=True)
    if cache_path is not None and not df.empty:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(cache_path, index=False)
    return df


def match_opta_to_tm(opta_names: list[str], tm_df: pd.DataFrame) -> pd.DataFrame:
    """Match Opta GK names (e.g. 'M. ter Stegen', 'R. Koeman') to Transfermarkt full names."""
    if tm_df.empty:
        return pd.DataFrame({"gk_name": opta_names})

    tm_records = tm_df.to_dict(orient="records")
    matched_rows: list[dict[str, Any]] = []

    for opta_name in opta_names:
        norm_opta = _norm_name(opta_name)
        parts = norm_opta.split()
        first_init = parts[0][0] if parts else ""
        last_part = " ".join(parts[1:]) if len(parts) > 1 else norm_opta

        best_score = -1.0
        best_rec: dict[str, Any] | None = None

        for rec in tm_records:
            tm_norm = _norm_name(rec["tm_name"])
            tm_parts = tm_norm.split()
            tm_first = tm_parts[0] if tm_parts else ""
            # Check suffix match on surname(s)
            surname_sim = SequenceMatcher(None, last_part, " ".join(tm_parts[1:]) if len(tm_parts) > 1 else tm_norm).ratio()
            if tm_norm.endswith(last_part) and len(last_part) >= 4:
                surname_sim = max(surname_sim, 0.96)
            init_bonus = 0.15 if (first_init and tm_first.startswith(first_init)) else -0.25
            # Special case: "R. Koeman" -> "Ronald Koeman Jr."
            if last_part and last_part in tm_norm:
                surname_sim = max(surname_sim, 0.92)
            score = surname_sim + init_bonus
            if score > best_score:
                best_score = score
                best_rec = rec

        if best_rec is not None and best_score >= 0.72:
            matched_rows.append({"gk_name": opta_name, "tm_match_score": round(best_score, 3), **best_rec})
        else:
            matched_rows.append({"gk_name": opta_name, "tm_match_score": round(best_score, 3)})

    return pd.DataFrame(matched_rows)
