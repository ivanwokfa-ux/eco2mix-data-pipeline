-- Intermediate : calculs du mix électrique à chaque quart d'heure.

with mesures as (

    select * from {{ ref('stg_eco2mix__mesures_15min') }}

),

productions as (

    select
        mesure_at_utc,
        datetime(mesure_at_utc, 'Europe/Paris')                          as mesure_at_paris,
        date_locale,
        extract(hour from datetime(mesure_at_utc, 'Europe/Paris'))       as heure_paris,
        nature_donnee,
        consommation_mw,
        taux_co2_g_kwh,
        echanges_physiques_mw,

        -- Une filière absente compte pour 0 MW dans les totaux
        coalesce(nucleaire_mw, 0)    as nucleaire_mw,
        coalesce(eolien_mw, 0)       as eolien_mw,
        coalesce(solaire_mw, 0)      as solaire_mw,
        coalesce(hydraulique_mw, 0)  as hydraulique_mw,
        coalesce(bioenergies_mw, 0)  as bioenergies_mw,
        coalesce(gaz_mw, 0)          as gaz_mw,
        coalesce(fioul_mw, 0)        as fioul_mw,
        coalesce(charbon_mw, 0)      as charbon_mw

    from mesures

),

totaux as (

    select
        *,
        nucleaire_mw + eolien_mw + solaire_mw + hydraulique_mw
            + bioenergies_mw + gaz_mw + fioul_mw + charbon_mw             as production_totale_mw,
        eolien_mw + solaire_mw + hydraulique_mw + bioenergies_mw          as production_renouvelable_mw,
        gaz_mw + fioul_mw + charbon_mw                                    as production_fossile_mw

    from productions

)

select
    *,
    safe_divide(nucleaire_mw, production_totale_mw)                as part_nucleaire,
    safe_divide(production_renouvelable_mw, production_totale_mw)  as part_renouvelable,
    safe_divide(production_fossile_mw, production_totale_mw)       as part_fossile

from totaux