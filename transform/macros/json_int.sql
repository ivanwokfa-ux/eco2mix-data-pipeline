{#-
  Extrait un champ d'une colonne JSON et le convertit en entier.
  SAFE_CAST renvoie NULL au lieu de planter si la valeur n'est pas convertible.
  Exemple : {{ json_int('payload', 'consommation') }}
-#}
{% macro json_int(json_column, key) -%}
    safe_cast(json_value({{ json_column }}, '$.{{ key }}') as int64)
{%- endmacro %}