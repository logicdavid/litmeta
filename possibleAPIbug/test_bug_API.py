import requests
import json
from pathlib import Path

# Use the exact same credentials and API URL from WBI script
api_url = "https://litmeta.wikibase.cloud/w/api.php"
bot_user = "Admin1@MetaLitBot"
auth = json.loads(Path("../authorization.json").read_text())
bot_pass = auth['BOT_PWD']


session = requests.Session()

# 1. Log in and get a CSRF token (the manual two-step process)
login_token_resp = session.get(api_url, params={
    "action": "query", "meta": "tokens", "type": "login", "format": "json"
}).json()
login_token = login_token_resp["query"]["tokens"]["logintoken"]

session.post(api_url, data={
    "action": "login", "lgname": bot_user, "lgpassword": bot_pass,
    "lgtoken": login_token, "format": "json"
})

csrf_token_resp = session.get(api_url, params={
    "action": "query", "meta": "tokens", "format": "json"
}).json()
csrf_token = csrf_token_resp["query"]["tokens"]["csrftoken"]

# 2. Attempt to create a minimal item directly
item_data = {
    "labels": {"en": {"language": "en", "value": "Direct API Test Item"}},
    "descriptions": {"en": {"language": "en", "value": "Test via raw API"}}
}

edit_resp = session.post(api_url, data={
    "action": "wbeditentity", "new": "item",
    "data": str(item_data).replace("'", '"'), # simple JSON conversion
    "token": csrf_token, "format": "json"
}).json()

print(edit_resp)