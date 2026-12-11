import { useEffect, useMemo, useState } from 'react';
import { Sparkles, CheckCircle2, AlertTriangle, School as SchoolIcon, Info, ShieldAlert } from 'lucide-react';
import { optimizeMealPlan, resolveOrganizationId, getOrganizationSchools, createProcurementOrder, getOptimizerInputs } from '../../services/organizationApi';
import './MealOptimizerPanel.css';

const inr = (n) => `₹ ${Number(n || 0).toLocaleString('en-IN', { maximumFractionDigits: 0 })}`;
const money = (n) => (Number(n) > 0 ? inr(n) : '—');

const NUTRIENT_LABEL = { calories: 'Calories', protein: 'Protein', iron: 'Iron', calcium: 'Calcium' };

// Group the "recipe not used" reasons so 170+ rows become a handful of understandable buckets.
function bucketOf(reason = '') {
  if (reason.startsWith('region:')) return 'Belongs to a different state';
  if (reason.startsWith('season:')) return 'Not in season for these dates';
  if (reason.includes('no price and no stock') || reason.includes('neither in stock')) return 'Ingredients not in stock or not purchasable';
  if (reason.includes('no ingredients')) return 'Recipe has no ingredients mapped';
  return 'Other';
}

function groupExcluded(list = []) {
  const m = new Map();
  list.forEach((e) => {
    const b = bucketOf(e.reason);
    if (!m.has(b)) m.set(b, []);
    m.get(b).push(e);
  });
  return [...m.entries()].sort((a, b) => b[1].length - a[1].length);
}

const regionOf = (s) => (s.region || '').trim();

function CreateOrderButton({ rows }) {
  const [state, setState] = useState({ busy: false, id: null, error: '' });
  if (!rows?.length) return null;
  const create = async () => {
    setState({ busy: true, id: null, error: '' });
    try {
      const orgId = await resolveOrganizationId();
      const order = await createProcurementOrder(orgId, {
        order_date: new Date().toISOString().slice(0, 10), status: 'pending',
        items: rows.map((p) => ({ ingredient_id: p.ingredient_id, quantity: Number(p.quantity_kg), unit_price: p.unit_price ?? null })),
      });
      setState({ busy: false, id: order.order_id, error: '' });
    } catch (e) { setState({ busy: false, id: null, error: e.message }); }
  };
  return (
    <div className="opt-actions">
      {state.id
        ? <span className="opt-ok"><CheckCircle2 size={15} /> Purchase order #{state.id} created. It will appear in the Procurement Report export.</span>
        : <button className="primary-button" onClick={create} disabled={state.busy}>{state.busy ? 'Creating…' : 'Create purchase order from this list'}</button>}
      {state.error && <span className="org-error">{state.error}</span>}
    </div>
  );
}

function CombinedBlock({ combined, stockShare }) {
  if (!combined) return null;
  const rows = combined.procurement || [];
  return (
    <div className="opt-result">
      <div className="opt-result-head"><h3><SchoolIcon size={15} /> Consolidated purchase order (all schools)</h3></div>
      <div className="opt-stats">
        <div><span>Order total</span><strong>{money(combined.total_purchase_cost)}</strong></div>
        <div><span>If each school bought alone</span><strong>{money(combined.sum_of_school_purchases)}</strong></div>
        <div><span>Saved by pooling stock</span><strong>{money(combined.saving_from_pooling_stock)}</strong></div>
      </div>
      {combined.warnings?.map((w, i) => <div className="opt-hint opt-hint-warn" key={i}>{w}</div>)}
      {rows.length > 0 && (
        <div className="opt-proc-table">
          <div className="opt-proc-row opt-th"><span>Ingredient</span><span>Quantity</span><span>Unit price</span><span>Cost</span></div>
          {rows.map((p) => (
            <div className="opt-proc-row" key={p.ingredient_id}>
              <span>{p.name}</span><span>{Number(p.quantity_kg).toLocaleString('en-IN')} kg</span><span>{money(p.unit_price)}</span><span>{money(p.estimated_cost)}</span>
            </div>
          ))}
        </div>
      )}
      <CreateOrderButton rows={rows} />
      <p className="opt-hint">{combined.note}</p>
    </div>
  );
}

