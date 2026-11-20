import pandas as pd

fichier = r"C:\Users\aalexandre\Desktop\master2\processing_natural_language\stock_data_articles.jsonl"

df = pd.read_json(fichier, lines=True)

print(df.head())
print(df.info())