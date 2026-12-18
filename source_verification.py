
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

# ==========================================
# APPROVED PRIMARY SOURCES
# ==========================================

APPROVED_SOURCES = {
    "Federal Reserve": {
        "url": "https://www.federalreserve.gov/feeds/press_monetary.xml",
        "category": "Central Bank",
        "source_type": "Primary"
    }
}


# ==========================================
# RETRIEVE OFFICIAL ANNOUNCEMENTS
# ==========================================

def retrieve_official_evidence(source_name, limit=10):

    if source_name not in APPROVED_SOURCES:
        raise ValueError("Source is not approved.")

    source = APPROVED_SOURCES[source_name]

    try:

        request = urllib.request.Request(
            source["url"],
            headers={
                "User-Agent": "MarketEdgeAI/1.0"
            }
        )

        with urllib.request.urlopen(
            request, timeout=20
        ) as response:

            content = response.read()

        root = ET.fromstring(content)

        evidence = []

        for item in root.findall(".//item")[:limit]:

            publication_date = item.findtext("pubDate")

            try:
                formatted_date = parsedate_to_datetime(
                    publication_date
                ).strftime("%d/%m/%Y")

            except (ValueError, TypeError):
                formatted_date = None

            evidence.append({
                "source": source_name,
                "source_type": source["source_type"],
                "category": source["category"],
                "title": item.findtext("title"),
                "description": item.findtext("description"),
                "url": item.findtext("link"),
                "publication_date": formatted_date,
                "retrieved_at": datetime.now(
                    timezone.utc
                ).isoformat(),
                "verification_status": "Not assessed"
            })

        return {
            "status": "Available" if evidence else "No evidence",
            "source": source_name,
            "evidence": evidence
        }

    except Exception as error:

        return {
            "status": "Unavailable",
            "source": source_name,
            "error_type": type(error).__name__,
            "evidence": []
        }



# ==========================================
# FULL ARTICLE RETRIEVAL
# ==========================================

from bs4 import BeautifulSoup
from urllib.parse import urlparse


def retrieve_article_text(url):

    allowed_domains = {
        "www.federalreserve.gov",
        "federalreserve.gov"
    }

    parsed_url = urlparse(url)

    if (
        parsed_url.scheme != "https"
        or parsed_url.hostname not in allowed_domains
    ):
        return {
            "status": "Rejected",
            "reason": "Source domain not approved.",
            "text": None
        }

    try:

        request = urllib.request.Request(
            url,
            headers={"User-Agent": "MarketEdgeAI/1.0"}
        )

        with urllib.request.urlopen(
            request, timeout=20
        ) as response:

            final_url = urlparse(response.geturl())

            if (
                final_url.scheme != "https"
                or final_url.hostname not in allowed_domains
            ):
                raise ValueError("Unapproved redirect.")

            content = response.read(2_000_000)

        soup = BeautifulSoup(content, "html.parser")

        article = soup.select_one(
            "#article, main article, article, main"
        )

        if article is None:
            raise ValueError("Article content not found.")

        for element in article.select(
            "script, style, nav, footer, header, aside"
        ):
            element.decompose()

        text = article.get_text(
            separator="\n", strip=True
        )

        if len(text) < 100:
            raise ValueError("Insufficient article content.")

        return {
            "status": "Available",
            "url": url,
            "source": "Federal Reserve",
            "source_type": "Primary",
            "retrieved_at": datetime.now(
                timezone.utc
            ).isoformat(),
            "text": text[:25000],
            "truncated": len(text) > 25000
        }

    except Exception as error:

        return {
            "status": "Unavailable",
            "url": url,
            "error_type": type(error).__name__,
            "text": None
        }



# ==========================================
# RELEVANT EVIDENCE SELECTION
# ==========================================

