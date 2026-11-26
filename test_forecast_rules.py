"""Pruebas ligeras: python test_forecast_rules.py"""
from pathlib import Path
from tempfile import TemporaryDirectory
import pandas as pd
from app.forecast_history import get_snapshot_period,remove_current_period_previous_snapshot
from app.forecast_accuracy import build_accuracy
from app.delivery_history import update_delivery_history

def sample(capture,article,quantity,target):
    return {'snapshot_datetime':pd.Timestamp(capture),'snapshot_period':get_snapshot_period('SEMANAL',capture),
       'empresa_id':'DM','cliente':'ZENTURIX','planta':None,'prevision_id':'000001','material_erp':article,
       'tipo_frecuencia':'SEMANAL','fecha_necesidad':pd.Timestamp(target),'cantidad':quantity}

assert get_snapshot_period('SEMANAL','2026-10-28')==pd.Timestamp('2026-10-26')
assert get_snapshot_period('MENSUAL','2026-10-28')==pd.Timestamp('2026-10-01')
old=pd.DataFrame([sample('2026-10-26','A',50,'2026-11-02')])
new=pd.DataFrame([sample('2026-10-28','B',40,'2026-11-02')])
assert remove_current_period_previous_snapshot(old,new).empty
h=pd.DataFrame([sample('2026-09-28','A',10,'2026-10-26'),sample('2026-10-26','B',20,'2026-10-26')])
a=build_accuracy(h,as_of='2026-11-02')
row=a[a.material_erp=='A'].iloc[0]
assert row.forecast_final==0, row.to_dict()
assert row.forecast_4w==10, row.to_dict()
assert pd.isna(a[a.material_erp=='B'].iloc[0].forecast_4w) or a[a.material_erp=='B'].iloc[0].forecast_4w==0
with TemporaryDirectory() as d:
    p=Path(d)/'sales.csv'
    sales=pd.DataFrame({'Grupo Cliente':['ZENTURIX'],'Artículo':['A'],'Fecha':['2026-10-22'],'Cantidad':[11]})
    x=update_delivery_history(sales,p,as_of='2026-11-02')
    y=update_delivery_history(sales,p,as_of='2026-11-02')
    assert len(x)==len(y)==2
print('OK: periodos, cancelación, reemplazo e idempotencia')
