#!/bin/sh
set -eu

if [ -f target/manifest.json ] && [ -f target/catalog.json ]; then
  echo "dbt artifacts present, skipping build"
  exit 0
fi

dbt deps
dbt seed
dbt build --exclude resource_type:seed
dbt docs generate