function ResultBlock({ group, schoolById, requestedDays }) {
  const { data, error, label, ids } = group;
  if (error) return <div className="org-error">{label}: {error}</div>;
  if (!data) return null;

  const plan = data.plan || [];
  const notes = [...new Set([...(data.notes?.forecast_warnings || []), ...(data.warnings || [])])];
  const noPrices = plan.length > 0 && Number(data.total_full_cost || 0) === 0;
  const fallbackSchools = ids.map((id) => ({ school_id: id, school_name: schoolById[id]?.school_name || `School ${id}` }));
  const explanation = data.explanation || {};
  const substitutionsUsed = explanation.substitutions_used || data.substitutions_used || [];
  const lowStockAlerts = explanation.low_stock_alerts || data.low_stock_alerts || [];
  const bindingConstraints = explanation.binding_constraints || [];
  const sharedConstraints = explanation.shared_constraints || data.notes?.shared_constraints || null;
  const budgetStatus = explanation.budget_status;
  const nutritionStatus = explanation.nutrition_status;

  return (
    <div className="opt-result">
      <div className="opt-result-head">
        <h3><SchoolIcon size={15} /> {label}</h3>
        <div className="opt-pills">
          {budgetStatus?.within_budget != null && (
            <span className={budgetStatus.within_budget ? 'opt-pill opt-pill-ok' : 'opt-pill opt-pill-warn'}>
              {budgetStatus.within_budget ? 'Within budget' : 'Over budget cap'}
            </span>
          )}
          {nutritionStatus && (
            <span className={nutritionStatus.all_targets_met ? 'opt-pill opt-pill-ok' : 'opt-pill opt-pill-warn'}>
              {nutritionStatus.all_targets_met ? 'Nutrition met (all 4 nutrients)' : 'Nutrition shortfall'}
            </span>
          )}
          {plan.length > 0 && (
            <span className={data.feasible ? 'opt-pill opt-pill-ok' : 'opt-pill opt-pill-warn'}>
              {data.feasible ? 'All targets met' : 'Needs attention'}
            </span>
          )}
        </div>
      </div>

      {plan.length === 0 && (
        <div className="opt-empty">
          <AlertTriangle size={16} />
          <div>
            <strong>No plan could be made.</strong>
            <p>{data.warnings?.[0] || 'No usable recipes for these schools and dates.'}</p>
          </div>
        </div>
      )}

      {plan.length > 0 && (
        <>
          <div className="opt-info">
            <Info size={14} />
            <span>
              {plan.length} service day{plan.length > 1 ? 's' : ''} planned out of {requestedDays} requested.
              Days with no school service (weekends, holidays) are skipped.
              One menu per day is cooked for all schools listed in that row.
            </span>
          </div>

          <div className="opt-stats opt-stats-4">
            <div><span>Purchase cost</span><strong>{money(data.total_purchase_cost)}</strong></div>
            <div><span>Stock value used</span><strong>{money(data.total_stock_value_used)}</strong></div>
            <div>
              <span>Budget used {data.budget_utilization_includes_stock ? '(incl. stock)' : ''}</span>
              <strong>{data.budget_utilization_pct != null ? `${data.budget_utilization_pct}%` : '—'}</strong>
            </div>
            <div><span>Meals planned</span><strong>{plan.reduce((a, r) => a + (r.students || 0), 0).toLocaleString('en-IN')}</strong></div>
          </div>
          {noPrices && <div className="opt-hint">Ingredient prices were not found, so costs are not calculated for this plan.</div>}

          {nutritionStatus && !nutritionStatus.all_targets_met && (nutritionStatus.unmet_nutrition?.length > 0) && (
            <div className="opt-block-banner" style={{ marginBottom: 12 }}>
              <ShieldAlert size={16} />
              <div>
                <strong>Unmet nutrition targets ({data.status}) — shortfalls cannot be hidden:</strong>
                <ul>
                  {Object.values(
                    nutritionStatus.unmet_nutrition.reduce((acc, u) => {
                      const prev = acc[u.nutrient];
                      if (!prev || u.compliance_pct < prev.compliance_pct) acc[u.nutrient] = u;
                      return acc;
                    }, {})
                  ).map((u) => (
                    <li key={u.nutrient}>
                      <b>{NUTRIENT_LABEL[u.nutrient] || u.nutrient}:</b> worst day {u.compliance_pct}% on {u.date} ({u.band})
                      {u.shortfall != null && ` — achieved ${u.achieved} ${u.unit || ''} vs ${u.target} ${u.unit || ''} target (shortfall ${u.shortfall} ${u.unit || ''})`}
                    </li>
                  ))}
                </ul>
                {data.considered_recipes?.length > 0 && (
                  <p style={{ margin: '6px 0 0' }}>
                    Considered {data.considered_recipes.length} eligible recipe(s): {data.considered_recipes.slice(0, 6).map((c) => c.meal_name).join(', ')}
                    {data.considered_recipes.length > 6 ? ` (+${data.considered_recipes.length - 6} more)` : ''}.
                  </p>
                )}
              </div>
            </div>
          )}

          {data.notes?.ingredient_seasonality_fallback === true && (
            <div className="opt-hint opt-hint-warn" style={{ marginBottom: 12 }}>
              <strong>Seasonality fallback active:</strong> regional seasonal calendar (<code>ingredient_region_season</code>) had no entries for{' '}
              {(data.notes.ingredient_seasonality_fallback_names || []).length || 'some'} ingredient(s); supplier availability dates were used as fallback.
            </div>
          )}

          <div className="opt-cards">
            {plan.map((r) => {
              const schools = r.schools?.length ? r.schools : fallbackSchools;
              return (
                <article className="opt-day" key={`${r.date}-${r.meal_type || 'single'}`}>
                  <div className="opt-day-date">
                    <strong>{new Date(r.date).toLocaleDateString('en-IN', { day: '2-digit', month: 'short' })}</strong>
                    <span>{new Date(r.date).toLocaleDateString('en-IN', { weekday: 'long' })}</span>
                    {r.meal_type && <span className="opt-meal-type-tag">{r.meal_type}</span>}
                  </div>
                  <div className="opt-day-main">
                    <h4>{r.meal_name}</h4>
                    <p className="opt-why">{r.why?.join(' · ')}</p>
                    {r.substitutions_applied?.length > 0 && (
                      <div className="opt-sub-applied">
                        {r.substitutions_applied.map((s, idx) => (
                          <span key={idx} className="opt-sub-chip">
                            Substituted {s.original_name} → {s.substitute_name} ({s.reason})
                          </span>
                        ))}
                      </div>
                    )}
                    <div className="opt-for">
                      <small>Cooked for</small>
                      {schools.map((s) => (
                        <span className="opt-chip" key={s.school_id}>
                          {s.school_name}{s.students != null ? <b>{s.students}</b> : null}
                        </span>
                      ))}
                    </div>
                  </div>
                  <div className="opt-day-side">
                    <div className="opt-nut">
                      {Object.entries(r.nutrition_compliance_pct || {}).map(([k, v]) => (
                        <span key={k} className={v >= 99.5 ? 'opt-nut-ok' : 'opt-nut-bad'}>{NUTRIENT_LABEL[k] || k} {Math.round(v)}%</span>
                      ))}
                    </div>
                    {r.by_band?.length > 1 && (
                      <div className="opt-bands">
                        {r.by_band.map((b) => (
                          <span key={b.band} className="opt-band" title={`${b.label}: ${Math.round(b.portion_g_per_student)} g per child`}>
                            {b.label} · {Math.round(b.portion_g_per_student)} g
                          </span>
                        ))}
                      </div>
                    )}
                    <div className="opt-day-total"><span>{r.students} students</span><b>{money(r.estimated_cost)}</b></div>
                  </div>
                </article>
              );
            })}
          </div>

          {data.procurement?.length > 0 && (
            <>
              <h3 className="opt-sub">To procure</h3>
              <div className="opt-proc-table">
                <div className="opt-proc-row opt-th"><span>Ingredient</span><span>Quantity</span><span>Unit price</span><span>Cost</span></div>
                {data.procurement.map((p) => (
                  <div className="opt-proc-row" key={p.ingredient_id}>
                    <span>
                      {p.name}
                      {p.moq_applied && <small style={{ display: 'block', color: '#8a5a00' }}>MOQ applied (need {p.raw_shortfall_kg} kg → min {p.min_order_qty_kg} kg)</small>}
                    </span>
                    <span>{p.quantity_kg} kg</span>
                    <span>{money(p.unit_price)}</span>
                    <span>{money(p.estimated_cost)}</span>
                  </div>
                ))}
              </div>
              {data.moq_adjustments?.length > 0 && (
                <div className="opt-hint opt-hint-warn">
                  <strong>Minimum order quantity rounding applied:</strong>{' '}
                  {data.moq_adjustments.map((m) => `${m.name}: ${m.raw_shortfall_kg} → ${m.rounded_purchase_kg} kg (+₹${m.added_cost})`).join(' · ')}
                </div>
              )}
              {!data.resource_share_pct && <CreateOrderButton rows={data.procurement} />}
            </>
          )}
        </>
      )}

      {data.personalized_on && (
        <details className="opt-details">
          <summary><Info size={13} /> What this plan is personalised on</summary>
          <ul>
            <li>Region: {data.personalized_on.region || 'not set'}{data.personalized_on.region_source ? ` (${data.personalized_on.region_source})` : ''}</li>
            <li>Children: {(data.personalized_on.age_gender_groups || []).map((g) => `${g.label} ~${Math.round(g.children_per_day_avg)}/day`).join(' · ') || 'no class data — primary norms used'}</li>
            <li>Budget for this plan: {data.personalized_on.budget_for_plan != null ? inr(data.personalized_on.budget_for_plan) : 'no budget set'}</li>
            <li>Season(s): {(data.personalized_on.seasons || []).join(', ') || '—'} · Service days: {data.personalized_on.service_days ?? '—'}</li>
            <li>Attendance forecast: {data.personalized_on.attendance_basis || '—'}{data.personalized_on.attendance_confidence ? ` (${data.personalized_on.attendance_confidence} confidence)` : ''}</li>
            <li>This school's own dish feedback/waste history: {data.personalized_on.dish_history?.has_feedback || data.personalized_on.dish_history?.has_waste_history ? 'used' : 'none yet (organisation averages used)'}</li>
            {data.resource_share_pct != null && <li>Share of shared stock &amp; suppliers: {data.resource_share_pct}%</li>}
          </ul>
        </details>
      )}

      {data.notes?.budget_slices?.length > 0 && (
        <details className="opt-details">
          <summary><Info size={13} /> How the budget was worked out</summary>
          <p className="opt-hint">
            Budget for this plan = (allocation − money already spent) × this plan's service days ÷ remaining service days in the budget period.
            Weekends and holidays are not counted, and unspent money carries over automatically.
          </p>
          <div className="opt-proc-table">
            <div className="opt-proc-row opt-th"><span>School</span><span>Allocated</span><span>Already spent</span><span>This plan may spend</span></div>
            {data.notes.budget_slices.map((b) => (
              <div className="opt-proc-row" key={b.budget_id} title={`${b.plan_service_days} of ${b.remaining_service_days} remaining service days`}>
                <span>{(data.notes.school_inputs || []).find((s) => s.school_id === b.school_id)?.school_name || `School ${b.school_id}`}</span>
                <span>{money(b.allocated)}</span>
                <span>{money(b.net_spent_before_plan)}</span>
                <span>{money(b.slice)} <small>({b.plan_service_days}/{b.remaining_service_days} days)</small></span>
              </div>
            ))}
          </div>
        </details>
      )}

      {sharedConstraints && (
        <div className="opt-hint">
          <strong>Shared menu governing rules:</strong>{' '}
          Budget governed by <b>{sharedConstraints.governing_school_name || 'tightest school'}</b> ({inr(sharedConstraints.shared_budget_cap)} total cap for {sharedConstraints.regions_rule}).
        </div>
      )}

      {substitutionsUsed.length > 0 && (
        <details className="opt-details" open>
          <summary><Info size={13} /> Automatic ingredient substitutions applied ({substitutionsUsed.length})</summary>
          <ul>
            {substitutionsUsed.map((s, idx) => (
              <li key={idx}>
                <b>{s.meal_name}:</b> {s.original_name} → <b>{s.substitute_name}</b> ({s.similarity_pct != null ? `${s.similarity_pct}% match · ` : ''}{s.reason})
              </li>
            ))}
          </ul>
        </details>
      )}

      {lowStockAlerts.length > 0 && (
        <details className="opt-details" open>
          <summary><AlertTriangle size={13} /> Low-stock alerts after planned usage ({lowStockAlerts.length})</summary>
          <ul>
            {lowStockAlerts.map((a) => (
              <li key={a.ingredient_id}>
                <b>{a.name}:</b> {a.in_stock_kg ?? a.starting_stock_kg} kg on hand → {a.remaining_after_plan_kg ?? a.projected_remaining_kg} kg left (reorder level: {a.reorder_level_kg} kg)
              </li>
            ))}
          </ul>
        </details>
      )}

      {bindingConstraints.length > 0 && (
        <details className="opt-details">
          <summary><Info size={13} /> Binding constraints &amp; inputs enforced ({bindingConstraints.length})</summary>
          <ul>{bindingConstraints.map((c, idx) => <li key={idx}>{c}</li>)}</ul>
        </details>
      )}

      {notes.length > 0 && (
        <div className="opt-hint opt-hint-warn">
          <strong>Forecast &amp; data warnings ({notes.length}):</strong>
          <ul style={{ margin: '4px 0 0', paddingLeft: 18 }}>
            {notes.map((w, i) => <li key={i}>{w}</li>)}
          </ul>
        </div>
      )}

      {data.excluded_recipes?.length > 0 && (
        <details className="opt-details">
          <summary>{data.excluded_recipes.length} recipe(s) not used — why?</summary>
          {groupExcluded(data.excluded_recipes).map(([bucket, items]) => (
            <details className="opt-bucket" key={bucket}>
              <summary>{bucket} <b>{items.length}</b></summary>
              <ul>
                {items.slice(0, 60).map((e) => (
                  <li key={e.meal_id}>
                    <span>{e.meal_name}</span>
                    <small> — {e.reason}</small>
                    {e.substitutes?.length > 0 && (
                      <div className="opt-sub-list">
                        {e.substitutes.map((m) => (
                          <div key={m.ingredient_id} className="opt-sub-item">
                            <span>Replace <strong>{m.ingredient_name}</strong> with: </span>
                            {m.substitutes?.length > 0
                              ? m.substitutes.map((s) => (
                                  <span key={s.ingredient_id} className="opt-sub-chip">
                                    {s.name} ({s.nutrition_similarity_pct}% match{s.price_per_unit != null ? ` · ₹${s.price_per_unit}/${s.unit}` : ''}{s.in_stock ? ' · In stock' : ' · Purchasable'})
                                  </span>
                                ))
                              : <span>No in-stock or purchasable substitutes available</span>}
                          </div>
                        ))}
                      </div>
                    )}
                  </li>
                ))}
              </ul>
            </details>
          ))}
        </details>
      )}
    </div>
  );
}

