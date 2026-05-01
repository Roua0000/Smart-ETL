# Interface web

Le projet inclut maintenant un tableau de bord web autonome dans `app.py`.
Il utilise uniquement la bibliotheque standard Python cote serveur et lit les
artefacts ETL existants dans `output/`.

## Lancer l'interface

```powershell
.\.venv\Scripts\python.exe app.py
```

Ouvrez ensuite l'URL affichee dans le terminal, par exemple:

```text
http://127.0.0.1:8501
```

L'interface lit par defaut:

- `airbnb_etl.db`
- `airbnb_summary_by_city.csv`
- `etl_report.md`

Depuis la barre laterale, le bouton `Relancer ETL` execute le pipeline complet
et rafraichit les indicateurs. Le lancement peut prendre du temps si le modele
ML doit etre charge.
