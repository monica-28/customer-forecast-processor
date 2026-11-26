"""Persistencia de snapshots por periodo, sin caducidad ni duplicados."""
from datetime import datetime
from pathlib import Path
import pandas as pd

HISTORY_COLUMNS = ['snapshot_datetime','snapshot_period','empresa_id','cliente','planta','prevision_id','material_erp','tipo_frecuencia','fecha_necesidad','cantidad']
KEY = ['snapshot_period','empresa_id','cliente','planta','prevision_id','material_erp','tipo_frecuencia','fecha_necesidad']

def get_snapshot_period(frequency, execution_date):
    day = pd.Timestamp(execution_date).normalize()
    freq = str(frequency).strip().upper()
    if freq == 'MENSUAL': return day.to_period('M').to_timestamp()
    if freq == 'SEMANAL': return day - pd.Timedelta(days=day.weekday())
    raise ValueError(f'Frecuencia desconocida: {frequency}')

def load_forecast_history(history_file):
    p=Path(history_file)
    if not p.exists(): return pd.DataFrame(columns=HISTORY_COLUMNS)
    df=pd.read_csv(p, dtype={c:str for c in ['empresa_id','cliente','planta','prevision_id','material_erp','tipo_frecuencia']},keep_default_na=False)
    for c in ['snapshot_datetime','snapshot_period','fecha_necesidad']:
        df[c]=pd.to_datetime(df[c],errors='coerce')
    df['cantidad']=pd.to_numeric(df['cantidad'],errors='coerce').fillna(0)
    df['planta']=df['planta'].replace('',pd.NA)
    return df

def build_snapshot(forecasts, registered_headers, execution_datetime=None):
    if forecasts.empty: return pd.DataFrame(columns=HISTORY_COLUMNS)
    snap=forecasts.copy()
    snap['snapshot_datetime']=pd.Timestamp(execution_datetime if execution_datetime is not None else datetime.now())
    snap['tipo_frecuencia']=snap['tipo_frecuencia'].astype(str).str.strip().str.upper()
    snap['snapshot_period']=snap['tipo_frecuencia'].map(lambda f:get_snapshot_period(f,snap['snapshot_datetime'].iloc[0]))
    headers={str(k).strip():v for k,v in registered_headers.items()}
    snap['prevision_id']=snap['prevision_id'].astype(str).str.strip()
    snap['cliente']=snap['prevision_id'].map(lambda p:headers.get(p,{}).get('fx_grupo_cliente'))
    snap['planta']=snap['prevision_id'].map(lambda p:headers.get(p,{}).get('fx_fab_prev') or None)
    if snap['cliente'].isna().any():raise ValueError('Faltan grupos cliente para algunas previsiones')
    snap['fecha_necesidad']=pd.to_datetime(snap['fecha_necesidad'],dayfirst=True).dt.normalize()
    snap['cantidad']=pd.to_numeric(snap['cantidad'],errors='coerce').fillna(0)
    return snap[HISTORY_COLUMNS]

def remove_current_period_previous_snapshot(history,snapshot):
    if history.empty or snapshot.empty:return history
    # Una actualización sustituye toda la previsión (también filas retiradas), pero no otros clientes.
    replacement=['snapshot_period','tipo_frecuencia','empresa_id','cliente','planta','prevision_id']
    old=history.copy(); new=snapshot.copy()
    for df in [old,new]:df['planta']=df['planta'].fillna('')
    keys=new[replacement].drop_duplicates().assign(_delete=1)
    old=old.merge(keys,on=replacement,how='left')
    return old.loc[old['_delete'].isna(),HISTORY_COLUMNS].replace({'planta':{'':pd.NA}})

def purge_old_history(history,execution_datetime=None):
    """Retención ilimitada: el histórico alimenta los análisis acumulativos."""
    return history

def save_forecast_snapshot(forecasts,registered_headers,history_file,execution_datetime=None):
    p=Path(history_file);p.parent.mkdir(parents=True,exist_ok=True)
    snap=build_snapshot(forecasts,registered_headers,execution_datetime)
    history=remove_current_period_previous_snapshot(load_forecast_history(p),snap)
    df=pd.concat([history,snap],ignore_index=True)
    df=df.sort_values('snapshot_datetime').drop_duplicates(KEY,keep='last').sort_values(['snapshot_period','cliente','material_erp','fecha_necesidad']).reset_index(drop=True)
    df.to_csv(p,index=False,date_format='%Y-%m-%d %H:%M:%S',encoding='utf-8-sig')
    return df
