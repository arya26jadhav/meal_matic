import { useEffect, useState } from 'react';
import { ClipboardList, Plus, RefreshCw, Trash2, ArrowLeftRight } from 'lucide-react';
import OrganizationLayout from '../components/organization/OrganizationLayout';
import {
  getRecipes,
  createRecipe,
  deleteRecipe,
  getRecipeIngredients,
  getIngredientSubstitutes,
  updateRecipeIngredient,
  resolveOrganizationId,
} from '../services/organizationApi';
import './Recipes.css';

function stockLabel(ing) {
  if (ing.in_stock) return { text: `In stock (${Number(ing.stock_kg || 0).toFixed(1)} ${ing.unit || 'kg'})`, cls: 'stock-ok' };
  if (ing.purchasable) return { text: `Out of stock · Purchasable (${Number(ing.purchasable_kg || 0).toFixed(1)} ${ing.unit || 'kg'})`, cls: 'stock-warn' };
  return { text: 'Missing stock', cls: 'stock-miss' };
}

export default function Recipes() {
  const [rows, setRows] = useState([]);
  const [ingredientsByMeal, setIngredientsByMeal] = useState({});
  const [org, setOrg] = useState();
  const [show, setShow] = useState(false);
  const [form, setForm] = useState({ meal_name: '', meal_type: 'lunch', region: '', estimated_cost: '', preparation_time: '' });
  const [error, setError] = useState('');
  const [subPicker, setSubPicker] = useState(null); // { mealId, mealIngredient, loading, error, data }
  const [applyingSub, setApplyingSub] = useState(false);

  const load = async () => {
    try {
      setError('');
      const id = await resolveOrganizationId();
      setOrg(id);
      const meals = await getRecipes(id);
      setRows(meals || []);
      const entries = await Promise.all(
        (meals || []).map(async (m) => {
          try {
            const list = await getRecipeIngredients(id, m.meal_id);
            return [m.meal_id, list || []];
          } catch {
            return [m.meal_id, []];
          }
        })
      );
      setIngredientsByMeal(Object.fromEntries(entries));
    } catch (e) {
      setError(e.message);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const submit = async (e) => {
    e.preventDefault();
    try {
      await createRecipe(org, {
        ...form,
        estimated_cost: form.estimated_cost ? Number(form.estimated_cost) : null,
        preparation_time: form.preparation_time ? Number(form.preparation_time) : null,
      });
      setShow(false);
      setForm({ meal_name: '', meal_type: 'lunch', region: '', estimated_cost: '', preparation_time: '' });
      load();
    } catch (e) {
      setError(e.message);
    }
  };

  const remove = async (id) => {
    if (confirm('Delete this recipe?')) {
      try {
        await deleteRecipe(org, id);
        load();
      } catch (e) {
        setError(e.message);
      }
    }
  };

  const openSubstitute = async (mealId, mealIngredient) => {
    setSubPicker({ mealId, mealIngredient, loading: true, error: '', data: null });
    try {
      const data = await getIngredientSubstitutes(org, mealIngredient.ingredient_id, 5);
      setSubPicker({ mealId, mealIngredient, loading: false, error: '', data });
    } catch (e) {
      setSubPicker({ mealId, mealIngredient, loading: false, error: e.message, data: null });
    }
  };

  const acceptSubstitute = async (mealId, mealIngredient, sub) => {
    setApplyingSub(true);
    try {
      const res = await updateRecipeIngredient(org, mealId, mealIngredient.meal_ingredient_id, {
        ingredient_id: sub.ingredient_id,
      });
      setIngredientsByMeal((prev) => ({
        ...prev,
        [mealId]: (prev[mealId] || []).map((item) =>
          item.meal_ingredient_id === mealIngredient.meal_ingredient_id ? res.ingredient : item
        ),
      }));
      setRows((prev) =>
        prev.map((m) =>
          m.meal_id === mealId
            ? {
                ...m,
                estimated_cost: res.estimated_cost ?? m.estimated_cost,
                calculated_cost: res.estimated_cost ?? m.calculated_cost,
                nutrition_per_student: res.nutrition_per_student ?? m.nutrition_per_student,
              }
            : m
        )
      );
      setSubPicker(null);
    } catch (e) {
      setSubPicker((prev) => (prev ? { ...prev, error: e.message } : null));
    } finally {
      setApplyingSub(false);
    }
  };

  return (
    <OrganizationLayout title="Recipes" subtitle="Meal & Recipe Library">
      <main className="recipes-page">
        <div className="page-header">
          <div>
            <h1>Recipes</h1>
            <p>Manage organization meals, check ingredient stock status, and substitute missing ingredients.</p>
          </div>
          <div className="page-actions">
            <button className="primary-button" onClick={() => setShow(!show)}><Plus size={16} /> Add Recipe</button>
            <button className="primary-button" onClick={load}><RefreshCw size={16} /></button>
          </div>
        </div>

        {error && <div className="org-error">{error}</div>}

        {show && (
          <form className="card org-form" onSubmit={submit}>
            <h2>New recipe</h2>
            <div className="form-grid">
              <label>Meal name<input required value={form.meal_name} onChange={(e) => setForm({ ...form, meal_name: e.target.value })} /></label>
              <label>Type<select value={form.meal_type} onChange={(e) => setForm({ ...form, meal_type: e.target.value })}><option>breakfast</option><option>lunch</option><option>snack</option></select></label>
              <label>Region<input value={form.region} onChange={(e) => setForm({ ...form, region: e.target.value })} /></label>
              <label>Estimated cost<input type="number" step="0.01" value={form.estimated_cost} onChange={(e) => setForm({ ...form, estimated_cost: e.target.value })} /></label>
              <label>Preparation time (min)<input type="number" value={form.preparation_time} onChange={(e) => setForm({ ...form, preparation_time: e.target.value })} /></label>
            </div>
            <button className="primary-button">Save recipe</button>
          </form>
        )}

        <div className="recipe-grid">
          {rows.map((r) => {
            const ings = ingredientsByMeal[r.meal_id] || [];
            const nut = r.nutrition_per_student;
            const displayCost = r.calculated_cost ?? r.estimated_cost;
            return (
              <div className="recipe-card" key={r.meal_id}>
                <div className="recipe-image"><ClipboardList /></div>
                <div className="recipe-body">
                  <h3>{r.meal_name}</h3>
                  <p>{r.meal_type || 'Meal'} · {r.preparation_time ?? '—'} min</p>
                  <div className="recipe-tags">
                    <span>₹ {Number(displayCost || 0).toFixed(2)} / student</span>
                    <span>{r.region || 'All regions'}</span>
                    <button onClick={() => remove(r.meal_id)} title="Delete"><Trash2 size={13} /></button>
                  </div>

                  {nut && (
                    <div className="recipe-nutrition">
                      <span>{Math.round(nut.calories || 0)} kcal</span>
                      <span>{Number(nut.protein || 0).toFixed(1)} g protein</span>
                      <span>{Number(nut.iron || 0).toFixed(1)} mg iron</span>
                      <span>{Math.round(nut.calcium || 0)} mg Ca</span>
                    </div>
                  )}

                  <div className="recipe-ingredients">
                    <strong>Ingredients ({ings.length})</strong>
                    {ings.length === 0 ? (
                      <div className="recipe-ing-empty">No ingredients mapped</div>
                    ) : (
                      <ul>
                        {ings.map((ing) => {
                          const st = stockLabel(ing);
                          const isMissing = !ing.in_stock;
                          const isOpen =
                            subPicker?.mealId === r.meal_id &&
                            subPicker?.mealIngredient?.meal_ingredient_id === ing.meal_ingredient_id;
                          return (
                            <li key={ing.meal_ingredient_id}>
                              <div className="recipe-ing-row">
                                <div>
                                  <b>{ing.ingredient_name || 'Unnamed ingredient'}</b>
                                  <small> · {Number(ing.quantity_per_student)} {ing.unit || 'kg'}/student</small>
                                  <span className={`recipe-stock ${st.cls}`}>{st.text}</span>
                                </div>
                                {isMissing && (
                                  <button
                                    type="button"
                                    className="recipe-sub-btn"
                                    onClick={() => (isOpen ? setSubPicker(null) : openSubstitute(r.meal_id, ing))}
                                  >
                                    <ArrowLeftRight size={12} /> Substitute
                                  </button>
                                )}
                              </div>

                              {isOpen && (
                                <div className="recipe-sub-box">
                                  {subPicker.loading && <div className="recipe-ing-empty">Finding substitutes…</div>}
                                  {subPicker.error && <div className="org-error">{subPicker.error}</div>}
                                  {!subPicker.loading && !subPicker.error && (
                                    subPicker.data?.substitutes?.length ? (
                                      <div className="recipe-sub-options">
                                        {subPicker.data.substitutes.map((s) => (
                                          <div className="recipe-sub-option" key={s.ingredient_id}>
                                            <div>
                                              <b>{s.name}</b>
                                              <small>
                                                {s.nutrition_similarity_pct}% nutrition match
                                                {s.price_per_unit != null ? ` · ₹${s.price_per_unit}/${s.unit}` : ''}
                                                {s.in_stock ? ` · In stock (${s.stock_kg} ${s.unit})` : ` · Purchasable (${s.purchasable_kg} ${s.unit})`}
                                              </small>
                                            </div>
                                            <button
                                              type="button"
                                              className="primary-button"
                                              disabled={applyingSub}
                                              onClick={() => acceptSubstitute(r.meal_id, ing, s)}
                                            >
                                              {applyingSub ? 'Updating…' : 'Accept'}
                                            </button>
                                          </div>
                                        ))}
                                      </div>
                                    ) : (
                                      <div className="recipe-ing-empty">No in-stock or purchasable substitutes available.</div>
                                    )
                                  )}
                                </div>
                              )}
                            </li>
                          );
                        })}
                      </ul>
                    )}
                  </div>
                </div>
              </div>
            );
          })}
          {!rows.length && <div className="card empty-state">No recipes found.</div>}
        </div>
      </main>
    </OrganizationLayout>
  );
}
