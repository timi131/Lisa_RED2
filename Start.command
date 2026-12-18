#!/bin/zsh
cd "$(dirname "$0")" || exit 1
python3 sms.py || read "?Нажмите Enter для выхода"
