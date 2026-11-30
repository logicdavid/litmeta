# A possible bug in wikibase

Upon creating the bot, I checked the create, move, edit pages box and even delete protected pages box. The main account associated to the bot also has the rights needed to edit terms and properties. But the bot, even though the boxes I described were checked, does not have the necessary rights. My previous bot on wikidata with the same boxes checked had no problems creating items.
Running the script yields:

```shell
% python make_ontology.py 
Logged in as Admin1, but these rights are missing: item-term, property-term.
Edit your bot password / OAuth consumer and tick these grants: Edit existing pages.
```
If we didn't check the right boxes upon bot creation, which ones should we check? How does one grant these rights to the OAuth consumer upon creation? We suspect that OAuth as well as bot password access should in fact grant the bot these rights, and that the behaviour is due to a bug during login on the wikibase side rather than a missing privilege. 
The scipt in this folder `test_bug_API.py` at least confirms this is not a WBI problem but persists when using API access. 
