"""Análisis consolidado por periodo objetivo; T-4/T-8 son periodos de captura."""
from pathlib import Path
import pandas as pd
from app.forecast_history import load_forecast_history,get_snapshot_period

IDENT=['empresa_id','cliente','planta','material_erp','tipo_frecuencia','periodo_objetivo']

def get_target_period(date,frequency):return get_snapshot_period(frequency,date)
def get_reference_period(target,frequency,horizon):
    p=pd.Timestamp(target)
    return p-pd.DateOffset(months=horizon//4) if str(frequency).upper()=='MENSUAL' else p-pd.Timedelta(weeks=horizon)

def calculate_error_metrics(forecast,actual):
    if pd.isna(forecast) or pd.isna(actual):return dict(error=None,error_abs=None,error_pct=None,accuracy_pct=None)
    d=float(forecast)-float(actual); a=abs(d); pct=a/abs(actual)*100 if actual else None
    return dict(error=d,error_abs=a,error_pct=pct,accuracy_pct=max(0,100-pct) if pct is not None else None)

def prepare_history(history):
    df=history.copy()
    for c in ['empresa_id','cliente','material_erp','tipo_frecuencia']:
        df[c]=df[c].fillna('').astype(str).str.strip()
    df['planta']=df['planta'].fillna('').astype(str).str.strip()
    for c in ['snapshot_datetime','snapshot_period','fecha_necesidad']:df[c]=pd.to_datetime(df[c],errors='coerce')
    df['periodo_objetivo']=[get_target_period(d,f) for d,f in zip(df['fecha_necesidad'],df['tipo_frecuencia'])]
    df['cantidad']=pd.to_numeric(df['cantidad'],errors='coerce').fillna(0)
    return df

def build_accuracy(history,delivery_notes=None,as_of=None):
    cols=IDENT+['forecast_final','forecast_4w','forecast_8w','error_4w','error_abs_4w','error_pct_4w','accuracy_pct_4w','error_8w','error_abs_8w','error_pct_8w','accuracy_pct_8w']
    if history.empty:return pd.DataFrame(columns=cols)
    h=prepare_history(history)
    # Las líneas de una misma semana/mes se agregan antes de comparar.
    h=h.sort_values('snapshot_datetime').drop_duplicates(['snapshot_period','empresa_id','cliente','planta','prevision_id','material_erp','tipo_frecuencia','fecha_necesidad'],keep='last')
    h=h.groupby(IDENT+['snapshot_period'],dropna=False,as_index=False)['cantidad'].sum()
    # Cobertura por cliente: una captura válida permite interpretar como 0 los artículos retirados.
    coverage=h[['cliente','tipo_frecuencia','snapshot_period']].drop_duplicates().assign(_capturado=True)
    latest=pd.Timestamp(as_of).normalize() if as_of is not None else pd.Timestamp.today().normalize()
    h=h[h['snapshot_period']<=latest]
    target=h[IDENT].drop_duplicates()
    for horizon,name in [(0,'forecast_final'),(4,'forecast_4w'),(8,'forecast_8w')]:
        ref=target[['periodo_objetivo','tipo_frecuencia']].apply(lambda row:get_reference_period(row['periodo_objetivo'],row['tipo_frecuencia'],horizon),axis=1)
        # Se necesitan los valores de todos los objetivos, aun si falta T0.
        ref_frame=target.assign(snapshot_period=ref.values)
        join=ref_frame.merge(h,on=IDENT+['snapshot_period'],how='left',sort=False)
        join=join.merge(coverage,on=['cliente','tipo_frecuencia','snapshot_period'],how='left',sort=False)
        values=join['cantidad'].where(join['cantidad'].notna() | join['_capturado'].ne(True),0)
        # La captura de T-0 solo tiene valor si pertenece al periodo objetivo.
        target[name]=values.values
    # Si no se capturó la misma semana / mes, no se inventa T0.
    for horizon in ('4w','8w'):
        metrics=[calculate_error_metrics(x,y) for x,y in zip(target['forecast_'+horizon],target['forecast_final'])]
        for metric in ['error','error_abs','error_pct','accuracy_pct']:
            target[f'{metric}_{horizon}']=[m[metric] for m in metrics]
    return target.sort_values(['tipo_frecuencia','periodo_objetivo','cliente','planta','material_erp']).reset_index(drop=True)

def build_delivery_actuals(delivery_notes):
    if delivery_notes is None or delivery_notes.empty:return pd.DataFrame(columns=['cliente','material_erp','tipo_frecuencia','periodo_objetivo','ventas_reales'])
    d=delivery_notes.copy()
    d.columns=[str(c).strip() for c in d.columns]
    d = d.rename(columns={'Fecha albarán': 'Fecha', 'Cantidad albaranada': 'Cantidad'})
    group_col=next((c for c in d if c.casefold() in ['grupo cliente','grupo_cliente']),None)
    if group_col is None:raise ValueError('La hoja Albaranes no contiene Grupo cliente')
    d['cliente']=d[group_col].fillna('').astype(str).str.strip().str.upper()
    d['material_erp']=d['Artículo'].fillna('').astype(str).str.strip().str.replace(r'\.0$','',regex=True)
    # Excel almacena fechas como números de serie en ocasiones.
    numeric=pd.to_numeric(d['Fecha'],errors='coerce')
    mask=numeric.notna() & numeric.between(20000,80000)
    d['Fecha']=pd.to_datetime(d['Fecha'],format='mixed',errors='coerce',dayfirst=True)
    d.loc[mask,'Fecha']=pd.to_datetime(numeric.loc[mask],unit='D',origin='1899-12-30')
    d['Cantidad']=pd.to_numeric(d['Cantidad'],errors='coerce').fillna(0)
    d=d[d['Fecha'].notna() & d['cliente'].ne('') & d['material_erp'].ne('')]
    frames=[]
    for freq in ['SEMANAL','MENSUAL']:
        f=d[['cliente','material_erp','Fecha','Cantidad']].copy()
        f['tipo_frecuencia']=freq
        f['periodo_objetivo']=[get_target_period(v,freq) for v in f['Fecha']]
        frames.append(f.groupby(['cliente','material_erp','tipo_frecuencia','periodo_objetivo'],as_index=False)['Cantidad'].sum().rename(columns={'Cantidad':'ventas_reales'}))
    return pd.concat(frames,ignore_index=True)

def summarize(data,keys,actuals=None,as_of=None):
    if data.empty:return pd.DataFrame(columns=keys+['horizonte','periodos_evaluados','cantidad_prevision','cantidad_referencia','error_neto','error_absoluto','error_pct','precision_pct'])
    today=pd.Timestamp(as_of).normalize() if as_of is not None else pd.Timestamp.today().normalize()
    parts=[]
    for horizon in ['4w','8w']:
        f='forecast_'+horizon
        valid=data[data[f].notna() & data['forecast_final'].notna()].copy()
        if not valid.empty:
            # Agregar cantidades antes de calcular error por grupo y periodo.
            g=valid.groupby(keys+['periodo_objetivo'],dropna=False)[[f,'forecast_final']].sum().reset_index()
            g['error']=g[f]-g['forecast_final'];g['abs']=g['error'].abs()
            a=g.groupby(keys,dropna=False).agg(periodos_evaluados=('periodo_objetivo','size'),cantidad_prevision=(f,'sum'),cantidad_referencia=('forecast_final','sum'),error_neto=('error','sum'),error_absoluto=('abs','sum')).reset_index()
            denom=g.assign(abs_ref=g['forecast_final'].abs()).groupby(keys,dropna=False)['abs_ref'].sum().reset_index()
            a=a.merge(denom,on=keys);a['error_pct']=a['error_absoluto']/a['abs_ref'].replace(0,float('nan'))*100;a['precision_pct']=(100-a['error_pct']).clip(lower=0)
            a['horizonte']='T-4' if horizon=='4w' else 'T-8'
            parts.append(a.drop(columns='abs_ref'))
    # Las ventas se comparan independientemente con T-0, T-4 y T-8, sin atribuir plantas.
    if actuals is not None and 'planta' not in keys and not actuals.empty:
        completed=data.copy()
        completed['periodo_actual']=[get_target_period(today,f) for f in completed['tipo_frecuencia']]
        completed=completed[completed['periodo_objetivo']<completed['periodo_actual']]
        joincols=['cliente','tipo_frecuencia','periodo_objetivo']+(['material_erp'] if 'material_erp' in keys else [])
        sales=actuals.groupby(joincols,as_index=False)['ventas_reales'].sum()
        for horizon,field in [('T-0','forecast_final'),('T-4','forecast_4w'),('T-8','forecast_8w')]:
            valid=completed[completed[field].notna()].copy()
            if valid.empty:continue
            g=valid.groupby(keys+['periodo_objetivo'],dropna=False)[field].sum().reset_index()
            g=g.merge(sales,on=joincols,how='inner')  # Nunca se supone cero si no existe un registro real del periodo.
            if g.empty:continue
            g['error']=g[field]-g['ventas_reales'];g['abs']=g['error'].abs()
            a=g.groupby(keys,dropna=False).agg(periodos_evaluados=('periodo_objetivo','size'),cantidad_prevision=(field,'sum'),cantidad_referencia=('ventas_reales','sum'),error_neto=('error','sum'),error_absoluto=('abs','sum')).reset_index()
            den=g.assign(abs_ref=g['ventas_reales'].abs()).groupby(keys,dropna=False)['abs_ref'].sum().reset_index()
            a=a.merge(den,on=keys);a['error_pct']=a['error_absoluto']/a['abs_ref'].replace(0,float('nan'))*100;a['precision_pct']=(100-a['error_pct']).clip(lower=0)
            a['horizonte']=horizon+' vs albaranes';parts.append(a.drop(columns='abs_ref'))
    return pd.concat(parts,ignore_index=True) if parts else pd.DataFrame(columns=keys+['horizonte','periodos_evaluados','cantidad_prevision','cantidad_referencia','error_neto','error_absoluto','error_pct','precision_pct'])

def export_forecast_accuracy(history_file,output_file,accuracy_history_file=None,delivery_notes=None,as_of=None):
    """Se conserva la firma pública y se generan 3 resúmenes y detalle."""
    from app.accuracy_history import save_accuracy_history
    detailed=build_accuracy(load_forecast_history(history_file),as_of=as_of)
    weekly=detailed[detailed['tipo_frecuencia']=='SEMANAL'].copy()
    monthly=detailed[detailed['tipo_frecuencia']=='MENSUAL'].copy()
    if accuracy_history_file is not None: save_accuracy_history(weekly,monthly,accuracy_history_file)
    from app.delivery_history import update_delivery_history
    delivery_file=Path(history_file).with_name('delivery_history.csv')
    actuals=update_delivery_history(delivery_notes,delivery_file,as_of=as_of)
    output_file=Path(output_file);output_file.parent.mkdir(parents=True,exist_ok=True)
    summaries={'Cliente':summarize(detailed,['cliente','tipo_frecuencia'],actuals,as_of),
      'Cliente_Planta':summarize(detailed,['cliente','planta','tipo_frecuencia'],as_of=as_of),
      'Cliente_Planta_Articulo':summarize(detailed,['cliente','planta','material_erp','tipo_frecuencia'],as_of=as_of),
      'Cliente_Articulo':summarize(detailed,['cliente','material_erp','tipo_frecuencia'],actuals,as_of)}
    # El detalle íntegro se conserva en CSV (accuracy_history_file); el XLSX contiene resúmenes.
    from app.spreadsheet_export import write_xlsx
    write_xlsx(output_file,{'Cliente':summaries['Cliente'],'Cliente_Planta':summaries['Cliente_Planta'],'Cliente_Planta_Articulo':summaries['Cliente_Planta_Articulo'],'Cliente_Articulo':summaries['Cliente_Articulo']})
    return weekly,monthly