export default function MealOptimizerPanel({ onSaved }) {
  const [days, setDays] = useState(7);
  const [startDate, setStartDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [mode, setMode] = useState('separate');          // separate (personalised, default) | together
  const [schools, setSchools] = useState([]);
  const [selected, setSelected] = useState([]);
  const [region, setRegion] = useState('');
  const [mealSlotMode, setMealSlotMode] = useState('single'); // single | lunch | breakfast_lunch
  const [groups, setGroups] = useState([]);              // [{label, ids, data, error}]
  const [combined, setCombined] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [saved, setSaved] = useState(false);
  const [loadingSchools, setLoadingSchools] = useState(true);
  const [inputsData, setInputsData] = useState(null);
  const [inputsLoading, setInputsLoading] = useState(false);
  const [inputsError, setInputsError] = useState('');

  useEffect(() => {
    (async () => {
      try {
        const id = await resolveOrganizationId();
        const list = await getOrganizationSchools(id);
        setSchools(list || []);
        setSelected((list || []).map((s) => s.school_id));
      } catch (e) { setError(e.message); } finally { setLoadingSchools(false); }
    })();
  }, []);

  useEffect(() => {
    if (loadingSchools || !selected.length) {
      setInputsData(null);
      setInputsError('');
      return;
    }
    let cancelled = false;
    (async () => {
      setInputsLoading(true);
      setInputsError('');
      try {
        const orgId = await resolveOrganizationId();
        const data = await getOptimizerInputs(orgId, { startDate, days: Number(days), schoolIds: selected });
        if (!cancelled) setInputsData(data);
      } catch (e) {
        if (!cancelled) setInputsError(e.message || 'Could not load planning inputs.');
      } finally {
        if (!cancelled) setInputsLoading(false);
      }
    })();
    return () => { cancelled = true; };
  }, [loadingSchools, startDate, days, selected]);

  const schoolById = useMemo(() => Object.fromEntries(schools.map((s) => [s.school_id, s])), [schools]);
  const regions = useMemo(() => [...new Set(schools.map(regionOf).filter(Boolean))].sort(), [schools]);
  const chosen = schools.filter((s) => selected.includes(s.school_id));
  const chosenRegions = [...new Set(chosen.map(regionOf).filter(Boolean))];
  const mixedRegions = !region && mode === 'together' && chosenRegions.length > 1;
  const missingRegion = !region && chosen.some((s) => !regionOf(s));

  const missingBySchool = useMemo(() => {
    if (!inputsData?.schools) return [];
    return inputsData.schools.filter((s) => (s.missing_inputs || []).length > 0);
  }, [inputsData]);
  const inputsBlocked = Boolean(inputsError) || missingBySchool.length > 0 || (selected.length > 0 && !inputsLoading && !inputsData);

  const toggle = (sid) => { setSelected((c) => (c.includes(sid) ? c.filter((x) => x !== sid) : [...c, sid])); setGroups([]); };
  const pickRegion = (r) => { setSelected(schools.filter((s) => regionOf(s) === r).map((s) => s.school_id)); setGroups([]); };

  const run = async (save) => {
    if (!selected.length) { setError('Select at least one school.'); return; }
    if (inputsBlocked) {
      const detail = missingBySchool.map((s) => `${s.school_name}: ${s.missing_inputs.join(', ')}`).join(' | ');
      setError(inputsError || `Cannot run until missing inputs are provided — ${detail}`);
      return;
    }
    setBusy(true); setError(''); setSaved(false);
    try {
      const orgId = await resolveOrganizationId();
      const payload = {
        days: Number(days),
        start_date: startDate,
        school_ids: selected,
        save_as_draft: save,
        per_school: mode === 'separate',
        age_bands: true,
        gender_bands: true,
        portion_scaling: true,
        demand_basis: 'recommended',
        school_history: true,
        allow_substitutions: true,
        hard_budget: true,
        strict_inputs: true,
      };
      if (mealSlotMode === 'lunch') payload.meal_types = ['lunch'];
      else if (mealSlotMode === 'breakfast_lunch') payload.meal_types = ['breakfast', 'lunch'];
      if (region) payload.region = region;
      const resp = await optimizeMealPlan(orgId, payload);
      let out;
      if (resp.mode === 'per_school') {
        out = resp.plans.map((p) => ({ label: p.school_name, ids: [p.school_id], data: p.result, error: p.error }));
        setCombined(resp.combined || null);
      } else {
        out = [{ label: chosen.length === 1 ? chosen[0].school_name : `${chosen.length} schools · one shared menu`, ids: selected, data: resp }];
        setCombined(null);
      }
      setGroups(out);
      if (save && out.some((g) => g.data?.saved_meal_plan_ids?.length)) { setSaved(true); onSaved?.(); }
    } catch (e) { setError(e.message); } finally { setBusy(false); }
  };

  const hasPlan = groups.some((g) => g.data?.plan?.length);

  return (
    <section className="card opt-panel">
      <div className="opt-head">
        <div>
          <h2><Sparkles size={18} /> Optimized meal plan</h2>
          <p>Lowest-cost menu that meets nutrition targets, using your recipes, stock, prices and predicted attendance.</p>
        </div>
      </div>

      <div className="opt-form">
        <div className="opt-field">
          <label>Start date</label>
          <input type="date" value={startDate} onChange={(e) => { setStartDate(e.target.value); setGroups([]); }} disabled={busy} />
        </div>
        <div className="opt-field">
          <label>Period</label>
          <select value={days} onChange={(e) => { setDays(e.target.value); setGroups([]); }} disabled={busy}>
            {[3, 5, 7, 10, 14].map((d) => <option key={d} value={d}>{d} days</option>)}
          </select>
        </div>
        <div className="opt-field">
          <label>Menu region</label>
          <select value={region} onChange={(e) => { setRegion(e.target.value); setGroups([]); }} disabled={busy}>
            <option value="">Each school's own region</option>
            {regions.map((r) => <option key={r} value={r}>{r}</option>)}
          </select>
        </div>
        <div className="opt-field">
          <label>Meal schedule</label>
          <select value={mealSlotMode} onChange={(e) => { setMealSlotMode(e.target.value); setGroups([]); }} disabled={busy}>
            <option value="single">Single daily meal</option>
            <option value="lunch">Lunch only</option>
            <option value="breakfast_lunch">Breakfast + Lunch</option>
          </select>
        </div>
        <div className="opt-field opt-field-wide">
          <label>Plan type</label>
          <div className="opt-seg">
            <button type="button" className={mode === 'together' ? 'on' : ''} onClick={() => { setMode('together'); setGroups([]); setCombined(null); }}>One shared menu</button>
            <button type="button" className={mode === 'separate' ? 'on' : ''} onClick={() => { setMode('separate'); setGroups([]); setCombined(null); }}>Personalised plan per school (recommended)</button>
          </div>
        </div>
        <button className="primary-button opt-go" onClick={() => run(false)} disabled={busy || !selected.length || inputsLoading || inputsBlocked}>
          {busy ? 'Optimizing…' : inputsLoading ? 'Checking inputs…' : 'Generate plan'}
        </button>
      </div>

      <div className="opt-schools">
        <div className="opt-schools-head">
          <strong>Schools <em>{selected.length} of {schools.length} selected</em></strong>
          <span>
            {regions.length > 1 && regions.map((r) => <button type="button" key={r} onClick={() => pickRegion(r)}>{r} only</button>)}
            <button type="button" onClick={() => { setSelected(schools.map((s) => s.school_id)); setGroups([]); }}>All</button>
            <button type="button" onClick={() => { setSelected([]); setGroups([]); }}>None</button>
          </span>
        </div>
        {loadingSchools ? <p className="opt-muted">Loading schools…</p> : !schools.length ? <p className="opt-muted">No active schools are assigned to this organization.</p> : (
          <div className="opt-school-list">
            {schools.map((s) => {
              const on = selected.includes(s.school_id);
              return (
                <button type="button" key={s.school_id} className={`opt-school ${on ? 'on' : ''}`} onClick={() => toggle(s.school_id)} disabled={busy}>
                  <span className="opt-tick">{on ? '✓' : ''}</span>
                  <span className="opt-school-text">
                    <b>{s.school_name}</b>
                    <small>{regionOf(s) || 'Region not set'}</small>
                  </span>
                </button>
              );
            })}
          </div>
        )}
        {mixedRegions && <div className="opt-hint opt-hint-warn">Selected schools are in different states ({chosenRegions.join(', ')}). Only region-neutral recipes can serve all of them — pick one state, or use “Personalised plan per school”.</div>}
        {missingRegion && <div className="opt-hint">Some schools have no region saved on their profile, so regional recipes are not restricted for them. Choose a Menu region above, or set the region on the school profile.</div>}
      </div>

      {selected.length > 0 && (
        <div className="opt-inputs-box">
          <div className="opt-inputs-head">
            <strong>Planning inputs check</strong>
            {inputsData?.nutrition_norms?.source_label && (
              <span className="opt-norm-source">Nutrition norms source: {inputsData.nutrition_norms.source_label}</span>
            )}
          </div>
          {inputsLoading && <p className="opt-muted">Loading enrollment, forecast, budget, and nutrition norms…</p>}
          {inputsError && <div className="org-error">{inputsError}</div>}

          {!inputsLoading && inputsData && (
            <>
              {inputsData.nutrition_norms?.norms?.length > 0 && (
                <div className="opt-norms-strip">
                  {inputsData.nutrition_norms.norms.map((n) => (
                    <span className="opt-norm-chip" key={n.stage}>
                      <b>{n.stage_label || n.stage}:</b> {n.calories_kcal} kcal · {n.protein_g} g protein
                    </span>
                  ))}
                </div>
              )}

              <div className="opt-inputs-table">
                <div className="opt-inputs-row opt-th">
                  <span>School</span>
                  <span>Enrollment groups</span>
                  <span>Attendance forecast</span>
                  <span>Budget ({days} days)</span>
                  <span>Status</span>
                </div>
                {(inputsData.schools || []).map((s) => (
                  <div className="opt-inputs-row" key={s.school_id}>
                    <span><strong>{s.school_name}</strong><small>{s.total_enrolled} enrolled</small></span>
                    <span>
                      {s.enrollment_groups?.length
                        ? s.enrollment_groups.map((g) => `${g.label} (~${g.students_est})`).join(' · ')
                        : <em className="opt-miss">Missing enrollment</em>}
                    </span>
                    <span>
                      {s.attendance_forecast?.service_days
                        ? `${s.attendance_forecast.avg_recommended_meals ?? '—'} meals/day (${s.attendance_forecast.service_days} service days)`
                        : <em className="opt-miss">No service days / forecast</em>}
                    </span>
                    <span>
                      {s.budget?.period_budget != null
                        ? inr(s.budget.period_budget)
                        : <em className="opt-miss">Missing budget allocation</em>}
                    </span>
                    <span>
                      {s.ready
                        ? <span className="opt-pill opt-pill-ok">Ready</span>
                        : <span className="opt-pill opt-pill-warn">Missing: {s.missing_inputs.join(', ')}</span>}
                    </span>
                  </div>
                ))}
              </div>

              {missingBySchool.length > 0 && (
                <div className="opt-block-banner">
                  <ShieldAlert size={16} />
                  <div>
                    <strong>Optimization blocked until required inputs are complete:</strong>
                    <ul>
                      {missingBySchool.map((s) => (
                        <li key={s.school_id}>{s.school_name}: missing {s.missing_inputs.join(', ')}</li>
                      ))}
                    </ul>
                  </div>
                </div>
              )}
            </>
          )}
        </div>
      )}

      {error && <div className="org-error">{error}</div>}

      {groups.map((g, i) => <ResultBlock key={i} group={g} schoolById={schoolById} requestedDays={days} />)}
      <CombinedBlock combined={combined} />

      {hasPlan && (
        <div className="opt-actions">
          {saved
            ? <span className="opt-ok"><CheckCircle2 size={15} /> Saved as draft for {mode === 'together' ? 'each selected school' : 'each school'}</span>
            : <button className="primary-button" onClick={() => run(true)} disabled={busy}>Approve &amp; save as draft</button>}
        </div>
      )}
    </section>
  );
}
