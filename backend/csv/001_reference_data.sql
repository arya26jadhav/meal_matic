-- MealMatic real-data foundation (PostgreSQL)
-- Additive/idempotent reference seed. Run on a BACKED-UP database first.
-- Does not invent school/NGO records, school-org assignments, prices, attendance or budgets.

BEGIN;

CREATE TABLE IF NOT EXISTS public.mealmatic_data_source (
  source_id BIGSERIAL PRIMARY KEY,
  entity_type VARCHAR(40) NOT NULL,
  source_name VARCHAR(200) NOT NULL,
  source_url TEXT NOT NULL,
  source_version VARCHAR(100),
  access_date DATE NOT NULL DEFAULT CURRENT_DATE,
  verification_status VARCHAR(30) NOT NULL DEFAULT 'needs_review',
  notes TEXT,
  UNIQUE(entity_type, source_name, source_url)
);

CREATE TABLE IF NOT EXISTS public.mealmatic_nutrition_standard (
  standard_id BIGSERIAL PRIMARY KEY,
  scheme_name VARCHAR(100) NOT NULL,
  effective_from DATE,
  effective_to DATE,
  school_stage VARCHAR(30) NOT NULL,
  energy_kcal NUMERIC(8,2),
  protein_g NUMERIC(8,2),
  food_grains_g NUMERIC(8,2),
  pulses_g NUMERIC(8,2),
  vegetables_g NUMERIC(8,2),
  oil_fat_g NUMERIC(8,2),
  material_cost_inr NUMERIC(10,2),
  basis VARCHAR(100) NOT NULL DEFAULT 'per child per school day',
  source_id BIGINT REFERENCES public.mealmatic_data_source(source_id),
  source_note TEXT,
  UNIQUE(scheme_name, effective_from, school_stage)
);

CREATE TABLE IF NOT EXISTS public.mealmatic_state_reference (
  state_code VARCHAR(3) PRIMARY KEY,
  state_name VARCHAR(100) NOT NULL UNIQUE,
  administrative_type VARCHAR(30) NOT NULL CHECK (administrative_type IN ('STATE','UNION TERRITORY')),
  source_id BIGINT REFERENCES public.mealmatic_data_source(source_id)
);

INSERT INTO public.mealmatic_data_source(entity_type,source_name,source_url,source_version,verification_status,notes)
VALUES
 ('nutrition_standard','PM POSHAN official food norms and material cost','https://pmposhan.education.gov.in/Meal%20Provision.html','Official PM POSHAN webpage; checked 2026-10-23','verified_source','Contains food norms and material-cost revision effective 2025-05-01. Re-check official page before policy use.'),
 ('nutrition_standard','PM POSHAN Scheme Guidelines','https://pmposhan.education.gov.in/Files/Guidelines/2023/Guidelines%20on%20PM%20POSHAN%20SCHEME.pdf','2023 guidelines','verified_source','Guidelines state that states/UTs authorize indicative menus; do not treat generic regional dishes as state-approved menus.'),
 ('ingredient','Indian Food Composition Tables 2017 (ICMR-NIN)','https://www.nin.res.in/ebooks/IFCT2017_16122024.pdf','IFCT 2017','verified_source','Official Indian raw-food nutrient composition; basis is generally raw food. Match ingredient identity and food state carefully.'),
 ('recipe','Indian Nutrient Databank (INDB)','https://www.anuvaad.org.in/indian-nutrient-databank/','INDB website; 1,014 recipes described by publisher','source_found','Open-access recipe/nutrient resource. Check download terms and record each imported recipe source and serving basis.'),
 ('school','UDISE+ official portal','https://udiseplus.gov.in/','Current portal','verified_source','Use official school identity/UDISE code only from an authorized downloadable/public directory. Do not infer private contact data.'),
 ('school','Open Government Data India - UDISE+ catalogue','https://www.data.gov.in/catalog/unified-district-information-system-education-plus-udise-plus','Catalogue updated 2025-06-27 per portal','verified_source','Provides UDISE+ catalogue/resources; confirm the specific resource includes individual school-level records before importing.'),
 ('organization','NGO Darpan portal','https://ngodarpan.gov.in/','Current portal','source_found','Use public registry records only where accessible; record registration number only if verified in the source.'),
 ('meal_operations','PM POSHAN state-wise monitoring','https://pmposhan.education.gov.in/Statewise%20Data.html','Current page','verified_source','State/UT scheme monitoring source; not a substitute for each state’s currently authorized menu.'),
 ('meal_operations','PM POSHAN food-grain allocations','https://pmposhan.education.gov.in/Food%20Grain.html','Current page','verified_source','Official allocation orders by period; not a substitute for school-specific procurement or actual delivery records.')
