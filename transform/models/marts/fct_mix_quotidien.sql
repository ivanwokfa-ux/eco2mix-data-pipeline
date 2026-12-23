-- Mart : une ligne par jour (heure de Paris).
-- Énergie (GWh) = somme des puissances (MW) x 0,25 h / 1000

with mix as (

    select * from {{ ref('int_eco2mix__mix_15min') }}

)

select
    date_locale,
    count(*)                                                              as nb_mesures,

    -- Énergies de la journée (GWh)
    round(sum(consommation_mw) * 0.25 / 1000, 1)                          as consommation_gwh,
    round(sum(production_totale_mw) * 0.25 / 1000, 1)                     as production_gwh,
    round(sum(nucleaire_mw) * 0.25 / 1000, 1)                             as nucleaire_gwh,
    round(sum(eolien_mw) * 0.25 / 1000, 1)                                as eolien_gwh,
    round(sum(solaire_mw) * 0.25 / 1000, 1)                               as solaire_gwh,
    round(sum(hydraulique_mw) * 0.25 / 1000, 1)                           as hydraulique_gwh,
    round(sum(production_fossile_mw) * 0.25 / 1000, 1)                    as fossile_gwh,
    round(sum(echanges_physiques_mw) * 0.25 / 1000, 1)                    as solde_echanges_gwh,  -- négatif = exportateur net

    -- Parts de la production (0 à 1)
    round(safe_divide(sum(nucleaire_mw), sum(production_totale_mw)), 4)               as part_nucleaire,
    round(safe_divide(sum(production_renouvelable_mw), sum(production_totale_mw)), 4) as part_renouvelable,
    round(safe_divide(sum(production_fossile_mw), sum(production_totale_mw)), 4)      as part_fossile,

    -- Intensité carbone : moyenne pondérée par la production
    round(safe_divide(sum(taux_co2_g_kwh * production_totale_mw), sum(production_totale_mw)), 1)
                                                                          as taux_co2_moyen_g_kwh,
    min(taux_co2_g_kwh)                                                   as taux_co2_min_g_kwh,
    max(taux_co2_g_kwh)                                                   as taux_co2_max_g_kwh

from mix
group by date_locale