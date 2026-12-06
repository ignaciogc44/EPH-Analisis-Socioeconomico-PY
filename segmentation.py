"""Segmentación por deciles de personas ordenadas por ingreso per cápita familiar."""
import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st

import metrics as m
from formatting import spanish
from ui import metric_cards


def classify(persons, households, period, local):
    """Usa los deciles oficiales de IPCF de personas, antes de los filtros."""
    people = m.select(persons, period)
    homes = m.select(households, period)
    people = people.merge(
        homes[m.KEYS + ['IPCF']], on=m.KEYS, how='left', validate='many_to_one'
    )
    field = 'P_ADECCF' if local else 'P_DECCF'
    valid = (
        people.IPCF.notna() & people.IPCF.ge(0)
        & people.PONDIH.gt(0) & people[field].between(1, 10)
    )
    people = people.loc[valid].copy()
    people['Referencia'] = people.Aglomerado if local else '31 aglomerados'
    people['Decil'] = people[field].astype(int)
    boundaries = (
        people.groupby(['Referencia', 'Decil'], observed=True).IPCF
        .agg(Desde='min', Hasta='max').reset_index()
    )
    return people, boundaries


def aggregate(people, households, boundaries, cities, sexes, ages=None):
    """Cuenta personas y hogares únicos, manteniendo los cortes de referencia."""
    selected = m.select(people, cities=cities, sexes=sexes)
    if ages is not None:
        selected = selected.loc[selected.CH06.between(*ages)]
    household_keys = selected[m.KEYS + ['Aglomerado', 'Decil']].drop_duplicates(m.KEYS + ['Decil'])
    homes = household_keys.merge(
        households[m.KEYS + ['PONDIH']], on=m.KEYS, validate='many_to_one'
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


def interval(lower, upper):
    if pd.isna(lower) or pd.isna(upper):
        return 'Sin datos'
    return '$ ' + spanish(lower) + ' a $ ' + spanish(upper)


def household_profile(persons, households, segment_people):
    """Describe hogares únicos usando todos sus integrantes del mismo período."""
    keys = segment_people[m.KEYS].drop_duplicates()
    homes = keys.merge(households, on=m.KEYS, validate='one_to_one')
    members = keys.merge(persons[m.KEYS + ['CH06']], on=m.KEYS, validate='one_to_many')
    flags = members[m.KEYS].copy()
    flags['Niños de 0 a 12 años'] = members.CH06.between(0, 12)
    flags['Adolescentes de 13 a 17 años'] = members.CH06.between(13, 17)
    flags['Adultos de 65 años o más'] = members.CH06.between(65, 120)
    presence = flags.groupby(m.KEYS, observed=True).any().reset_index()
    homes = homes.merge(presence, on=m.KEYS, validate='one_to_one')
    total = homes.PONDIH.sum()
    rows = []
    for label in ['Niños de 0 a 12 años', 'Adolescentes de 13 a 17 años', 'Adultos de 65 años o más']:
        amount = homes.loc[homes[label], 'PONDIH'].sum()
        rows.append({'Integrantes del hogar': label, 'Hogares': amount,
                     'Porcentaje': 100 * amount / total if total else np.nan})
    return homes, pd.DataFrame(rows)


def profile_chart(rows, category, color=None):
    fig = px.bar(
        rows, x='Personas', y=category, orientation='h',
        text=rows.Personas.map(spanish), color=color,
        color_discrete_map={'Dentro del rango': '#F34B18', 'Fuera del rango': '#BDC4CB'},
        color_discrete_sequence=['#252B33'], template='plotly_white',
        custom_data=['Personas'],
    )
    fig.update_traces(
        textposition='outside', cliponaxis=False,
        hovertemplate='%{y}<br>Personas: %{customdata[0]:,.0f}<extra></extra>',
    )
    fig.update_layout(
        height=260, font=dict(family='Arial', color='#181E26'), separators=',.',
        margin=dict(l=0, r=65, t=5, b=20), showlegend=False,
        xaxis_title=None, yaxis_title=None,
        yaxis=dict(autorange='reversed', categoryorder='array', categoryarray=list(rows[category])),
    )
    fig.update_xaxes(rangemode='tozero', tickformat=',.0f', gridcolor='#EDF0F2')
    return fig


def render(persons, households, ref, period, regions, cities, sexes):
    st.subheader('Segmentación por ingresos y edad')
    scope = m.select(persons, period, regions)
    options = sorted(scope.Aglomerado.unique())
    if not options:
        st.info('No hay aglomerados disponibles con estos filtros.')
        return
    with st.container(key='segment_controls'):
        first, second = st.columns([1.1, 1.5], gap='small')
        with first:
            basis = st.segmented_control(
                'Deciles de ingreso', ['Cada aglomerado', '31 aglomerados'],
                default='Cada aglomerado', required=True, key='segment_basis',
                format_func=lambda value: 'Del aglomerado' if value == 'Cada aglomerado' else 'Nacionales',
                help='Deciles oficiales de IPCF de personas del INDEC. Cada aglomerado conserva su clasificación.',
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
        filter_age = st.toggle('Filtrar por edad', value=False, key='segment_filter_age')
        age_min, age_max = None, None
        ages = None
        if filter_age:
            lower, upper = st.columns(2, gap='small')
            with lower:
                age_min = st.number_input('Edad desde', min_value=0, max_value=120, value=18, step=1, key='segment_age_min')
            with upper:
                age_max = st.number_input('Edad hasta', min_value=0, max_value=120, value=35, step=1, key='segment_age_max')
            st.caption('Edad cumplida · extremos incluidos.')
            if age_min > age_max:
                st.info('La edad inicial debe ser menor o igual a la final.')
                return
            ages = (age_min, age_max)
        age_label = f'personas de {age_min} a {age_max} años' if filter_age else 'todas las edades'
        price_factor = ref['deflators'].get(period) if currency == 'Constantes' else 1.0
        if price_factor is None or price_factor <= 0:
            st.info('No hay IPC de referencia para expresar este período en pesos constantes.')
            return
        price_unit = 'Pesos de ' + ref['price_base'] if currency == 'Constantes' else 'Pesos nominales de ' + period
        st.caption('Ingreso mensual por persona · ' + price_unit)
    if not chosen_cities:
        st.info('Seleccioná al menos un aglomerado.')
        return
    people, boundaries = classify(persons, households, period, basis == 'Cada aglomerado')
    rows = aggregate(people, households, boundaries, chosen_cities, sexes, ages)
    if rows.empty:
        st.info('No hay ingresos conocidos en la población de referencia.')
        return
    for col in ['Desde', 'Hasta', 'Ingreso medio', 'Mínimo observado', 'Máximo observado']:
        rows[col] = rows[col] / price_factor
    chosen = rows.loc[rows.Decil.isin(deciles)]
    population = chosen.Personas.sum()
    segment_people = m.select(people, cities=chosen_cities, sexes=sexes)
    segment_people = segment_people.loc[segment_people.Decil.isin(deciles)]
    income_segment = segment_people.copy()
    if ages is not None:
        segment_people = segment_people.loc[segment_people.CH06.between(*ages)]
    unique_homes, composition = household_profile(persons, households, segment_people)
    households_count = unique_homes.PONDIH.sum()
    average = (
        (chosen['Ingreso medio'].fillna(0) * chosen.Personas).sum() / population
        if population > 0 else np.nan
    )
    share = 100 * population / income_segment.PONDIH.sum() if income_segment.PONDIH.sum() > 0 else np.nan
    cards = [
        ('Personas del público objetivo', spanish(population)),
        ('Hogares alcanzados', spanish(households_count)),
        ('Dentro de los deciles elegidos', spanish(share, 1) + ' %'),
        ('Ingreso por persona', '$ ' + spanish(average) if pd.notna(average) else 'Sin datos'),
    ]
    st.markdown(metric_cards(cards, ref['price_base']), unsafe_allow_html=True)
    st.caption(
        ', '.join(chosen_cities) + f' · {age_label} · '
        + ('todos los deciles' if len(deciles) == 10 else 'deciles ' + ', '.join(map(str, deciles)))
        + ' · ' + period[-2:] + ' ' + period[:4]

    )
    if sexes:
        st.caption('Personas · ' + ', '.join(sexes) + '. Hogares con al menos una persona del sexo seleccionado.')
    if not deciles:
        st.info('Seleccioná uno o más deciles para delimitar el segmento.')
    age_data = income_segment.copy()
    age_data['Edad'] = pd.cut(
        age_data.CH06, [-1, 17, 24, 35, 44, 59, 120],
        labels=['0–17', '18–24', '25–35', '36–44', '45–59', '60 o más'],
    ).astype('object').fillna('Sin información')
    in_range = age_data.CH06.between(*ages) if ages is not None else pd.Series(True, index=age_data.index)
    age_data['Rango'] = in_range.map({True: 'Dentro del rango', False: 'Fuera del rango'})
    age_rows = age_data.groupby(['Edad', 'Rango'], sort=False, observed=True).PONDIH.sum().rename('Personas').reset_index()
    age_order = ['0–17', '18–24', '25–35', '36–44', '45–59', '60 o más', 'Sin información']
    age_rows['orden'] = age_rows.Edad.map({name: i for i, name in enumerate(age_order)})
    age_rows = age_rows.sort_values('orden').drop(columns='orden')
    labor = segment_people.assign(
        Estado=segment_people.ESTADO.map({
            1: 'Ocupados', 2: 'Desocupados', 3: 'Inactivos de 10 años o más',
            4: 'Menores de 10 años',
        }).fillna('Sin información')
    ).groupby('Estado', sort=False, observed=True).PONDIH.sum().rename('Personas').reset_index()
    age_panel, labor_panel = st.columns(2, gap='small')
    with age_panel:
        st.markdown('**Perfil por edad de los deciles seleccionados**')
        st.plotly_chart(profile_chart(age_rows, 'Edad', 'Rango' if filter_age else None), width='stretch', config={'displayModeBar': False})
        if filter_age:
            st.caption('Naranja: edades incluidas en el público. Gris: resto del segmento de ingresos.')
    with labor_panel:
        st.markdown('**Situación laboral del público objetivo**')
        st.plotly_chart(profile_chart(labor, 'Estado'), width='stretch', config={'displayModeBar': False})

    st.markdown('**Perfil de los hogares**')
    income_homes = unique_homes.loc[unique_homes.ITF.ge(0)]
    family_income = m.mean(income_homes, 'ITF', 'PONDIH') / price_factor
    household_income, household_details = st.columns([1, 2], gap='small')
    with household_income:
        st.markdown(metric_cards([
            ('Ingreso mensual del hogar', '$ ' + spanish(family_income) if pd.notna(family_income) else 'Sin datos')
        ], ref['price_base']), unsafe_allow_html=True)
        st.caption(price_unit + ' · ingreso total medio de los hogares alcanzados.')
    with household_details:
        st.dataframe(
            composition.style.format({'Hogares': spanish, 'Porcentaje': lambda value: spanish(value, 1) + ' %'}),
            hide_index=True, width='stretch', row_height=31,
        )
    st.caption('Se consideran todos los integrantes del hogar. Las categorías pueden superponerse.')
    st.markdown('**Población del público por decil**')
    chart_rows = rows.copy()
    chart_rows['Selección'] = chart_rows.Decil.isin(deciles).map({True: 'Incluido', False: 'Fuera del segmento'})
    chart_rows['Decil'] = 'D' + chart_rows.Decil.astype(str)
    chart_rows['Etiqueta'] = chart_rows.Personas.map(spanish)
    fig = px.bar(
        chart_rows, x='Decil', y='Personas', facet_col='Aglomerado', facet_col_wrap=2,
        text='Etiqueta' if len(chosen_cities) == 1 else None,
        color='Selección', color_discrete_map={'Incluido': '#252B33' if len(deciles) == 10 else '#F34B18', 'Fuera del segmento': '#BDC4CB'},
        category_orders={'Decil': [f'D{i}' for i in range(1, 11)]},
        custom_data=['Personas', 'Ingreso medio'],
        template='plotly_white',
    )
    fig.update_traces(
        textposition='outside', cliponaxis=False,
        hovertemplate='%{x}<br>Personas: %{customdata[0]:,.0f}<br>Ingreso por persona: $ %{customdata[1]:,.0f}<extra></extra>',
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
    display['Ingreso por persona · rango observado'] = [interval(lo, hi) for lo, hi in zip(display.Desde, display.Hasta)]
    table = display[['Aglomerado', 'Decil', 'Ingreso por persona · rango observado', 'Ingreso medio', 'Personas', 'Hogares', 'Porcentaje']]
    table = table.rename(columns={'Ingreso medio': 'Ingreso medio por persona', 'Porcentaje': '% del público del aglomerado'})
    styled = table.style.format({
        'Ingreso medio por persona': lambda value: '$ ' + spanish(value) if pd.notna(value) else 'Sin datos',
        'Personas': spanish, 'Hogares': spanish,
        '% del público del aglomerado': lambda value: spanish(value, 1) + ' %',
    })
    st.dataframe(styled, hide_index=True, width='stretch', row_height=31)
    export = chosen.assign(
        Periodo=period,
        Referencia='P_ADECCF' if basis == 'Cada aglomerado' else 'P_DECCF',
        Unidad=price_unit, Regla_hogares='Hogares con personas del decil; no sumar entre deciles',
        Hogares_unicos_segmento=households_count,
        Sexo=', '.join(sexes) if sexes else 'Total',
        Filtro_edad=filter_age, Edad_desde=age_min, Edad_hasta=age_max,
        Ingreso_total_familiar_medio_segmento=family_income,
    )
    st.caption(
        'Rangos observados, con posibles límites compartidos entre deciles. '
        'Un hogar puede tener integrantes en varios deciles. El total del segmento cuenta cada hogar una sola vez.'
    )
    st.download_button(
        'Descargar segmento CSV', export.to_csv(index=False, sep=';', decimal=',').encode('utf-8-sig'),
        file_name=f'eph_segmentos_{period}.csv', mime='text/csv',
    )
    with st.expander('Cómo se calculan los segmentos'):
        st.write(
            'Se usan las clasificaciones oficiales del INDEC para el IPCF de las personas: '
            'P_DECCF para el total de los 31 aglomerados y P_ADECCF para cada aglomerado. '
            'Las personas se expanden con PONDIH, que corrige la no respuesta de ingresos. '
            'Se incluyen ingresos iguales a cero dentro de los deciles oficiales. '
            'La selección de sexo y deciles se aplica después de identificar la clasificación.'
        )
        st.write(
            'Se muestran mínimos y máximos observados en la población de referencia de cada decil, '
            'antes de los filtros. Los deciles oficiales pueden compartir un ingreso en sus límites. '
            'La pertenencia se determina por el código oficial, no únicamente por un intervalo monetario. '
            'El promedio de ingreso se pondera entre las personas seleccionadas. '
            'La proporción del público tiene como denominador las personas de los deciles y sexo elegidos, '
            'antes del filtro de edad. La composición del hogar usa todos sus miembros, aunque estén fuera del público. '
            'La situación laboral usa PONDIH para describir el mismo segmento por ingresos. '
            'No corresponde a tasas laborales generales calculadas con PONDERA.'
        )
        st.write(
            'Cada fila cuenta hogares con al menos una persona en ese decil. '
            'Las filas de hogares no se suman entre deciles porque pueden compartir integrantes del mismo hogar. '
            'El total del segmento deduplica los hogares de la unión seleccionada y los expande con PONDIH.'
        )
        st.write(
            'Pesos constantes: elaboración propia con IPC nacional promedio de los tres meses de referencia '
            'con rezago de un mes, expresado a precios de ' + ref['price_base'] + '. '
            'Por ejemplo, 2T 2026 usa marzo, abril y mayo. Es una aproximación trimestral. '
            'Para comparar evolución conviene elegir el mismo trimestre de cada año por la captación del aguinaldo. '
            'Las aperturas pequeñas tienen mayor incertidumbre muestral. La población corresponde a los aglomerados relevados.'
        )
        st.markdown(
            '[Diseño de registros y ponderadores · INDEC]'
            '(https://www.indec.gob.ar/ftp/cuadros/menusuperior/eph/EPH_registro_3T2025.pdf#page=33) · '
            '[Distribución del ingreso 2T 2026 · cuadro 1]'
            '(https://www.indec.gob.ar/uploads/informesdeprensa/ingresos2trim26B36ABAB2C6.pdf#page=5)'
        )
