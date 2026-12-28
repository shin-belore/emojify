#!/bin/sh

if [[ -d .venvs ]]; then
	rm -rf .venvs
fi
mkdir -p .venvs
python3 -m venv .venvs/MyEnv
.venvs/MyEnv/bin/python -m pip install --upgrade pip
#.venvs/MyEnv/bin/python -m pip install package_name > /dev/null
.venvs/MyEnv/bin/python -m pip install --upgrade -r requirements.txt