{% macro hash_pii(column) %}
    sha256(concat('{{ env_var("PII_SALT") }}', lower(trim({{ column }}))))
{% endmacro %}
