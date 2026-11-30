from __future__ import annotations

from wikibaseintegrator import WikibaseIntegrator, wbi_helpers, wbi_login, datatypes
from wikibaseintegrator.wbi_enums import WikibaseDatatype
from wikibaseintegrator.wbi_config import config as wbi_config
from wikibaseintegrator.entities import ItemEntity
from wikibaseintegrator.models import Qualifiers, References, Reference
from wikibaseintegrator.wbi_enums import ActionIfExists
import argparse
import logging
import json
import random
from pathlib import Path
import os
from time import sleep
import getpass

from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from typing import Optional


CONFIG_FILE_PATH = 'config.json'
LOG_FILE_PATH = 'logs/litmeta.log'
PROPERTY_SPECS_FILE_PATH = 'properties.json'

PROPS = {'instance_of': None,
         }
ENTITIES = {
   'literary_work':None, 
}


#
# HELPER FUNCTIONS
#

def _write_shared_entity(wbi, entity, labels, descriptions):
    """Handles setting metadata and writing."""

    for language, description in descriptions.items():
        entity.descriptions.set(language=language, value=description)
    for language, label in labels.items():
        entity.labels.set(language=language, value=label)
    entity.write()
    return entity.id

def save_specs(json_path: str | Path, specs: list[PropertySpec]) -> None:
    """Write specs (including IDs / timestamps) back to JSON atomically."""
    path = Path(json_path)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump([asdict(s) for s in specs], fh, indent=2, ensure_ascii=False)
    tmp.replace(path)

#
# WRITING PROPERTIES
#

def load_property_specs(json_path: str | Path) -> list[PropertySpec]:
    """Read a JSON file (a list of objects) into PropertySpec instances."""
    with open(json_path, "r", encoding="utf-8") as fh:
        raw = json.load(fh)
    return [PropertySpec(**item) for item in raw]



@dataclass
class PropertySpec:
    """Specification for a single Wikibase property.

    `labels` and `descriptions` are dicts of language-code -> text, so one
    property can carry translations for any number of languages.

    `datatype` is required because ``wbi.property.new(datatype=...)`` needs it.
    `id` and `created_at` are populated after creation (or after a successful
    lookup of an existing property) and are what makes the JSON round‑trip
    idempotent.
    """
    labels: dict[str, str]
    descriptions: dict[str, str]
    datatype: str
    id: Optional[str] = None
    created_at: Optional[str] = None

def create_property(
    wbi,
    spec: PropertySpec,
    wbi_config: dict,
    *,
    verbose: bool = True,) -> str:
    """Ensure the property described by `spec` exists and return its PID.

    * If ``spec.id`` is set, we assume it already exists and skip creation.
    * Otherwise we fall back to a label search (English label if present),
      and finally create the property.
    * On creation, ``spec.id`` and ``spec.created_at`` are filled in‑place so
      the caller can persist them via :func:`save_property_specs`.
    """
    # 1. Already tracked -> skip.
    if spec.id:
        if verbose:
            print(f"Property {spec.labels!r} already has ID {spec.id}; skipping.")
        return spec.id

    # 2. Fallback: try to locate an existing property by label.
    search_label = spec.labels.get("en") or next(iter(spec.labels.values()), None)
    if search_label:
        results = wbi_helpers.search_entities(
            search_string=search_label,
            mediawiki_api_url=wbi_config["MEDIAWIKI_API_URL"],
            search_type="property",       # ← restricts to properties
            language="en",
            max_results=5,
        )
        if results:
            spec.id = results[0]["id"]
            return spec.id

    # 3. Create it.
    prop = wbi.property.new(datatype=spec.datatype)
    _write_shared_entity(wbi, entity=prop, labels=spec.labels, descriptions=spec.descriptions)

    spec.id = prop.id
    spec.created_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if verbose:
        print(f"Created property {spec.labels!r} -> {spec.id}")
    return spec.id



#
# LOG IN FUNCTIONS
#

