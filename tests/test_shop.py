"""The webshop lookup, on the recorded answers of the shop's API."""

import pytest
import requests

from conftest import FIXTURES
from harness import CachedSession, CachedSessionWithoutSkus, _Response
from label_miner import shop
from label_miner.review import review_question
from label_miner.shop import Shop


def look_up(number, name="", part="", session=None):
    return Shop(session or CachedSession(FIXTURES / "shop")).look_up(number, name, part)


def test_number_only_with_one_variant_fills_in_the_product():
    """A typed number and no name: the product has one variant, so name,
    price and link are filled in - with a warning, so the user confirms it."""
    result, warnings = look_up("106854")
    assert result.varenavn == "Oris sofabord, marmor emperador | Ø82"
    assert (result.price, result.compare_price) == ("2.699 kr", "")
    assert "/products/oris-sofabord-marmor-emperador-o82?variant=56390611075449" in result.url
    assert [w.category for w in warnings] == ["by_number"]
    assert review_question(warnings).title == "Er det den rigtige vare?"


def test_the_number_is_the_variants_sku():
    """The shop's SKU is the item number of one exact variant, so the
    number tells the colour even when the label's name doesn't."""
    result, warnings = look_up("103284")  # typed number alone
    assert result.varenavn == "Nord spisebordsstol Taupe"
    assert [w.category for w in warnings] == ["by_number"]
    result, warnings = look_up("103284", "Nord spisebordsstol")
    assert (result.varenavn, result.price, warnings) == ("Nord spisebordsstol Taupe", "899 kr", [])
    beige, _ = look_up("103485", "Curve spisebordsstol")
    brown, _ = look_up("103484", "Curve spisebordsstol")
    assert beige.varenavn == "Curve spisebordsstol Amiya Beige"
    assert brown.varenavn == "Curve spisebordsstol Amiya Brun"


def test_a_german_label_gets_the_danish_product():
    """The German shop's labels have the same item numbers, so only the name
    has to be understood - the result is the Danish shop's."""
    result, warnings = look_up("100718", "Lissabon 2-Sitzer-Sofa Rebel Dunkelbeige")
    assert warnings == []
    assert result.varenavn == "Lissabon 2 personers sofa Rebel Mørk Beige"
    assert result.url.startswith("https://moebelkompagniet.dk/")


def test_name_that_disagrees_with_the_sku_variant_is_reviewed():
    """The label has a word the variant hasn't: reviewed, with the number's
    variant first."""
    result, warnings = look_up("100718", "Lissabon 2 personers sofa Rebel")
    assert warnings == []
    result, warnings = look_up("103284", "Nord spisebordsstol Himmelblå")
    assert result.price == "" and [w.category for w in warnings] == ["variant"]
    assert result.candidates[0].name == "Nord spisebordsstol Taupe"


def test_a_number_mistyped_as_another_colour_is_never_approved():
    """The number says Taupe and the name Beige. Either can be the mistake,
    so both are offered and neither is selected for the user."""
    result, warnings = look_up("103284", "Nord spisebordsstol Beige")
    assert result.varenavn == result.price == result.url == ""
    assert [w.category for w in warnings] == ["conflict"]
    first, second = result.candidates[:2]
    assert (first.name, first.likely, first.right_number) == ("Nord spisebordsstol Beige", False, first.sku)
    assert (second.name, second.likely, second.right_number) == ("Nord spisebordsstol Taupe", False, "")
    assert "tastet forkert" not in warnings[0].message


def test_a_number_mistyped_as_another_product_suggests_the_right_one():
    result, warnings = look_up("106839", "Ground TV-stander Natur egetræ")
    first = result.candidates[0]
    assert result.varenavn == "" and [w.category for w in warnings] == ["conflict"]
    assert (first.name, first.likely, first.right_number) == (
        "Ground TV-stander Natur egetræ",
        True,
        "106836",
    )
    assert "skal være 106836" in warnings[0].message


def test_a_suppliers_number_is_not_called_mistyped():
    result, warnings = look_up("UE 45990201", "Carno spisebord, Ø120")
    assert [w.category for w in warnings] == ["by_name"]
    assert result.candidates[0].likely and result.candidates[0].right_number == ""


@pytest.mark.parametrize(
    ("number", "other", "slip"),
    [
        ("106839", "106836", True),  # a wrong digit
        ("106389", "106839", True),  # two swapped
        ("10683", "106839", True),  # one missing
        ("1068399", "106839", True),  # one too many
        ("106839", "106839", False),
        ("106258", "101362", False),
        ("906831", "106839", False),
    ],
)
def test_one_slip_apart(number, other, slip):
    assert shop._one_slip_apart(number, other) == shop._one_slip_apart(other, number) == slip


