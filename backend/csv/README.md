# MealMatic — real-data foundation pack

This pack is tailored to the uploaded MealMatic SQLAlchemy model names (`school`, `organization`, `ingredient`, `ingredient_nutrition`, `ingredient_price`, `meal`, `meal_ingredient`, `administrative_unit`, etc.). It does not replace existing tables or insert fabricated schools, organisations, suppliers, prices, assignments, attendance, or transactions.

## Contents
- `001_reference_data.sql`: idempotent, additive PostgreSQL seed for source provenance, all 28 states + 8 union territories, and PM POSHAN reference norms/material costs effective 2025-05-01.
- `templates/schools_import_template.csv`: maps to the existing school table plus provenance fields for a staging/import workflow.
- `templates/organizations_import_template.csv`: real organization records only when publicly verifiable.
- `templates/ingredients_nutrition_import_template.csv`: import staging for IFCT/INDB nutrient values with food-state and source fields.
- `templates/recipes_import_template.csv`: recipes require a source and approval status; a regional dish is not automatically a state-authorized PM POSHAN menu.
- `templates/supplier_prices_import_template.csv`: prices must include price unit, effective date, and a verifiable source.
- `sources.csv`: authoritative source register.

## Apply
1. Confirm your PostgreSQL backup is current.
2. Run `001_reference_data.sql` in pgAdmin Query Tool against the intended MealMatic database.
3. Review the two validation queries at the end of the script.
4. Do not import the CSV templates as if they were populated records; they are staging templates.

## Real data sources
- UDISE+ official portal: https://udiseplus.gov.in/
- Open Government Data UDISE+ catalogue: https://www.data.gov.in/catalog/unified-district-information-system-education-plus-udise-plus
- PM POSHAN food norms/material cost: https://pmposhan.education.gov.in/Meal%20Provision.html
- PM POSHAN scheme guidelines: https://pmposhan.education.gov.in/Files/Guidelines/2023/Guidelines%20on%20PM%20POSHAN%20SCHEME.pdf
- ICMR–NIN Indian Food Composition Tables 2017: https://www.nin.res.in/ebooks/IFCT2017_16122024.pdf
- Indian Nutrient Databank (1,014 recipe records described by publisher; includes recipe and ingredient nutrient methodology): https://www.anuvaad.org.in/indian-nutrient-databank/
- PM POSHAN state-wise monitoring: https://pmposhan.education.gov.in/Statewise%20Data.html
- PM POSHAN food-grain allocation orders: https://pmposhan.education.gov.in/Food%20Grain.html
- NGO Darpan: https://ngodarpan.gov.in/

## Integrity rules
- Do not invent UDISE codes, NGO registration IDs, phone numbers, emails, budgets, attendance, service assignments, deliveries, ratings, or supplier quotations.
- Use `NULL` when an attribute is unavailable in the source.
- Mark recipe nutrient values as calculated/estimated until reviewed; do not claim lab measurement.
- IFCT values are generally for raw foods. Never mix raw and cooked nutrient bases without a documented conversion.
- Prices require explicit units (e.g., INR/kg, INR/L) and effective dates. The current app model's `ingredient_price` lacks a price-unit/provenance field; use the staging template until a versioned migration adds those columns or a dedicated price-source table.
- The official material cost norm is a scheme reference, not the actual price of an ingredient and not proof of a specific school's budget allocation.
- State-specific recipes/menu plans should be marked draft/review unless supported by a current state-authorized menu document.