def find_relevant_evidence(event, limit=3):

    if not isinstance(event, str) or not event.strip():
        raise ValueError("Financial event cannot be empty.")

    event_lower = event.lower()

    keywords = {
        "interest rate": 3,
        "rate cut": 3,
        "rate hike": 3,
        "federal funds": 4,
        "monetary policy": 3,
        "fomc": 3,
        "inflation": 2,
        "employment": 2,
        "economic growth": 2,
        "balance sheet": 2
    }

    active_keywords = {
        keyword: weight
        for keyword, weight in keywords.items()
        if keyword in event_lower
    }

    result = retrieve_official_evidence(
        "Federal Reserve", limit=30
    )

    if result["status"] != "Available":
        return result

    ranked_evidence = []

    for item in result["evidence"]:

        searchable_text = (
            (item.get("title") or "") + " " +
            (item.get("description") or "")
        ).lower()

        score = sum(
            weight
            for keyword, weight in active_keywords.items()
            if keyword in searchable_text
        )

        if "rate" in event_lower:

            if "fomc statement" in searchable_text:
                score += 5

            if "discount rate" in searchable_text:
                score -= 3

        if score > 0:

            ranked_evidence.append({
                **item,
                "relevance_score": score
            })

    ranked_evidence.sort(
        key=lambda item: item["relevance_score"],
        reverse=True
    )

    selected_evidence = []

    for item in ranked_evidence[:limit]:

        article = retrieve_article_text(item["url"])

        selected_evidence.append({
            **item,
            "article_status": article["status"],
            "article_text": article.get("text"),
            "truncated": article.get("truncated")
        })

    return {
        "status": (
            "Available" if selected_evidence
            else "No relevant evidence"
        ),
        "evidence": selected_evidence
    }

# ==========================================
# CLAIM VERIFICATION: FED POLICY RATE DECISIONS
# ==========================================
import re


def _normalise(text):
    return ' '.join(text.split())



from fractions import Fraction


def _date(value):
    for fmt in ('%d/%m/%Y', '%Y-%m-%d', '%d %B %Y', '%B %d, %Y', '%d %b %Y', '%b %d, %Y'):
        try:
            return datetime.strptime(value, fmt).strftime('%d/%m/%Y')
        except ValueError:
            pass
    return None


def _dates(text):
    pattern = r'\b(?:\d{1,2}/\d{1,2}/\d{4}|\d{4}-\d{2}-\d{2}|\d{1,2} [A-Za-z]+ \d{4}|[A-Za-z]+ \d{1,2}, \d{4})\b'
    return {d for m in re.findall(pattern, text) if (d := _date(m))}


def _number(value):
    value = value.lower().strip()
    words = {'one-quarter': .25, 'a quarter': .25, 'one-half': .5, 'a half': .5, 'three-quarters': .75, 'one': 1}
    if value in words:
        return words[value]
    if '-' in value:
        whole, fraction = value.split('-', 1)
        return float(whole) + float(Fraction(fraction))
    return float(Fraction(value))


_NUM = r'(?:one-quarter|a quarter|one-half|a half|three-quarters|one|\d+-\d+/\d+|\d+/\d+|\d+(?:\.\d+)?)'


