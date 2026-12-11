from sqlalchemy import inspect
from database import engine

insp = inspect(engine)
print("DATABASE:", engine.url.database, "| HOST:", engine.url.host)
print()
for table in sorted(insp.get_table_names()):
    cols = [c["name"] for c in insp.get_columns(table)]
    print(f"{table}: {', '.join(cols)}")
    print()