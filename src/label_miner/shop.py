"""Finding a label's product on the webshop.

The shop is a Shopify store. Products are looked up through its Storefront
API (see SHOP_API_URL), which the shop has opened for this without a key:
one search for the label's number, and one for its name only when the
number alone doesn't settle it. The public product list (``/products.json``)
is closed to programs and must not be used.

The strategy is built around one rule: a price is only filled in when it is
certain. The product is found by the label's number, the SKU of one exact
variant, and counts only if that variant contains every word of the label's
name. Everything else becomes a question for the user, with the likely
products offered as choices.
"""

import re
import time
from collections.abc import Callable
from dataclasses import replace
from threading import Lock

import requests

from .choices import remembered_choice
from .config import APP_VERSION, SHOP_API_URL
from .error_log import log_error
from .names import danish_search_text, name_tokens, token_coverage, words_for_number
from .parsing import PART_SUFFIX_RE
from .records import Candidate, Product, ShopResult, Warning
from .util import debug_log

# Warning categories that come from the webshop lookup. They are replaced as
# a whole whenever the lookup runs again (e.g. after the user fixed a field).
SHOP_WARNING_CATEGORIES = {"conflict", "by_name", "by_number", "variant", "not_found", "shop", "part"}


def _shop_warning(message: str) -> Warning:
    """The shop couldn't be asked, or didn't tell everything: the price is
    then for the user to fill in."""
    return Warning("shop", message, ("price",))


def _format_shop_price(money: dict | None) -> str:
    """A price from the API as Danish text: {"amount": "16999.0"} -> "16.999 kr"."""
    if not money:
        return ""
    try:
        amount = float(money["amount"])
    except (KeyError, TypeError, ValueError):
        return ""
    if amount.is_integer():
        return f"{int(amount):,}".replace(",", ".") + " kr"
    return f"{amount:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".") + " kr"


# ---- Asking the shop ---------------------------------------------------------

# Products a search returns. The shop's search puts the best matches first
# but also returns products with only some of the words, so the right one is
# near the top, not always at it
SEARCH_PRODUCTS = 20
# An answer is used again for this long - several photos of one item make one
# search - and a batch reviewed hours later still gets today's prices (seconds)
ANSWER_MAX_AGE = 60 * 60
# When the shop is busy or can't be reached, these waits before asking again
RETRY_WAITS = (2, 8)
# After giving up, the next attempt waits this long - so a blocked or offline
# shop isn't asked again for every label (seconds)
RETRY_AFTER = 60

# 250 variants is Shopify's most per request. The sofas have 60-70, and
# _all_variants fetches the rest of a product that has more. The whole search
# costs about 300 of the 1000 a request without a key may cost.
_VARIANTS = """
    pageInfo { hasNextPage endCursor }
    nodes { id sku title price { amount } compareAtPrice { amount } image { url } }
"""
_PRODUCT = "id title onlineStoreUrl variants(first: 250) {" + _VARIANTS + "}"
SEARCH_QUERY = (
    """query ($text: String!, $first: Int!) {
  search(query: $text, first: $first, types: PRODUCT, unavailableProducts: SHOW) {
    nodes { ... on Product { """
    + _PRODUCT
    + """ } }
  }
}"""
)
PRODUCT_QUERY = "query ($handle: String!) { product(handle: $handle) { " + _PRODUCT + " } }"
MORE_VARIANTS_QUERY = (
    "query ($id: ID!, $after: String!) { product(id: $id) { variants(first: 250, after: $after) {"
    + _VARIANTS
    + "} } }"
)


class ShopError(Exception):
    """The webshop didn't answer the lookup. The message is shown to the user."""


class ShopBusyError(ShopError):
    """The webshop is busy or refuses for now: worth asking again."""


def _wait(seconds: float) -> None:
    """time.sleep, as its own function so the tests can skip the waiting."""
    time.sleep(seconds)


