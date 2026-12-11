import { useEffect, useState } from 'react';
import { Building2, Utensils, Truck, Star, Bell, Package, CheckCircle2, AlertTriangle, ArrowRight } from 'lucide-react';
import OrganizationLayout from '../components/organization/OrganizationLayout';
import { getOrganizationDashboard, getInventory, getIngredients, getOrganizationSchools, getOrganizationMealPlans, resolveOrganizationId } from '../services/organizationApi';
import { useOrganizationProfile } from '../components/organization/OrganizationGuard';
import OrganizationOnboarding from './OrganizationOnboarding';
import './Dashboard.css';

function StatCard({icon:Icon,title,value,subtitle}){return <div className="stat-card"><div className="stat-icon"><Icon size={23}/></div><div><p>{title}</p><h2>{value}</h2><span>{subtitle}</span></div><ArrowRight size={18} className="stat-arrow"/></div>}

function formatMealPlanDate(value) {
 const raw=String(value).slice(0,10);
 const date=new Date(`${raw}T00:00:00`);
 return Number.isNaN(date.getTime())?raw:date.toLocaleDateString('en-GB',{weekday:'short',day:'2-digit',month:'short'});
}

// Main (personalized) dashboard — only reachable once the organization profile is saved.
function PersonalizedDashboard(){
 const [data,setData]=useState(null),[inventory,setInventory]=useState([]),[ingredients,setIngredients]=useState([]),[schools,setSchools]=useState([]),[plans,setPlans]=useState([]),[error,setError]=useState('');
 const [selectedPlanDate,setSelectedPlanDate]=useState('');
 useEffect(()=>{(async()=>{try{const [d,id]=await Promise.all([getOrganizationDashboard(),resolveOrganizationId()]);setData(d);const [inv,ings,sch,mealPlans]=await Promise.all([getInventory(id),getIngredients(),getOrganizationSchools(id),getOrganizationMealPlans(id)]);setInventory(inv);setIngredients(Array.isArray(ings)?ings:[]);setSchools(Array.isArray(sch)?sch:[]);setPlans(Array.isArray(mealPlans)?mealPlans:[])}catch(e){setError(e.message)}})()},[]);
 const ingredientName=(id)=>ingredients.find(x=>x.ingredient_id===id)?.name||'Unnamed ingredient';
 const low=inventory.filter(i=>i.reorder_level!=null && Number(i.current_quantity||0)<=Number(i.reorder_level));
 const mealPlanRows=plans.flatMap(p=>(p.items||[]).map(item=>({...item,school_name:p.school_name,meal_plan_id:p.meal_plan_id}))).filter(item=>item.date).sort((a,b)=>String(a.date).localeCompare(String(b.date))||String(a.school_name||'').localeCompare(String(b.school_name||'')));
 const mealPlanDates=[...new Set(mealPlanRows.map(item=>String(item.date).slice(0,10)))];
 const activePlanDate=mealPlanDates.includes(selectedPlanDate)?selectedPlanDate:mealPlanDates[0];
 const visibleMealPlanRows=mealPlanRows.filter(item=>String(item.date).slice(0,10)===activePlanDate);
 const alerts=[...(data?.pending_actions||[]).map(x=>({type:'warning',title:'Action required',detail:x})),...low.slice(0,5).map(i=>({type:'danger',title:'Low stock',detail:`${ingredientName(i.ingredient_id)}: ${i.current_quantity ?? 0} available`}))];
 return (
  <OrganizationLayout title="Organization Dashboard" subtitle="Organization Dashboard">
   <main className="dashboard-page">
    <div className="hero">
     <div><span>Organization operations</span><h1>{data?.organization?.organization_name || 'Organization Dashboard'}</h1><p>Monitor assigned schools, meal planning, inventory and delivery activity from one place.</p></div>
     <div className="hero-food">🍚 🥗</div>
    </div>
    {error&&<div className="org-error">{error}</div>}
    <div className="stats-grid">
     <StatCard icon={Building2} title="Schools Managed" value={data?.schools_managed ?? '—'} subtitle="Active assignments"/>
     <StatCard icon={Utensils} title="Active Meal Plans" value={data?.active_meal_plans ?? '—'} subtitle="From assigned schools"/>
     <StatCard icon={Truck} title="Pending Deliveries" value={data?.pending_deliveries ?? '—'} subtitle="Require attention"/>
     <StatCard icon={Star} title="Organization Score" value={data ? `${Number(data.organization_score||0).toFixed(0)} / 100` : '—'} subtitle="Average recorded score"/>
    </div>
    <div className="dashboard-grid">
     <section className="operations card">
      <div className="section-header"><div><h2>Organization Status</h2><span>Current operational summary</span></div></div>
      <div className="operation-stats">
       <div><Building2/><span>Assigned Schools</span><strong>{data?.schools_managed??0}</strong></div>
       <div><Utensils/><span>Meal Plans</span><strong>{data?.active_meal_plans??0}</strong></div>
       <div><Truck/><span>Pending Deliveries</span><strong>{data?.pending_deliveries??0}</strong></div>
       <div><CheckCircle2/><span>Low Stock Items</span><strong>{low.length}</strong></div>
      </div>
     </section>
     <section className="alerts card">
      <div className="section-header"><div><h2><Bell size={20}/> Alerts & Notifications</h2><span>Items requiring attention</span></div></div>
      <div className="alert-list">{alerts.length ? alerts.map((a,i)=><div className={`alert-item ${a.type}`} key={i}><div className="alert-icon"><AlertTriangle size={18}/></div><div className="alert-content"><strong>{a.title}</strong><small>{a.detail}</small></div></div>):<div className="empty-state">No pending organization alerts.</div>}</div>
     </section>
    </div>
    <div className="bottom-grid">
     <section className="card">
      <div className="section-header"><h2>Schools currently in service</h2><a href="/organization/schools">View schools →</a></div>
      {schools.length ? schools.map(s=><div className="inventory-row" key={s.assignment_id||s.school_id}><span><strong>{s.school_name}</strong><small style={{display:'block'}}>Service since {s.operation_start_date||'—'}</small></span><span>Until {s.operation_end_date||'Ongoing'}</span></div>):<div className="empty-state">No schools are currently within an active service period.</div>}
     </section>
     <section className="card">
      <div className="section-header"><h2>Seven-day meal plan</h2><a href="/organization/meal-planning">Open meal planning →</a></div>
      {mealPlanRows.length ? (
       <>
        <div className="meal-plan-tabs" role="tablist" aria-label="Meal plan dates">
         {mealPlanDates.map(date=><button type="button" role="tab" aria-selected={activePlanDate===date} className={activePlanDate===date?'on':''} key={date} onClick={()=>setSelectedPlanDate(date)}>{formatMealPlanDate(date)}</button>)}
        </div>
        <div role="tabpanel">
         {visibleMealPlanRows.map((item,i)=><div className="inventory-row meal-plan-row" key={item.meal_plan_item_id||i}>
          <span><strong>{item.school_name}</strong><small style={{display:'block'}}>{item.meal_name||'Meal not named'}</small></span>
          <span>{item.meal_type||'Meal'}</span>
          <strong>{item.expected_students??'—'} students</strong>
         </div>)}
        </div>
       </>
      ) : <div className="empty-state">No meal plans scheduled for the next 7 days. <a href="/organization/meal-planning">Open meal planning →</a></div>}
     </section>
    </div>
    <div className="bottom-grid">
     <section className="card">
      <div className="section-header"><h2>Inventory Snapshot</h2><a href="/organization/inventory">View inventory →</a></div>
      {inventory.slice(0,5).map(i=><div className="inventory-row" key={i.inventory_id}><span>{ingredientName(i.ingredient_id)}</span><span className={Number(i.current_quantity||0)<=Number(i.reorder_level||-1)?'low':'good'}>{Number(i.current_quantity||0)<=Number(i.reorder_level||-1)?'Low stock':'Available'}</span><strong>{i.current_quantity ?? 0}</strong></div>)}
      {!inventory.length&&<div className="empty-state">No inventory records yet.</div>}
     </section>
     <section className="card">
      <div className="section-header"><h2>Quick Actions</h2></div>
      <div className="quick-actions"><a href="/organization/budget">View allocated budgets <ArrowRight size={15}/></a></div>
     </section>
    </div>
   </main>
  </OrganizationLayout>
 );
}

// Profile NOT saved yet -> "complete profile" dashboard
// Profile saved         -> personalized dashboard
export default function OrganizationDashboard(){
 const {complete}=useOrganizationProfile();
 return complete ? <PersonalizedDashboard/> : <OrganizationOnboarding/>;
}
