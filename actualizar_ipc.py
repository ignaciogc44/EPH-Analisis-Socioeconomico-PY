"""Carga el IPC nacional directamente de la serie histórica oficial del INDEC."""
from pathlib import Path
import hashlib,io,json,urllib.request
import os
import tempfile
import pandas as pd
from metrics import ROOT

URL='https://www.indec.gob.ar/ftp/cuadros/economia/sh_ipc_divisiones.xls'

def update(raw=None):
    if raw is None:
        with urllib.request.urlopen(URL, timeout=60) as response:
            raw = response.read()
    sheet=pd.read_excel(io.BytesIO(raw),sheet_name=2,header=None,engine='xlrd')
    if str(sheet.iloc[5,0]).strip()!='Total nacional': raise ValueError('El XLS no corresponde al IPC nacional esperado.')
    if str(sheet.iloc[9,0]).strip()!='Nivel general': raise ValueError('No se encontró el nivel general del IPC.')
    dates=pd.to_datetime(sheet.iloc[5,1:],errors='coerce')
    values=pd.to_numeric(sheet.iloc[9,1:],errors='coerce')
    d=pd.DataFrame({'Fecha':dates.to_numpy(),'Indice':values.to_numpy()}).dropna()
    refpath=ROOT/'data/reference.json'
    ref=json.loads(refpath.read_text(encoding='utf-8'))
    periods=set(ref['deflators'])
    d['Fecha'] = d.Fecha.dt.to_period('M').dt.to_timestamp()
    # Los ingresos se refieren al mes anterior al de la semana de referencia.
    collection_month = d.Fecha + pd.offsets.MonthBegin(1)
    d['Periodo'] = collection_month.dt.year.astype(str) + ' - ' + collection_month.dt.quarter.astype(str) + 'T'
    if d.Fecha.duplicated().any() or not d.Indice.gt(0).all():
        raise ValueError('La serie IPC contiene fechas duplicadas o índices inválidos.')
    month = d.Fecha.max()
    names = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio',
             'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre']
    price_base = f'{names[month.month-1]} de {month.year}'
    d = d.loc[d.Periodo.isin(periods) | d.Fecha.eq(month)].copy()
    base = float(d.loc[d.Fecha.eq(month), 'Indice'].item())
    d.loc[~d.Periodo.isin(periods), 'Periodo'] = None
    months_per_period = d.groupby('Periodo').size()
    if d.Fecha.duplicated().any() or set(months_per_period.index) != periods or not d.Indice.gt(0).all() or not months_per_period.eq(3).all():
        raise ValueError('Base del IPC o composición trimestral inválida.')
    ref.update(price_base=price_base,price_base_month=month.strftime('%Y-%m-%d'),deflators=(d.groupby('Periodo').Indice.mean()/base).to_dict(),ipc_reference_value=base,ipc_mode=f"IPC nacional oficial INDEC; promedio de tres meses con rezago de un mes / {price_base}",ipc_source=URL,ipc_source_sha256=hashlib.sha256(raw).hexdigest())
    d.to_csv(ROOT/'data/ipc_referencia.csv',index=False)
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=refpath.parent,
                                     suffix='.tmp', delete=False) as handle:
        json.dump(ref, handle, ensure_ascii=False, indent=2)
        temporary = handle.name
    try:
        os.replace(temporary, refpath)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    (ROOT/'data/ipc_oficial.xls').write_bytes(raw)
    return ref

if __name__=='__main__':
    result = update()
    print('Precios actualizados a', result['price_base'])
