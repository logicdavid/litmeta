# LitMeta

To run this script, you need a username at `https://litmeta.wikibase.cloud/`. Then put `authorization.json` in the parent directory (of the project directory, the one containing this README),
and put your username for the litmeta wikibase instance in the `USER_NAME` field in that file.

Run the script with 
```shell
python make_ontology.py
```
and enter your password when prompted. It will create each property described in `properties.json`; provided we do not have a record of having created this property already and provided , and the new property isn't so similar to an already existing one that a quick search turns up a match (this should probably be improved somewhat). Any created property gets its ID and a timestamp saved in `properties.json`. 

## TODO: 
 - Use different files for inputting new properties and saving ID and timestamp, and allow to set the names on the commandline.
 - Extend the script so it will create items from an items.json in a similar fashion.
 - Create properties.json and items.json to match our data model(s).
 - Write script to upload data entities.
 - Upload.
 - Write script to translate between datamodels, and to export to wikidata.