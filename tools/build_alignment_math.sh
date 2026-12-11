#!/bin/sh
# Build the small Mol* math bundle without replacing the PDBe viewer bundle.
set -eu
SOURCE_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
ROOT_DIR=$(CDPATH= cd -- "$SOURCE_DIR/.." && pwd)
BUILD_DIR=$(mktemp -d "${TMPDIR:-/tmp}/splicevis-alignment.XXXXXX")
trap 'rm -rf "$BUILD_DIR"' EXIT
curl -fsSL https://registry.npmjs.org/molstar/-/molstar-5.8.0.tgz -o "$BUILD_DIR/molstar.tgz"
tar -xzf "$BUILD_DIR/molstar.tgz" -C "$BUILD_DIR"
npm install --prefix "$BUILD_DIR" --no-audit --no-fund esbuild@0.25.0
cp "$SOURCE_DIR/alignment-math-entry.js" "$BUILD_DIR/entry.js"
"$BUILD_DIR/node_modules/.bin/esbuild" "$BUILD_DIR/entry.js" --bundle --format=iife --global-name=SpliceVisAlignmentMath --minify --outfile="$ROOT_DIR/web/vendor/molstar-alignment.js" --footer:js='if(typeof module==="object"&&module.exports)module.exports=SpliceVisAlignmentMath;'
cp "$BUILD_DIR/package/LICENSE" "$ROOT_DIR/web/vendor/molstar-alignment.LICENSE"
