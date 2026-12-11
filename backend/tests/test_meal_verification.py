"""Run:  python -m pytest tests/test_meal_verification.py   (no database, no AI calls)"""
import io, os, sys
from datetime import date
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import meal_photo
import meal_scoring as M
from PIL import Image

# nutrition per 100 g of ingredient: kcal, protein g, iron mg, calcium mg
NUT = {1: {"calories": 350, "protein": 7, "iron": 0.8, "calcium": 10},
       2: {"calories": 340, "protein": 22, "iron": 5, "calcium": 70},
       3: {"calories": 40, "protein": 2, "iron": 1.5, "calcium": 40},
       4: {"calories": 0, "protein": 0, "iron": 0, "calcium": 0}}
ING = [{"ingredient_id": 1, "name": "Rice", "kg_per_student": 0.10},
       {"ingredient_id": 2, "name": "Dal", "kg_per_student": 0.03},
       {"ingredient_id": 3, "name": "Vegetables", "kg_per_student": 0.05},
       {"ingredient_id": 4, "name": "Salt", "kg_per_student": 0.002}]
EXPECTED = M.build_expected("Rice + Dal + Veg", ING, NUT, meal_id=7)


def item(name, g, kcal, prot, iron, ca):
    return {"name": name, "estimated_grams": g, "calories": kcal, "protein_g": prot,
            "iron_mg": iron, "calcium_mg": ca, "confidence": "high"}


def check(**statuses):
    return [{"component": k, "status": v, "note": ""} for k, v in statuses.items()]


GOOD_PHOTO = {
    "photo_type": "single_plate", "image_quality": "good", "portion": "adequate",
    "items": [item("cooked rice", 250, 330, 6.5, 0.8, 10), item("dal", 150, 130, 8, 2.5, 30),
              item("mixed veg", 80, 40, 2, 1.2, 35)],
    "expected_check": check(Rice="present", Dal="present", Vegetables="present"),
    "unexpected_items": [], "notes": "",
}


def test_expected_is_built_from_the_recipe_not_the_photo():
    assert EXPECTED["nutrition"]["calories"] == 472.0           # 350 + 102 + 20
    assert EXPECTED["nutrition"]["protein"] == 14.6
    names = [c["name"] for c in M.checkable_components(EXPECTED)]
    assert set(names) == {"Rice", "Dal", "Vegetables"}
    imp = {c["name"]: c["importance"] for c in EXPECTED["components"]}
    assert imp["Dal"] > imp["Vegetables"] and imp["Dal"] > 0.25           # protein-rich: counts for more than its weight
    assert "Salt" not in names                                   # 2 g: not judged by eye


def test_matching_plate_scores_good():
    r = M.score_meal(EXPECTED, GOOD_PHOTO, "YES", "YES")
    assert r["total"] >= 90 and r["status"] == "Good" and r["confidence"] == "high"
    assert not [f for f in r["flags"] if f["severity"] == "high"]
    assert {row["nutrient"] for row in r["nutrition_comparison"]} == set(M.NUTRIENTS)


def test_missing_dal_and_low_protein_is_flagged_and_explained():
    photo = dict(GOOD_PHOTO, items=[item("cooked rice", 250, 330, 6.5, 0.8, 10), item("veg", 80, 40, 2, 1.2, 35)],
                 expected_check=check(Rice="present", Dal="missing", Vegetables="present"), portion="small")
    r = M.score_meal(EXPECTED, photo, "YES", "YES")
    assert r["total"] < 80 and r["status"] in ("Moderate", "Flagged")
    msgs = " ".join(f["message"] for f in r["flags"])
    assert "Dal" in msgs and "protein" in msgs
    dal = next(c for c in r["components"] if c["component"] == "Dal")
    assert dal["status"] == "missing"


def test_substitution_lowers_adherence_only():
    photo = dict(GOOD_PHOTO, unexpected_items=[{"name": "biscuits", "kind": "substitute"}])
    a, b = M.score_meal(EXPECTED, GOOD_PHOTO), M.score_meal(EXPECTED, photo)
    assert b["total"] < a["total"]
    assert b["breakdown"]["adherence"]["score"] == 95.0
    assert any("biscuits" in f["message"] for f in b["flags"])


