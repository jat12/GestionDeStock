#!/usr/bin/env bash
set -euo pipefail

project_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
if [[ -e "$project_dir/android" || -e "$project_dir/ios" ]]; then
  echo "Les dossiers android/ ou ios/ existent déjà; aucun fichier n’a été modifié." >&2
  exit 1
fi

temp_dir="$(mktemp -d)"
trap 'rm -rf "$temp_dir"' EXIT

flutter create \
  --platforms=android,ios \
  --org com.gestionstock \
  --project-name gestion_stock_mobile \
  --no-pub \
  "$temp_dir/scaffold"

cp -R "$temp_dir/scaffold/android" "$project_dir/android"
cp -R "$temp_dir/scaffold/ios" "$project_dir/ios"
cp "$temp_dir/scaffold/.metadata" "$project_dir/.metadata"
rm -f "$project_dir/android/local.properties"

echo "Projets natifs Android et iOS créés."