def _ask_once(session, query: str, variables: dict) -> dict:
    response = session.post(
        SHOP_API_URL,
        json={"query": query, "variables": variables},
        headers={"User-Agent": f"Label-Miner/{APP_VERSION}"},
        timeout=15,
    )
    status = response.status_code
    # 430 is Shopify's own "too many requests"
    if status in (429, 430):
        raise ShopBusyError(
            f"hjemmesiden har fået for mange søgninger på kort tid (HTTP {status}). Vent et minut, "
            "og søg igen."
        )
    if status >= 500:
        raise ShopBusyError(f"hjemmesiden svarer ikke lige nu (HTTP {status})")
    if status >= 400:
        raise ShopError(f"hjemmesiden afviste opslaget (HTTP {status})")
    answer = response.json()
    # A query the API can't run is answered with HTTP 200 and "errors"
    if answer.get("errors"):
        error = answer["errors"][0]
        code = (error.get("extensions") or {}).get("code", "")
        kind = ShopBusyError if code == "THROTTLED" else ShopError
        raise kind(f"hjemmesiden afviste opslaget ({code or error.get('message')})")
    return answer["data"]


def _ask(session, query: str, variables: dict) -> dict:
    """Ask the shop's Storefront API - again after a pause when the shop is
    busy or the connection fails (see RETRY_WAITS), before giving up."""
    for wait in RETRY_WAITS:
        try:
            return _ask_once(session, query, variables)
        except (ShopBusyError, requests.ConnectionError, requests.Timeout) as error:
            debug_log(f"The shop didn't answer ({error}): asking again in {wait} s")
            _wait(wait)
    return _ask_once(session, query, variables)


def _all_variants(session, product_data: dict) -> list[dict]:
    """A product's variants, with the pages after the first 250 fetched."""
    page = product_data["variants"]
    variants = list(page["nodes"])
    while page["pageInfo"]["hasNextPage"]:
        variables = {"id": product_data["id"], "after": page["pageInfo"]["endCursor"]}
        product = _ask(session, MORE_VARIANTS_QUERY, variables)["product"]
        if product is None:
            break
        page = product["variants"]
        variants += page["nodes"]
    return variants


def _product(session, product_data: dict) -> Product | None:
    """A product with a candidate per variant - None when it has no page on
    the webshop."""
    url = (product_data.get("onlineStoreUrl") or "").split("?")[0]
    if not url:
        return None
    title = (product_data.get("title") or "").strip()
    return Product(title, url, _variant_candidates(title, url, _all_variants(session, product_data)))


def _variant_candidates(product_title: str, product_url: str, variants: list[dict]) -> list[Candidate]:
    """One candidate per variant of a product. The same shape is used for
    automatic matching and for the review window's choices."""
    candidates = []
    for variant in variants:
        variant_title = (variant.get("title") or "").strip()
        if not variant_title or variant_title.casefold() == "default title":
            name = product_title
        else:
            name = f"{product_title} {variant_title}"
        # "gid://shopify/ProductVariant/54932797653369": the number is the
        # one in the shop's links, and in the remembered choices
        variant_id = int(variant["id"].rsplit("/", 1)[-1])
        candidates.append(
            Candidate(
                name=name,
                price=_format_shop_price(variant.get("price")),
                compare_price=_format_shop_price(variant.get("compareAtPrice")),
                id=variant_id,
                sku=(variant.get("sku") or "").strip(),
                # Opens the product page with this variant (colour, size) and its price selected
                url=f"{product_url}?variant={variant_id}",
                image=(variant.get("image") or {}).get("url") or "",
            )
        )
    return candidates


# ---- Matching ----------------------------------------------------------------


def _compact(code: str) -> str:
    return " ".join(code.split()).casefold()


def has_number(candidate: Candidate, item_number: str) -> bool:
    """Whether this is the shop's variant with the label's item number, also
    when the label is for only part of it ("101338_1/2")."""
    number = PART_SUFFIX_RE.sub("", item_number.strip())
    return bool(candidate.sku) and _compact(candidate.sku) == _compact(number)


def variant_with_sku(products: list[Product], item_number: str) -> tuple[Product, Candidate] | None:
    """The product and variant whose SKU is the label's item number. The
    shop's SKU is the number of one exact variant (colour, size). The search
    also finds products whose SKU merely starts with the number."""
    for product in products:
        for candidate in product.candidates:
            if has_number(candidate, item_number):
                return product, candidate
    return None


def candidates_with_name(products: list[Product], label_tokens: list[str]) -> list[Candidate]:
    """The variants that contain every word of the label's name (numbers,
    sizes and the model name included), best fit first: a near miss
    (Bali -> Cali, Siesta 140x200 -> Siesta 200x300) must never be offered,
    and the shop's search returns plenty of them. When the label has the
    whole name of exactly one of them, that one is marked as likely."""
    if not label_tokens:
        return []
    found = []
    for product in products:
        for candidate in product.candidates:
            shop_tokens = name_tokens(candidate.name)
            if token_coverage(label_tokens, shop_tokens) == 1.0:
                found.append((token_coverage(shop_tokens, label_tokens), candidate))
    found.sort(key=lambda entry: -entry[0])  # equal ones stay in the search's order
    whole_names = sum(coverage == 1.0 for coverage, _ in found)
    return [replace(candidate, likely=coverage == 1.0 and whole_names == 1) for coverage, candidate in found]


