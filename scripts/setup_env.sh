#!/usr/bin/env bash
# Creates the `rag` conda env and installs pilot dependencies. Re-runnable.
set -e
CONDA=$HOME/anaconda3/Scripts/conda.exe
ENV=$HOME/anaconda3/envs/rag
[ -x "$ENV/python.exe" ] || "$CONDA" create -y -n rag python=3.12
PY="$ENV/python.exe"
"$PY" -m pip install --upgrade pip
"$PY" -m pip install torch --index-url https://download.pytorch.org/whl/cu128
"$PY" -m pip install -r requirements.txt
"$PY" -c "import torch;print('torch',torch.__version__,'cuda',torch.cuda.is_available())"
echo SETUP_DONE
