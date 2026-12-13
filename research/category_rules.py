"""Offline title and breadcrumb rules from the supplied Duet Step 1 handoff."""
import re

CATEGORIES = ["shampoo", "conditioner", "body wash", "lotion", "oils", "deodorant", "body mist", "laundry"]

SMELL = re.compile(
    r"\b(smell\w*|scent\w*|unscented|fragran\w*|aroma\w*|odou?r\w*|perfum\w*|stinks?|stinky|whiff|notes? of)\b",
    re.I)
SENT_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+|<br\s*/?>", re.I)

# Named scents used to tell scent variants apart. Generic words (fresh, clean, original, sweet)
# are left out on purpose: they don't name a variant.
SCENT_TERMS = sorted({
    "lavender", "coconut", "vanilla", "eucalyptus", "peppermint", "spearmint", "mint", "tea tree",
    "rose", "rosemary", "lemon", "lime", "orange", "grapefruit", "mandarin", "citrus", "bergamot",
    "cucumber", "aloe", "shea", "cocoa butter", "cocoa", "almond", "honey", "oatmeal", "oat",
    "sandalwood", "cedarwood", "cedar", "pine", "juniper", "ocean", "sea salt", "sea breeze", "rain",
    "linen", "cotton", "lilac", "lily", "jasmine", "gardenia", "magnolia", "peony", "cherry blossom",
    "sweet pea", "hibiscus", "orchid", "freesia", "apple", "pear", "peach", "mango", "pineapple",
    "watermelon", "strawberry", "raspberry", "blueberry", "berry", "cherry", "pomegranate",
    "passion fruit", "papaya", "banana", "fig", "plum", "grape", "cranberry", "pumpkin", "cinnamon",
    "ginger", "clove", "cardamom", "caramel", "brown sugar", "marshmallow", "cotton candy",
    "chocolate", "coffee", "matcha", "green tea", "white tea", "chamomile", "sage", "basil",
    "patchouli", "musk", "amber", "oud", "vetiver", "tobacco", "leather", "charcoal", "argan",
    "jojoba", "avocado", "baby powder", "unscented", "fragrance free", "fragrance-free", "tropical",
}, key=len, reverse=True)
# words that name the same scent count as one ("fragrance free" and "unscented" are not two variants)
SCENT_ALIAS = {"fragrance free": "unscented", "scent free": "unscented", "scentless": "unscented"}
SCENT_RE = re.compile(r"\b(" + "|".join(re.escape(t) for t in SCENT_TERMS) + r")\b", re.I)

PA_RE = re.compile(r'"parent_asin":\s*"([^"]+)"')
ASIN_RE = re.compile(r'"asin":\s*"([^"]+)"')
USER_RE = re.compile(r'"user_id":\s*"([^"]+)"')

# ---------------------------------------------------------------- category rules
EXCLUDE_TITLE = re.compile(
    r"\b(empty|dispensers?|refillable|travel bottles?|organizers?|holders?|brush(es)?|combs?|towels?|"
    r"shower caps?|pets?|dogs?|cats?|puppy|horses?|car wash|carpet|upholstery|sample vials?|"
    r"sunscreen|spf\s?\d*|self[- ]tan\w*|leather (conditioner|cleaner|care|balm)|wood (conditioner|oil|polish|finish|wax)|cutting boards?|butcher block|"
    r"furniture|food grade|eyelash|eyebrow|lash serum|tanning|bronz\w*|foot creams?|cuticle (oil|cream)s?|heels?|car shampoo|"
    r"pressure washer|polish|after ?shave|loofahs?|sponges?|poufs?|scrubbers?|powder puffs?|"
    r"sets?(?! of)|kits?|bundles?|collection:|gift baskets?|spa baskets?|"
    r"lip (tint|gloss|shine|balm|stick|conditioner|mask|butter|repair|scrub|care|plumper)s?|hand sanitizers?|"
    r"waterbed|suppositor\w*|household cleaner|all[- ]purpose cleaner|(detergent|powder|storage) (containers?|bins?)|"
    r"cover case\w*|phone case|scent killer|hunting|tattoo|scar (gel|cream|treatment|remover)s?|after[- ]sun (moisturizing |body )?spray|sunburn|"
    r"trio|room spray|deodorant soaps?|flannel|(?<!as )body powders?|sweat pads?|underarm pads?|hair removal|polysorbate|"
    r"chlorophyll|liquid drops|supplements?|capsules?|softgels?|dryer balls?|gift sets?|lot of|pillow mist|"
    r"ointment|bar soaps?|soap bars?|deodorant bars?|hair dye|grey reducing|gray reducing|socks|gloves|wipes|beard)\b", re.I)
# Amazon category paths that hold no everyday scented product of ours, even when the title says "oil" etc.
EXCLUDE_BC = re.compile(
    r"beard|\bface\b|facial|nail art|nail polish|cuticle|wood|vitamin|supplement|tanning|sunscreen|makeup|"
    r"styling tools|tools & accessories|cleaning tools|accessor|sexual wellness|medication|medical|"
    r"lint|stain|bleach|starch|washing machine|dryer balls|socks|gloves|\blips?\b|\beyes?\b|oral|"
    r"feminine|pet supplies|kitchen|automotive|shoe|foot creams|aromatherapy|home fragrance|candles", re.I)
