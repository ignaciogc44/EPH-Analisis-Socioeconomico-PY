"""Segmentación por deciles de personas ordenadas por ingreso per cápita familiar."""
import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st

import metrics as m
from formatting import spanish
from ui import metric_cards


def classify(persons, households, period, local):
    """Calcula cortes sobre la población con IPCF conocido, antes de filtrar."""
    people = m.select(persons, period)
    homes = m.select(households, period)
    people = people.merge(
        homes[m.KEYS + ['IPCF']], on=m.KEYS, how='left', validate='many_to_one'
    )
    valid = people.IPCF.notna() & people.IPCF.ge(0) & people.PONDIH.gt(0)
    people = people.loc[valid].copy()
    people['Referencia'] = people.Aglomerado if local else '31 aglomerados'
    people['Decil'] = 0
    boundaries = []
    for reference, group in people.groupby('Referencia', observed=True):
        income_weights = group.groupby('IPCF', sort=True).PONDIH.sum()
        cumulative = income_weights.cumsum().to_numpy()
        targets = np.arange(1, 10) * cumulative[-1] / 10
        cuts = income_weights.index.to_numpy()[np.searchsorted(cumulative, targets)]
        # Los empates quedan juntos, en el intervalo cerrado por la derecha.
        people.loc[group.index, 'Decil'] = np.searchsorted(cuts, group.IPCF, side='left') + 1
        for decile in range(1, 11):
            boundaries.append({
                'Referencia': reference,
                'Decil': decile,
                'Desde': 0.0 if decile == 1 else float(cuts[decile-2]),
                'Hasta': float(cuts[decile-1]) if decile < 10 else np.nan,
            })
    return people, pd.DataFrame(boundaries, columns=['Referencia', 'Decil', 'Desde', 'Hasta'])


def aggregate(people, households, boundaries, cities, sexes):
    """Cuenta personas y hogares únicos, manteniendo los cortes de referencia."""
    selected = m.select(people, cities=cities, sexes=sexes)
    household_keys = selected[m.KEYS + ['Aglomerado', 'Decil']].drop_duplicates(m.KEYS)
    homes = household_keys.merge(
        households[m.KEYS + ['PONDIH']], on=m.KEYS, validate='one_to_one'
    )
    groups = ['Aglomerado', 'Decil']
    counts = selected.groupby(groups, observed=True).PONDIH.sum().rename('Personas')
    home_counts = homes.groupby(groups, observed=True).PONDIH.sum().rename('Hogares')
    weighted = selected.assign(total_income=selected.IPCF * selected.PONDIH)
    incomes = weighted.groupby(groups, observed=True).total_income.sum()
    observed = selected.groupby(groups, observed=True).IPCF.agg(['min', 'max'])
    rows = []
    for city in cities:
        reference = city if city in set(boundaries.Referencia) else '31 aglomerados'
        city_cuts = boundaries.loc[boundaries.Referencia.eq(reference)].drop(columns='Referencia')
        city_cuts = city_cuts.assign(Aglomerado=city)
        rows.append(city_cuts)
    if not rows:
        return pd.DataFrame()
    result = pd.concat(rows, ignore_index=True).set_index(groups)
    result = result.join(counts).join(home_counts).join(observed)
    result[['Personas', 'Hogares']] = result[['Personas', 'Hogares']].fillna(0)
    result['Ingreso medio'] = incomes / result.Personas.replace(0, np.nan)
    totals = result.groupby(level='Aglomerado').Personas.transform('sum')
    result['Porcentaje'] = 100 * result.Personas / totals.replace(0, np.nan)
    return result.reset_index().rename(columns={'min': 'Mínimo observado', 'max': 'Máximo observado'})


def interval(lower, upper, decile):
    if pd.isna(upper):
        return 'Más de $ ' + spanish(lower)
    if decile == 1:
        return '$ 0 a $ ' + spanish(upper)
    return 'Más de $ ' + spanish(lower) + ' hasta $ ' + spanish(upper)


