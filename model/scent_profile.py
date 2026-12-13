"""Scent vocabulary and sparse vectors shared by the app and offline experiments."""
import math
import re
import unicodedata

# Accord groupings are editorial priors, never concentrations or ingredients.
GROUPS = {
    'citrus': 'lemon|lime|bergamot|orange|blood orange|grapefruit|mandarin|tangerine|yuzu|citron|lemon verbena|lemongrass|litsea cubeba|orange zest',
    'herbal': 'lavender|mint|spearmint|peppermint|tea tree|eucalyptus|basil|sage|thyme|rosemary|chamomile|aloe|camphor|clary sage|tea|green tea|white tea|matcha',
    'green': 'cucumber|bamboo|grass|banana leaf|fig leaf|green apple|cactus|juniper',
    'floral': 'rose|rose water|rose hips|peony|gardenia|geranium|violet|iris|orchid|magnolia|freesia|lotus|lilac|lily|hibiscus|wildflowers|tulip|cherry blossom|plum blossom|daisy|sakura blossom|sweet pea|narcissus|honeysuckle|ylang ylang|vanilla orchid|french lavender',
    'white floral': 'jasmine|tuberose|orange blossom|white lily|lily of the valley|tiare flower|neroli|frangipani',
    'woody': 'sandalwood|cedar|pine|oak|balsam fir|fir|hinoki|driftwood|palo santo|cypress|oud|teak|evergreen cypress|birch|mahogany|santal',
    'earthy': 'patchouli|moss|vetiver|oakmoss',
    'spicy': 'black pepper|pink pepper|cardamom|ginger|clove|cinnamon|saffron|star anise|nutmeg',
    'amber': 'incense|benzoin|myrrh|resin|frankincense',
    'gourmand': 'vanilla|honey|sugar|brown sugar|tonka|caramel|coffee|cocoa|cocoa butter|chocolate|marshmallow|cotton candy|maple|sweet rice milk|pumpkin|oatmeal|cream soda',
    'nutty': 'pistachio|almond|macadamia nut|shea|hazelnut',
    'tropical': 'coconut|pineapple|mango|passion fruit|guava|banana|papaya|dragon fruit|kiwi|starfruit',
    'fruity': 'apple|pear|peach|apricot|plum|raspberry|strawberry|lychee|cherry|pomegranate|berry|fig|cassis|watermelon|cranberry|blueberry|grape|blackberry|red berries|melon|dark fruits|orchard fruits',
    'aquatic': 'ocean|ocean air|rain|sea salt|sea breeze|water|sand|aqua',
    'clean': 'linen|cotton|soap|tide original|spring meadow|clean breeze|fresh burst|fresh botanical|clean burst|daybreak fresh|refreshing breeze|april fresh|spring renewal',
    'musky': 'musk|white musk|cashmere',
    'powdery': 'baby powder|talc',
    'smoky': 'leather|tobacco|wood fire',
    'boozy': 'rum|vodka|whiskey|champagne',
}
PARENT = {n:a for a,values in GROUPS.items() for n in values.split('|')}
ACCORDS = set(GROUPS) | set(('fresh|sweet|warm spicy|fresh spicy|soft spicy|aromatic|ozonic|marine|yellow floral|'
                             'lactonic|balsamic|aldehydic|mossy|salty|metallic|mineral|sour|savory|conifer|'
                             'animalic|airy|creamy|soapy|zesty|resinous').split('|'))
ALIASES = {'cedarwood':'cedar','cacao':'cocoa','pink peppercorn':'pink pepper','passionfruit':'passion fruit',
           'white florals':'white floral','white flower':'white floral','wild flower':'wildflowers',
           'tulips':'tulip','spice':'spicy','rose oil':'rose','anis':'star anise','tonka bean':'tonka',
           'fresh scent':'fresh','spring and renewal':'spring renewal','french lavender':'lavender',
           'santal':'sandalwood','rosewater':'rose water','shea butter':'shea','lemons':'lemon',
           'ocean breeze':'sea breeze','cocoanut':'coconut','lavandin':'lavender','roses':'rose',
           'lilies':'lily','oranges':'orange','berries':'berry','peppercorn':'black pepper',
           'ylangylang':'ylang ylang','beeswax':'honey'}
VOCAB = set(PARENT) | ACCORDS | set(ALIASES)
MATCH = re.compile(r'\b(?:'+'|'.join(map(re.escape,sorted(VOCAB,key=lambda x:(-len(x),x))))+r')\b')
NO_SCENT = re.compile(r'\b(?:unscented|fragrance free|scent free|no added fragrance|unperfumed)\b')


def normalize(text):
    s = unicodedata.normalize('NFKD', text or '').encode('ascii','ignore').decode().lower()
    return ' '.join(re.findall('[a-z]+',s))


def extract(text):
    return {ALIASES.get(t,t) for t in MATCH.findall(normalize(text))}


def vector(terms, intensity=None):
    """Map evidence strengths to a unit vector. Related notes share accord coordinates."""
    v={}
    for term,weight in terms.items():
        if not weight:
            continue
        if term in ACCORDS:
            key='accord/'+term
            v[key]=max(v.get(key,0),weight)
        else:
            v['note/'+term]=weight
            if term in PARENT:
                key='accord/'+PARENT[term]
                v[key]=max(v.get(key,0),.55*weight)
    if intensity and v:
        v['strength/'+intensity]=.25
    length=math.sqrt(sum(x*x for x in v.values()))
    return {k:v[k]/length for k in sorted(v)}


def app_vector(item):
    terms={}
    for label in item.get('notes',[]):
        term=normalize(label)
        if term:
            terms[ALIASES.get(term,term)]=1.
    return vector(terms)


def similarity(x,y):
    if len(x)>len(y):
        x,y=y,x
    return sum(v*y.get(k,0.) for k,v in x.items())


def adapt(prior, category, embedding, history):
    """Fixed-penalty partial pooling of prior residuals, from broad to specific.

    History contains (category, vector, actual - prior, reliability). Each
    smaller group estimates only what the broader group did not explain.
    All residuals and the prior must be on the same scale.
    """
    if not history:
        return prior
    broad=sum(r*w for c,v,r,w in history)/(5+sum(w for c,v,r,w in history))
    local=[(r,w) for c,v,r,w in history if c==category]
    context=sum((r-broad)*w for r,w in local)/(6+sum(w for r,w in local))
    neighbors=[(c,r,w*max(0.,similarity(embedding,v))**2) for c,v,r,w in history]
    note=sum((r-broad-(context if c==category else 0))*w for c,r,w in neighbors)/(3+sum(w for c,r,w in neighbors))
    within=[(r,w) for c,r,w in neighbors if c==category]
    interaction=sum((r-broad-context-note)*w for r,w in within)/(2+sum(w for r,w in within))
    return prior+broad+context+note+interaction