# Bot passwords and OAuth consumers only get the rights covered by the grants
# chosen when creating them. Wikibase maps its rights onto grants like this:
#   "Edit existing pages"          (editpage)           -> item-term, property-term
#   "Create, edit, and move pages" (createeditmovepage) -> createpage, property-create
# Without the second grant, login succeeds but creating entities fails.
REQUIRED_RIGHTS = {
    'edit': 'Edit existing pages',
    'item-term': 'Edit existing pages',
    'property-term': 'Edit existing pages',
    'createpage': 'Create, edit, and move pages',
    'property-create': 'Create, edit, and move pages',
}

OAUTH_KEYS = ('CONSUMER_TOKEN', 'CONSUMER_SECRET', 'ACCESS_TOKEN', 'ACCESS_SECRET')
LOGIN_METHODS = ('auto', 'oauth', 'bot', 'main')


def load_authorization(path: str | Path) -> dict:
    """Read the authorization file.

    If the file has a "litmeta" section, only that section is used. This lets
    one authorization.json hold credentials for several wikis (e.g. Wikidata
    and litmeta) without their keys colliding. Otherwise the whole file is used.
    """
    with Path(path).open(mode='r', encoding='utf-8') as fh:
        data = json.load(fh)
    return data.get('litmeta', data)


def bot_pwd_login(authorization):
    """Log in with a bot password created at Special:BotPasswords.

    Uses USER_NAME, BOT_NAME and BOT_PWD; prompts for the password if BOT_PWD is empty.
    The bot password needs the grants listed in REQUIRED_RIGHTS.
    """
    user = f"{authorization['USER_NAME']}@{authorization['BOT_NAME']}"
    password = authorization.get('BOT_PWD') or getpass.getpass(f'Bot password for {user}: ')
    return wbi_login.Login(user=user, password=password,
                           mediawiki_api_url=wbi_config['MEDIAWIKI_API_URL'])


def oauth_login(authorization=None):
    """Log in with an owner-only OAuth 1.0a consumer.

    Takes the four tokens from the authorization dict if all are set there;
    otherwise from the environment variables WB_CONSUMER_TOKEN, WB_CONSUMER_SECRET,
    WB_ACCESS_TOKEN and WB_ACCESS_SECRET.
    """
    if authorization and all(authorization.get(key) for key in OAUTH_KEYS):
        creds = {key: authorization[key] for key in OAUTH_KEYS}
    else:
        missing = [f'WB_{key}' for key in OAUTH_KEYS if not os.environ.get(f'WB_{key}')]
        if missing:
            raise SystemExit(f"OAuth login: tokens not found in authorization file or environment ({', '.join(missing)}).")
        creds = {key: os.environ[f'WB_{key}'] for key in OAUTH_KEYS}

    return wbi_login.OAuth1(
        consumer_token=creds['CONSUMER_TOKEN'],
        consumer_secret=creds['CONSUMER_SECRET'],
        access_token=creds['ACCESS_TOKEN'],
        access_secret=creds['ACCESS_SECRET'],
        mediawiki_api_url=wbi_config['MEDIAWIKI_API_URL'],
    )


def main_account_login(authorization):
    """Log in with the main user account, prompting for the password.

    Uses action=clientlogin, since main-account login via action=login is deprecated.
    """
    user = authorization['USER_NAME']
    return wbi_login.Clientlogin(user=user, password=getpass.getpass(f'Password for {user}: '),
                                 mediawiki_api_url=wbi_config['MEDIAWIKI_API_URL'])


def choose_login_method(authorization) -> str:
    """Pick OAuth if all tokens are set, else bot password if BOT_NAME is set, else main account."""
    if all(authorization.get(key) for key in OAUTH_KEYS):
        return 'oauth'
    if authorization.get('BOT_NAME'):
        return 'bot'
    return 'main'


def login(authorization, method: str = 'auto'):
    """Log in with the given method ('auto' chooses one from the authorization dict)."""
    if method == 'auto':
        method = choose_login_method(authorization)
    logins = {'oauth': oauth_login, 'bot': bot_pwd_login, 'main': main_account_login}
    return method, logins[method](authorization)


