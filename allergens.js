// The allergen words, used here by diet.js and in Python by ingredient_tracker/allergens.py.
// no: the label lists it. maybe: could go either way. ignore: look-alikes to take out first, by name from "alike" or as a pattern.
export default {
 "denied": "\\bfree (?:of|from) (?:(?:milk|dairy|lactose|casein|eggs?|fish|(?:crustacean )?shellfish|(?:tree )?nuts?|peanuts?|wheat|gluten|soy(?:beans?)?|sesame|corn)\\b(?:,? (?:and |or )?|,)?)+|\\bfree (?:of|from)\\b[^.;:,(]*|\\b(?:contains? no|no added|without|does not contain)\\b[^.;:,(]*|\\b[\\w]+[- ]free\\b",
 "traces": "(?:may (?:also )?contain|\\b(?:(?:made|produced|manufactured|processed|packaged|packed|prepared|baked|roasted) (?:in|on|with|using) [^.,(]*(?:facility|equipment|plant|line|machinery)|shared (?:equipment|facility)|used to (?:pack|process|make|handle)|(?:facility|equipment|plant|lines?|machinery) (?:that|which|where|also)))\\b(?:[^.()]|\\((?:[^()]|\\([^()]*\\))*\\))*",
 "alike": {
  "milk": "\\b(?:coconut|almond|soy|soya|oat|rice|cashew|hemp|pea|macadamia|walnut|pistachio|hazelnut|peanut|nut|flax|sunflower|sesame|plant|plant[- ]based|vegan|dairy[- ]free|non[- ]?dairy)[- ]?(?:milk|cream|creamer|butter|yogurt|cheese)\\b|\\b(?:soymilk|almondmilk|oatmilk|coconutmilk|cashewmilk)\\b|\\b(?:cocoa|shea|apple|pumpkin|cookie|mango|seed|kokum) butter\\b|\\bbutter (?:beans?|lettuce)\\b|\\bcream of (?:tartar|wheat|rice|coconut)\\b|\\bcream(?:ed)? corn\\b|\\bmilk thistle\\b|\\bnon[- ]?dairy\\b|\\bcream soda\\b|\\bbread (?:&|and|'?n'?) ?butters?\\b|\\bwater kefir\\b|\\bvegan (?:\\w+[- ]){0,2}(?:cheddar|mozzarella|parmesan|parmezan|cheese|butter|cream|yogurt|milk)\\b|\\b(?:cheddar|mozzarella|parmesan|cheese|butter|cream|milk) flavou?r \\(vegan[^)]*\\)|\\bice cream stabilizers?\\b|\\bkefir cultures?\\b|\\bnot from (?:milk|dairy)\\b|\\bvegan ghee\\b|\\bbaby butter\\b",
  "meat": "\\b(?:vegan|vegetarian|veggie|meatless|plant[- ]based|imitation|meat[- ]free)\\s+(?:\\w+\\s+)?(?:beef|pork|ham|bacon|veal|lamb|mutton|goat meat|bison|venison|elk|rabbit|chicken|turkey|duck|goose|poultry|sausage|salami|pepperoni|prosciutto|pancetta|chorizo|bologna|pastrami|liver|meat|meatballs?|fish|salmon|tuna|cod|anchov(?:y|ies)|tilapia|pollock|haddock|halibut|sardines?|mackerel|trout|catfish|swordfish|sea bass|snapper|mahi|herring|surimi|caviar|roe|flounder|sole fillets?)\\b|\\bcoconut meat\\b|\\bduck sauce\\b|\\bturkey red\\b|\\bmeat (?:substitute|alternative|analogue)\\b|\\boyster (?:mushrooms?|crackers?)\\b|\\bcrab ?apples?\\b",
  "flour": "\\b(?:rice|corn|maize|almond|oat|coconut|tapioca|cassava|potato|chick ?pea|garbanzo|garbanzo bean|bean|lentil|pea|sorghum|millet|soy|soya|buckwheat|quinoa|teff|amaranth|banana|plantain|arrowroot|peanut|nut|flax(?:seed)?|chestnut|masa|yam|green lentil|navy bean|fava bean)s? flours?\\b",
  "soy oil": "\\bsoy(?:a| ?be ?ans?)?(?:[ ,/&]+(?:and|or|high|oleic|partially|fully|hydrogenated|modified|refined|interesterified|canola|palm|kernel|corn|cottonseed|sunflower|safflower|olive|peanut|coconut|rapeseed|vegetable|sesame|rice|bran))*[ ,/&]+(?:oils?|shortening)\\b|\\b(?:oils?|shortening)(?: blend)?\\W{0,3}[(\\[](?=[^()\\[\\]]*\\bsoy)(?:(?!lecithin|protein|flour)[^()\\[\\]])*[)\\]]"
 },
 "allergens": {
  "milk": {
   "label": "Milk",
   "no": "\\b(?:milk|milkfat|buttermilk|cream|creme|butter|butterfat|butteroil|cheeses?|whey|casein|caseinates?|lactose|lactalbumin|yogh?urt|ghee|curds?|custard|kefir|dairy|cheddar|mozzarella|parmesan|parm[ai]g+iano|romano|ricotta|feta|queso|quark|dulce de leche)\\b",
   "maybe": "\\b(?:chocolate(?! liquor)|margarine|creamer)\\b",
   "ignore": [
    "milk",
    "\\bbutter flavou?r(?:ing)?\\b"
   ]
  },
  "egg": {
   "label": "Eggs",
   "no": "\\b(?:eggs?|egg whites?|egg yolks?|albumen|ovalbumin|mayonnaise|meringue)\\b",
   "ignore": [
    "\\b(?:vegan|eggless) mayonnaise\\b",
    "\\begg rolls?\\b"
   ]
  },
  "fish": {
   "label": "Fish",
   "no": "\\b(?:fish|bonito|katsuobushi|eel|perch|whiting|swai|basa|salmon|tuna|cod|anchov(?:y|ies)|tilapia|pollock|haddock|halibut|sardines?|mackerel|trout|catfish|swordfish|sea bass|snapper|mahi|herring|surimi|caviar|roe|flounder|sole fillets?)\\b",
   "maybe": "\\b(?:worcestershire(?: sauce)?)\\b",
   "ignore": [
    "meat"
   ]
  },
  "shellfish": {
   "label": "Shellfish",
   "no": "\\b(?:shrimps?|prawns?|crabs?|crabmeat|lobsters?|crayfish|crawfish|krill|langoustines?|clams?|oysters?|mussels?|scallops?|squid|calamari|cuttlefish|cephalopods?|octopus)\\b",
   "ignore": [
    "meat",
    "\\bmushrooms? \\([^)]*\\)"
   ]
  },
  "treenut": {
   "label": "Tree nuts",
   "no": "\\b(?:almonds?|almondmilk|cashews?|walnuts?|pecans?|pistachios?|hazelnuts?|filberts?|macadamias?|brazil nuts?|pine ?nuts?|pralines?|marzipan|gianduja|tree nuts?|mixed nuts|chestnuts?)\\b",
   "maybe": "\\b(?:nuts?|nougat|nut butter)\\b",
   "ignore": [
    "\\bwater chestnuts?\\b"
   ]
  },
  "peanut": {
   "label": "Peanuts",
   "no": "\\b(?:peanuts?|groundnuts?)\\b",
   "maybe": "\\b(?:mixed nuts|nuts)\\b"
  },
  "wheat": {
   "label": "Wheat",
   "no": "\\b(?:wheat|whole ?wheat|semolina|durum|spelt|farro|kamut|einkorn|bulg[ua]r|couscous|seitan|farina|graham|triticale|panko|(?:enriched|bleached|unbleached|all[- ]purpose|white|bread|cake|pastry) flour)\\b",
   "maybe": "\\b(?:flour|bread ?crumbs?|noodles?|pasta|macaroni|spaghetti)\\b",
   "ignore": [
    "flour",
    "\\bgraham flavou?r\\b"
   ]
  },
  "soy": {
   "label": "Soy",
   "no": "\\b(?:soy|soya|soybeans?|soymilk|shoyu|tofu|tempeh|edamame|miso|tamari|natto)\\b",
   "maybe": "\\b(?:textured vegetable protein|hydrolyzed vegetable protein)\\b",
   "ignore": [
    "soy oil"
   ]
  },
  "sesame": {
   "label": "Sesame",
   "no": "\\b(?:sesame|tahini|benne|halvah)\\b"
  }
 }
};
