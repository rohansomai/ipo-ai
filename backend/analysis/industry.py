"""One industry tag per issue from a fixed list, set by rules from the company name, the peers the prospectus names and the business
summary near the front of the prospectus. The tag is a label for grouping, never a judgement; 'Other' when nothing clearly fits."""
import re

# (tag, patterns). Each pattern hit scores 1; a hit in the company name or a peer name scores 3. Highest score wins, ties go to the earlier tag.
INDUSTRIES = [
    ("Banks and lenders", r"\bnbfc\b|non-banking financial|housing finance|microfinance|gold loan|vehicle finance|lending|\bbank\b|small finance|credit card|loans? against property"),
    ("Insurance and broking", r"insurance|reinsur|stock broking|broking|depository|asset management|wealth management"),
    ("Pharma and healthcare", r"pharma|formulation|\bapi\b|drug|healthcare|hospital|diagnostic|medical|medtech|biotech|laborator|therapeutic|dental"),
    ("Chemicals", r"chemical|specialty chem|agrochem|pesticide|dye|pigment|polymer|fertili[sz]er"),
    ("Capital goods and engineering", r"transformer|switchgear|engineering|machinery|machine tool|\bcnc\b|forging|casting|bearing|pump|valve|gear|capital goods|industrial equipment|automation|electrical equipment"),
    ("Auto and ancillaries", r"automotive|automobile|auto component|auto ancillar|tyre|tire|two-wheeler|electric vehicle|\bev\b|vehicle components"),
    ("Infrastructure and construction", r"infrastructure|construction|epc\b|road|railway|rail |wagon|real estate|realty|housing|cement|building material|steel|pipes|tubes"),
    ("Power and energy", r"power|solar|renewable|energy|oil and gas|petroleum|\bgas\b|coal|battery|wind"),
    ("Consumer and retail", r"consumer|fmcg|retail|apparel|garment|footwear|jewel|furniture|home appliance|fans?\b|lighting|food|restaurant|beverage|packaged|hygiene|baby|diaper|wipes|personal care|cosmetic|e-commerce"),
    ("Travel, hotels and leisure", r"hotel|travel|tourism|resort|aviation|airline|leisure|hospitality"),
    ("Technology and services", r"software|information technology|\bit services\b|saas|digital|cloud|data centre|fintech|internet|platform|bpo|consulting"),
    ("Logistics and transport", r"logistic|shipping|freight|supply chain|warehous|transport|courier"),
    ("Textiles and materials", r"textile|yarn|fabric|spinning|paper|packaging|plastic|rubber|glass|ceramic"),
    ("Metals and mining", r"metal|aluminium|copper|forging|recycl|mining|alloy|ferro"),
    ("Media and education", r"media|broadcast|entertainment|education|school|learning"),
    ("Agri and food processing", r"agri|seed|dairy|rice|sugar|edible oil|fisher|aqua|tea\b|coffee"),
]
OTHER = "Other"


_SELF = re.compile(r"[^.]{0,200}\b(?:we are an?|our company is an?|we are engaged|is engaged in|engaged in the business|we operate|we manufacture|we provide|we offer)\b[^.]{0,300}\.", re.I)


def business_sentences(pages, first=10, last=70, limit=10):
    """The first few sentences in which the company describes itself, from the front of the prospectus (boilerplate about banks and
    loans elsewhere would otherwise swamp the scoring)."""
    text = re.sub(r"\s+", " ", " ".join(pages[first:last]))
    return " ".join(m.group(0) for m in list(_SELF.finditer(text))[:limit])


def industry_tag(company, peers, text, lender=False):
    """Returns {'tag', 'score', 'runner_up'}. company: the issuer's name; peers: list of peer names; text: the company's own business
    sentences (see business_sentences). A lender, as the analysis run decides, is always 'Banks and lenders'; no other issue is."""
    if lender:
        return {"tag": INDUSTRIES[0][0], "score": 99, "runner_up": None}
    scores = []
    blob_names = " ".join([company or ""] + list(peers or []))
    for tag, rx in INDUSTRIES[1:]:
        s = 3 * len(re.findall(rx, blob_names, re.I)) + min(len(re.findall(rx, text or "", re.I)), 12)
        scores.append((s, tag))
    ranked = sorted(scores, key=lambda x: (-x[0], [t for t, _ in INDUSTRIES].index(x[1])))
    best, second = ranked[0], ranked[1]
    if best[0] < 4:
        return {"tag": OTHER, "score": best[0], "runner_up": best[1] if best[0] else None}
    return {"tag": best[1], "score": best[0], "runner_up": second[1] if second[0] else None}
