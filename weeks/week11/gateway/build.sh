#!/bin/bash
# Build lambda.zip: the gateway plus pymysql, its only library. Upload the zip in the Lambda console.
set -e
cd "$(dirname "$0")"
rm -rf build lambda.zip
python3 -m pip install pymysql --target build --quiet --upgrade
cp lambda_function.py build/
(cd build && zip -qr ../lambda.zip .)
rm -rf build
echo "Built $(pwd)/lambda.zip"