def test_unclear_components_are_excluded_and_lower_confidence():
    photo = dict(GOOD_PHOTO, expected_check=check(Rice="present", Dal="unclear", Vegetables="unclear"))
    r = M.score_meal(EXPECTED, photo)
    assert r["total"] is not None and r["confidence"] in ("low", "medium")
    assert r["breakdown"]["menu_match"]["score"] == 100.0       # only the judgeable part counted


def test_not_a_meal_photo_gets_no_score():
    r = M.score_meal(EXPECTED, {"photo_type": "not_food", "items": []})
    assert r["total"] is None and r["status"] == "Unverifiable"


def test_no_plan_means_no_score_but_nutrition_is_still_estimated():
    r = M.score_meal(None, GOOD_PHOTO)
    assert r["total"] is None and r["status"] == "No plan to compare"
    assert r["nutrition_estimate"]["calories"] == 500.0


def test_served_yes_but_photo_does_not_match_plan_is_a_high_flag():
    photo = dict(GOOD_PHOTO, items=[item("biscuits", 40, 190, 2, 0.5, 20)],
                 expected_check=check(Rice="missing", Dal="missing", Vegetables="missing"))
    r = M.score_meal(EXPECTED, photo, served_status="YES")
    assert r["status"] == "Flagged"
    assert any("Marked as served" in f["message"] for f in r["flags"])


def test_bulk_container_skips_portion_and_caps_confidence():
    r = M.score_meal(EXPECTED, dict(GOOD_PHOTO, photo_type="bulk_container"))
    assert r["breakdown"]["portion"]["score"] is None and r["confidence"] != "high"


def test_garbled_model_output_does_not_crash():
    r = M.score_meal(EXPECTED, {"photo_type": "single_plate", "items": [{"name": "x", "calories": "n/a"}],
                                "expected_check": [{"component": "Rice", "status": "banana"}]})
    assert r["status"] in ("Good", "Moderate", "Flagged", "Unverifiable")


# ---- photo metadata ----
def _jpeg_with_date(stamp):
    img, buf = Image.new("RGB", (8, 8), "white"), io.BytesIO()
    exif = Image.Exif(); exif[306] = stamp
    img.save(buf, "JPEG", exif=exif)
    return buf.getvalue()


def test_exif_date_and_freshness_flag():
    old = _jpeg_with_date("2026:10:01 12:30:00")
    assert meal_photo.photo_taken_on(old) == date(2026, 10, 1)
    assert meal_photo.freshness_flag(date(2026, 10, 1), date(2026, 10, 20))["severity"] == "high"
    assert meal_photo.freshness_flag(date(2026, 10, 19), date(2026, 10, 20)) is None   # within a day
    assert meal_photo.freshness_flag(None, date(2026, 10, 20)) is None                 # no EXIF: no accusation


def test_photo_without_exif_and_hash():
    buf = io.BytesIO(); Image.new("RGB", (8, 8)).save(buf, "PNG")
    assert meal_photo.photo_taken_on(buf.getvalue()) is None
    assert meal_photo.photo_hash(b"a") == meal_photo.photo_hash(b"a") != meal_photo.photo_hash(b"b")


def test_missing_main_item_caps_the_score_below_good():
    # the dal is replaced by a nutritious egg curry: nutrition looks fine and only one small item is
    # "unplanned", so without the cap this plate would score ~86 and pass as Good
    photo = dict(GOOD_PHOTO,
                 items=[item("cooked rice", 250, 330, 6.5, 0.8, 10), item("egg curry", 150, 220, 14, 2.5, 50),
                        item("mixed veg", 80, 40, 2, 1.2, 35)],
                 expected_check=check(Rice="present", Dal="missing", Vegetables="present"),
                 unexpected_items=[{"name": "egg curry", "kind": "substitute"}])
    r = M.score_meal(EXPECTED, photo, "YES", "YES")
    assert r["score_capped"] and r["total"] < 80 and r["status"] == "Moderate"
    assert any("capped" in f["message"] for f in r["flags"])


def test_missing_minor_item_does_not_cap():
    photo = dict(GOOD_PHOTO, expected_check=check(Rice="present", Dal="present", Vegetables="missing"))
    r = M.score_meal(EXPECTED, photo)
    assert not r["score_capped"]