def verify_claims(event, event_date=None, hypothetical=False):
    """Conservative verification of explicit dated Fed policy decisions."""
    if not isinstance(event, str) or not event.strip():
        raise ValueError('Financial event cannot be empty.')
    dates = _dates(event)
    if event_date is not None:
        parsed = _date(event_date)
        if not parsed:
            raise ValueError('Unsupported event date.')
        dates.add(parsed)
    event_date = next(iter(dates)) if len(dates) == 1 else None
    result = {'event': event, 'event_date': event_date, 'claims': [], 'evidence': [], 'verification_status': 'Unverified'}
    def add(claim, status, reason, citation=None):
        result['claims'].append(dict(claim=claim, status=status, reason=reason, citation=citation))
    if hypothetical or re.search(r'\b(if|suppose|hypothetical|imagine|scenario|would|could|might)\b', event, re.I):
        add(event, 'Hypothetical', 'Conditional or scenario wording; not verified as an actual event.')
        result['verification_status'] = 'Hypothetical'
        return result
    # Restrict verification to direct, affirmative Fed decision wording.
    subject = r'\b(?:the\s+)?(?:federal reserve|fed|fomc)\s+(?:unexpectedly\s+|surprisingly\s+)?'
    hold = re.search(subject + r'(?:held|maintained|kept|left)\s+(?:its\s+)?(?:interest rates|rates|the federal funds rate)(?:\s+unchanged)?(?=\s*(?:[.,;]|$|on\b|at\b))', event, re.I)
    change = re.search(subject + r'(cut|lowered|reduced|raised|hiked|increased)\s+(?:its\s+)?(?:interest rates|rates|the federal funds rate)\s+by\s+(\d+(?:\.\d+)?)\s*(basis points|bps|bp|percentage points?)\b', event, re.I)
    if (not hold and not change) or (hold and change) or re.search(r'\b(discount rate|reserve requirements|denied|not|false|rumou?r)\b', event, re.I):
        add(event, 'Unverified', 'Outside the supported affirmative Fed policy-rate claim format.')
        return result
    direction, amount = 'hold', 0.0
    if change:
        direction = 'cut' if change[1].lower() in ('cut','lowered','reduced') else 'raise'
        amount = float(change[2]) * (100 if change[3].lower().startswith('percentage') else 1)
    status, citation = 'Unverified', None
    reason = 'An explicit, unambiguous event date is required.'
    observations = []
    if event_date:
        feed = retrieve_official_evidence('Federal Reserve', limit=100)
        matches = [x for x in feed['evidence'] if x['publication_date'] == event_date and 'fomc statement' in (x['title'] or '').lower()]
        reason = 'No matching dated FOMC statement in the available feed.'
        for item in matches:
            article = retrieve_article_text(item['url'])
            result['evidence'].append({**item, 'article_status': article['status']})
            if article['status'] != 'Available':
                continue
            text = _normalise(article['text'])
            prefix = r'\b(?:the\s+)?committee\s+(?:decided|voted)\s+to\s+'
            target = r'\s+the target range for the federal funds rate'
            patterns = [(prefix + r'(?:maintain|keep|leave)' + target, 'hold'), (prefix + r'(lower|reduce|raise|increase)' + target + r'\s+by\s+(' + _NUM + r')\s*(percentage points?|basis points?)\b', 'change')]
            for pattern, kind in patterns:
                for m in re.finditer(pattern, text, re.I):
                    d, b = 'hold', 0.0
                    if kind == 'change':
                        d = 'cut' if m[1].lower() in ('lower','reduce') else 'raise'
                        b = _number(m[2]) * (100 if m[3].lower().startswith('percentage') else 1)
                    # Include target range where explicitly stated.
                    tail = re.match(r'\s+(?:at|to|of)\s+(' + _NUM + r')\s+to\s+(' + _NUM + r')\s+percent\b', text[m.end():], re.I)
                    quote = m[0] + (tail[0] if tail else '')
                    c = {'url': item['url'], 'publication_date': event_date, 'quote': quote}
                    if tail:
                        c['target_range_percent'] = [_number(tail[1]), _number(tail[2])]
                    observations.append((d,b,c))
        distinct = {(d,b) for d,b,c in observations}
        if len(distinct)>1:
            status, reason = 'Conflicting', 'Retrieved decision passages disagree.'
        elif observations:
            d,b,citation = observations[0]
            status = 'Verified' if (d,b)==(direction,amount) else 'Incorrect'
            reason = f'Dated official statement reports {d} ({b:g} basis points).'
        elif matches:
            reason = 'Matching statement found, but supported decision wording was not extracted.'
    add(f'Federal Reserve policy rate {direction} ({amount:g} basis points)', status, reason, citation)
    if re.search(r'\b(unexpected\w*|surpris\w*)\b', event, re.I):
        add('Decision was unexpected', 'Unverified', 'Requires dated pre-decision market expectations.')
    add(event, 'Unverified', 'Full original wording and additional claims require separate assessment.')
    result['verification_status'] = 'Partially verified' if status == 'Verified' else status
    return result
