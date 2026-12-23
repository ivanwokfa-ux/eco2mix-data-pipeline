-- Test singulier : la consommation francaise reste entre 15 et 110 GW.
-- Le test ECHOUE si cette requete renvoie au moins une ligne.
select
    mesure_at_utc,
    consommation_mw
from {{ ref('stg_eco2mix__mesures_15min') }}
where consommation_mw not between 15000 and 110000
