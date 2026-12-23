-- Staging : une ligne par quart d'heure, colonnes typées et renommées.
-- Aucune logique métier ici : uniquement nettoyage, typage et renommage.

with source as (

    select * from {{ source('eco2mix_raw', 'eco2mix_national_raw') }}

),

renamed as (

    select
        -- Temps
        timestamp(json_value(payload, '$.date_heure'))           as mesure_at_utc,
        safe_cast(json_value(payload, '$.date') as date)          as date_locale,   -- reçu en texte
        json_value(payload, '$.heure')                            as heure_locale,

        -- Contexte
        json_value(payload, '$.perimetre')                        as perimetre,
        json_value(payload, '$.nature')                           as nature_donnee,

        -- Consommation (MW)
        {{ json_int('payload', 'consommation') }}                 as consommation_mw,
        {{ json_int('payload', 'prevision_j1') }}                 as prevision_j1_mw,
        {{ json_int('payload', 'prevision_j') }}                  as prevision_j_mw,

        -- Production par filière (MW)
        {{ json_int('payload', 'nucleaire') }}                    as nucleaire_mw,
        {{ json_int('payload', 'eolien') }}                       as eolien_mw,
        {{ json_int('payload', 'eolien_terrestre') }}             as eolien_terrestre_mw,
        {{ json_int('payload', 'eolien_offshore') }}              as eolien_offshore_mw,
        {{ json_int('payload', 'solaire') }}                      as solaire_mw,
        {{ json_int('payload', 'hydraulique') }}                  as hydraulique_mw,
        {{ json_int('payload', 'hydraulique_fil_eau_eclusee') }}  as hydraulique_fil_eau_mw,  -- reçu en texte
        {{ json_int('payload', 'hydraulique_lacs') }}             as hydraulique_lacs_mw,
        {{ json_int('payload', 'hydraulique_step_turbinage') }}   as hydraulique_step_mw,
        {{ json_int('payload', 'bioenergies') }}                  as bioenergies_mw,
        {{ json_int('payload', 'gaz') }}                          as gaz_mw,
        {{ json_int('payload', 'fioul') }}                        as fioul_mw,
        {{ json_int('payload', 'charbon') }}                      as charbon_mw,
        {{ json_int('payload', 'pompage') }}                      as pompage_mw,
        {{ json_int('payload', 'stockage_batterie') }}            as stockage_batterie_mw,
        {{ json_int('payload', 'destockage_batterie') }}          as destockage_batterie_mw,

        -- Échanges (MW, négatif = export)
        {{ json_int('payload', 'ech_physiques') }}                as echanges_physiques_mw,

        -- Émissions (gCO2 par kWh produit)
        {{ json_int('payload', 'taux_co2') }}                     as taux_co2_g_kwh,

        -- Métadonnées techniques
        date_jour                                                 as partition_date,
        ingested_at,
        source                                                    as source_donnees

    from source

)

select * from renamed