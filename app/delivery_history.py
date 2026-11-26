"""Conservación acumulada de ventas reales por periodo; nunca borrar periodos pasados."""
from pathlib import Path
import pandas as pd

def update_delivery_history(delivery_notes,history_file,as_of=None):
    from app.forecast_accuracy import build_delivery_actuals, get_target_period
    path=Path(history_file);path.parent.mkdir(parents=True,exist_ok=True)
    cols=['cliente','material_erp','tipo_frecuencia','periodo_objetivo','ventas_reales']
    old=pd.read_csv(path,dtype={'material_erp':str,'cliente':str},parse_dates=['periodo_objetivo']) if path.exists() else pd.DataFrame(columns=cols)
    new=build_delivery_actuals(delivery_notes)
    if new.empty:return old
    today=pd.Timestamp(as_of).normalize() if as_of is not None else pd.Timestamp.today().normalize()
    new=new[[*cols]]
    new=new[[pd.Timestamp(r.periodo_objetivo)<get_target_period(today,r.tipo_frecuencia) for r in new.itertuples()]]
    if new.empty:return old
    key=cols[:-1]
    combined=new if old.empty else pd.concat([old,new],ignore_index=True)
    combined=combined.drop_duplicates(key,keep='last').sort_values(key).reset_index(drop=True)
    combined.to_csv(path,index=False,encoding='utf-8-sig',date_format='%Y-%m-%d')
    return combined
