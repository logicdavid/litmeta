from __future__ import annotations

from wikibaseintegrator import WikibaseIntegrator, wbi_helpers, wbi_login, datatypes
from wikibaseintegrator.wbi_enums import WikibaseDatatype
from wikibaseintegrator.wbi_config import config as wbi_config
from wikibaseintegrator.entities import ItemEntity
from wikibaseintegrator.models import Qualifiers, References, Reference
from wikibaseintegrator.wbi_enums import ActionIfExists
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

def _normalise_label(label: str) -> str:
    """Compare labels ignoring case and surrounding / repeated whitespace."""
    return ' '.join(label.split()).casefold()


def find_existing_property(spec: PropertySpec, mediawiki_api_url: str) -> list[tuple[str, str, str]]:
    """Return existing properties whose label equals one of the spec's labels.

    Checks each language of ``spec.labels`` separately. Wikibase search matches by
    prefix, ignores case and also looks at aliases and other languages, so a hit
    only counts if it is a *label* in the *same language* that is equal to ours
    (ignoring case and whitespace). Returns (property ID, language, matched label)
    tuples, possibly for several different properties.
    """
    matches = []
    for lang, label in spec.labels.items():
        results = wbi_helpers.search_entities(
            search_string=' '.join(label.split()),
            mediawiki_api_url=mediawiki_api_url,
            search_type="property",
            language=lang,
            strict_language=True,
            max_results=50,
            dict_result=True,
        )
        for result in results:
            match = result['match']
            if (match['type'] == 'label' and match['language'] == lang
                    and _normalise_label(match['text']) == _normalise_label(label)):
                matches.append((result['id'], lang, match['text']))
    return matches


def create_property(
    wbi,
    spec: PropertySpec,
    wbi_config: dict,
    *,
    verbose: bool = True,) -> Optional[str]:
    """Ensure the property described by `spec` exists and return its PID.

    * If ``spec.id`` is set, we assume it already exists and skip creation.
    * Otherwise we look for an existing property with an identical label in any
      of the spec's languages (see :func:`find_existing_property`) and reuse it.
      If labels match *different* properties, we warn and return None.
    * Otherwise we create the property.
    * On creation, ``spec.id`` and ``spec.created_at`` are filled in‑place so
      the caller can persist them via :func:`save_property_specs`.
    """
    # 1. Already tracked -> skip.
    if spec.id:
        if verbose:
            print(f"Property {spec.labels!r} already has ID {spec.id}; skipping.")
        return spec.id

    # 2. Fallback: reuse an existing property whose label matches exactly.
    matches = find_existing_property(spec, wbi_config["MEDIAWIKI_API_URL"])
    matched_ids = {pid for pid, _, _ in matches}
    if len(matched_ids) > 1:
        details = ', '.join(f'{pid} ({lang}: {text!r})' for pid, lang, text in matches)
        print(f"WARNING: labels of {spec.labels!r} match different existing properties: {details}. "
              f"Skipping; resolve this by hand and set the ID in {PROPERTY_SPECS_FILE_PATH}.")
        return None
    if matched_ids:
        pid, lang, text = matches[0]
        spec.id = pid
        if verbose:
            print(f"Property {spec.labels!r} matches existing {pid} ({lang} label {text!r}); reusing it.")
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

def bot_pwd_login(authorization):
    """Log in using bot password (BUG in WB? Can't create entities)."""

    BOT_NAME = authorization['BOT_NAME']
    BOT_PWD = authorization['BOT_PWD']
    USER_NAME = authorization['USER_NAME']
    login_instance = wbi_login.Login(user=USER_NAME + '@' + BOT_NAME, 
                                     password=BOT_PWD, mediawiki_api_url=wbi_config['MEDIAWIKI_API_URL'])
    return login_instance


def oauth_env_login(authorization=None):
    """Log in using OAuth1 (BUG in WB? Can't create entities).

Takes tokens and secrets from dict in authorization parameter, if given; else tries to find them in the shell's env."""

    if authorization:
        consumer_token=authorization['CONSUMER_TOKEN'],
        consumer_secret=authorization['CONSUMER_SECRET'],
        access_token=authorization['ACCESS_TOKEN'],
        access_secret=authorization['ACCESS_SECRET']
    else:
        consumer_token  = os.environ["WB_CONSUMER_TOKEN"]
        consumer_secret = os.environ["WB_CONSUMER_SECRET"]
        access_token    = os.environ["WB_ACCESS_TOKEN"]
        access_secret   = os.environ["WB_ACCESS_SECRET"]

    login_instance = wbi_login.OAuth1(
        consumer_token=consumer_token,
        consumer_secret=consumer_secret,
        access_token=access_token,
        access_secret=access_secret,
    )
    return login_instance

def main_account_login(authorization):
    """Log in using main user account."""

    login_instance = wbi_login.Login(user=authorization['USER_NAME'], password=getpass.getpass('Admin1 password: '))
    return login_instance


#
#   MAIN
#
        
def main():
    with Path('../authorization.json').open(mode='r') as authorization_file:
        authorization = json.load(authorization_file)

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
    wbi_config['USER_AGENT'] = f'{authorization["BOT_NAME"]} (https://litmeta.wikibase.cloud/wiki/User:{authorization["USER_NAME"]})'
    wbi_config['MEDIAWIKI_API_URL'] = 'https://litmeta.wikibase.cloud/w/api.php'
    wbi_config['WIKIBASE_URL'] = 'https://litmeta.wikibase.cloud'
    wbi_config['TIMEOUT'] = (5, 30)

    #login_instance = oauth_login(authorization=authorization)
    login_instance = main_account_login(authorization=authorization)
    
    wbi = WikibaseIntegrator(login=login_instance)

    # Ask the API who we are and what rights are active
    info = login_instance.session.get(
    wbi_config['MEDIAWIKI_API_URL'],
    params={
        'action': 'query',
        'meta': 'userinfo',
        'uiprop': 'rights',
        'format': 'json',
    }
    ).json()

    logger.debug(info)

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

