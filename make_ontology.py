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

CONFIG_FILE_PATH = 'config.json'
LOG_FILE_PATH = 'logs/litmeta.log'
MODEL_FILE_PATH = 'model.json'

PROPS = {'instance_of': None,
         }
ENTITIES = {
   'literary_work':None, 
}

# TODO: type must be 'property' or 'item'
def _write_shared_entity(wbi, entity, type, labels, descriptions):
    """Handles setting metadata and writing."""

    for language, description in descriptions.items():
        entity.descriptions.set(language=language, value=description)
    for language, label in labels.items():
        entity.labels.set(language=language, value=label)
        entity.write()
    return entity.id



def create_property(wbi, label, description, datatype):
    """Create a Property."""
    
    search_results = wbi.session.get(
        wbi_config['MEDIAWIKI_API_URL'],
        params={
            'action': 'wbsearchentities',
            'search': label,
            'language': 'en',
            'type': 'property',
            'format': 'json',
        }
    ).json()

    # If a result exists, return its ID immediately.
    if search_results.get('search'):
        existing_id = search_results['search'][0]['id']
        print(f"Property '{label}' already exists, ID: {existing_id}. Skipping creation.")
        return existing_id

    prop = wbi.property.new(datatype=datatype)
    return _write_shared_entity(prop, label, description)

def create_item(wbi, label, description, claims=None):
    """Create a Item."""

    search_results = wbi.session.get(
            wbi_config['MEDIAWIKI_API_URL'],
            params={
                'action': 'wbsearchentities',
                'search': label,
                'language': 'en',
                'type': 'item',
                'format': 'json',
            }
        ).json()
    
    # If a result exists, return its ID immediately.
    if search_results.get('search') and search_results['search'][0]['description'] == description:
        existing_id = search_results['search'][0]['id']
        print(f"Item '{label}' with descpriotion '{description}'\nalready exists, ID: {existing_id}. Skipping creation.")
        return existing_id
    
    item = wbi.item.new()

    if claims:
        for claim in claims:
            item.claims.add(claim)
    
    return _write_shared_entity(item, label, description)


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


def test_without_wbi(login_instance):
        """This is only for testing purposes (to isolate why creating items didn't work)."""
    
        csrf = login_instance.session.get(
        wbi_config['MEDIAWIKI_API_URL'],
        params={'action': 'query', 'meta': 'tokens', 'format': 'json'}).json()['query']['tokens']['csrftoken']

        payload = {
                                "labels":       {"en": {"language": "en", "value": "Test"}},
                                "descriptions": {"en": {"language": "en", "value": "Created during testing log in methods"}},
                                "aliases":      {},
                                "sitelinks":    {},
                                "claims":       {},
                                "type":         "item",
                    }
        
        variants = [{
                'action': 'wbeditentity',
                'new': 'item',
                'data': '{}',
                'token': csrf,
                'format': 'json',
            },
            {
                'action': 'wbeditentity',
                'new':    'item',
                'data':   json.dumps(payload),
                'token':  csrf,
                'format': 'json',
            },
            {
                'action': 'wbeditentity',
                'new':    'item',
                'data':   '{}',
                'token':  csrf,
                'maxlag': 5,
                'format': 'json',
            },
            {
                'action': 'wbeditentity',
                'new':    'item',
                'data':   json.dumps(payload),
                'token':  csrf,
                'maxlag': 5,
                'format': 'json',
            }
        ]

        results = []
        
        for data in variants:
            check = login_instance.session.post(
                wbi_config['MEDIAWIKI_API_URL'],
                data=data).json()
            results.append(check)
            sleep(5)
        
        for check in results:
            print("\n\n", check, "\n\n") 
        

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
    # create an item
    #
    new_item = wbi.item.new()

    # Add a label and a description (good practice for every entity)
    new_item.labels.set(language="en", value="Example Entity")
    new_item.descriptions.set(language="en", value="Another sample item")

    #login_instance.generate_edit_credentials()

    # Write the item to your instance
    #new_item.write(login=login_instance)
    new_item.write()
    logger.info(f"Created item with ID: {new_item.id}")

    #
    # create a property
    #
    new_property = wbi.property.new(datatype=WikibaseDatatype.STRING)
    new_property.labels.set(language="en", value="Test")
    new_property.descriptions.set(
        language="en", value="Just a test"
    )
    #new_property.write(login=login_instance)
    new_property.write()
    logger.info(f"Created item with ID: {new_property.id}")

    # The written property now has an ID (e.g., "P1") – we need it for the item claim
    property_id = new_property.id


if __name__ == "__main__":
    main()