def test_a_number_is_only_found_as_a_whole_sku():
    """A number that is no variant's SKU finds nothing on its own - not a
    product whose SKU starts with it, or one that merely has it in its name."""
    for number in ("10328", "1032845", "103 284 1"):
        result, warnings = look_up(number)
        assert result.varenavn == "" and result.candidates == []
        assert [w.category for w in warnings] == ["not_found"]
    result, _ = look_up("ay  h000022202")  # case and spacing don't matter (SKU "AY H000022202")
    assert result.varenavn.startswith("Vega")


def test_a_name_alone_offers_the_variants_with_every_word():
    result, warnings = look_up("", "Nord spisebordsstol")
    assert result.varenavn == result.price == result.url == ""
    assert sorted(candidate.name for candidate in result.candidates) == [
        "Nord spisebordsstol Beige",
        "Nord spisebordsstol Taupe",
    ]
    assert [w.category for w in warnings] == ["by_name"]
    result, _ = look_up("", "Como puf")  # 20 colours: the five best are offered
    assert len(result.candidates) == 5


def test_number_only_part_of_an_item_gets_no_price():
    result, warnings = look_up("106854_1/2", part="1/2")
    assert result.varenavn and result.url
    assert result.price == result.compare_price == ""
    assert [w.category for w in warnings] == ["by_number"]


def test_number_with_name_still_needs_every_word_of_the_name():
    result, warnings = look_up("106854", "Oris sofabord, marmor emperador | Ø82")
    assert result.price and warnings == []
    # A number the shop doesn't have: the name finds the product, but the
    # colour is the user's to pick
    without_skus = CachedSessionWithoutSkus(FIXTURES / "shop")
    result, warnings = look_up("103284", "Nord spisebordsstol", session=without_skus)
    assert result.price == "" and [w.category for w in warnings] == ["by_name"]
    assert len(result.candidates) == 2


class Refusing:
    """A webshop that answers every lookup with the same refusal."""

    def __init__(self, status, payload=None):
        self.status, self.payload, self.requests = status, payload, 0

    def post(self, url, json=None, headers=None, timeout=None):
        self.requests += 1
        return _Response(self.status, self.payload)


@pytest.mark.parametrize("name", ["", "Nord spisebordsstol"])
@pytest.mark.parametrize("status", [429, 430])
def test_too_many_searches_says_so(name, status):
    result, warnings = look_up("103284", name, session=Refusing(status))
    assert result.candidates == [] and result.price == ""
    [warning] = warnings
    category, message = warning.category, warning.message
    assert category == "shop" and warning.fields == ("price",)
    assert "for mange søgninger" in message and "Vent et minut" in message
    assert f"HTTP {status}" in message


def test_a_refusal_gives_its_code_and_is_not_repeated():
    """The shop asked for the code if lookups are ever refused again."""
    session = Refusing(403)
    _, [warning] = look_up("103284", session=session)
    assert warning.category == "shop" and "HTTP 403" in warning.message
    assert session.requests == 1


def test_errors_answered_with_http_200_are_errors():
    """The API answers a query it can't run with HTTP 200 and "errors":
    that must not look like a product the shop doesn't have."""
    for code, tries in [("undefinedField", 1), ("THROTTLED", 1 + len(shop.RETRY_WAITS))]:
        session = Refusing(200, {"errors": [{"message": "No", "extensions": {"code": code}}]})
        _, [warning] = look_up("103284", session=session)
        assert warning.category == "shop" and code in warning.message
        assert session.requests == tries


class CountingSession(CachedSession):
    """The recorded shop, noting what is asked; answers with ``failure``
    (a status, or an exception) while that is set."""

    def __init__(self, failure=None):
        super().__init__(FIXTURES / "shop")
        self.asked, self.failure = [], failure

    def post(self, url, json=None, headers=None, timeout=None):
        self.asked.append(json["variables"].get("text"))
        if isinstance(self.failure, Exception):
            raise self.failure
        if self.failure:
            return _Response(self.failure, None)
        return super().post(url, json, headers, timeout)


def test_the_name_is_only_searched_for_when_the_number_is_not_enough():
    session = CountingSession()
    look_up("103284", "Nord spisebordsstol", session=session)
    assert session.asked == ["103284"]
    look_up("106258", "Manhattan chaiselong sofa, venstrevendt Sneak Grå/Beige", session=session)
    assert session.asked[1:] == ["106258", "manhattan chaiselong sofa venstrevendt sneak grå beige"]