def render(persons, households, ref, period, regions, cities, sexes):
    st.subheader('Segmentación por ingresos')
    scope = m.select(persons, period, regions)
    options = sorted(scope.Aglomerado.unique())
    if not options:
        st.info('No hay aglomerados disponibles con estos filtros.')
        return
    first, second = st.columns([1.1, 1.5], gap='small')
    with first:
        basis = st.segmented_control(
            'Deciles de ingreso', ['Cada aglomerado', '31 aglomerados'],
            default='Cada aglomerado', required=True, key='segment_basis',
            format_func=lambda value: 'Del aglomerado' if value == 'Cada aglomerado' else 'Nacionales',
            help='Deciles por personas. Los cortes locales se calculan por separado para cada ciudad.',
        )
        if basis == '31 aglomerados':
            st.caption('Referencia del conjunto de los 31 aglomerados relevados por la EPH.')
    with second:
        if cities:
            chosen_cities = list(cities)
            st.caption('Aglomerados seleccionados · ' + ', '.join(chosen_cities))
        else:
            current = st.session_state.get('segment_cities')
            if current is None:
                st.session_state['segment_cities'] = ['Corrientes'] if 'Corrientes' in options else [options[0]]
            else:
                valid_cities = [city for city in current if city in options]
                if valid_cities != current:
                    st.session_state['segment_cities'] = valid_cities
            chosen_cities = st.multiselect('Aglomerados', options, key='segment_cities')
    controls, units = st.columns([1.6, 1], gap='small')
    with controls:
        deciles = st.pills(
            'Deciles incluidos', list(range(1, 11)), selection_mode='multi',
            default=list(range(1, 11)), format_func=lambda value: f'D{value}',
            key='segment_deciles', width='stretch',
        )
    with units:
        currency = st.segmented_control(
            'Ingresos mensuales', ['Constantes', 'Nominales'],
            default='Constantes', required=True, key='segment_currency',
        )
    price_factor = ref['deflators'].get(period) if currency == 'Constantes' else 1.0
    if price_factor is None or price_factor <= 0:
        st.info('No hay IPC de referencia para expresar este período en pesos constantes.')
        return
    price_unit = 'Pesos de ' + ref['price_base'] if currency == 'Constantes' else 'Pesos nominales de ' + period
    st.caption('Ingreso per cápita familiar mensual · ' + price_unit)
    if not chosen_cities:
        st.info('Seleccioná al menos un aglomerado.')
        return
    people, boundaries = classify(persons, households, period, basis == 'Cada aglomerado')
    rows = aggregate(people, households, boundaries, chosen_cities, sexes)
    if rows.empty:
        st.info('No hay ingresos conocidos en la población de referencia.')
        return
    for col in ['Desde', 'Hasta', 'Ingreso medio', 'Mínimo observado', 'Máximo observado']:
        rows[col] = rows[col] / price_factor
    chosen = rows.loc[rows.Decil.isin(deciles)]
    population = chosen.Personas.sum()
    households_count = chosen.Hogares.sum()
    average = (
        (chosen['Ingreso medio'].fillna(0) * chosen.Personas).sum() / population
        if population > 0 else np.nan
    )
    share = 100 * population / rows.Personas.sum() if rows.Personas.sum() > 0 else np.nan
    cards = [
        ('Personas del segmento', spanish(population)),
        ('Hogares del segmento', spanish(households_count)),
        ('Proporción seleccionada', spanish(share, 1) + ' %'),
        ('IPCF medio del segmento', '$ ' + spanish(average) if pd.notna(average) else 'Sin datos'),
    ]
    st.markdown(metric_cards(cards, ref['price_base']), unsafe_allow_html=True)
    if sexes:
        st.caption('Personas · ' + ', '.join(sexes) + '. Hogares con al menos una persona del sexo seleccionado.')
    if not deciles:
        st.info('Seleccioná uno o más deciles para delimitar el segmento.')
    chart_rows = rows.copy()
    chart_rows['Selección'] = chart_rows.Decil.isin(deciles).map({True: 'Incluido', False: 'Fuera del segmento'})
    chart_rows['Decil'] = 'D' + chart_rows.Decil.astype(str)
    chart_rows['Etiqueta'] = chart_rows.Personas.map(spanish)
    fig = px.bar(
        chart_rows, x='Decil', y='Personas', facet_col='Aglomerado', facet_col_wrap=2,
        text='Etiqueta' if len(chosen_cities) == 1 else None,
        color='Selección', color_discrete_map={'Incluido': '#F34B18', 'Fuera del segmento': '#BDC4CB'},
        category_orders={'Decil': [f'D{i}' for i in range(1, 11)]},
        custom_data=['Personas', 'Ingreso medio'],
        template='plotly_white',
    )
    fig.update_traces(
        textposition='outside', cliponaxis=False,
        hovertemplate='%{x}<br>Personas: %{customdata[0]:,.0f}<br>IPCF medio: $ %{customdata[1]:,.0f}<extra></extra>',
    )
    fig.update_layout(
        height=max(300, 260 * int(np.ceil(len(chosen_cities)/2))),
        font=dict(family='Arial', color='#181E26'),
        margin=dict(l=10, r=15, t=35, b=20), legend_title_text='',
        legend=dict(orientation='h', y=-.2), separators=',.',
    )
    fig.update_yaxes(title_text='Personas estimadas', rangemode='tozero')
    fig.update_xaxes(title_text=None)
    fig.for_each_annotation(lambda a: a.update(text=a.text.split('=')[-1]))
    st.plotly_chart(fig, width='stretch', config={'displayModeBar': False})
    display = chosen.copy()
    display['Tramo de IPCF'] = [interval(lo, hi, decile) for lo, hi, decile in zip(display.Desde, display.Hasta, display.Decil)]
    table = display[['Aglomerado', 'Decil', 'Tramo de IPCF', 'Ingreso medio', 'Personas', 'Hogares', 'Porcentaje']]
    table = table.rename(columns={'Ingreso medio': 'IPCF medio', 'Porcentaje': '% de personas del aglomerado'})
    styled = table.style.format({
        'IPCF medio': lambda value: '$ ' + spanish(value) if pd.notna(value) else 'Sin datos',
        'Personas': spanish, 'Hogares': spanish,
        '% de personas del aglomerado': lambda value: spanish(value, 1) + ' %',
    })
    st.dataframe(styled, hide_index=True, width='stretch', row_height=31)
    export = chosen.assign(
        Periodo=period, Referencia=basis, Unidad=price_unit,
        Sexo=', '.join(sexes) if sexes else 'Total',
    )
    st.download_button(
        'Descargar segmento CSV', export.to_csv(index=False, sep=';', decimal=',').encode('utf-8-sig'),
        file_name=f'eph_segmentos_{period}.csv', mime='text/csv',
    )
    with st.expander('Cómo se calculan los segmentos'):
        st.write(
            'Deciles propios calculados sobre personas ordenadas por ingreso per cápita familiar (IPCF), '
            'con ponderación PONDIH. La referencia general es el conjunto de los 31 aglomerados de la EPH. '
            'Cada referencia se calcula antes de los filtros de sexo y deciles. '
            'Se incluyen ingresos conocidos, también los iguales a cero. Se excluyen ingresos sin respuesta '
            'o con ponderador no positivo. Las proporciones se refieren a esta población con ingresos conocidos.'
        )
        st.write(
            'Los límites superiores son inclusivos y los inferiores, exclusivos, salvo el cero inicial. '
            'Los ingresos iguales quedan en el mismo decil, por lo que las proporciones locales pueden diferir '
            'del 10 % y algunos tramos pueden quedar vacíos. El último decil no tiene límite superior. '
            'Los cortes se calculan en pesos nominales y se convierten con el mismo factor IPC del tablero.'
        )
        st.write(
            'Las personas y los hogares se expanden por separado con PONDIH. Los hogares se cuentan una sola vez. '
            'La selección de ciudades conserva los cortes propios de cada aglomerado. '
            'Son estimaciones de población dentro de los aglomerados relevados. '
            'Las aperturas pequeñas tienen mayor incertidumbre muestral.'
        )