def _one_slip_apart(number: str, other: str) -> bool:
    """Whether one typing mistake turns one number into the other: a wrong,
    missing or extra digit, or two swapped."""
    if number == other:
        return False
    if len(number) == len(other):
        wrong = [index for index in range(len(number)) if number[index] != other[index]]
        if len(wrong) == 1:
            return True
        first, last = wrong[0], wrong[-1]
        return last - first == 1 and number[first] + number[last] == other[last] + other[first]
    longer, shorter = sorted((number, other), key=len, reverse=True)
    return any(longer[:index] + longer[index + 1 :] == shorter for index in range(len(longer)))


def _right_number(item_number: str, candidate: Candidate, is_another_product: bool) -> str:
    """The number the label should have had, when picking this product (found
    by its name) means the label's is mistyped: it belongs to something else,
    or is one slip away. "" for anything else not on the shop, such as a
    supplier's code ("UE 45990201") or an old number: those are right, and
    are exported as printed."""
    if not (item_number.isdigit() and candidate.sku.isdigit()):
        return ""
    if is_another_product or _one_slip_apart(item_number, candidate.sku):
        return candidate.sku
    return ""


def _rank_by_name(candidates: list[Candidate], label_tokens: list[str]) -> list[tuple]:
    """Candidates sorted best first, each as (label_coverage,
    shop_coverage, candidate): label_coverage = how much of the label's
    name is in the shop name, shop_coverage = the reverse."""
    ranked = []
    for candidate in candidates:
        shop_tokens = name_tokens(candidate.name)
        ranked.append(
            (
                token_coverage(label_tokens, shop_tokens),
                token_coverage(shop_tokens, label_tokens),
                candidate,
            )
        )
    ranked.sort(key=lambda entry: (entry[0], entry[1]), reverse=True)
    return ranked


def format_combined_price(current_price: str, compare_price: str) -> str:
    """ "8.999 kr (12.999 kr)": the sale price, with the normal price in brackets."""
    if current_price and compare_price and current_price != compare_price:
        return f"{current_price} ({compare_price})"
    return current_price


# ---- Looking up a label ------------------------------------------------------


