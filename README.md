# EPH · Análisis socioeconómico

[Ver tablero online](https://eph-analisis-socioeconomico.onrender.com/) · Alojado en el plan gratuito de Render.

Tablero interactivo en Python sobre vivienda, educación, mercado de trabajo e ingresos, construido con microdatos de la Encuesta Permanente de Hogares del INDEC.

**EPH · 1T 2024 a 2T 2026 · 31 aglomerados urbanos**

**Autor:** José Ignacio González Cabañas · Análisis, desarrollo y visualización de datos.

[Ver las capturas del tablero en PDF](EPH_Capturas_del_tablero.pdf) con resultados y metodología.

## Qué muestra el tablero

- En 2T 2026, la tasa de actividad fue de **48,9 %**, la de empleo de **45,0 %** y la de desocupación de **7,9 %**. [INDEC, mercado de trabajo, cuadro 1.1](https://www.indec.gob.ar/uploads/informesdeprensa/mercado_trabajo_eph_2trim26433FCBC5A8.pdf)
- En ese trimestre, el **66,1 % de las personas de 18 años o más** había completado al menos la secundaria. El indicador se calcula con los microdatos de la EPH.
- El ingreso medio de la ocupación principal de asalariados con ingresos fue **$1.161.833 nominales**. En el tablero se expresa como **$1.308.915 a precios de octubre de 2026**. [INDEC, distribución del ingreso, cuadro 6.1](https://www.indec.gob.ar/uploads/informesdeprensa/ingresos2trim26B36ABAB2C6.pdf#page=11)

El proyecto descarga las bases oficiales, vincula hogares y personas y calcula estimaciones con los ponderadores de cada indicador. El tablero y la exploración por celdas comparten gráficos y cálculos. La app permite filtrar por territorio y sexo, cambiar el trimestre y descargar los resultados en CSV.

Las tasas laborales y el ingreso asalariado nominal se cotejaron con los informes del INDEC. Los indicadores con aperturas propias, como el ingreso por educación y sexo, se recalcularon por separado a partir de los microdatos.

## Ejecutar

Requiere Python 3.12. En PowerShell, desde la carpeta del proyecto:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
foreach ($year in 2024,2025,2026) {
    $lastQuarter = if ($year -eq 2026) { 2 } else { 4 }
    foreach ($quarter in 1..$lastQuarter) {
        .venv\Scripts\python sync_sources.py eph --year $year --quarter $quarter
    }
}
.venv\Scripts\python -m streamlit run app.py
```

Abrir `http://127.0.0.1:8501`. En Linux/macOS, usar `.venv/bin/python` en lugar de `.venv\Scripts\python` y descargar cada trimestre con el mismo comando `sync_sources.py eph`.

Para explorar los gráficos y las tablas por celdas, abrir `exploracion_eph.py` en un entorno con soporte para celdas de Python. Seleccionar el intérprete de `.venv` y ejecutar las celdas de preparación, filtros y análisis.

## Segmentación por ingresos

En **Ingresos → Segmentación por ingresos** se pueden seleccionar aglomerados y deciles de personas ordenadas por ingreso per cápita familiar. La referencia puede ser cada aglomerado por separado o el conjunto de los 31 aglomerados. Se muestran los límites de ingreso, el IPCF medio, las personas y los hogares estimados del segmento y su proporción dentro de la población con ingresos conocidos.

Se usan los campos oficiales **P_DECCF** (total EPH) y **P_ADECCF** (cada aglomerado), con expansión **PONDIH** e ingresos cero incluidos según la clasificación oficial. Son deciles de personas, distintos de los deciles de hogares del gráfico de distribución. Los límites mostrados son los mínimos y máximos observados de la referencia y pueden coincidir entre deciles. El filtro de sexo se aplica después de establecer la clasificación. Un hogar puede tener integrantes en varios deciles: las filas de hogares no son aditivas y la tarjeta del segmento deduplica la unión seleccionada. Los ingresos se muestran por defecto a precios de octubre de 2026, con opción nominal. El CSV incluye la referencia oficial y la regla de conteo de hogares. Para comparar evolución se recomienda el mismo trimestre de cada año por la captación del aguinaldo. [Diseño de registros del INDEC](https://www.indec.gob.ar/ftp/cuadros/menusuperior/eph/EPH_registro_3T2025.pdf#page=33).

La vista permite filtrar por edad cumplida con extremos incluidos (desactivado por defecto; se activa con «Filtrar por edad»). Los deciles oficiales se conservan al aplicar la edad. La proporción del público se calcula sobre las personas de los deciles y sexo seleccionados antes de filtrar la edad. Se muestran el perfil por edad, la situación laboral del público y el ingreso total familiar medio de los hogares alcanzados. La composición del hogar se calcula con todos sus miembros: niños de 0 a 12, adolescentes de 13 a 17 y adultos de 65 años o más. Las categorías de hogares pueden superponerse. La situación laboral se pondera con PONDIH para describir el segmento por ingresos y no equivale a las tasas laborales generales con PONDERA. El CSV conserva el rango etario y el contexto monetario.

La base de precios se verifica al abrir el tablero y se vuelve a consultar después de 24 horas, con la serie oficial del IPC nacional del INDEC. Si la consulta falla, se conserva la última base disponible y se informa en pantalla. Para actualizarla manualmente: `python actualizar_ipc.py`. El mes base se toma del último índice publicado con valor válido. Los CSV y gráficos usan esa misma base.

## Datos y método

Los microdatos se descargan directamente de [INDEC](https://www.indec.gob.ar/indec/web/Institucional-Indec-BasesDeDatos-1); no se incluyen en GitHub y no requieren una clave de API. `data/reference.json` contiene las referencias territoriales, la clasificación de actividades y los factores de precios de esta instantánea.

- Población, vivienda y educación: **PONDERA**. Educación: 18 años o más; analfabetismo: 10 años o más.
- Ingreso laboral: asalariados ocupados con P21 positivo, **PONDIIO**.
- Ingreso individual por educación y sexo: PEA con P47T positivo, **PONDII**.
- IPCF: promedio entre hogares y deciles nacionales de hogares, **PONDIH**. El filtro de sexo no se aplica a hogares.
- Las comparaciones por sexo incluyen el total de ambos sexos del mismo período y territorio.

Los ingresos reales se expresan a precios de **octubre de 2026**. Para calcularlos se multiplica el ingreso nominal por el IPC nacional de octubre de 2026 y se divide por el promedio de los índices mensuales de los tres meses de referencia aproximados. En el **2T 2026** el denominador es el promedio de **marzo, abril y mayo**, porque la EPH releva ingresos del mes anterior al de la semana de referencia. Se aplica un solo factor a todo el trimestre. [Período de referencia en la EPH](https://www.indec.gob.ar/uploads/informesdeprensa/ingresos2trim26B36ABAB2C6.pdf#page=17) · [Serie nacional del IPC](https://www.indec.gob.ar/ftp/cuadros/economia/sh_ipc_divisiones.xls)

Los deciles conservan los cortes nacionales. Los indicadores de vivienda son trimestrales; el informe de condiciones de vida del INDEC es semestral. Las categorías de inactividad se muestran cuando la base oficial incluye esa variable; en los períodos sin ella se informa su ausencia.

Fuentes: [mercado de trabajo 2T 2026](https://www.indec.gob.ar/uploads/informesdeprensa/mercado_trabajo_eph_2trim26433FCBC5A8.pdf), [distribución del ingreso 2T 2026](https://www.indec.gob.ar/uploads/informesdeprensa/ingresos2trim26B36ABAB2C6.pdf), [condiciones de vida 1S 2026](https://www.indec.gob.ar/uploads/informesdeprensa/eph_indicadores_hogares_11_269E1CF84248.pdf) e [IPC nacional](https://www.indec.gob.ar/ftp/cuadros/economia/sh_ipc_divisiones.xls).

## Archivos

`app.py` muestra el tablero; `metrics.py` calcula indicadores; `charts.py` define los gráficos; `formatting.py` prepara las tablas; `ui.py` y `editorial.css` definen el diseño. `sync_sources.py` descarga las bases y `exploracion_eph.py` permite explorar los indicadores por celdas. La configuración de Streamlit, las referencias, las dependencias y este README completan el proyecto.

El repositorio incluye el código, las referencias y el PDF con capturas del tablero. Las estimaciones se verificaron en los diez trimestres de la cobertura. La revisión de filtros abarcó selecciones representativas.

**José Ignacio González Cabañas** · Elaboración propia con datos del INDEC.
