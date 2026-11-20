from echr_extractor import get_echr

df = get_echr(
    count=10,
    language=["FRE"]
)

print(df.shape)
print(df.columns)
print(df.head())
print(df["doctype"].value_counts())
print(df["doctypebranch"].value_counts())

print(df["judgementdate"].min())
print(df["judgementdate"].max())
print(df[["docname", "judgementdate"]].head(20))

import inspect
from echr_extractor import get_echr_extra

print(inspect.signature(get_echr))
print(inspect.signature(get_echr_extra))