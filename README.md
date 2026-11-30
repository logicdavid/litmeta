# LitMeta

To run this script, you need a username at `https://litmeta.wikibase.cloud/`. Then put `authorization.json` in the parent directory (of the project directory, the one containing this README),
and put your username for the litmeta wikibase instance in the `USER_NAME` field in that file.

Run the script with 
```shell
python make_ontology.py
```
and enter your password when prompted. It will create each property described in `properties.json`; provided we do not have a record of having created this property already and provided , and the new property isn't so similar to an already existing one that a quick search turns up a match (this should probably be improved somewhat). Any created property gets its ID and a timestamp saved in `properties.json`. 

## Logging in

`python make_ontology.py --login {auto,oauth,bot,main}` (default `auto`: OAuth if all four tokens are set, else bot password if `BOT_NAME` is set, else main account with a password prompt).

- **Bot password**: create one at `Special:BotPasswords`, then set `BOT_NAME` (the part after the `@`) and `BOT_PWD` (left empty, you are prompted for it).
- **OAuth 1.0a**: propose an owner-only consumer at `Special:OAuthConsumerRegistration/propose/oauth1` and put the four tokens into `CONSUMER_TOKEN`, `CONSUMER_SECRET`, `ACCESS_TOKEN`, `ACCESS_SECRET` (or the environment variables `WB_CONSUMER_TOKEN` etc.).
- Both need the grants **"Edit existing pages"** and **"Create, edit, and move pages"**. Wikibase only gives the `property-create` right through the second one: without it, login works but creating entities fails. The script checks the rights after login and says which grant is missing.

If your `authorization.json` also holds credentials for other wikis, put the litmeta ones in a `"litmeta": { ... }` section; only that section is used then. `--auth PATH` points to a different file.

## TODO: 
 - Create properties.json and items.json describing our data model(s).
 - Use different files for inputting new properties and saving ID and timestamp, and allow to set the names on the commandline.
 - Put ID and creation time as subfields in a separate field in the `.json` output, called `LitMetaBot_data`; adapt script accordingly.
 - Extend the script so it will create items from an items.json in a similar fashion.
 - Write script to upload data entities.
 - Upload.
 - Write script to translate between datamodels, and to export to wikidata.