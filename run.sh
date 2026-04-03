#!/usr/bin/env bash
clear

set -euo pipefail

# Function to construct connection string using Python
construct_conn_string() {
    if [ -f "config.yaml" ]; then
        python3 -c "
import yaml
with open('config.yaml', 'r') as f:
    config = yaml.safe_load(f)
db = config['database']
schema = config.get('database_schema', 'public')
print(f\"postgresql://{db['user']}:{db['password']}@{db['host']}:{db['port']}/{db['dbname']}\")
print(f\"{schema}\")
"
    fi
}

# Set connection string and schema from config or use defaults
if [ -f "config.yaml" ]; then
    CONFIG_OUTPUT=$(construct_conn_string)
    CONN=$(echo "$CONFIG_OUTPUT" | sed -n '1p')
    SCHEMA_NAME=$(echo "$CONFIG_OUTPUT" | sed -n '2p')
else
    CONN=${CONN:-"postgresql://user:password@localhost:5432/dbname"}
    SCHEMA_NAME=${SCHEMA_NAME:-"public"}
fi



if [ "$1" = "1" ]; then
    conda run -n data_3.13 --no-capture-output python -u step1.py
elif [ "$1" = "2" ]; then
    conda run -n data_3.13 --no-capture-output python -u step2.py
elif [ "$1" = "3" ]; then
    # 先建表
    psql "$CONN" \
    -v schema_name="$SCHEMA_NAME" \
    -v ON_ERROR_STOP=1 \
    -f ./sqls/schema.sql
    #（Python 已导入 stage_main_latest 之后）
    psql "$CONN" \
    -v ON_ERROR_STOP=1 \
    -v schema_name="$SCHEMA_NAME" \
    -f ./sqls/transform.sql
else
    echo "Usage: $0 {1|2|3}"
    exit 1
fi