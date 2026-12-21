#!/bin/bash
# Save the DeepSeek API key in the macOS Keychain (entry "deepseek-api-key").
# A window asks for the key; it is not shown, written to a file or kept in the shell history.
while true; do
    key=$(osascript -e 'display dialog "Paste your DeepSeek API key (it starts with sk-):" default answer "" with hidden answer with title "DeepSeek key" buttons {"Cancel", "Save"} default button "Save"' -e 'text returned of result' 2>/dev/null) || { echo "Cancelled. Nothing was changed."; exit 1; }
    key=$(printf '%s' "$key" | tr -d '[:space:]')
    [[ $key =~ ^sk-[A-Za-z0-9_-]{16,}$ ]] && break
    osascript -e 'display alert "That is not a DeepSeek key." message "A key starts with sk-. Copy it again from the DeepSeek page and try once more."' >/dev/null
done
printf 'add-generic-password -U -a "%s" -s deepseek-api-key -w "%s"\n' "$USER" "$key" | security -i || exit 1
code=$(printf 'header = "Authorization: Bearer %s"\n' "$key" | curl -s -o /dev/null -w '%{http_code}' -K - https://api.deepseek.com/models)
case $code in
    200) echo "Key saved. DeepSeek accepts it." ;;
    401) echo "Key saved, but DeepSeek does not accept it. Create a new key and run this again." ;;
    *)   echo "Key saved, but it could not be checked (answer $code)." ;;
esac