class Shop:
    """The webshop, as the app asks it: one per run, shared by the threads
    that read photos at the same time (see OCR_WORKERS).

    ``session`` is how it is asked: a requests.Session, or in the tests a
    stand-in with recorded answers (see tests/harness.py) - anything with
    requests' ``post``. Swap it to ask another way; the answers kept so far
    stay. Answers are kept for ANSWER_MAX_AGE, so several photos of one item
    make one search. When the shop couldn't be asked, every lookup fails the
    same way for RETRY_AFTER, so a blocked or offline shop isn't asked again
    for every label - until forget_failure."""

    def __init__(self, session):
        self.session = session
        self._lock = Lock()  # guards _answers and _failure, never held while asking
        self._answers = {}  # (query, *variables) -> (time.monotonic(), [Product])
        self._failure = None  # (time.monotonic(), the error) after the shop couldn't be asked

    def look_up(self, mk_varenummer: str, varenavn: str, part: str = "") -> tuple[ShopResult, list[Warning]]:
        """Find the label's product on the webshop.

        Fills in varenavn/price/url only when it is safe to do so without
        anyone looking: the label's number is the SKU of a variant, and that
        variant contains every word of the label's name. Only part of an item
        (``part``, e.g. "1/2") gets its name and link that way but never a
        price; a part that isn't confirmed like this also gets a "part"
        warning. Everything else returns ``candidates`` for the user to choose
        from, plus a warning that says what to check:

        - the number isn't on the shop but the name is -> offered, to confirm
          (the number is often a supplier code, e.g. "UE 45990201")
        - the number points to a different product or variant than the name ->
          both are offered, as the label's number may be mistyped (e.g. 106258 is
          a Vetro table, but the label says Manhattan sofa)
        - the number's variant doesn't have every word of the name (a word the
          shop doesn't use, a typo) -> its product's variants are offered, that
          one first
        - neither is found -> nothing is offered

        With a number but no name (the user typed only the number in the
        review window, or the name couldn't be read), the number's variant
        fills in name, price and link, with a "by_number" warning so it is
        never approved without someone looking.

        The warnings' categories are SHOP_WARNING_CATEGORIES. The shop not
        answering is a "shop" warning with ``failed`` set on the result,
        never an exception."""
        result, warnings = _look_up(self._search, mk_varenummer, varenavn, part)
        if part and not result.varenavn:
            warnings.append(
                Warning(
                    "part",
                    f"Delvis vare ({part}) – der sættes ingen pris. Tjek, at labelen er læst rigtigt.",
                    ("mk_varenummer", "varenavn"),
                )
            )
        return result, warnings

    def with_remembered_choice(
        self, choices: dict | None, mk_varenummer: str, varenavn: str, candidates: list[Candidate]
    ) -> list[Candidate]:
        """The suggestions, with the product the user picked for this label
        before (see choices.py) first - if there is one and the shop still has
        it as it was. Only ever a suggestion: nothing is approved by it."""
        choice = remembered_choice(choices, mk_varenummer, varenavn)
        if choice is None:
            return candidates
        remembered = self._remembered_candidate(choice)
        if remembered is None:
            return candidates
        for candidate in candidates:
            if candidate.id == remembered.id:
                remembered.right_number = candidate.right_number
        return [remembered] + [candidate for candidate in candidates if candidate.id != remembered.id]

    def forget_failure(self) -> None:
        """Ask the shop at the next lookup even if it just failed (see
        RETRY_AFTER): the user pressed a button for it, or the batch is done and
        its failed lookups get another try."""
        with self._lock:
            self._failure = None

    def _remembered_candidate(self, choice: dict) -> Candidate | None:
        """A remembered choice as a suggestion, with today's price - or None
        when the shop no longer has that variant, or it is now called
        something else (the shop reorganised its products, so the old choice
        may no longer be what the user picked)."""
        handle = re.search(r"/products/([^?/]+)", choice["url"])
        if handle is None:
            return None
        try:
            products = self._products(PRODUCT_QUERY, {"handle": handle.group(1)})
        except Exception:
            return None
        if not products:
            return None
        for candidate in products[0].candidates:
            if candidate.id == choice["variant_id"]:
                if name_tokens(candidate.name) != name_tokens(choice["name"]):
                    return None
                return replace(candidate, found_by="valgt før", chosen_before=choice["count"])
        return None

    def _search(self, text: str) -> list[Product]:
        return self._products(SEARCH_QUERY, {"text": text, "first": SEARCH_PRODUCTS})

    def _products(self, query: str, variables: dict) -> list[Product]:
        """The products a query finds, best match first (see the class for
        how answers and failures are kept)."""
        key = (query, *variables.values())
        with self._lock:
            answer = self._answers.get(key)
            if answer is not None and time.monotonic() - answer[0] < ANSWER_MAX_AGE:
                return answer[1]
            if self._failure is not None and time.monotonic() - self._failure[0] < RETRY_AFTER:
                raise self._failure[1]
        session = self.session
        try:
            data = _ask(session, query, variables)
            found = data["search"]["nodes"] if "search" in data else [data["product"]]
            products = [_product(session, product_data) for product_data in found if product_data]
        except Exception as error:
            with self._lock:
                self._failure = (time.monotonic(), error)
            log_error("The webshop couldn't be asked", error, trace=False)
            raise
        products = [product for product in products if product is not None]
        with self._lock:
            self._answers[key] = (time.monotonic(), products)
            self._failure = None
        return products


