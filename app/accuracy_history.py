"""Histórico derivado de todas las instantáneas, se recalcula íntegramente."""
from pathlib import Path
import pandas as pd

def load_accuracy_history(history_file):
    p=Path(history_file)
    if not p.exists():return pd.DataFrame()
    return pd.read_csv(p,keep_default_na=False)

def save_accuracy_history(weekly_accuracy,monthly_accuracy,history_file):
    p=Path(history_file);p.parent.mkdir(parents=True,exist_ok=True)
    df=pd.concat([weekly_accuracy,monthly_accuracy],ignore_index=True)
    if not df.empty:df=df.sort_values(['periodo_objetivo','cliente','planta','material_erp'])
    df.to_csv(p,index=False,encoding='utf-8-sig',date_format='%Y-%m-%d')
    return df
