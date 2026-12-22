#!/bin/bash
# Double-click this file to build and install UGC Ledger.
cd "$(dirname "$0")"
bash ./install.sh 2>&1 | tee build.log
echo
read -n 1 -s -r -p "Done. Press any key to close this window."
