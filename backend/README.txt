Government portal backend additions
===================================

1. Copy into your backend folder (next to main.py):
     government.py             <- REPLACES your existing government.py
     government_monitoring.py  <- NEW

2. In main.py, right after the existing government router lines, add:

     from government_monitoring import router as government_monitoring_router
     app.include_router(government_monitoring_router)

3. (optional, cosmetic) auth.py, complete_profile(): change the error text to
     "Invalid role. Allowed roles: SCHOOL, ORGANIZATION, SUPPLIER, GOVERNMENT"
   GOVERNMENT is already accepted there.

4. Start the backend:
     Local development: uvicorn main:app --reload --port 8001
     Production:         uvicorn main:app --host 0.0.0.0 --port $PORT
   --reload is for local development only.

New / changed routes
--------------------
GET  /government/jurisdictions                    State/District/Block names for the profile form
GET  /government/profile/{user_id}                now returns completed + form fields (no 400 when unset)
POST /government/profile/{user_id}                NEW - saves the profile (creates government_authority
                                                  + government_admin_profile, sets users.name/contact)
GET  /government/schools/{user_id}                NEW - school monitoring list + KPI stats
GET  /government/schools/{user_id}/{school_id}    NEW - school detail
GET  /government/organizations/{user_id}          NEW - organization list
GET  /government/organizations/{user_id}/{org_id} NEW - organization detail

Notes
-----
* Scope = the admin's jurisdiction unit and every administrative_unit below it.
  A State admin sees all districts/blocks; a District admin only theirs.
* The jurisdiction picked on the form must exist in administrative_unit (the form now
  loads its options from there). If saving fails with an IntegrityError, check that the
  FK government_admin_profile.unit_id points to administrative_unit(unit_id)
  (models.py declares it against the older "unit" table).
* Metrics with no data yet show 0; trend arrows are 0 (no history is stored).
* Meals delivered = attendance present_count (meals served) - there is no meals column.