def _look_up(
    search: Callable[[str], list[Product]], mk_varenummer: str, varenavn: str, part: str
) -> tuple[ShopResult, list[Warning]]:
    """Shop.look_up, with ``search`` asking the shop for a text."""
    result = ShopResult()
    label_tokens = name_tokens(varenavn)
    item_number = PART_SUFFIX_RE.sub("", (mk_varenummer or "").strip())
    if not item_number and not label_tokens:
        return result, [_shop_warning("Kan ikke søge på hjemmesiden uden varenummer eller varenavn")]
    number_product = sku_variant = None
    try:
        if item_number:
            found = variant_with_sku(search(item_number), item_number)
            number_product, sku_variant = found or (None, None)
        certain = sku_variant is not None and _name_agrees(label_tokens, number_product, sku_variant)
        # The name is only searched for when the number doesn't settle it
        name_products = []
        if label_tokens and not certain:
            name_products = search(danish_search_text(label_tokens))
    except Exception as error:
        return ShopResult(failed=True), [_shop_warning(f"Kunne ikke søge på hjemmesiden: {error}")]

    if number_product is not None and not label_tokens:
        return _number_only(sku_variant, item_number, part)

    ranked_variants = []
    if number_product is not None:
        # The number names the variant; the label's name must agree with it
        if certain:
            result.varenavn = sku_variant.name
            result.url = sku_variant.url
            result.match = replace(sku_variant, found_by="nummer")
            if part:
                return result, []  # a part never gets a price
            result.price = sku_variant.price
            result.compare_price = sku_variant.compare_price
            warnings = (
                [] if sku_variant.price else [_shop_warning("Kunne ikke læse aktuel pris på hjemmesiden")]
            )
            return result, warnings
        # If it doesn't (an unknown word, a typo), it is still the first suggestion
        ranked_variants = _rank_by_name(number_product.candidates, label_tokens)
        ranked_variants.sort(key=lambda entry: entry[2] is not sku_variant)

    if number_product is not None:
        # The name may be another variant's of the same product
        name_products = [number_product] + [p for p in name_products if p.url != number_product.url]
    name_candidates = [
        replace(
            candidate,
            found_by="navn",
            right_number=_right_number(item_number, candidate, number_product is not None),
        )
        for candidate in candidates_with_name(name_products, label_tokens)
    ]
    if number_product is not None:
        # Number and name agree on the product, but not on the variant (colour,
        # size): either can be the wrong one, so nothing is suggested as right
        same_product = {candidate.id for candidate in number_product.candidates}
        for candidate in name_candidates:
            candidate.likely = candidate.likely and candidate.id not in same_product
    found_by_name = {candidate.id for candidate in name_candidates}
    number_candidates = [
        replace(candidate, found_by="nummer")
        for _, _, candidate in ranked_variants
        if candidate.id not in found_by_name
    ][:5]
    if number_product is not None and name_candidates:
        result.candidates = name_candidates[:3] + number_candidates[:3]
        return result, [
            Warning(
                "conflict",
                f"Nummeret {item_number} hører til »{sku_variant.name}« på hjemmesiden, "
                f"men labelen siger »{varenavn}«. "
                + (
                    f"Nummeret er nok tastet forkert og skal være {name_candidates[0].sku}. "
                    "Tjek, at den valgte vare er den rigtige."
                    if name_candidates[0].likely
                    else "Vælg den rigtige vare."
                ),
                ("mk_varenummer", "varenavn"),
            )
        ]
    if number_product is not None:
        result.candidates = number_candidates
        return result, [Warning("variant", "Navnet er ikke helt som på hjemmesiden – vælg den rigtige vare")]
    if name_candidates:
        result.candidates = name_candidates[:5]
        return result, [
            Warning(
                "by_name",
                f"Nummeret {item_number} findes ikke på hjemmesiden, men varen blev fundet via navnet. "
                + (
                    f"Nummeret er nok tastet forkert og skal være {name_candidates[0].right_number}. "
                    if name_candidates[0].right_number
                    else ""
                )
                + "Tjek, at det er den rigtige."
                if item_number
                else "Varen blev fundet via navnet. Tjek, at det er den rigtige.",
            )
        ]
    return result, [Warning("not_found", "Varen blev ikke fundet på hjemmesiden", ("price",))]


def _name_agrees(label_tokens: list[str], product: Product, variant: Candidate) -> bool:
    """Whether every word of the label's name fits the variant its number
    belongs to."""
    siblings = [candidate.name for candidate in product.candidates if candidate is not variant]
    words = words_for_number(variant.name, siblings)
    return token_coverage(label_tokens, words) == 1.0


def _number_only(variant: Candidate, item_number: str, part: str) -> tuple[ShopResult, list[Warning]]:
    """The lookup for a number without a name: there is no name to check
    the product against, so the user always confirms it."""
    result = ShopResult(varenavn=variant.name, url=variant.url, match=replace(variant, found_by="nummer"))
    if not part:  # a part never gets a price
        result.price = variant.price
        result.compare_price = variant.compare_price
    return result, [
        Warning(
            "by_number",
            f"Udfyldt ud fra nummeret {item_number} alene. Tjek, at varen passer til labelen.",
            ("varenavn",),
        )
    ]