def test_the_same_label_is_only_searched_for_once_an_hour(monkeypatch):
    """Several photos of one item make one search - but a batch reviewed
    hours later still gets today's prices."""
    now = [1000.0]
    monkeypatch.setattr(shop.time, "monotonic", lambda: now[0])
    session = CountingSession()
    the_shop = Shop(session)
    the_shop.look_up("106854", "")
    now[0] += shop.ANSWER_MAX_AGE - 1
    the_shop.look_up("106854", "")
    assert len(session.asked) == 1
    now[0] += 2
    the_shop.look_up("106854", "")
    assert len(session.asked) == 2


@pytest.mark.parametrize("failure", [429, 503, requests.ConnectionError("no internet")])
def test_a_shop_that_does_not_answer_is_left_alone_for_a_minute(monkeypatch, failure):
    """A blocked or offline shop isn't asked again for every label."""
    now = [1000.0]
    monkeypatch.setattr(shop.time, "monotonic", lambda: now[0])
    session = CountingSession(failure)
    the_shop = Shop(session)
    for number in ("106854", "103284", "100718"):
        _, warnings = the_shop.look_up(number, "")
        assert [w.category for w in warnings] == ["shop"]
    tries = 1 + len(shop.RETRY_WAITS)  # asked again after each wait, then given up
    assert len(session.asked) == tries
    session.failure = None
    now[0] += shop.RETRY_AFTER + 1
    result, _ = the_shop.look_up("106854", "")
    assert result.price and len(session.asked) == tries + 1


def test_after_forget_failure_the_shop_is_asked_at_once():
    """A button the user pressed, or the end of a batch, asks again at once."""
    session = CountingSession(requests.ConnectionError("no internet"))
    the_shop = Shop(session)
    assert the_shop.look_up("106854", "")[0].failed
    session.failure = None
    assert the_shop.look_up("106854", "")[0].failed  # within RETRY_AFTER: not asked
    the_shop.forget_failure()
    result, warnings = the_shop.look_up("106854", "Oris sofabord, marmor emperador | Ø82")
    assert result.price and warnings == []


@pytest.mark.parametrize("failure", [429, 503, requests.Timeout("too slow")])
def test_a_busy_shop_is_asked_again_after_a_pause(no_waiting_for_the_shop, failure):
    session = CountingSession(failure)
    real_post = session.post

    def busy_once(*args, **kwargs):
        try:
            return real_post(*args, **kwargs)
        finally:
            session.failure = None

    session.post = busy_once
    result, warnings = look_up("106854", "Oris sofabord, marmor emperador | Ø82", session=session)
    assert result.price and warnings == []
    assert len(session.asked) == 2
    assert no_waiting_for_the_shop == [shop.RETRY_WAITS[0]]


def _variants(numbers, more):
    nodes = [
        {"id": f"gid://shopify/ProductVariant/{n}", "sku": str(n), "title": f"Farve {n}",
         "price": {"amount": "5599.0"}, "compareAtPrice": None, "image": None}
        for n in numbers
    ]  # fmt: skip
    return {"pageInfo": {"hasNextPage": more, "endCursor": f"after {numbers[-1]}"}, "nodes": nodes}


def test_a_variant_past_the_first_page_is_found():
    """A product with more variants than one request gives."""
    asked = []

    class ManyVariants:
        def post(self, url, json=None, headers=None, timeout=None):
            asked.append(json["variables"])
            if "after" in json["variables"]:
                last = json["variables"]["after"] == "after 2"
                data = {"product": {"variants": _variants([3] if last else [2], not last)}}
            else:
                url = f"{shop_url}/products/sofa"
                sofa = {
                    "id": "sofa-id",
                    "title": "Sofa",
                    "onlineStoreUrl": url,
                    "variants": _variants([1], True),
                }
                data = {"search": {"nodes": [sofa]}}
            return _Response(200, {"data": data})

    shop_url = "https://moebelkompagniet.dk"
    result, _ = look_up("3", "Sofa", session=ManyVariants())
    assert (result.varenavn, result.price, result.compare_price) == ("Sofa Farve 3", "5.599 kr", "")
    assert result.url == f"{shop_url}/products/sofa?variant=3"
    assert asked[1:] == [{"id": "sofa-id", "after": "after 1"}, {"id": "sofa-id", "after": "after 2"}]


def test_a_product_without_a_page_on_the_webshop_is_left_out():
    class Hidden(CachedSession):
        def post(self, *args, **kwargs):
            response = super().post(*args, **kwargs)
            for product in response.payload["data"]["search"]["nodes"]:
                product["onlineStoreUrl"] = None
            return response

    result, warnings = look_up("106854", session=Hidden(FIXTURES / "shop"))
    assert result.url == "" and [w.category for w in warnings] == ["not_found"]
