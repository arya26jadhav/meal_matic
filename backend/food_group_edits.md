# Food-group targets (advisory) and case-insensitive categories: edits

Put `food_groups.py` in `backend/optimization/`. Then make these edits.
Each anchor is an exact line that already exists. Insert where it says.

## 1. optimization/solver.py

**a) Weights** -- after the line `substitution_penalty: float = 0.05 ...` add:

    food_group_weight: float = 0.5        # per unit of fractional food-group shortfall (advisory)

**b) BandSpec** -- after the line `advisory: Set[str] = field(default_factory=set)` add:

    group_targets: Dict[str, float] = field(default_factory=dict)   # grams per child per day, advisory

**c) Problem** -- after the line `max_prep_time_min: Optional[float] = None ...` add:

    ingredient_group: Dict[int, str] = field(default_factory=dict)  # ingredient_id -> food group

**d) solve()** -- insert this block right BEFORE the line `    # budget: spend <= budget (hard) or spend - over <= budget (soft)`:

    # food-group grams per band and day: ADVISORY (shortfall penalised, never infeasible)
    groups = sorted({g for b in bands for g, t in b.group_targets.items() if t > 0})
    grp_g = {}                                          # (meal_id, group) -> grams per student in one serving
    for r in recipes:
        for g in groups:
            grp_g[r.meal_id, g] = sum(q * u.qty_kg_per_unit * 1000.0 for i, q in r.per_student_kg.items()
                                      if p.ingredient_group.get(i) == g)
    gshort = {}
    for b in bands:
        for g, t in b.group_targets.items():
            if t <= 0:
                continue
            for d in days:
                gs = s.NumVar(0.0, inf, f"gshort_{g}_{b.key}_{d}")
                gshort[g, b.key, d] = gs
                c = s.Constraint(t, inf, f"grp_{g}_{b.key}_{d}")
                for sl in slots:
                    for r in slot_recipes[sl]:
                        gr = grp_g.get((r.meal_id, g), 0.0)
                        if gr:
                            c.SetCoefficient(x[r.meal_id, sl, d], gr * mult[r.meal_id, b.key])
                c.SetCoefficient(gs, 1)

**e) Objective** -- insert this block right BEFORE the line `    obj.SetMinimization()`:

    for (g, bk, d), var in gshort.items():
        band = next(b for b in bands if b.key == bk)
        obj.SetCoefficient(var, w.nutrition_shortfall * band.students.get(d, 0.0)
                           / band.group_targets[g] / 100.0 * w.food_group_weight)

**f) Read-back** -- inside the `for b in bands:` loop of the read-back section, insert this right BEFORE the line `            for n in NUTRIENTS:` (the one that follows `comp_b`/`worst` handling, just before `avg_nut[n] += ...`):

            for g, t in b.group_targets.items():
                if t <= 0 or n_b <= 0:
                    continue
                ach = sum(grp_g.get((r.meal_id, g), 0.0) * mult[r.meal_id, b.key] for _, r in chosen_day)
                if ach < 0.995 * t:
                    advisory_gaps.append({
                        "date": d.isoformat(), "nutrient": g, "compliance_pct": round(100.0 * ach / t, 1),
                        "band": b.key, "target": round(t, 2), "achieved": round(ach, 2),
                        "shortfall": round(t - ach, 2), "unit": "g",
                    })

## 2. optimization/data.py

**a) Import** -- add to the imports near the top:

    from optimization import food_groups

**b) Bands** -- replace the line

    bands = [solver.BandSpec(b.key, b.label, b.targets, b.students, b.advisory) for b in band_list] or None

with

    group_by_stage = food_groups.group_targets_by_stage(norm_meta.get("rows", []))
    bands = [solver.BandSpec(b.key, b.label, b.targets, b.students, b.advisory,
                             group_targets=group_by_stage.get(b.key.split(":")[0], {})) for b in band_list] or None

**c) Ingredient groups** -- insert right BEFORE the line `    problem = Problem(`:

    cats = {i.ingredient_id: i.category for i in fetch(
        db, Ingredient, ["ingredient_id", "category"],
        [("ingredient_id", lambda c: c.in_(list(ingredients.keys())))])}
    group_map = food_groups.ingredient_groups(cats)

**d) Problem** -- inside `problem = Problem(...)`, add this argument (for example after `max_prep_time_min=max_prep_min,`):

        ingredient_group=group_map,

## 3. optimization/substitutes.py  (stop silent failures)

In `_load_dietary_conflicts`, replace

    except Exception:
        return {}

    _BLOCKS = {

with

    except Exception as e:
        import logging
        logging.getLogger(__name__).warning("Dietary restriction check failed, no conflicts applied: %s", e)
        return {}

    _BLOCKS = {

## Test

1. Run one plan for a school with class data.
2. Check the response: `advisory_nutrition_gaps` may now list `food_grains`, `pulses`, `vegetables` or `oil_fat` rows with unit `g`.
3. Check that `status` and `feasible` are unchanged compared with before. Food-group gaps must not change them.
4. If the plan fails with an error about `group_targets` or `ingredient_group`, check that the edits above were pasted into the right class or function.
