FROM apache/airflow:3.0.2-python3.11

COPY requirements.txt /opt/airflow/requirements.txt

USER airflow
RUN pip install --no-cache-dir -r /opt/airflow/requirements.txt && \
    python -m venv /opt/airflow/dbt_venv && \
    /opt/airflow/dbt_venv/bin/pip install --no-cache-dir "dbt-postgres>=1.9.0,<1.11.0" "dbt-core>=1.9.0,<1.11.0"
