-- Mart : profil moyen par heure de la journée (heure de Paris).
-- Répond à « à quelle heure l'électricité est-elle la moins carbonée ? »

with mix as (

    select * from {{ ref('int_eco2mix__mix_15min') }}

)

select
    heure_paris,
    count(distinct date_locale)                          as nb_jours_observes,
    round(avg(taux_co2_g_kwh), 1)                        as taux_co2_moyen_g_kwh,
    round(avg(part_renouvelable), 4)                     as part_renouvelable_moyenne,
    round(avg(part_fossile), 4)                          as part_fossile_moyenne,
    round(avg(consommation_mw))                          as consommation_moyenne_mw,
    rank() over (order by avg(taux_co2_g_kwh))           as rang_moins_carbone   -- 1 = heure la plus propre

from mix
group by heure_paris  