DRY_SHAMPOO = re.compile(r"dry shampoo", re.I)
SET_RE = re.compile(r"shampoo (&|and) conditioner sets?|hair care sets?", re.I)
TWO_IN_ONE = re.compile(r"2[- ]in[- ]1|3[- ]in[- ]1", re.I)
BROAD_SECTION = re.compile(r"hair care|bath|body|personal care|skin care|deodorant|laundry|household|fragrance", re.I)
NOT_PRODUCT_SECTION = re.compile(r"tools|accessories|appliances|brushes|storage", re.I)
FACE = re.compile(r"\b(face|facial|eye|lip)\b", re.I)


SHAVE_RE = re.compile(r"\b(shave creams?|shaving creams?|shave gels?|pre-?(electric )?shave)\b", re.I)


def classify(cats, title):
    """Return (category, subcategory, source) or (None, reason, source)."""
    bc = " > ".join(cats).lower()
    leaf = (cats[-1] if cats else "").lower()
    t = (title or "").lower()
    if not t:
        return None, "no title", ""
    if DRY_SHAMPOO.search(bc) or DRY_SHAMPOO.search(t):
        return None, "dry shampoo", ""
    if SET_RE.search(bc):
        return None, "shampoo+conditioner set", ""
    if EXCLUDE_TITLE.search(t):
        return None, "title: not an everyday scented product", ""
    if SHAVE_RE.search(t) and not re.search(r"body wash|shower|bath", t):
        return None, "title: shave cream, not an everyday scented product", ""
    if re.search(r"\bshampoo", t) and re.search(r"\bconditioner", t) and not TWO_IN_ONE.search(t):
        return None, "shampoo+conditioner set", ""
    if (re.search(r"\bessential oil\b(?!s)", t)   # a bottle of essential oil, not a body wash "with tea tree essential oil"
            and not re.search(r"shampoo|conditioner|wash|shower gel|lotion|cream|butter|massage|body oil|hair oil|"
                              r"deodorant|mist|spray|detergent|moisturi[sz]er", t)):
        return None, "essential oil (left out)", ""

    # 1) breadcrumb rules
    bc_off = False
    if bc:
        if "essential oil" in bc:
            return None, "essential oil (left out)", "breadcrumb"
        bc_off = bool(EXCLUDE_BC.search(bc))
    if bc and not bc_off:
        if re.search(r"body sprays?|body mists?|fragrance mists?|body splash", bc):
            if re.search(r"\boil\b", t):
                return "oils", "body oil mist", "breadcrumb"
            return "body mist", leaf, "breadcrumb"
        if re.search(r"deodorant|antiperspirant", bc):
            return "deodorant", leaf, "breadcrumb"
        if re.search(r"\bshampoos?\b", leaf) and "&" not in leaf:
            return "shampoo", leaf, "breadcrumb"
        if re.search(r"conditioners?\b", leaf) and "fabric" not in bc and "&" not in leaf:
            return "conditioner", leaf, "breadcrumb"
        if re.search(r"body wash|shower gels?|bath (&|and) shower gels?", bc):
            return "body wash", leaf, "breadcrumb"
        if (re.search(r"body oils?|hair oils?|hair treatment oils?|massage oils?|bath oils?", bc)
                or (leaf == "oils" and "body" in bc)):
            return "oils", leaf, "breadcrumb"
        if "laundry" in bc and re.search(r"detergent|softener|dryer sheets?|scent boost|in-wash|fabric refresh|fabric deodori", bc):
            return "laundry", leaf, "breadcrumb"
        if (re.search(r"lotions?|body butters?|creams?|moisturiz", leaf) and re.search(r"body|hand|bath", bc)
                and not FACE.search(bc)):
            return "lotion", leaf, "breadcrumb"
        if NOT_PRODUCT_SECTION.search(bc) or not BROAD_SECTION.search(bc):
            bc_off = True
    # 2) title rules. Amazon files many products under the wrong path (a body wash under "Face >
    #    Serums"), so a clear product word in the title wins over an off-topic breadcrumb.
    cat, sub, src = classify_title(t)
    if cat is None and bc and bc_off:
        return None, "breadcrumb outside our sections", "breadcrumb"
    if cat == "lotion" and bc_off and not re.search(r"\b(body|hand)\b", t):
        return None, "breadcrumb outside our sections", "breadcrumb"
    if cat and bc_off:
        src = "title (breadcrumb off-topic)"
    return cat, sub, src


def classify_title(t):
    """Title rules: used for empty breadcrumbs, broad sections, and products filed under the wrong path."""
    if re.search(r"deodorant|antiperspirant", t):
        return "deodorant", "", "title"
    if re.search(r"body mist|body spray|fragrance mist|body splash", t):
        if re.search(r"\boil\b", t):
            return "oils", "body oil mist", "title"
        return "body mist", "", "title"
    if re.search(r"body wash|shower gel", t):
        return "body wash", "", "title"
    has_sh, has_co = re.search(r"\bshampoo", t), re.search(r"\bconditioner", t)
    if has_sh and has_co and not TWO_IN_ONE.search(t):
        return None, "shampoo+conditioner set", "title"
    if has_sh:
        return "shampoo", "2-in-1" if has_co else "", "title"
    if has_co and not re.search(r"fabric|air conditioner", t):
        return "conditioner", "", "title"
    if re.search(r"essential oil", t):
        return None, "essential oil (left out)", "title"
    if re.search(r"body oil|hair oil|massage oil|bath oil", t):
        return "oils", "", "title"
    if re.search(r"laundry detergent|laundry pods?|fabric softener|dryer sheets?|scent booster|in-wash scent", t):
        return "laundry", "", "title"
    if re.search(r"body lotion|hand lotion|body butter|body cream|hand cream|\blotion\b", t) and not FACE.search(t):
        return "lotion", "", "title"
    return None, "no rule matched", "title"