def check_rights(login_instance) -> str:
    """Ask the API who we are logged in as and stop if rights needed for creating entities are missing."""
    info = login_instance.session.get(
        wbi_config['MEDIAWIKI_API_URL'],
        params={'action': 'query', 'meta': 'userinfo', 'uiprop': 'rights', 'format': 'json'},
        timeout=wbi_config['TIMEOUT'],
    ).json()['query']['userinfo']

    if 'anon' in info:
        raise SystemExit('Not logged in: the API treats this session as anonymous.')

    missing = sorted(set(REQUIRED_RIGHTS) - set(info.get('rights', [])))
    if missing:
        grants = sorted({REQUIRED_RIGHTS[right] for right in missing})
        raise SystemExit(
            f"Logged in as {info['name']}, but these rights are missing: {', '.join(missing)}.\n"
            f"Edit your bot password / OAuth consumer and tick these grants: {', '.join(grants)}."
        )
    return info['name']


#
#   MAIN
#
        
def main():
    parser = argparse.ArgumentParser(description='Create the properties described in properties.json on litmeta.wikibase.cloud.')
    parser.add_argument('--login', choices=LOGIN_METHODS, default='auto',
                        help="login method (default: auto = OAuth if all tokens are set, else bot password if BOT_NAME is set, else main account)")
    parser.add_argument('--auth', default='../authorization.json',
                        help='path to the authorization file (default: ../authorization.json)')
    args = parser.parse_args()

    authorization = load_authorization(args.auth)

    #with Path(CONFIG_FILE_PATH).open(mode='r') as config_file:
    #    config = json.load(config_file)

    #model = json.loads(MODEL_FILE.read_text())

    #
    # LOGGING
    #
    log_file = str(Path(LOG_FILE_PATH))
    logging.basicConfig(filename=LOG_FILE_PATH, force=True,
                        format='%(asctime)s %(message)s', 
                        datefmt='%Y/%m/%d %H:%M:%S',
                        encoding='utf-8', 
                        level=logging.WARNING)
    console = logging.StreamHandler()               # defaults to sys.stderr
    console.setFormatter(logging.Formatter(
                            fmt='%(asctime)s %(message)s',
                            datefmt='%Y/%m/%d %H:%M:%S')
                        )
    logging.getLogger().addHandler(console)

    logger = logging.getLogger('make_ontology')
    logger.debug('Start logging')  

    #logging.getLogger('wikibaseintegrator').setLevel(logging.DEBUG)
    #logging.getLogger('requests').setLevel(logging.DEBUG)
    #logging.getLogger('oauthlib').setLevel(logging.DEBUG)
    #logging.getLogger('requests_oauthlib').setLevel(logging.DEBUG) 

    #
    # LOG IN
    #     
    bot_name = authorization.get("BOT_NAME") or "LitMetaBot"
    wbi_config['USER_AGENT'] = f'{bot_name} (https://litmeta.wikibase.cloud/wiki/User:{authorization["USER_NAME"]})'
    wbi_config['MEDIAWIKI_API_URL'] = 'https://litmeta.wikibase.cloud/w/api.php'
    wbi_config['WIKIBASE_URL'] = 'https://litmeta.wikibase.cloud'
    wbi_config['TIMEOUT'] = (5, 30)

    method, login_instance = login(authorization, method=args.login)
    user = check_rights(login_instance)
    print(f'Logged in as {user} (login method: {method}).')

    wbi = WikibaseIntegrator(login=login_instance)

    #randhex = "{:x}".format(random.randrange(0, 2**48))
    #EDIT_SUMMARY=f'{BOTNAME}: test ([[:toolforge:editgroups/b/CB/{randhex}|details]])'

    #
    # CREATE ITEMS
    #

    properties = load_property_specs(PROPERTY_SPECS_FILE_PATH)

    try:
        for property in properties:
            create_property(wbi, spec=property, wbi_config=wbi_config)
    finally:
        save_specs(PROPERTY_SPECS_FILE_PATH, properties)

if __name__ == "__main__":
    main()