ON CONFLICT(entity_type,source_name,source_url) DO UPDATE SET
 source_version=EXCLUDED.source_version,
 verification_status=EXCLUDED.verification_status,
 notes=EXCLUDED.notes;

INSERT INTO public.mealmatic_state_reference(state_code,state_name,administrative_type,source_id)
SELECT v.state_code,v.state_name,v.administrative_type,s.source_id
FROM (VALUES
 ('AP','Andhra Pradesh','STATE'),('AR','Arunachal Pradesh','STATE'),('AS','Assam','STATE'),('BR','Bihar','STATE'),
 ('CG','Chhattisgarh','STATE'),('GA','Goa','STATE'),('GJ','Gujarat','STATE'),('HR','Haryana','STATE'),
 ('HP','Himachal Pradesh','STATE'),('JH','Jharkhand','STATE'),('KA','Karnataka','STATE'),('KL','Kerala','STATE'),
 ('MP','Madhya Pradesh','STATE'),('MH','Maharashtra','STATE'),('MN','Manipur','STATE'),('ML','Meghalaya','STATE'),
 ('MZ','Mizoram','STATE'),('NL','Nagaland','STATE'),('OD','Odisha','STATE'),('PB','Punjab','STATE'),
 ('RJ','Rajasthan','STATE'),('SK','Sikkim','STATE'),('TN','Tamil Nadu','STATE'),('TS','Telangana','STATE'),
 ('TR','Tripura','STATE'),('UP','Uttar Pradesh','STATE'),('UK','Uttarakhand','STATE'),('WB','West Bengal','STATE'),
 ('AN','Andaman and Nicobar Islands','UNION TERRITORY'),('CH','Chandigarh','UNION TERRITORY'),
 ('DN','Dadra and Nagar Haveli and Daman and Diu','UNION TERRITORY'),('DL','Delhi','UNION TERRITORY'),
 ('JK','Jammu and Kashmir','UNION TERRITORY'),('LA','Ladakh','UNION TERRITORY'),
 ('LD','Lakshadweep','UNION TERRITORY'),('PY','Puducherry','UNION TERRITORY')
) AS v(state_code,state_name,administrative_type)
JOIN public.mealmatic_data_source s ON s.entity_type='meal_operations' AND s.source_name='PM POSHAN state-wise monitoring'
ON CONFLICT(state_code) DO UPDATE SET state_name=EXCLUDED.state_name,administrative_type=EXCLUDED.administrative_type,source_id=EXCLUDED.source_id;

-- Official PM POSHAN webpage lists these food norms. Energy/protein values are the scheme's commonly stated norms.
-- The material cost below is the published rate effective 2025-05-01, not a supplier price or an individual school's allocation.
INSERT INTO public.mealmatic_nutrition_standard
(scheme_name,effective_from,school_stage,energy_kcal,protein_g,food_grains_g,pulses_g,vegetables_g,oil_fat_g,material_cost_inr,source_id,source_note)
SELECT 'PM POSHAN',DATE '2025-05-01',v.school_stage,v.energy_kcal,v.protein_g,v.food_grains_g,v.pulses_g,v.vegetables_g,v.oil_fat_g,v.material_cost_inr,s.source_id,
 'Per child per school day. Scheme norm/reference only; calculate each recipe from its ingredient quantities and a consistent nutrition basis. Material cost is policy norm, not current local market cost.'
FROM (VALUES
 ('primary',450.00,12.00,100.00,20.00,50.00,5.00,6.78),
 ('upper_primary',700.00,20.00,150.00,30.00,75.00,7.50,10.17)
) AS v(school_stage,energy_kcal,protein_g,food_grains_g,pulses_g,vegetables_g,oil_fat_g,material_cost_inr)
JOIN public.mealmatic_data_source s ON s.entity_type='nutrition_standard' AND s.source_name='PM POSHAN official food norms and material cost'
ON CONFLICT(scheme_name,effective_from,school_stage) DO UPDATE SET
 energy_kcal=EXCLUDED.energy_kcal,protein_g=EXCLUDED.protein_g,food_grains_g=EXCLUDED.food_grains_g,
 pulses_g=EXCLUDED.pulses_g,vegetables_g=EXCLUDED.vegetables_g,oil_fat_g=EXCLUDED.oil_fat_g,
 material_cost_inr=EXCLUDED.material_cost_inr,source_id=EXCLUDED.source_id,source_note=EXCLUDED.source_note;

COMMIT;

-- Quick validation
SELECT administrative_type, COUNT(*) AS count FROM public.mealmatic_state_reference GROUP BY administrative_type ORDER BY administrative_type;
SELECT scheme_name, school_stage, energy_kcal, protein_g, food_grains_g, pulses_g, vegetables_g, oil_fat_g, material_cost_inr, effective_from FROM public.mealmatic_nutrition_standard ORDER BY school_stage;
